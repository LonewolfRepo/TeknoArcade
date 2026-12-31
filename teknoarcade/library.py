"""The game library: the user's game folders brought into ES-DE's ROM folder, with art.

Your original game files are never changed: files as hard links (symbolic links across drives),
game dumps (folders) as directory junctions. Art (covers, screenshots, title screens) comes
from libretro's thumbnail collection, by game name, into ES-DE's downloaded_media folder.

settings.yaml:
    library:
      folders: [C:/Users/me/Downloads/NES ROMS, D:/Arcade]
      roms: C:/Users/me/TeknoArcade/roms         # ES-DE's ROM folder (default <data>/roms)
"""
from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .launcher import data_home, load_data, user_settings

# File types that belong to one system only; other types (.zip, .iso, .chd...) need a hint
# from a folder name (NES ROMS, Genesis, MAME...).
_UNIQUE = {".nes": "nes", ".sfc": "snes", ".smc": "snes", ".z64": "n64", ".n64": "n64", ".v64": "n64",
           ".gba": "gba", ".gen": "megadrive", ".rvz": "gamecube", ".gcz": "gamecube",
           ".cdi": "dreamcast", ".gdi": "dreamcast", ".xbe": "chihiro", ".sms": "mastersystem", ".gg": "gamegear",
           ".32x": "sega32x", ".pce": "pcengine", ".gb": "gb", ".gbc": "gbc", ".nds": "nds", ".vb": "virtualboy",
           ".ngp": "ngp", ".ngc": "ngpc", ".ws": "wswan", ".wsc": "wswanc", ".a26": "atari2600", ".a78": "atari7800",
           ".lnx": "lynx", ".d64": "c64", ".adf": "amiga500", ".wbfs": "wii",
           ".wua": "wiiu", ".rpx": "wiiu", ".3ds": "3ds", ".cci": "3ds", ".vpk": "psvita"}
_ALIASES = [("nintendo entertainment system", "nes"), ("famicom", "nes"), ("super nintendo", "snes"),
            ("super famicom", "snes"), ("nintendo 64", "n64"), ("game boy advance", "gba"),
            ("mega drive", "megadrive"), ("genesis", "megadrive"), ("playstation 2", "ps2"),
            ("ps2", "ps2"), ("playstation portable", "psp"), ("playstation", "psx"), ("ps1", "psx"), ("psx", "psx"), ("gamecube", "gamecube"),
            ("dreamcast", "dreamcast"), ("neo geo", "neogeo"), ("master system", "mastersystem"), ("game gear", "gamegear"),
            ("sega cd", "segacd"), ("mega cd", "segacd"), ("saturn", "saturn"), ("pc engine", "pcengine"),
            ("turbografx", "pcengine"), ("wii u", "wiiu"), ("arcade", "mame"), ("coleco", "colecovision")]
_SKIP_DIRS = {"bepinex", "__macosx", ".git", "appdata", "node_modules", "$recycle.bin"}
# a folder holding one of these is an emulator's or loader's own install: its files (BIOS, test discs) are no games
_EMU_MARKERS = {"teknoparrotui.exe", "dolphin.exe", "retroarch.exe", "mame.exe", "pcsx2.exe", "pcsx2-qt.exe",
                "duckstation-qt-x64-releaseltcg.exe", "ppsspp.exe", "flycast.exe", "supermodel.exe", "cemu.exe",
                "rpcs3.exe", "xemu.exe", "es-de.exe", "teknoarcadeui.exe", "openparrotloader.exe", "openparrotloader64.exe"}

