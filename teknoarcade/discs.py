"""Games on more than one disc. Every library sync writes a playlist (.m3u) for the discs of a game whose emulator
takes one, so the menu shows one game and saves are shared. RetroArch keeps the disc a game was stopped at in a
.ldci file beside the saves; starting with another disc writes that file. The other emulators get the disc's own file."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import launcher, players
from .launcher import load_data

DISC = re.compile(r"[ _]*[(\[](?:disc|disk|cd)[ _]*(\d+)(?:[ _]*of[ _]*\d+)?[)\]]", re.I)  # the menu's Discs.cpp has the same


def number(name: str) -> int:
    """Which disc a file is, 0 for a game that says nothing about discs."""
    found = DISC.search(name)
    return int(found[1]) if found else 0


def _set(path: Path) -> list[Path]:
    """The discs of the game this disc belongs to, in order: same name, region and kind of file."""
    key = DISC.sub("", path.name)
    return sorted((f for f in path.parent.iterdir() if number(f.name) and DISC.sub("", f.name) == key), key=lambda f: number(f.name))


def _lines(m3u: Path) -> list[str]:
    lines = m3u.read_text(encoding="utf-8", errors="replace").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def sync(roms: Path, log=print) -> list[tuple[str, Path]]:
    added = []
    for sid, system in load_data("systems.yaml").items():
        folder = roms / sid
        if ".m3u" not in (system.get("extensions") or []) or not folder.is_dir():
            continue
        exts = set(system["extensions"]) - {".m3u"}
        listed = {ln.lower() for m in folder.glob("*.m3u") for ln in _lines(m)}
        for first in sorted(f for f in folder.iterdir() if f.suffix.lower() in exts and number(f.name) == 1):
            found = _set(first)
            m3u = folder / (DISC.sub("", first.stem) + ".m3u")
            if len(found) < 2 or m3u.exists() or first.name.lower() in listed:
                continue
            m3u.write_text("\n".join(f.name for f in found) + "\n", encoding="utf-8", newline="\n")
            added.append((sid, m3u))
            log(f"added {sid}/{m3u.name} ({len(found)} discs)")
    return added


def clean(roms: Path) -> None:
    """Playlists of discs that were taken out of the menu go with them (a link to a disk that is away counts as there)."""
    for m3u in roms.glob("*/*.m3u"):
        if (lines := _lines(m3u)) and not any(os.path.lexists(m3u.parent / ln) for ln in lines):
            m3u.unlink()


def _record(m3u: Path) -> Path | None:
    """RetroArch's note of the disc this game was stopped at, for the player's own saves or everyone's."""
    home = launcher.data_home()
    saves = (players.saves(home) or home) / "saves"
    found = [f for f in [saves / f"{m3u.stem}.ldci", *saves.glob("*/*.ldci")] if f.stem == m3u.stem and f.is_file()]
    return max(found, key=lambda f: f.stat().st_mtime, default=None)


def _discs(rom: str) -> tuple[Path, list[Path]]:
    path = Path(rom)
    if path.suffix.lower() == ".m3u":
        return path, [path.parent / ln for ln in _lines(path)]
    return path, _set(path) if number(path.name) else []


def game(rom: str) -> dict:
    """What the menu's Start With shows: the discs, and which one was played last (from 0)."""
    path, all_ = _discs(rom)
    at = all_.index(path) if path in all_ else 0
    if path.suffix.lower() == ".m3u" and (record := _record(path)):
        try:
            at = int(json.loads(record.read_text(encoding="utf-8")).get("image_index", 0))
        except (ValueError, AttributeError, TypeError):
            pass  # RetroArch starts such a file over as well
    return {"discs": [{"name": f"Disc {number(f.name) or n}", "path": str(path if path.suffix.lower() == ".m3u" else f)}
                      for n, f in enumerate(all_, 1)], "at": at if 0 <= at < len(all_) else 0}


def start(rom: str, index: int) -> None:
    """The next start of this playlist is with that disc (from 0)."""
    path, all_ = _discs(rom)
    if path.suffix.lower() != ".m3u" or not 0 <= index < len(all_):
        return
    record = _record(path)
    old = {}
    if record:
        try:
            old = json.loads(record.read_text(encoding="utf-8"))
        except ValueError:
            pass
    else:
        record = _new_record(path)
    # the core compares the path with its own, so one it wrote keeps its folder as it is
    folder = re.match(r".*[\\/]|", str(old.get("image_path") or ""))[0]
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"version": "1.0", "image_index": index,
                                  "image_path": folder + all_[index].name if folder else str(all_[index])}), encoding="utf-8")


def _new_record(m3u: Path) -> Path:
    """Where RetroArch will look: its saves are in a folder named after the core."""
    from . import scanner
    launch = launcher.prepare(scanner.profile_for_file(m3u, None, launcher.data_home() / "profiles"))
    core = Path(launch.cmd[launch.cmd.index("-L") + 1]) if "-L" in launch.cmd else None
    home = launcher.data_home()
    saves = (players.saves(home) or home) / "saves"
    name = ""
    if core:
        info = Path(launch.cmd[0]).parent / "info" / (re.sub(r"\.(dll|so|dylib)$", "", core.name) + ".info")
        if info.is_file():
            found = re.search(r'^corename\s*=\s*"([^"]+)"', info.read_text(encoding="utf-8", errors="replace"), re.M)
            name = found[1] if found else ""
    return saves / name / f"{m3u.stem}.ldci"
