"""Save Backup: a copy of a game's saves after each time it's played, and of the menu's own settings every week.

All in one folder of the user's (settings.yaml `backup: {folder, keep, games, menu, art}`), which may be one that
OneDrive, Google Drive or Dropbox keeps online; TeknoArcade itself sends nothing anywhere.

    Games/<game> (<system>)/game.json, <when>.zip     its saves, each path starting with where it belongs (_places)
    Settings/<when>.zip                               players, lists, game lists, settings
    Art/                                              the menu's covers, logos and screenshots

A backup that goes wrong never stops a game: what went wrong is on the page."""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import sys
import zipfile
import zlib
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from . import launcher, library, players

WHEN = "%Y-%m-%d %H-%M-%S"
KEEP = [5, 10, 20, 50]
EVERY = {"day": 1, "week": 7, "off": 0}
BIGGEST = 256 << 20  # a bigger file is a disk or a cache, not a save
MENU = ["players", "collections", "gamelists", "settings", "My Pictures"]  # in the menu's data folder
OURS = ["settings.yaml", "profiles"]  # in TeknoArcade's


def options() -> dict:
    """On from the start, beside the saves: that survives a bad save, not a broken disk, so the page asks for a folder."""
    own = launcher.user_settings().get("backup") or {}
    return {"games": True, "keep": 10, "menu": "week", "art": False, **own,
            "folder": Path(own.get("folder") or launcher.data_home() / "backup")}


def _set(**changes) -> None:
    from .controls import save_yaml, settings_path
    settings = launcher.user_settings()
    settings.setdefault("backup", {}).update(changes)
    save_yaml(settings_path(), settings)


def _problem() -> Path:
    return launcher.data_home() / "backup-problem.txt"


@contextmanager
def _told():
    """What stops a backup is written down for the page, and nothing else stops with it."""
    try:
        yield
        _problem().unlink(missing_ok=True)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print(f"backup: {e}", file=sys.stderr)
        try:
            _problem().write_text(str(e), encoding="utf-8")
        except OSError:
            pass


# --- where saves are ---------------------------------------------------------------------------
def _place(name: str) -> Path:
    """The folder that a path in a backup starts from, on this PC."""
    if name == "data":
        return launcher.data_home()
    if name == "roms":
        return library.settings()["roms"]
    emus = launcher.load_data("emulators.yaml")
    return launcher.find_exe(name, emus[name], launcher.host_os()).parent


def _folders(profile: dict, launch) -> dict[str, list[Path]]:
    """{place: the folders this game's emulator saves in}."""
    systems = launcher.load_data("systems.yaml")
    emu = profile.get("emulator", systems[profile["system"]]["emulator"])
    rom = Path(profile.get("rom") or "")
    exe = _place(emu)
    found = {emu: [exe / f.replace("{rom_name}", rom.stem) for f in launcher.load_data("emulators.yaml")[emu].get("saves", [])]}
    if emu == "retroarch":
        found["data"] = [Path(d) for d in launch.dirs if Path(d).is_relative_to(launcher.data_home())]
    if emu == "windowsarcadeloader" and rom.parent.is_relative_to(_place("roms")):
        found["roms"] = [rom.parent]
    return found


def _look(folders: dict[str, list[Path]], skip=()) -> dict[str, tuple[Path, tuple]]:
    """{its path in a backup: (the file, its size and time)}."""
    seen = {}
    for place, dirs in folders.items():
        root = _place(place)
        for folder in dirs:
            for at, _, names in os.walk(folder):
                for name in names:
                    path = Path(at, name)
                    try:
                        st = path.stat()
                    except OSError:
                        continue
                    if st.st_size <= BIGGEST and path.suffix.lower() != ".log" and str(path) not in skip:
                        seen[f"{place}/{path.relative_to(root).as_posix()}"] = (path, (st.st_size, st.st_mtime_ns))
    return seen


def _target(inside: str) -> Path:
    """Where a backup's file goes back to. The folder may be shared, so its paths can't lead out of their place."""
    place, *parts = PurePosixPath(inside).parts
    root = _place(place)
    path = root.joinpath(*parts)
    if not parts or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"this backup has a path that TeknoArcade doesn't use: {inside}")
    return path


