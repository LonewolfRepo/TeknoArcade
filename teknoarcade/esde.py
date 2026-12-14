"""Hook TeknoArcade into ES-DE: a custom es_systems.xml whose systems launch through us."""
from __future__ import annotations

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
            f'"{python}" -m teknoarcade launch %ROM% --system {sid}'
        ET.SubElement(s, "platform").text = system.get("theme", sid)
        ET.SubElement(s, "theme").text = system.get("theme", sid)
    # TeknoArcade's own screens as a system, like Batocera's settings in its menu: one empty
    # file per screen (Controls.teknoarcade) in <roms>/teknoarcade
    s = ET.SubElement(root, "system")
    for tag, text in (("name", "teknoarcade"), ("fullname", "TeknoArcade settings"),
                      ("path", "%ROMPATH%/teknoarcade"), ("extension", ".teknoarcade")):
        ET.SubElement(s, tag).text = text
    ET.SubElement(s, "command", label="TeknoArcade").text = f'"{python}" -m teknoarcade %BASENAME%'
    ET.SubElement(s, "platform").text = "desktop"
    ET.SubElement(s, "theme").text = "desktop"  # ES-DE themes' "Desktop applications" art
    ET.indent(root)
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


SETTINGS = {"controls": ("Controls", "Buttons, keys and arcade panels for every emulator"),
            "outputs": ("Outputs", "See a game's lamps, recoil and force feedback live")}


def nice_name(stem: str) -> str:
    """A file name as people write the game's name: teenage-mutant-ninja-turtles -> Teenage Mutant Ninja Turtles."""
    return stem if any(c.isupper() for c in stem) or " " in stem else stem.replace("-", " ").replace("_", " ").title()


def write_gamelists(appdata: Path, roms: Path, names: dict[str, str]) -> None:
    """Add readable names to ES-DE's gamelists for games it has none for; entries ES-DE or its
    scraper already wrote (names, art, descriptions) are left as they are."""
    for system_dir in sorted(p for p in roms.iterdir() if p.is_dir()):
        path = appdata / "gamelists" / system_dir.name / "gamelist.xml"
        root = ET.parse(path).getroot() if path.exists() else ET.Element("gameList")
        known = {g.findtext("path") for g in root.iter("game")}
        added = False
        for f in sorted(system_dir.rglob("*")):
            rel = "./" + f.relative_to(system_dir).as_posix()
            if not f.is_file() or rel in known or f.suffix.lower() in (".xml", ".txt"):
                continue
            game = ET.SubElement(root, "game")
            ET.SubElement(game, "path").text = rel
            name, desc = SETTINGS.get(f.stem, (names.get(f.stem) or nice_name(f.stem), ""))
            ET.SubElement(game, "name").text = name
            if desc:
                ET.SubElement(game, "desc").text = desc
            added = True
        if added:
            path.parent.mkdir(parents=True, exist_ok=True)
            ET.indent(root)
            path.write_text('<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")


def write(path: str | Path | None = None, roms: str | Path | None = None, names: dict | None = None) -> Path:
    path = Path(path) if path else default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(systems_xml(), encoding="utf-8")
    if roms:  # the settings entries ES-DE lists: %BASENAME% is the teknoarcade command
        (Path(roms) / "teknoarcade").mkdir(parents=True, exist_ok=True)
        for screen in ("controls", "outputs"):
            (Path(roms) / "teknoarcade" / f"{screen}.teknoarcade").touch()
        write_gamelists(path.parent.parent, Path(roms), names or {})  # custom_systems' parent: ES-DE's data
    return path
