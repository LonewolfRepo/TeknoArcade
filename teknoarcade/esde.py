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


def write(path: str | Path | None = None, roms: str | Path | None = None) -> Path:
    path = Path(path) if path else default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(systems_xml(), encoding="utf-8")
    if roms:  # the settings entries ES-DE lists: %BASENAME% is the teknoarcade command
        (Path(roms) / "teknoarcade").mkdir(parents=True, exist_ok=True)
        for screen in ("controls", "outputs"):
            (Path(roms) / "teknoarcade" / f"{screen}.teknoarcade").touch()
    return path