# --- copies ------------------------------------------------------------------------------------
def _clean(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "_"


def _copies(folder: Path) -> list[Path]:
    """Newest first."""
    return sorted(folder.glob("????-??-?? ??-??-??.zip"), reverse=True) if folder.is_dir() else []


def _date(copy: Path) -> str:
    from .checkup import _when
    return _when(datetime.datetime.strptime(copy.stem, WHEN).isoformat(), datetime.datetime.now())


def _write(folder: Path, files: dict[str, Path], keep: int) -> bool:
    """A new copy of these files, unless the last one is the same; then only `keep` of them stay."""
    data = {k: p.read_bytes() for k, p in files.items()}
    copies = _copies(folder)
    if copies:
        with zipfile.ZipFile(copies[0]) as z:
            if {i.filename: i.CRC for i in z.infolist()} == {k: zlib.crc32(d) for k, d in data.items()}:
                return False
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.datetime.now().strftime(WHEN)}.zip"
    part = path.with_suffix(".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        for name, d in data.items():
            z.writestr(name, d)
    part.replace(path)
    for old in _copies(folder)[keep:]:
        old.unlink()
    return True


def _put_back(copy: Path, target=_target) -> None:
    with zipfile.ZipFile(copy) as z:
        files = {target(n): z.read(n) for n in z.namelist()}  # all read and checked before the first is written
    for path, data in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_name(path.name + ".new")
        new.write_bytes(data)
        new.replace(path)


@contextmanager
def after(profile: dict, launch):
    """While a game runs: the saves it changed are copied when it ends."""
    folders, before, opts = {}, {}, options()
    if opts["games"]:
        with _told():
            folders = _folders(profile, launch)
            before = _look(folders, launch.files)
    try:
        yield
    finally:
        if folders:
            with _told():
                now = _look(folders, launch.files)
                changed = {k: p for k, (p, state) in now.items() if before.get(k, (None, None))[1] != state}
                if changed:
                    _game(profile, changed, opts)


def _game(profile: dict, changed: dict[str, Path], opts: dict) -> None:
    from .settings_api import _game_title
    own = players.saves(launcher.data_home())
    name = Path(profile.get("rom") or profile["name"]).stem
    folder = opts["folder"] / "Games" / _clean(f"{name} ({profile['system']}{f', {own.name}' if own else ''})")
    files = {}
    for copy in _copies(folder)[:1]:  # what it saved another time belongs to it too
        with zipfile.ZipFile(copy) as z:
            files = {n: p for n in z.namelist() if (p := _target(n)).is_file()}
    if _write(folder, {**files, **changed}, int(opts["keep"])):
        about = {"name": _game_title(profile["name"]), "system": profile["system"], "player": own.name if own else "",
                 "emulator": profile.get("emulator") or launcher.load_data("systems.yaml")[profile["system"]]["emulator"]}
        (folder / "game.json").write_text(json.dumps(about, ensure_ascii=False), encoding="utf-8")


# --- the menu's own ----------------------------------------------------------------------------
def _menu_files(menu: Path) -> dict[str, Path]:
    found = {}
    for place, root, names in (("menu", menu, MENU), ("data", launcher.data_home(), OURS)):
        for name in names:
            top = root / name
            for path in [top] if top.is_file() else top.rglob("*") if top.is_dir() else []:
                if path.is_file():
                    found[f"{place}/{path.relative_to(root).as_posix()}"] = path
    return found


def _mirror(src: Path, dst: Path) -> None:
    """New and changed pictures; none is taken away."""
    for path in src.rglob("*") if src.is_dir() else []:
        to = dst / path.relative_to(src)
        if path.is_file() and not (to.is_file() and to.stat().st_size == path.stat().st_size and to.stat().st_mtime >= path.stat().st_mtime):
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, to)


def menu_now(menu: Path) -> None:
    opts = options()
    _write(opts["folder"] / "Settings", _menu_files(menu), int(opts["keep"]))
    if opts["art"]:
        _mirror(menu / "downloaded_media", opts["folder"] / "Art")
    (launcher.data_home() / "last-backup.txt").write_text(datetime.datetime.now().isoformat(timespec="minutes"))


