"""Hook TeknoArcade into ES-DE: a custom es_systems.xml whose systems launch through us."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from .launcher import load_data


def default_path(exe: Path | None = None) -> Path:
    # ES-DE's application data folder: a portable build keeps it in ES-DE\ next to its exe
    if exe and (exe.parent / "ES-DE").is_dir():
        return exe.parent / "ES-DE" / "custom_systems" / "es_systems.xml"
    return Path.home() / "ES-DE" / "custom_systems" / "es_systems.xml"


def systems_xml(python: str = sys.executable) -> str:
    root = ET.Element("systemList")
    for sid, system in load_data("systems.yaml").items():
        exts = system.get("extensions") or []
        if not exts:
            continue  # folder-based loaders: launched from hand-written profiles, not files
        s = ET.SubElement(root, "system")
        for tag, text in (("name", sid), ("fullname", system["name"]), ("path", f"%ROMPATH%/{sid}"),
                          ("extension", " ".join(sorted({c for e in exts for c in (e.lower(), e.upper())})))):
            ET.SubElement(s, tag).text = text
        ET.SubElement(s, "command", label="TeknoArcade").text = \
            f'"{python}" -m teknoarcade launch %ROM% --system {sid} --show-errors'
        ET.SubElement(s, "platform").text = system.get("platform", sid)  # ES-DE's platform id, for its scraper
        ET.SubElement(s, "theme").text = system.get("theme", sid)
    # TeknoArcade's own screens as a system, like Batocera's settings in its menu: one empty
    # file per screen (Controls.teknoarcade) in <roms>/teknoarcade
    s = ET.SubElement(root, "system")
    for tag, text in (("name", "teknoarcade"), ("fullname", "Settings"),
                      ("path", "%ROMPATH%/teknoarcade"), ("extension", ".teknoarcade")):
        ET.SubElement(s, tag).text = text
    ET.SubElement(s, "command", label="TeknoArcade").text = f'"{python}" -m teknoarcade %BASENAME%'
    ET.SubElement(s, "platform").text = "ignore"  # nothing to scrape
    ET.SubElement(s, "theme").text = "teknoarcade"  # our gear art, see customize()
    ET.indent(root)
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


SETTINGS = {"settings": ("Settings", "Controls, force feedback, games, emulators, updates: everything in one list")}


def nice_name(stem: str) -> str:
    """A file name as people write the game's name: teenage-mutant-ninja-turtles -> Teenage Mutant Ninja Turtles."""
    return stem if any(c.isupper() for c in stem) or " " in stem else stem.replace("-", " ").replace("_", " ").title()


def fill(game: ET.Element, tags: dict) -> None:
    """What a game's entry doesn't say yet; what it says stays."""
    for tag, text in tags.items():
        if text and not game.findtext(tag):
            (game.find(tag) if game.find(tag) is not None else ET.SubElement(game, tag)).text = text