# libretro-thumbnails playlists per system (github.com/libretro-thumbnails, one repository each)
LIBRETRO = {"nes": "Nintendo - Nintendo Entertainment System", "snes": "Nintendo - Super Nintendo Entertainment System",
            "n64": "Nintendo - Nintendo 64", "gba": "Nintendo - Game Boy Advance",
            "megadrive": "Sega - Mega Drive - Genesis", "psx": "Sony - PlayStation", "ps2": "Sony - PlayStation 2",
            "gamecube": "Nintendo - GameCube", "dreamcast": "Sega - Dreamcast",
            "mastersystem": "Sega - Master System - Mark III", "gamegear": "Sega - Game Gear", "sega32x": "Sega - 32X",
            "segacd": "Sega - Mega-CD - Sega CD", "saturn": "Sega - Saturn", "pcengine": "NEC - PC Engine - TurboGrafx 16",
            "pcenginecd": "NEC - PC Engine CD - TurboGrafx-CD", "gb": "Nintendo - Game Boy", "gbc": "Nintendo - Game Boy Color",
            "nds": "Nintendo - Nintendo DS", "virtualboy": "Nintendo - Virtual Boy", "ngp": "SNK - Neo Geo Pocket",
            "ngpc": "SNK - Neo Geo Pocket Color", "wswan": "Bandai - WonderSwan", "wswanc": "Bandai - WonderSwan Color",
            "atari2600": "Atari - 2600", "atari7800": "Atari - 7800", "lynx": "Atari - Lynx",
            "colecovision": "Coleco - ColecoVision", "intellivision": "Mattel - Intellivision", "3do": "The 3DO Company - 3DO",
            "psp": "Sony - PlayStation Portable", "msx": "Microsoft - MSX", "c64": "Commodore - 64", "amiga500": "Commodore - Amiga",
            "dos": "DOS", "wii": "Nintendo - Wii", "3ds": "Nintendo - Nintendo 3DS", "ps3": "Sony - PlayStation 3",
            "psvita": "Sony - PlayStation Vita", "xbox": "Microsoft - Xbox",
            **{s: "MAME" for s in ("mame", "cps1", "cps2", "cps3", "neogeo", "naomi", "naomi2", "atomiswave",
                                   "model2", "stv", "model1", "segas32", "hikaru", "namcos11", "namcos12",
                                   "namcos21", "namcos22", "namcos23", "hornet", "viper", "konamim2", "cojag",
                                   "harddriv", "hng64", "psikyo", "taitotz", "taitojc", "taitopjc", "taitofx1",
                                   "taitogn", "midzeus", "vegas", "midvunit", "seibuspi", "gaelco3d", "cobra",
                                   "taitoz", "taitoair", "namcofl", "gticlub", "plygonet", "iteagle", "crystal",
                                   "gaelco4", "vp101", "mediagx")}}
ART = {"covers": "Named_Boxarts", "screenshots": "Named_Snaps", "titlescreens": "Named_Titles"}
LOGOS = {"marquees": "Named_Logos"}  # fetched while the menu is open: a big library has thousands
API = "https://api.github.com/repos/libretro-thumbnails"
RAW = "https://raw.githubusercontent.com/libretro-thumbnails"
DISCS = (".iso", ".chd", ".cue", ".cso")  # several systems have games in these files
_REGIONS = ["USA", "World", "Europe", "Japan"]


def settings() -> dict:
    lib = dict(user_settings().get("library") or {})
    lib.setdefault("folders", [])
    lib.setdefault("systems", {})  # folder -> the system the user chose for it (a folder without one: detected)
    lib["roms"] = Path(lib.get("roms") or data_home() / "roms")
    return lib


def system_for(path: Path, systems: dict) -> str | None:
    ext = path.suffix.lower()
    if ext in _UNIQUE:
        return _UNIQUE[ext]
    for parent in path.parents:
        name = parent.name.lower()
        tokens = set(re.split(r"[^a-z0-9]+", name))
        for sid, system in systems.items():
            if sid in tokens and ext in {e.lower() for e in system.get("extensions") or []}:
                return sid
        for alias, sid in _ALIASES:
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", name) and ext in {e.lower() for e in systems[sid].get("extensions") or []}:
                return sid
    return None


def _wal_profiles(os_name: str = "windows") -> Path | None:
    """windowsarcadeloader's systemprofiles folder, if it is installed."""
    from .launcher import find_exe, LaunchError
    try:
        exe = find_exe("windowsarcadeloader", load_data("emulators.yaml")["windowsarcadeloader"], os_name)
    except LaunchError:
        return None
    return next((d / "systemprofiles" for d in (exe.parent, exe.parent.parent)  # next to the launcher, or above dist/
                 if (d / "systemprofiles").is_dir()), None)


def wal_index() -> dict[str, list[dict]]:
    """windowsarcadeloader's known game executables (its exe-index.yaml), by file name in lower case."""
    f = (_wal_profiles() or Path("/nonexistent")) / "exe-index.yaml"
    return _wal_index(str(f), f.stat().st_mtime if f.is_file() else 0)


@functools.lru_cache(maxsize=2)
def _wal_index(path: str, mtime: float) -> dict[str, list[dict]]:
    """Read once per version of the file (a loader update is still seen): a sync looked it up 53 times."""
    import yaml
    f = Path(path)
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    index = {}
    for e in (yaml.load(f.read_text(encoding="utf-8"), Loader=loader) if mtime else None) or []:
        index.setdefault(e["exe"].rsplit("/", 1)[-1].lower(), []).append(e)
    return index