def menu_when_due(menu: Path) -> None:
    """When the menu starts."""
    every = EVERY.get(options()["menu"], 0)
    last = launcher.data_home() / "last-backup.txt"
    if every and not (last.is_file() and datetime.datetime.now() - datetime.datetime.fromisoformat(last.read_text()) < datetime.timedelta(days=every)):
        with _told():
            menu_now(menu)


def bring_back(menu: Path) -> None:
    """Asked for on the page, done here before the menu starts: a running menu would write its own over it."""
    asked = launcher.data_home() / "bring-back.txt"
    if not asked.is_file():
        return
    folder = Path(asked.read_text(encoding="utf-8"))
    with _told():
        def target(inside: str) -> Path:
            place, _, rest = inside.partition("/")
            if place == "menu" and (menu / rest).resolve().is_relative_to(menu.resolve()):
                return menu / rest
            return _target(inside)
        for copy in _copies(folder / "Settings")[:1]:
            _put_back(copy, target)
        _mirror(folder / "Art", menu / "downloaded_media")
        missing = []
        for game in sorted((folder / "Games").iterdir()) if (folder / "Games").is_dir() else []:
            for copy in _copies(game)[:1]:
                try:
                    _put_back(copy)
                except launcher.LaunchError:  # its emulator isn't on this PC
                    missing.append(game.name)
        asked.unlink()
        _set(folder=str(folder))  # the settings that came back may name another PC's folder
        if missing:
            raise ValueError(f"Everything is back, but the saves of these need their emulator first: {', '.join(missing)}")


