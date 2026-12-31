"""Check game files before playing: MAME sets with MAME itself, windowsarcadeloader dumps by their
exe's MD5 against WAL's exe index, other games by opening the file. One line per game."""
from __future__ import annotations

import functools
import hashlib
import re
import subprocess
import zipfile
from pathlib import Path

import yaml

from . import library
from .launcher import LaunchError, find_exe, host_os, load_data, load_profile, data_home


def discs_listed(files: list[Path]) -> set[Path]:
    from .discs import _lines
    return {m.parent / ln for m in files if m.suffix.lower() == ".m3u" for ln in _lines(m)}


def games_in(roms: Path, systems: dict) -> list[tuple[str, Path]]:
    """(system, file) for every game file in the ROM folder, by its system folder's extensions."""
    found = []
    for sid, system in systems.items():
        exts = {e.lower() for e in system.get("extensions") or []}
        folder = roms / sid
        if not exts or not folder.is_dir():
            continue
        files = [f for f in sorted(folder.rglob("*")) if f.is_file() and f.suffix.lower() in exts]  # as scanner.scan: in subfolders too
        discs = discs_listed(files)
        found += [(sid, f) for f in files if f not in discs]  # the playlist stands for its discs
    return found


def parse_mame(output: str, code: int, name: str = r"\S+") -> tuple[bool, str]:
    """`mame -verifyroms` output -> (ok, reason); name: the set asked for (its line only, not its parent's)."""
    m = re.search(rf"romset {name} (?:\[\S+\] )?is (good|best available)", output)
    if m:
        return True, "MAME: " + ("good" if m.group(1) == "good" else "best available (some dumps are known bad)")
    if "No matching systems found" in output:
        return False, "MAME does not know this set name (renamed or from another MAME version)"
    if re.search(r'romset "?\S+?"? not found', output):
        return False, "MAME: set not found in this folder"
    missing = len(re.findall(r"- NOT FOUND", output))
    wrong = len(re.findall(r"- INCORRECT (?:LENGTH|CHECKSUM)", output))
    if missing or wrong or " is bad" in output:
        return False, f"MAME: bad set, {missing} files missing, {wrong} files wrong (another MAME version's set?)"
    return code == 0, f"MAME exit code {code}"


def check_mame(mame: Path, rom: Path) -> tuple[bool, str]:
    r = subprocess.run([str(mame), "-verifyroms", rom.stem, "-rompath", str(rom.parent)], cwd=mame.parent,
                       capture_output=True, text=True, errors="replace", timeout=120)
    return parse_mame(r.stdout + r.stderr, r.returncode, re.escape(rom.stem))


def md5(path: Path) -> str:
    st = Path(path).stat()
    return _md5(str(path), st.st_size, st.st_mtime_ns)


@functools.lru_cache(maxsize=32)  # the launch check and its prompt hash the same big exe: read it once
def _md5(path: str, size: int, mtime: int) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def loader_exe(loader: Path) -> str:
    """The game exe a .windowsloader file names: its first line that isn't empty or a # comment (ours start with one)."""
    return next((l.strip() for l in loader.read_text(encoding="utf-8", errors="replace").splitlines()
                 if l.strip() and not l.strip().startswith("#")), "")


def check_wal(index: list[dict], loader: Path) -> tuple[bool, str]:
    rel = loader_exe(loader)
    exe = loader.parent / rel
    if not rel or not exe.is_file():
        return False, f"game exe '{rel}' named in {loader.name} is missing"
    size, digest = exe.stat().st_size, md5(exe)
    known = [e for e in index if e.get("size") == size and e.get("md5") == digest]
    if known:
        return True, f"known version of {known[0]['game']}"
    same_game = [e for e in index if e.get("game") == loader.stem]
    if same_game:
        return False, f"{exe.name} differs from every known version of {loader.stem} (modified or other release)"
    return False, f"{exe.name} is not in windowsarcadeloader's list of known games"


def check_file(path: Path) -> tuple[bool, str]:
    if path.stat().st_size == 0:
        return False, "empty file"
    if path.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(path) as z:
                if not z.namelist():
                    return False, "empty zip"
                bad = z.testzip()
        except zipfile.BadZipFile:
            return False, "not a readable zip"
        return (False, f"damaged zip entry {bad}") if bad else (True, "zip readable")
    return True, "file readable"


def verify(targets: list[str] | None = None, roms: Path | None = None) -> list[tuple[bool, str]]:
    """(ok, line) per game: targets are game files or profile ids, default every game in the ROM folder."""
    systems, emus, os_name = load_data("systems.yaml"), load_data("emulators.yaml"), host_os()
    games = []
    for t in targets or []:
        path = Path(t)
        if not path.exists():
            saved = data_home() / "profiles" / f"{t}.yaml"
            if not saved.exists():
                raise LaunchError(f"{t}: no such game file or profile")
            prof = load_profile(saved)
            games.append((prof["system"], Path(prof.get("rom", ""))))
        else:
            from .scanner import _system_of
            games.append((_system_of(path.resolve(), systems) or path.parent.name, path))
    if not targets:
        games = games_in(Path(roms or library.settings()["roms"]), systems)
    tools: dict[str, object] = {}

    def tool(emu_id):  # the emulator's exe, or the LaunchError saying it is missing; looked up once
        if emu_id not in tools:
            try:
                tools[emu_id] = find_exe(emu_id, emus[emu_id], os_name)
            except LaunchError as e:
                tools[emu_id] = e
        return tools[emu_id]

    results = []
    for sid, path in games:
        emu = (systems.get(sid) or {}).get("emulator")
        try:
            if not path.is_file():
                ok, why = False, "file not found"
            elif emu == "mame":
                mame = tool("mame")
                ok, why = (False, str(mame)) if isinstance(mame, Exception) else check_mame(mame, path)
            elif emu == "windowsarcadeloader":
                profiles = library._wal_profiles(os_name)  # the launch check's lookup (beside the exe, or above dist/)
                index_file = profiles / "exe-index.yaml" if profiles else None
                if index_file is None or not index_file.exists():
                    ok, why = False, "windowsarcadeloader's exe index not found (is it installed?)"
                else:
                    ok, why = check_wal(yaml.safe_load(index_file.read_text(encoding="utf-8")) or [], path)
            else:
                ok, why = check_file(path)
        except (OSError, subprocess.SubprocessError) as e:
            ok, why = False, str(e)
        results.append((ok, f"{'OK     ' if ok else 'PROBLEM'} {sid}/{path.name}: {why}"))
    return results