def wal_game(root: Path, name: str, index: dict, loose: bool = False) -> dict | None:
    """The exe-index entry of a dump without its .windowsloader file: its exe by name and size, a marker file if several."""
    def has(rel, size):
        try:
            return (root / rel).stat().st_size == size
        except OSError:
            return False
    hits = [e for e in index.get(name.lower(), []) if has(e["exe"], e["size"])]
    if len(hits) > 1:
        hits = [e for e in hits if e.get("marker") and has(e["marker"], e["marker_size"])]
    if not hits and (loose or root.name.lower().endswith(".teknoparrot")):
        # a TeknoParrot dump: often another revision of the exe (Mario Kart DX's, 400 KB smaller): its name alone, if only one game has it
        by_name = [e for e in index.get(name.lower(), []) if "/" not in e["exe"] and (root / e["exe"]).is_file()]
        hits = by_name if len({e["game"] for e in by_name}) == 1 else []
    return hits[0] if len(hits) == 1 or (hits and len({e["game"] for e in hits}) == 1) else None  # shortcut: no MD5 check (size + name + marker), add it if a false match shows up


def find_games(folder: Path, skip=(), system: str | None = None, unsure: list | None = None) -> list[tuple[str, Path]]:
    """(system, file or dump folder) for every game under folder; skip: folders not to enter (the menu's own);
    system: the one the user chose for the folder, nothing detected; unsure: gets the discs whose system can't be told."""
    systems = load_data("systems.yaml")
    if system:
        return _games_of(folder, system, systems, {Path(p).resolve() for p in skip})
    exts = set(_UNIQUE) | {e.lower() for s in systems.values() for e in s.get("extensions") or []}
    skip = {Path(p).resolve() for p in skip}
    # shortcut: a skip folder is recognised by name first (resolving every folder cost a quarter of a sync);
    # a link to it under another name would be entered, check links too if that ever shows up
    skip_names = {p.name.lower() for p in skip}
    found, index = [], wal_index()
    for root, dirs, files in os.walk(folder):
        here = Path(root)
        if any(f.lower().endswith(".windowsloader") for f in files):  # windowsarcadeloader dump: the whole folder
            found.append(("windows-arcade", here))
            dirs[:] = []
            continue
        game = next((g for f in files if f.lower() in index and (g := wal_game(here, f, index))), None)
        # shortcut: only dumps whose exe sits at their root (most); a nested exe needs the root found from its path
        if game and "/" not in game["exe"]:  # a dump with no .windowsloader file, known by its exe
            found.append(("windows-arcade", here))
            dirs[:] = []
            continue
        if any(f.lower() in _EMU_MARKERS for f in files):  # e.g. TeknoParrot's Triforce BIOS segaboot.gcm
            dirs[:] = []
            continue
        if here.name.lower().endswith(".teknoparrot"):  # a PC arcade dump: its data files are no console games
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if d.lower() not in _SKIP_DIRS and not d.startswith(".")
                         and not (d.lower() in skip_names and (here / d).resolve() in skip))
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in exts:  # most files: no game extension, no Path made
                sid = system_for(here / name, systems)
                if sid:
                    found.append((sid, here / name))
                elif unsure is not None and name.lower().endswith(DISCS):
                    unsure.append(here / name)
    return found


def _games_of(folder: Path, sid: str, systems: dict, skip: set) -> list[tuple[str, Path]]:
    """The games of a folder the user said holds `sid` games."""
    if sid == "windows-arcade":  # the folder is one game, or each folder in it is
        index = wal_index()
        known = lambda d: any(d.glob("*.windowsloader")) or any(
            f.is_file() and f.name.lower() in index and wal_game(d, f.name, index, loose=True) for f in d.iterdir())
        dirs = [folder] if known(folder) else [d for d in sorted(folder.iterdir()) if d.is_dir() and known(d)]
        return [(sid, d) for d in dirs]
    exts = {e.lower() for e in systems.get(sid, {}).get("extensions") or []} | {e for e, s in _UNIQUE.items() if s == sid}
    found = []
    for root, dirs, files in os.walk(folder):
        if any(f.lower() in _EMU_MARKERS for f in files) or Path(root).name.lower().endswith(".teknoparrot"):
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if d.lower() not in _SKIP_DIRS and not d.startswith(".")
                         and (Path(root) / d).resolve() not in skip)
        found += [(sid, Path(root) / f) for f in sorted(files) if Path(f).suffix.lower() in exts]
    return found