# --- the pages ---------------------------------------------------------------------------------
def _about(game: Path) -> dict:
    try:
        return json.loads((game / "game.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"name": game.name, "system": "", "emulator": "", "player": ""}


def _made_by(about: dict) -> str:
    from .settings_api import EMU_NAMES
    if about["system"] == "windows-arcade":
        return "PC Arcade"
    return EMU_NAMES.get(about["emulator"], about["emulator"])


def page(rest: str) -> dict:
    from .settings_api import row
    opts = options()
    kind, _, inside = rest.partition("/")
    if kind == "browse":
        here = Path(inside) if inside else None
        if not here:
            roots = [Path.home()] + ([Path(f"{d}:/") for d in "CDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{d}:/").exists()]
                                     if launcher.host_os() == "windows" else [Path("/")])
            return {"title": "Backup Folder", "rows": [row(f"backup/browse/{r}", "page", str(r), icon="folder") for r in roots]}
        try:
            dirs = sorted((d for d in here.iterdir() if d.is_dir() and not d.name.startswith(".")), key=lambda d: d.name.lower())
        except OSError:
            dirs = []
        return {"title": here.name or str(here), "rows": [
            row(f"use:{here}", "action", "Use This Folder", f"Backups go in {here / 'TeknoArcade Saves'}", icon="check"),
            *[row(f"backup/browse/{d}", "page", d.name, icon="folder") for d in dirs]]}
    if kind == "game":
        game = opts["folder"] / "Games" / Path(inside).name
        return {"title": _about(game)["name"], "about": "The saves it has now are copied first, so you can come back to them.", "rows": [
            row(f"back:{c.name}", "action", _date(c), "Go back to the saves from then", icon="restart_alt",
                confirm=f"Go back to the saves from {_date(c)}?", value="Newest" if n == 0 else "") for n, c in enumerate(_copies(game))]
            or [row("none", "info", "No Copies Left")]}
    games = sorted(((c[0].stem, g, c) for g in (opts["folder"] / "Games").iterdir() if (c := _copies(g))), reverse=True) \
        if (opts["folder"] / "Games").is_dir() else []
    last = launcher.data_home() / "last-backup.txt"
    from .checkup import _when
    problem = [row("problem", "info", "The Last Backup Didn't Work", _problem().read_text(encoding="utf-8"), icon="file_alert")] \
        if _problem().is_file() else []
    rows = [row("games", "switch", "Back Up After Every Game", "Copies the saves a game changed when you leave it. Steam, GOG and itch.io games "
                "aren't copied: their stores do that", value=bool(opts["games"]), icon="save"),
            row("backup/browse", "page", "Backup Folder", f"{opts['folder']}\nA OneDrive, Google Drive or Dropbox folder keeps your saves online "
                "and on your other PCs", value=opts["folder"].name if opts["folder"].parent != launcher.data_home() else "On This PC", icon="folder"),
            row("keep", "choice", "Copies To Keep For Each Game", "The oldest goes when there are more", value=str(opts["keep"]),
                choices=[[str(n), str(n)] for n in sorted({*KEEP, int(opts["keep"])})], icon="content_copy"),
            row("h-games", "header", "Go Back To An Older Save")]
    for _, game, copies in games:
        about = _about(game)
        rows.append(row(f"backup/game/{game.name}", "page", about["name"] + (f" ({about['player'].upper()})" if about["player"] else ""),
                        f"{_made_by(about)}, {len(copies)} {'copy' if len(copies) == 1 else 'copies'}", value=_date(copies[0]), icon="videogame_asset"))
    if not games:
        rows.append(row("none", "info", "No Copies Yet", "Play a game that saves, and it shows up here", icon="info"))
    has = bool(games or _copies(opts["folder"] / "Settings"))
    return {"title": "Save Backup", "about": "Copies your game saves to a folder after each game. Nothing goes to TeknoArcade.", "rows": problem + rows + [
        row("h-menu", "header", "Settings And Library"),
        row("menu", "choice", "Back Up Players, Lists And Settings", "When TeknoArcade starts", value=opts["menu"],
            choices=[["day", "Every Day"], ["week", "Every Week"], ["off", "Never"]], icon="people"),
        row("art", "switch", "Back Up Art Too", "Covers, logos and screenshots. They can take gigabytes, and can be downloaded again",
            value=bool(opts["art"]), icon="image"),
        row("now", "action", "Back Up Players, Lists And Settings Now", "Copies them right away", icon="refresh", busy="Copying...",
            value=_when(last.read_text(), datetime.datetime.now()) if last.is_file() else ""),
        *([row("all", "action", "Bring Everything Back", "The newest copy of every game's saves, your players, lists and settings: "
               "for a new PC. It happens the next time TeknoArcade starts", icon="restart_alt",
               confirm="Replace the saves, players, lists and settings on this PC with the newest copies?")] if has else [])]}


def apply(changes: dict) -> None:
    good = {k: int(v) if k == "keep" else v if k == "menu" else bool(v) for k, v in changes.items() if k in ("games", "keep", "menu", "art")}
    _set(**good)


def do(menu: Path, rest: str, rid: str) -> dict:
    kind, _, inside = rest.partition("/")
    opts = options()
    if rid.startswith("use:"):
        folder = Path(rid[4:])
        if folder.name != "TeknoArcade Saves":  # that one: the same folder chosen again, on another PC too
            folder /= "TeknoArcade Saves"
        folder.mkdir(parents=True, exist_ok=True)
        _set(folder=str(folder))
        return {"message": [f"Backups go in {folder} from now on.", "Copies made before stay where they were."], "back": "backup/browse"}
    if kind == "game" and rid.startswith("back:"):
        game = opts["folder"] / "Games" / Path(inside).name
        copy = game / Path(rid[5:]).name
        with zipfile.ZipFile(copy) as z:
            now = {n: p for n in z.namelist() if (p := _target(n)).is_file()}
        for newest in _copies(game)[:1]:
            with zipfile.ZipFile(newest) as z:
                now |= {n: p for n in z.namelist() if (p := _target(n)).is_file()}
        said = _date(copy)
        kept = copy.read_bytes()  # the copy of today's saves may push this one out
        _write(game, now, int(opts["keep"]))
        if not copy.exists():
            copy.write_bytes(kept)
        _put_back(copy)
        return {"message": [f"The saves from {said} are back."], "back": f"backup/game/{game.name}"}
    if rid == "now":
        menu_now(menu)
        return {"message": ["Copied."]}
    if rid == "all":
        (launcher.data_home() / "bring-back.txt").write_text(str(opts["folder"]), encoding="utf-8")
        return {"message": ["Quit TeknoArcade and start it again: everything comes back then."]}
    raise KeyError(rid)
