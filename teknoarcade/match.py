"""Which Game Is It?: games IGDB didn't know by their file's name, and discs whose system can't be told. The menu's page
(GuiWhichGame) asks here; the user chooses the game, its system, or that it isn't a game."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from . import checkup, igdb, library, titles
from .launcher import LaunchError, load_data

NOWHERE = "?"  # the system of a file that isn't in the menu yet; its id has the whole path


def _described(menu: Path, sid: str) -> set[str]:
    try:
        root = ET.fromstring("<all>" + re.sub(r"<\?xml.*?\?>", "", (menu / "gamelists" / sid / "gamelist.xml").read_text(encoding="utf-8")) + "</all>")
    except (OSError, ET.ParseError):
        return set()
    return {(g.findtext("path") or "").removeprefix("./") for g in root.iter("game") if g.findtext("desc")}


def _systems(suffix: str) -> list[dict]:
    from .settings_api import _short_name
    return [{"id": s, "name": _short_name(s)} for s, y in load_data("systems.yaml").items()
            if suffix.lower() in [e.lower() for e in y.get("extensions") or []]]


def _item(sid: str, path: Path, gid: str) -> dict:
    from .settings_api import _short_name
    systems = _systems(path.suffix)
    label = _short_name(sid) if sid != NOWHERE else " or ".join(s["name"] for s in systems) if len(systems) < 3 else "One Of Several Systems"
    return {"id": gid, "system": "" if sid == NOWHERE else sid, "label": label, "file": path.name, "path": str(path),
            "size": checkup._size(path.stat().st_size), "search": words(path.stem),
            # a disc's tracks and a list's discs are files of their own: those don't move
            "systems": systems if path.suffix.lower() not in (".cue", ".m3u") or sid == NOWHERE else []}


def words(stem: str) -> str:
    """What to look for: ff_vii_d1 is "ff vii"."""
    name = re.sub(r"[._]+| - ", " ", titles.plain(stem))
    name = re.sub(r"\b(d|cd|disc|disk)\s?\d+\b|\bv\d[\d.]*\b|(?<=[a-z])(?=[A-Z][a-z])", " ", name, flags=0)
    return re.sub(r"\s+", " ", name).strip() or stem


def page(menu: Path) -> dict:
    roms, off, games = Path(library.settings()["roms"]), checkup.hidden(menu), []
    known = igdb.facts()
    for sid in sorted({k.partition("/")[0] for k, v in known.items() if not v.get("tags")}):
        told = _described(menu, sid)
        for gid, fact in known.items():
            rel = gid.removeprefix(f"{sid}/")
            if rel != gid and not fact.get("tags") and rel not in told and gid not in off and (path := roms / sid / rel).is_file():
                games.append(_item(sid, path, gid))
    for p in (checkup.load() or {}).get("unsure", []):
        if f"{NOWHERE}/{p}" not in off and (path := Path(p)).is_file():
            games.append(_item(NOWHERE, path, f"{NOWHERE}/{p}"))
    return {"title": "Which Game Is It?", "rows": [], "games": games, "known": sum(bool(v.get("tags")) for v in known.values())}


def _where(gid: str) -> tuple[str, Path]:
    sid, _, rel = gid.partition("/")
    path = Path(rel) if sid == NOWHERE else Path(library.settings()["roms"]) / sid / rel
    if not path.is_file():
        raise LaunchError("This file isn't there any more.")
    return sid, path


def do(menu: Path, gid: str, rid: str, value: str) -> dict:
    sid, path = _where(gid)
    if rid == "search":
        if not igdb.on():
            raise LaunchError("This needs the IGDB addon: install it from Addons.")
        found, look = [], value
        while look and not (found := igdb.candidates(sid, look)) and " " in look:
            look = look.rpartition(" ")[0]  # the last word may be a leftover of the file's name
        return {"searched": look, "found": [{**t, "id": g["id"]} for g, t in found]}
    if rid == "choose":
        number, _, look = value.partition("\n")
        g, t = next(((g, t) for g, t in igdb.candidates(sid, look) if str(g["id"]) == number), (None, None))
        if t is None:
            raise LaunchError("IGDB doesn't have this game any more.")
        stem = Path(gid.partition("/")[2]).with_suffix("").as_posix()
        igdb._pictures(g, t, menu / "downloaded_media" / sid, stem)
        tags = {"name": titles.plain(t["name"]), **titles.tags(t)}
        igdb._remember(gid, {"for": tags["name"], "tags": titles.tags(t)})
        return {"tags": tags}
    if rid == "system":
        if value not in [s["id"] for s in _systems(path.suffix)]:
            raise LaunchError("This system doesn't play such files.")
        to = Path(library.settings()["roms"]) / value / path.name
        if to.exists():
            raise LaunchError(f"There is another file called {path.name} there.")
        to.parent.mkdir(parents=True, exist_ok=True)
        if sid == NOWHERE:
            library._link(path, to)
        else:
            path.rename(to)
        return {"system": value, "path": str(to)}
    if rid == "hide":
        off = checkup.hidden(menu) | {gid}
        checkup.hide(menu, off)
        return {}
    raise LaunchError(f"unknown: {rid}")