def _link(src: Path, dst: Path) -> str:
    """Put src at dst without copying it. Returns how, or raises OSError."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".m3u" and src.is_file():  # the discs it lists are all in one folder here
        lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
        dst.write_text("".join(re.split(r"[\\/]", ln.strip())[-1] + "\n" for ln in lines if ln.strip() and not ln.startswith("#")),
                       encoding="utf-8", newline="\n")
        return "list of discs"
    if src.suffix.lower() == ".cue" and src.is_file():  # the emulator looks for the tracks beside it
        for name in re.findall(r'^\s*FILE\s+"([^"]+)"', src.read_text(encoding="utf-8", errors="replace"), re.M | re.I):
            track = src.parent / name
            if track.is_file() and "/" not in name and "\\" not in name and not (dst.parent / name).exists():
                _link(track, dst.parent / name)
    if src.is_dir():
        if sys.platform.startswith("win"):
            import _winapi
            _winapi.CreateJunction(str(src), str(dst))  # no admin rights needed, unlike a symlink
            return "junction"
        os.symlink(src, dst, target_is_directory=True)
        return "symlink"
    try:
        os.link(src, dst)
        return "hard link"
    except OSError:
        os.symlink(src, dst)  # another drive: needs Developer Mode on Windows
        return "symlink"


_MIRROR = "# TeknoArcade: links to "


def _mirror(src: Path, dst: Path) -> str:
    """A PC arcade dump: a folder of links to its files plus our own .windowsloader file, so the dump stays
    untouched and files it lacks can be added beside the links."""
    marker = next(src.glob("*.windowsloader"), None)
    if marker:
        from .verify import loader_exe
        exe = loader_exe(marker)
        game = {"game": marker.stem, "exe": exe}
    else:
        game = next(g for f in src.iterdir() if (g := wal_game(src, f.name, wal_index(), loose=True)))
    _fill(src, dst, skip=marker)
    (dst / f"{game['game']}.windowsloader").write_text(f"{_MIRROR}{src}\n{_LAYOUT}\n{game['exe']}\n", encoding="utf-8")
    return "links"


_SYSTEM_DIRS = {"$recycle.bin", "system volume information"}
# Files a game writes (scores, settings, audits: Batman's 888 KB ScoreTable.txt, Justice League's JLH.ini) are
# copied, up to this size; the rest is hard linked. So writes land in the menu's copy, never in the user's dump,
# and game data isn't duplicated (copying every small file cost 2.7 GB on the test PC).
# shortcut: a save of another type, or a big file rewritten in place, still writes through; add its type if one shows up
_COPY_MAX = 4 << 20
_WRITTEN = {"", ".ini", ".txt", ".cfg", ".conf", ".xml", ".json", ".dat", ".sav", ".bak", ".db", ".sqlite", ".log",
            ".nv", ".nvram", ".eep", ".hst", ".csv", ".reg", ".prefs"}
_LAYOUT = "# layout: real folders, written files copied (2)"


def _copied(f: Path) -> bool:
    return f.suffix.lower() in _WRITTEN and f.stat().st_size <= _COPY_MAX


def _fill(src: Path, dst: Path, skip: Path | None = None) -> None:
    """The dump's folders made as real folders in dst, its files copied or hard linked (_COPY_MAX). Also repairs
    a mirror made by older versions: a linked folder becomes real, a small hard-linked file a copy, content first."""
    dst.mkdir(parents=True, exist_ok=True)  # a game taken out before keeps what it wrote here
    for f in src.iterdir():
        d = dst / f.name
        if f == skip or f.name.lower() in _SYSTEM_DIRS:
            continue
        if f.is_dir():
            if d.is_symlink() or (d.exists() and _is_link(d)):
                d.unlink() if d.is_symlink() else os.rmdir(d)  # rmdir: the junction only, never what it points to
            _fill(f, d)
        elif not d.exists():
            shutil.copy2(f, d) if _copied(f) else _link(f, d)
        elif d.is_file() and d.stat().st_nlink > 1 and _copied(f) and os.path.samefile(f, d):
            tmp = d.with_name(d.name + ".teknoarcade-copy")  # content first, then the switch
            shutil.copy2(f, tmp)
            os.replace(tmp, d)
        elif (d.is_file() and d.stat().st_nlink == 1 and not _copied(f) and d.stat().st_size == f.stat().st_size
              and int(d.stat().st_mtime) == int(f.stat().st_mtime)):
            tmp = d.with_name(d.name + ".teknoarcade-link")  # an untouched copy of game data: a link again (space)
            _link(f, tmp)
            os.replace(tmp, d)


def _unmirror(dst: Path, src: Path | None, marker: Path | None = None) -> None:
    """A mirror's links, and copies the game never changed, taken away; what the game wrote stays."""
    for c in dst.iterdir():
        s = src / c.name if src else None
        if c.is_symlink() or _is_link(c):
            c.unlink() if c.is_symlink() else os.rmdir(c)  # rmdir: the junction only
        elif c.is_dir():
            _unmirror(c, s)
            if not any(c.iterdir()):
                os.rmdir(c)
        elif c == marker or c.stat().st_nlink > 1:
            c.unlink()
        elif s and s.is_file() and s.stat().st_size == c.stat().st_size and int(s.stat().st_mtime) == int(c.stat().st_mtime):
            c.unlink()  # our copy, untouched since  # a dump copied from a whole drive brings these