def write_gamelists(appdata: Path, roms: Path, names: dict[str, str]) -> None:
    """Readable names in ES-DE's gamelists for game files whose entry has none (or only the file
    name). Names, art and descriptions from ES-DE's scraper are left as they are."""
    systems = load_data("systems.yaml")
    exts = {sid: {e.lower() for e in sy.get("extensions") or []} for sid, sy in systems.items()}
    exts["teknoarcade"] = {".teknoarcade"}
    from . import igdb
    facts = igdb.facts()
    for system_dir in sorted(p for p in roms.iterdir() if p.is_dir() and p.name in exts):
        ok = exts[system_dir.name]
        path = appdata / "gamelists" / system_dir.name / "gamelist.xml"
        root = ET.parse(path).getroot() if path.exists() else ET.Element("gameList")
        # entries an earlier version wrote for files that are no games (a dump's DLLs): path and name only
        for g in list(root.iter("game")):
            if Path(g.findtext("path") or "").suffix.lower() not in ok and {c.tag for c in g} <= {"path", "name"}:
                root.remove(g)
        if system_dir.name == "teknoarcade":  # our own entries: drop ones whose screen is gone
            for g in list(root.iter("game")):
                if not (system_dir / (g.findtext("path") or "")).exists():
                    root.remove(g)
        entries = {g.findtext("path"): g for g in root.iter("game")}
        for f in sorted(system_dir.rglob("*")):
            if f.suffix.lower() not in ok or not f.is_file():  # extension first: a stat per file is slow on Windows
                continue
            rel = "./" + f.relative_to(system_dir).as_posix()
            name, desc = SETTINGS.get(f.stem, (names.get(f.stem) or nice_name(f.stem), ""))
            game = entries.get(rel)
            if game is None:
                game = ET.SubElement(root, "game")
                ET.SubElement(game, "path").text = rel
            if (game.findtext("name") or f.stem) == f.stem:  # no name yet, or just the file's
                (game.find("name") if game.find("name") is not None else ET.SubElement(game, "name")).text = name
            if desc and game.find("desc") is None:
                ET.SubElement(game, "desc").text = desc
            fill(game, facts.get(f"{system_dir.name}/{rel[2:]}", {}).get("tags", {}))
            if system_dir.name == "teknoarcade" and game.find("nogamecount") is None:
                ET.SubElement(game, "nogamecount").text = "true"  # a screen, not a game: out of counts and All games
        path.parent.mkdir(parents=True, exist_ok=True)
        ET.indent(root)
        path.write_text('<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")


def write(path: str | Path | None = None, roms: str | Path | None = None, names: dict | None = None) -> Path:
    path = Path(path) if path else default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(systems_xml(), encoding="utf-8")
    if roms:  # the settings entries ES-DE lists: %BASENAME% is the teknoarcade command
        (Path(roms) / "teknoarcade").mkdir(parents=True, exist_ok=True)
        for old in ("controls", "outputs"):  # earlier versions' entries, now rows of Settings
            (Path(roms) / "teknoarcade" / f"{old}.teknoarcade").unlink(missing_ok=True)
        (Path(roms) / "teknoarcade" / "settings.teknoarcade").touch()
        write_gamelists(path.parent.parent, Path(roms), names or {})  # custom_systems' parent: ES-DE's data
        covers = path.parent.parent / "downloaded_media" / "teknoarcade" / "covers"
        covers.mkdir(parents=True, exist_ok=True)
        (covers / "settings.png").write_bytes((Path(__file__).parent / "data" / "brand" / "settings.png").read_bytes())
    return path


def brand(esde_exe: Path) -> list[str]:
    """TeknoArcade's start screen and window icon in place of ES-DE's (its resources folder; an ES-DE
    update puts its own back, so this runs before every start). ES-DE's originals are kept as .es-de."""
    brand_dir, done = Path(__file__).parent / "data" / "brand", []
    graphics = esde_exe.parent / "resources" / "graphics"
    if not graphics.is_dir():
        return done
    for name in ("splash.svg", "window_icon_256.png"):
        ours, theirs = (brand_dir / name).read_bytes(), graphics / name
        if theirs.exists() and theirs.read_bytes() == ours:
            continue
        if theirs.exists():
            theirs.replace(theirs.with_name(name + ".es-de"))
        theirs.write_bytes(ours)
        done.append(name)
    return done


def only_one(lock: Path):
    """Hold on to what this returns while the menu runs. None: one is already open, and it is in front now."""
    if os.name == "nt":
        import ctypes
        import msvcrt
        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = ctypes.c_void_p
        hwnd = user32.FindWindowW("SDL_app", "TeknoArcade")  # the class too: a folder window can have that title
        if hwnd:
            hwnd = ctypes.c_void_p(hwnd)
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            return None
    # the first one may still be looking for games, with no window yet
    lock.parent.mkdir(parents=True, exist_ok=True)
    held = open(lock, "w")
    try:
        if os.name == "nt":
            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        held.close()
        return None
    return held


def retitle(title: str = "TeknoArcade", wait: float = 30.0) -> None:
    """Rename ES-DE's window (its title is built into the program) once it opens. Windows only;
    runs in the background while the menu starts."""
    if sys.platform != "win32":
        return  # shortcut: on Linux the title comes from the desktop file, set in the OS image (step 5)
    import ctypes
    import threading
    import time

    def watch():
        user32, end = ctypes.windll.user32, time.monotonic() + wait
        while time.monotonic() < end:
            hwnd = user32.FindWindowW(None, "ES-DE")
            if hwnd:
                user32.SetWindowTextW(hwnd, title)
                return
            time.sleep(0.2)
    threading.Thread(target=watch, daemon=True).start()


def collections(settings_file: Path, wanted=("all", "favorites")) -> bool:
    """Turn on ES-DE's own All games and Favorites collections (every system's games in one list) and
    start on All games; collections and a start system the user picked stay. True if changed."""
    import re
    text = settings_file.read_text(encoding="utf-8") if settings_file.exists() else ""
    m = re.search(r'<string name="CollectionSystemsAuto" value="([^"]*)"\s*/>', text)
    have = [c for c in (m.group(1).split(",") if m else []) if c]
    start = re.search(r'<string name="StartupSystem" value="([^"]*)"\s*/>', text)
    if not start or not start.group(1):  # open on All games, unless the user picked a system
        line = '<string name="StartupSystem" value="all" />'
        text = text.replace(start.group(0), line) if start else text + line + "\n"
        # on the systems screen with All games highlighted, not inside a system's list
        text, n = re.subn(r'<string name="StartupView" value="[^"]*"\s*/>', '<string name="StartupView" value="system" />', text)
        text += "" if n else '<string name="StartupView" value="system" />\n'
    elif all(w in have for w in wanted):
        return False
    if not all(w in have for w in wanted):
        line = f'<string name="CollectionSystemsAuto" value="{",".join(have + [w for w in wanted if w not in have])}" />'
        text = text.replace(m.group(0), line) if m else text + line + "\n"
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings_file.write_text(text, encoding="utf-8")
    return True


# Elementerial's own hook: it includes theme-customizations/metadata-custom/<system>.xml per system
_SAME_TILES = """<theme>
  <variables><systemCoverSize>3-4</systemCoverSize></variables>
  <view name="gamelist"><grid name="game-grid"><imageFit>cover</imageFit></grid></view>
</theme>
"""
_SETTINGS_SYSTEM = """<theme>
  <view name="system"><text name="systemInfo"><visible>false</visible></text></view>
</theme>
"""


def customize(theme: Path) -> list[str]:
    """Our touches to the Elementerial theme, in the folders it reads for a user's own changes (and
    one new logo file; none of its own files change): one tile shape in All games and Favorites,
    the settings tile's gear art, no game count on it."""
    if not (theme / "theme.xml").exists():
        return []
    brand = Path(__file__).parent / "data" / "brand"
    custom = theme / "theme-customizations"
    files = {custom / "metadata-custom" / "auto-allgames.xml": _SAME_TILES.encode(),
             custom / "metadata-custom" / "auto-favorites.xml": _SAME_TILES.encode(),
             custom / "metadata-custom" / "teknoarcade.xml": _SETTINGS_SYSTEM.encode(),
             theme / "_inc" / "systems" / "logos" / "teknoarcade.webp": (brand / "settings-logo.webp").read_bytes()}
    for folder in ("artwork (modern)", "artwork (classic)"):
        files[custom / folder / "teknoarcade.webp"] = (brand / "settings-art.webp").read_bytes()
    done = []
    for path, data in files.items():
        if not path.exists() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            done.append(path.name)
    return done


def set_command(settings_file: Path, python: str = sys.executable) -> None:
    """Tell TeknoArcade's own menu build how to open a Settings page (its Start menu rows)."""
    import re
    text = settings_file.read_text(encoding="utf-8") if settings_file.exists() else ""
    line = f'<string name="TeknoArcadeCommand" value="&quot;{python}&quot; -m teknoarcade" />'
    text, n = re.subn(r'<string name="TeknoArcadeCommand" value="[^"]*"\s*/>', lambda m: line, text)
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings_file.write_text(text if n else text + line + "\n", encoding="utf-8")