def _wal_name(gid: str, fallback: str | None = None) -> str:
    """A game's folder name: the loader profile's name ("Mario Kart Arcade GP DX"), else fallback or its id title-cased."""
    import yaml
    f = next((_wal_profiles() or Path("/nonexistent")).glob(f"*/{gid}.yaml"), None)
    name = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("name") if f else None
    return re.sub(r'[<>"/\\|?*]', "", str(name or fallback or gid.replace("-", " ").title()).replace(":", " -")).strip()


def _dump_id(src: Path) -> str | None:
    marker = next(src.glob("*.windowsloader"), None)
    if marker:
        return marker.stem
    game = next((g for f in src.iterdir() if (g := wal_game(src, f.name, wal_index(), loose=True))), None)
    return game and game["game"]


def _menu_ids(roms: Path) -> set[str]:
    return {m.stem for m in (roms / "windows-arcade").glob("*/*.windowsloader")}


def sync(roms: Path | None = None, log=print, only: str | None = None) -> list[tuple[str, Path]]:
    """Link every game of the library folders (or only one of them) into the ROM folder; what was added."""
    lib = settings()
    roms, added = Path(roms or lib["roms"]), []
    # the files the menu already holds, wherever the user put them: a game moved to the right system's folder stays there
    placed = {(st.st_dev, st.st_ino) for f in (roms.glob("*/*") if roms.is_dir() else []) if f.is_file() and (st := f.stat())}
    folders = [Path(f) for f in ([only] if only else lib["folders"])]
    for folder in folders:
        if not only and not lib["systems"].get(str(folder)) and any(o in folder.parents and not lib["systems"].get(str(o)) for o in folders):
            continue  # inside another library folder, which finds its games already
        if not folder.is_dir():
            log(f"missing folder: {folder}")
            continue
        for sid, src in find_games(folder, skip=[roms], system=lib["systems"].get(str(folder))):
            dst = roms / sid / src.name
            if sid == "windows-arcade" and src.is_dir():
                gid = _dump_id(src)
                mine = roms / sid / _wal_name(gid, src.name)
                lines = (mine / f"{gid}.windowsloader").read_text(encoding="utf-8").splitlines() \
                    if (mine / f"{gid}.windowsloader").is_file() else []
                if lines and lines[0] == f"{_MIRROR}{src}":
                    try:  # this dump's mirror, made by an older version: its links made safe, once
                        if _LAYOUT not in lines:
                            _mirror(src, mine)
                    except OSError as e:
                        log(f"could not update {mine.name}: {e}")
                    continue
                if gid in _menu_ids(roms):
                    continue  # the menu already has this game (e.g. a set-up copy with its input patch)
                dst = roms / sid / _wal_name(gid, src.name)  # named after the game, not the download's folder
                if dst.is_symlink() or (dst / f"{gid}.windowsloader").exists():
                    continue  # (a folder left by a game taken out, with only what it wrote: filled again)
            elif dst.exists() or dst.is_symlink() or (src.stat().st_dev, src.stat().st_ino) in placed:
                continue
            try:
                how = _link(src, dst) if not (sid == "windows-arcade" and src.is_dir()) else _mirror(src, dst)
            except OSError as e:
                log(f"could not add {src.name}: {e}")
                continue
            added.append((sid, dst))
            log(f"added {sid}/{src.name} ({how})")
    from . import discs
    added += discs.sync(roms, log=log)
    if not only:
        from . import stores
        added += stores.sync(roms, log=log)
    return added


def remove_folder(folder: str, roms: Path | None = None, log=print) -> int:
    """Take a folder out of the library and its games out of the menu: only our links go, never a game."""
    import yaml
    lib = settings()
    roms, removed = Path(roms or lib["roms"]), 0
    src_dir = Path(os.path.realpath(folder))
    # TeknoArcade's own folders (its data, its install with games\ copies) hold set-up games: a broad Remove keeps them
    own = [Path(os.path.realpath(p)) for p in (data_home(), Path(__file__).parents[1])]
    inside = lambda p: (p == src_dir or src_dir in p.parents) and not any(o == p or o in p.parents for o in own)
    hard = {}  # (device, inode) -> the menu's hard link: its source is found by walking the folder
    # every link the menu holds, whatever rule made it (rules change; a removed folder leaves nothing)
    for dst in (roms.glob("*/*") if roms.is_dir() else []):
        try:
            marker = next(dst.glob("*.windowsloader"), None) if dst.is_dir() and not _is_link(dst) else None
            head = marker.read_text(encoding="utf-8").partition("\n")[0] if marker else ""
            if head.startswith(_MIRROR):
                source = Path(os.path.realpath(head[len(_MIRROR):]))
                if inside(source):
                    from . import addons
                    addons.swap(dst, {})  # the originals' links back first
                    _unmirror(dst, source if source.is_dir() else None, marker)
                    # what the game or TeknoArcade wrote here (saves, settings, extra files) stays, off the menu
                    if not any(dst.iterdir()):
                        os.rmdir(dst)
                    removed += 1
                continue
            real = Path(os.path.realpath(dst))
            if _is_link(dst):
                if inside(real):
                    dst.unlink() if dst.is_symlink() else os.rmdir(dst)  # rmdir: the junction only
                    removed += 1
            elif dst.is_file() and dst.stat().st_nlink > 1:
                st = dst.stat()
                hard[(st.st_dev, st.st_ino)] = dst
        except OSError as e:
            log(f"could not remove {dst.name}: {e}")
    roms_real = Path(os.path.realpath(roms))
    for root, dirs, files in (os.walk(src_dir) if hard else []):
        dirs[:] = [d for d in dirs if Path(os.path.realpath(Path(root) / d)) != roms_real]
        for name in files:
            try:
                st = os.lstat(Path(root) / name)
                dst = hard.pop((st.st_dev, st.st_ino), None)
                if dst is not None:
                    dst.unlink()  # a hard link: the game stays in its own folder
                    removed += 1
            except OSError as e:
                log(f"could not remove {name}: {e}")
        if not hard:
            break
    from . import discs
    discs.clean(roms)
    path = data_home() / "settings.yaml"
    data = user_settings()
    folders = data.setdefault("library", {}).setdefault("folders", [])
    data["library"]["folders"] = [f for f in folders if f != folder]
    (data["library"].get("systems") or {}).pop(folder, None)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return removed


def _is_link(p: Path) -> bool:
    return Path(os.path.realpath(p)) != Path(os.path.realpath(p.parent)) / p.name  # a symlink or junction


# --- extra files a game's loader profile takes from its dump (codecs, cabinet DLLs) --------------
EXTRA_INFO = {"ir50_32.dll": "the Indeo 5 video codec, for its movies",
              "msvcr71.dll": "the Visual C++ 2003 runtime", "msvcp71.dll": "the Visual C++ 2003 runtime",
              "mfc71.dll": "the Visual C++ 2003 MFC runtime"}


def extras_dir() -> Path:
    """One folder for files games lack: what is dropped here once serves every game that needs it."""
    d = data_home() / "extra-files"
    d.mkdir(parents=True, exist_ok=True)
    return d


def wal_profile(dump: Path) -> dict:
    """The game's windowsarcadeloader profile (system layer, then the user's), as far as TeknoArcade reads it."""
    import yaml
    marker, profiles = next(dump.glob("*.windowsloader"), None), _wal_profiles()
    out = {"files": {}, "tricks": []}
    if not marker or not profiles:
        return out
    for layer in (profiles, profiles.parent / "userprofiles"):  # the user's layer can add files
        for f in layer.glob(f"*/{marker.stem}.yaml"):
            d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            out["files"].update(d.get("files") or {})
            out["tricks"] += [t for t in (d.get("tricks") or []) + (d.get("prefix_tricks") or []) if isinstance(t, str)]
    return out


def needed_extras(dump: Path) -> list[str]:
    """The files (paths in the dump) the game's windowsarcadeloader profiles take from its dump."""
    files = wal_profile(dump)["files"]
    return [v.split("/", 1)[1] for v in files.values() if isinstance(v, str) and v.startswith("{dump}/")]


def _find_file(name: str, folders) -> Path | None:
    name = name.lower()
    for folder in folders:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d.lower() not in _SKIP_DIRS and not d.startswith(".")]
            hit = next((f for f in files if f.lower() == name), None)
            if hit:
                return Path(root) / hit
    return None


def fill_extras(dump: Path, log=print) -> list[str]:
    """Put in the files the game's profile wants from its dump and this copy lacks, found by name in the
    extra-files folder, the game's own download, the library folders and Windows; the ones still missing."""
    missing = [rel for rel in needed_extras(dump) if not (dump / rel).exists()]
    if _is_link(dump):  # a dump of the user's own (a junction): never written into
        return missing
    _add_codecs(dump, log)
    if not missing:
        return missing
    marker = next(dump.glob("*.windowsloader")).read_text(encoding="utf-8").partition("\n")[0]
    own = [Path(marker[len(_MIRROR):])] if marker.startswith(_MIRROR) else []
    windir = os.environ.get("WINDIR")
    where = [extras_dir(), *own, *(p for p in map(Path, settings()["folders"]) if p.is_dir()),
             *([Path(windir) / "SysWOW64", Path(windir) / "System32"] if windir else [])]
    still = []
    for rel in missing:
        found = _find_file(rel.rsplit("/", 1)[-1], where)
        if not found:
            still.append(rel)
            continue
        _put(found, dump / rel)
        log(f"{dump.name}: {rel} from {found}")
    return still


def _put(found: Path, target: Path):
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(found, target)
    except OSError:
        shutil.copy2(found, target)  # another drive


# Video codecs the loader installs for a game when they sit next to its exe (windowsarcadeloader's vfw.rs),
# with the names they have in the extra-files folder (Indeo XP's Indeo 4 decoder is ir41_32.ax)
CODECS = {"ir50_32.dll": ("ir50_32.dll",), "ir41_32.dll": ("ir41_32.dll", "ir41_32.ax"), "ir32_32.dll": ("ir32_32.dll",)}


def _add_codecs(dump: Path, log):
    """The extra-files folder's video codecs next to the game's exe, for any game whose movies need one."""
    marker = next(dump.glob("*.windowsloader"), None)
    lines = marker.read_text(encoding="utf-8", errors="replace").splitlines() if marker else []
    exe = next((l.strip() for l in lines if l.strip() and not l.strip().startswith("#")), "")
    folder = (dump / exe.replace("\\", "/")).parent
    if not exe or not folder.resolve().is_relative_to(dump.resolve()):  # a linked folder: the user's own files
        return
    for name, sources in CODECS.items():
        found = next(filter(None, (_find_file(s, [extras_dir()]) for s in sources)), None)
        if found and not (folder / name).exists():
            _put(found, folder / name)
            log(f"{dump.name}: {name} from {found}")


def broad(folder: Path) -> bool:
    """A home folder or a whole drive: a scan there links every zip and ISO it finds."""
    folder = folder.resolve()
    return folder == Path.home().resolve() or folder.parent == folder


# --- art -----------------------------------------------------------------------------------------
def _clean(name: str) -> str:
    """libretro's thumbnail file names: these characters become _."""
    return re.sub(r'[&*/:`<>?\\|"]', "_", name)


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\s*[\(\[].*?[\)\]]", "", name.lower()).replace("&", "and"))


def best_match(name: str, available: list[str]) -> str | None:
    """The thumbnail for a game name: the same title, preferring USA, World, Europe, Japan."""
    if name in available:
        return name
    key = _key(name)
    same = [a for a in available if _key(a) == key]
    if not same:
        return None
    rank = lambda a: next((n for n, r in enumerate(_REGIONS) if f"({r}" in a or f", {r}" in a), len(_REGIONS))
    return min(same, key=lambda a: (rank(a), len(a)))


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "TeknoArcade"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


_listings: dict[str, list[str]] = {}


def _repo(playlist: str) -> str:
    return playlist.replace(" ", "_")


def listing(playlist: str, kind: str) -> list[str]:
    """Names (without .png) in one libretro thumbnail folder, from its GitHub repository.
    Kept on disk for 30 days: GitHub's API allows 60 requests an hour per connection."""
    key = f"{playlist}/{kind}"
    cache = data_home() / "cache" / "art-lists" / f"{_repo(playlist)}-{kind}.json"
    if key not in _listings and cache.is_file() and time.time() - cache.stat().st_mtime < 30 * 86400:
        _listings[key] = json.loads(cache.read_text(encoding="utf-8"))
    if key not in _listings:
        try:
            root = json.loads(_get(f"{API}/{_repo(playlist)}/git/trees/master"))
            sha = next((t["sha"] for t in root["tree"] if t["path"] == kind), None)
            tree = json.loads(_get(f"{API}/{_repo(playlist)}/git/trees/{sha}"))["tree"] if sha else []
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429) or not cache.is_file():
                raise
            _listings[key] = json.loads(cache.read_text(encoding="utf-8"))  # limit reached: the old list still works
            return _listings[key]
        _listings[key] = [t["path"][:-4] for t in tree if t["path"].endswith(".png")]
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(_listings[key]), encoding="utf-8")
    return _listings[key]


def image(playlist: str, kind: str, name: str) -> bytes:
    data = _get(f"{RAW}/{_repo(playlist)}/master/{kind}/{urllib.parse.quote(name)}.png")
    if not data.startswith(b"\x89PNG") and len(data) < 512:  # a git symlink: its text is the real file name
        target = data.decode("utf-8", "replace").strip()
        data = _get(f"{RAW}/{_repo(playlist)}/master/{kind}/{urllib.parse.quote(target)}")
    return data


def mame_titles(names: list[str]) -> dict[str, str]:
    """Arcade ROM set names (sf2) -> their titles, from MAME if it is installed."""
    from .launcher import LaunchError, find_exe, host_os
    try:
        exe = find_exe("mame", load_data("emulators.yaml")["mame"], host_os())
        out = subprocess.run([str(exe), "-listfull", *names], capture_output=True, text=True, timeout=60).stdout
    except (LaunchError, OSError, subprocess.SubprocessError):
        return {}
    return {m.group(1): m.group(2) for m in re.finditer(r'^(\S+)\s+"(.*)"$', out, re.M)}


def fetch_art(roms: Path, media: Path, names: dict[str, str] | None = None, log=print, systems=None, art=ART) -> int:
    """Download missing covers, screenshots and title screens (or other `art`); how many images were saved.
    names: file stem -> game title where the file name is not the title (arcade sets)."""
    misses_file = data_home() / "art-misses.json"
    misses = set(json.loads(misses_file.read_text(encoding="utf-8"))) if misses_file.exists() else set()
    saved, limited = 0, False
    for sid, playlist in LIBRETRO.items():
        folder = roms / sid
        if not folder.is_dir() or (systems is not None and sid not in systems):
            continue
        games = [f for f in sorted(folder.rglob("*")) if f.is_file() and not f.name.startswith(".")]
        if playlist == "MAME":
            names = {**mame_titles([g.stem for g in games]), **(names or {})}
        for game in games:
            rel = game.relative_to(folder).with_suffix(".png")
            title = _clean((names or {}).get(game.stem, game.stem))
            for media_kind, kind in art.items():
                target = media / sid / media_kind / rel
                tag = f"{sid}/{media_kind}/{rel.as_posix()}"
                if target.exists() or tag in misses:
                    continue
                try:
                    try:
                        match = best_match(title, listing(playlist, kind))
                    except urllib.error.HTTPError as e:
                        if e.code not in (403, 429):
                            raise
                        if not limited:
                            log("art: GitHub's hourly limit reached: exact names only for now, the rest next time")
                            limited = True
                        match = title  # no list to match against: try the name as it is
                    if match is None:
                        misses.add(tag)
                        continue
                    try:
                        data = image(playlist, kind, match)
                    except urllib.error.HTTPError as e:
                        if not limited or e.code != 404:
                            raise
                        continue  # not under that name: tried again with the list next time
                except OSError as e:
                    log(f"art: {e}")
                    return saved  # offline: try again next time
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                saved += 1
            log(f"art: {sid}/{game.name}")
    if art is ART and (systems is None or "windows-arcade" in systems):
        saved += wal_art(roms, media, log)
    misses_file.parent.mkdir(parents=True, exist_ok=True)
    misses_file.write_text(json.dumps(sorted(misses)), encoding="utf-8")
    return saved


COVERS = "https://raw.githubusercontent.com/LonewolfRepo/TeknoArcade/main/covers/windows-arcade"  # by loader game id


def wal_art(roms: Path, media: Path, log=print) -> int:
    """PC Arcade covers: a cover.png beside the game or in its dump wins, else TeknoArcade's own (covers/windows-arcade)."""
    saved, base = 0, roms / "windows-arcade"
    for marker in sorted(base.glob("*/*.windowsloader")) if base.is_dir() else []:
        target = media / "windows-arcade" / "covers" / marker.relative_to(base).with_suffix(".png")
        first = (marker.read_text(encoding="utf-8", errors="replace").splitlines() or [""])[0]
        dirs = [marker.parent] + ([Path(first[len(_MIRROR):])] if first.startswith(_MIRROR) else [])
        own = next((d / "cover.png" for d in dirs if (d / "cover.png").is_file()), None)
        try:
            if own:
                data = own.read_bytes()
                if target.is_file() and target.read_bytes() == data:
                    continue
            elif target.exists():
                continue
            else:
                try:
                    data = _get(f"{COVERS}/{urllib.parse.quote(marker.stem)}.png")
                except urllib.error.HTTPError as e:
                    if e.code != 404:
                        raise
                    continue  # no cover for it yet
        except OSError as e:
            log(f"art: {e}")
            return saved  # offline: try again next time
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        saved += 1
        log(f"art: windows-arcade/{marker.parent.name}")
    return saved


def add_folder(folder: str | Path, system: str | None = None) -> None:
    import yaml
    path = data_home() / "settings.yaml"
    data = user_settings()
    lib = data.setdefault("library", {})
    folders = lib.setdefault("folders", [])
    folder = str(Path(folder).resolve())
    if folder not in folders:
        folders.append(folder)
    if system:
        lib.setdefault("systems", {})[folder] = system
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
