"""Library Check-Up: copies of one game, damaged and missing files, games without art or emulator.

It only looks: no game file is changed, moved or deleted. What it found is kept in <data>/library-checkup.json until
the next check. Copies the user doesn't want to see are listed in the menu's data folder, hidden-copies.txt, one
`<system>/<path in its folder>` a line; the menu leaves those out."""
from __future__ import annotations

import datetime
import json
import re
import subprocess
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from . import addons, launcher, library, verify
from .launcher import LaunchError

HASH_MAX = 64 << 20  # bigger games (discs) are compared by name only: reading them all takes hours
KINDS = {"twice": ("Same Game Twice", "content_copy", "Choose which copy the menu shows. The others are only hidden.\n\nNothing is deleted from your disk."),
         "damaged": ("Files That Look Damaged", "file_alert", "Games that may not start: get a good copy of the file, then check again.\n\nNothing is deleted from your disk."),
         "gone": ("Files That Moved Or Are Gone", "folder_question", "Games the library knows but can't find: connect the disk they are on, or add the folder they are in now."),
         "art": ("No Cover Or Screenshot", "image_off", "Refresh Games And Art looks for them again. Logos And Descriptions finds more."),
         "emulator": ("Emulator Not Installed", "package", "Emulators, in Settings, says how to get each one.")}


def _path() -> Path:
    return launcher.data_home() / "library-checkup.json"


def load() -> dict | None:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def hidden(menu: Path) -> set[str]:
    try:
        return set(filter(None, (menu / "hidden-copies.txt").read_text(encoding="utf-8").splitlines()))
    except FileNotFoundError:
        return set()


def hide(menu: Path, off: set[str]) -> None:
    (menu / "hidden-copies.txt").write_bytes("".join(f"{i}\n" for i in sorted(off)).encode())


def _apart(data: dict, menu: Path) -> list[str]:
    """What the user hid as no game: hidden, and not a copy of another."""
    return sorted(hidden(menu) - {c["id"] for copies in data["twice"] for c in copies})


def _title(stem: str) -> str:
    """What copies of one game share; each disc or side of a game is its own."""
    part = re.search(r"\b(disc|disk|side|tape|part)[ _]*([0-9a-d]+)\b", stem, re.I)
    return library._key(stem) + (f"#{part[2].lower()}" if part else "")


def _played(menu: Path, sid: str) -> dict[str, str]:
    """{path in the system's folder: when it was last played}, from the menu's list."""
    try:
        text = (menu / "gamelists" / sid / "gamelist.xml").read_text(encoding="utf-8")
        root = ET.fromstring("<all>" + re.sub(r"<\?xml.*?\?>", "", text) + "</all>")
    except (OSError, ET.ParseError):
        return {}
    return {(g.findtext("path") or "").removeprefix("./"): g.findtext("lastplayed") or "" for g in root.iter("game")}


def _copies(games: list[dict]) -> list[list[dict]]:
    """The games there are more than one of: by title, or the very same file under another name."""
    groups: dict[str, list[dict]] = {}
    for g in games:
        groups.setdefault(g["system"] + "/" + g["title"], []).append(g)
    home: dict[str, str] = {}  # a file's checksum -> the group it is in
    for key in list(groups):
        for crc in {f"{g['system']}/{g['crc']}" for g in groups.get(key, []) if g["crc"]}:
            other = home.setdefault(crc, key)
            if other != key and other in groups and key in groups:
                groups[other] += groups.pop(key)
                home = {c: other if k == key else k for c, k in home.items()}
                key = other
    rank = lambda g: (g["played"], bool(re.search(r"\((USA|U|World)\b", g["name"])), -len(g["name"]))
    return [sorted(c, key=rank, reverse=True) for c in groups.values() if len(c) > 1]


def _damage(sid: str, path: Path, emu: str, mame: Path | None) -> str:
    """Why this file looks damaged, "" when it doesn't."""
    if emu == "mame":
        ok, why = verify.check_mame(mame, path) if mame else verify.check_file(path)
    elif emu == "windowsarcadeloader":
        rel = verify.loader_exe(path)
        ok, why = bool(rel) and (path.parent / rel.replace("\\", "/")).is_file(), f"its program {rel} is missing"
    else:
        ok, why = verify.check_file(path)
        if ok and path.suffix.lower() == ".cue":
            named = re.findall(r'^\s*FILE\s+"([^"]+)"', path.read_text(encoding="utf-8", errors="replace"), re.M | re.I)
            lost = [n for n in named if not (path.parent / n.replace("\\", "/")).is_file()]
            ok, why = not lost, f"{', '.join(lost[:2])} is missing"
    return "" if ok else why[:1].upper() + why[1:]


def scan(menu: Path, now: datetime.datetime | None = None) -> dict:
    systems, emus, os_name = launcher.load_data("systems.yaml"), launcher.load_data("emulators.yaml"), launcher.host_os()
    lib = library.settings()
    roms = Path(lib["roms"])
    ready = {}
    found = {k: [] for k in KINDS}
    games = []
    played: dict[str, dict] = {}
    media = menu / "downloaded_media"
    pictures: dict[str, set[str]] = {}
    # store games (pc) are links, not files to check
    for sid, path in verify.games_in(roms, {k: v for k, v in systems.items() if k != "pc"}):
        rel = path.relative_to(roms / sid).as_posix()
        if path.suffix.lower() in (".bin", ".img", ".iso") and path.with_suffix(".cue").is_file():
            continue  # the disc's own cue stands for it
        emu = systems[sid].get("emulator", "")
        name = path.parent.name if path.suffix.lower() == ".windowsloader" else path.stem
        item = {"id": f"{sid}/{rel}", "system": sid, "name": name, "file": path.name}
        try:
            size = path.stat().st_size
            if emu not in ready:
                try:
                    ready[emu] = launcher.find_exe(emu, emus[emu], os_name)
                except (LaunchError, KeyError):
                    ready[emu] = None
            if why := _damage(sid, path, emu, ready.get("mame")):
                found["damaged"].append({**item, "why": why})
            crc = addons.checksum({"rom": str(path)}) if size <= HASH_MAX and sid != "windows-arcade" else None
        except (OSError, subprocess.SubprocessError, zlib.error, RuntimeError) as e:  # unreadable, or a zip with a password
            found["damaged"].append({**item, "why": f"It can't be read: {e}"})
            continue
        if not ready[emu]:
            found["emulator"].append({**item, "why": f"Needs {emus.get(emu, {}).get('name') or emu}"})
        for kind in ("covers", "screenshots"):
            if (key := f"{sid}/{kind}") not in pictures:
                folder = media / sid / kind
                pictures[key] = {f.relative_to(folder).with_suffix("").as_posix() for f in folder.rglob("*") if f.is_file()} \
                    if folder.is_dir() else set()
        stem = rel[:-len(path.suffix)]
        lacks = [w for kind, w in (("covers", "cover"), ("screenshots", "screenshot")) if stem not in pictures[f"{sid}/{kind}"]]
        if lacks:
            found["art"].append({**item, "why": f"No {' and no '.join(lacks)}"})
        if sid not in played:
            played[sid] = _played(menu, sid)
        games.append({**item, "size": size, "crc": crc, "played": played[sid].get(rel, ""),
                      "title": _title(name) or name})
    found["twice"] = _copies(games)
    for folder in lib["folders"]:
        if not Path(folder).is_dir():
            found["gone"].append({"id": folder, "name": Path(folder).name or folder, "why": f"The game folder {folder} isn't there"})
    for link in (roms.glob("*/*") if roms.is_dir() else []):
        if library._is_link(link) and not link.exists():
            found["gone"].append({"id": str(link), "name": link.stem, "why": f"It was {link.resolve()}"})
        elif link.is_dir() and (marker := next(link.glob("*.windowsloader"), None)):
            head = marker.read_text(encoding="utf-8", errors="replace").partition("\n")[0]
            if head.startswith(library._MIRROR) and not Path(source := head[len(library._MIRROR):]).is_dir():
                found["gone"].append({"id": str(link), "name": link.name, "why": f"It was {source}"})
    unsure: list[Path] = []
    for folder in lib["folders"]:
        if Path(folder).is_dir() and not lib["systems"].get(folder):
            library.find_games(Path(folder), skip=[roms], unsure=unsure)
    # one the user gave a system is in the menu: the same file, by its number on the disk
    linked = {(st.st_dev, st.st_ino) for f in roms.glob("*/*") if f.suffix.lower() in library.DISCS and f.is_file() and (st := f.stat())}
    found["unsure"] = [str(p) for p in dict.fromkeys(unsure) if (p.stat().st_dev, p.stat().st_ino) not in linked]
    result = {"when": (now or datetime.datetime.now()).isoformat(timespec="minutes"), "games": len(games), **found}
    _path().parent.mkdir(parents=True, exist_ok=True)
    _path().write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def _size(n: int) -> str:
    return f"{n / (1 << 20):.1f} MB" if n >= 1 << 20 else f"{max(1, round(n / 1024))} KB"


def _when(text: str, now: datetime.datetime) -> str:
    """A moment as people say it: Today, 9:40 PM."""
    t = datetime.datetime.fromisoformat(text)
    days = (now.date() - t.date()).days
    day = "Today" if days == 0 else "Yesterday" if days == 1 else f"{t.strftime('%b')} {t.day}"
    return f"{day}, {t.hour % 12 or 12}:{t.minute:02} {'PM' if t.hour > 11 else 'AM'}"


def _last(played: str) -> str:
    try:
        t = datetime.datetime.strptime(played[:8], "%Y%m%d")
    except ValueError:
        return "never played"
    return f"last played {t.strftime('%b')} {t.day}, {t.year}" if t.year > 1970 else "never played"


def _card(copies: list[dict], off: set[str]) -> dict:
    """A game's copies beside its row: [icon, file, about it, whether it is the one shown]."""
    seen = [c for c in copies if c["id"] not in off]
    lines = []
    for c in copies[:4]:
        same = c["crc"] and any(c["crc"] == o["crc"] for o in copies if o is not c)
        about = [*(["hidden"] if c["id"] in off else []), *(["the very same game"] if same else []), _last(c["played"]), _size(c["size"])]
        lines.append(["check_circle" if c is seen[0] else "content_copy", c["file"], (text := ", ".join(about))[:1].upper() + text[1:], c is seen[0]])
    return {"title": copies[0]["name"].split(" (")[0], "lines": lines}


def page(menu: Path, rest: str) -> dict:
    from .settings_api import _short_name, row
    data = load()
    again = row("check", "action", "Check Again" if data else "Check My Library", "Looks at every game file. This can take a few minutes "
                "for a big library.\n\nNothing is deleted from your disk.", icon="refresh", busy="Checking your games...",
                value=_when(data["when"], datetime.datetime.now()) if data else "Not Checked Yet")
    if not rest or not data:
        rows = []
        off = hidden(menu)
        for kind, (label, icon, help) in KINDS.items() if data else []:
            n = len(data[kind])
            value = f"{n} {'File' if kind == 'damaged' else 'Game'}{'s' * (n != 1)}" if n else "None"
            more = {"card": _card(data["twice"][0], off)} if kind == "twice" and n else {}
            rows.append(row(f"library/checkup/{kind}" if n else kind, "page" if n else "info", label, help, icon=icon, value=value, **more))
        if data:
            from . import match
            n = len(match.page(menu)["games"])
            rows.append(row("library/match" if n else "match", "page" if n else "info", "Which Game Is It?", "Games that weren't found by their file's "
                            "name: choose the right one, and they get their name, cover and description.", icon="search", value=f"{n} Game{'s' * (n != 1)}" if n else "None"))
            if gone := _apart(data, menu):
                rows.append(row("library/checkup/hidden", "page", "Hidden By You", "Files you said are no games. Show them again here.",
                                icon="delete", value=str(len(gone))))
        return {"title": "Library Check-Up", "rows": [*([row("h-found", "header", f"Found In {data['games']} Game{'s' * (data['games'] != 1)}")] if data else []),
                                                      *rows, row("h-check", "header", "Check"), again]}
    kind, _, n = rest.partition("/")
    if kind == "hidden":
        return {"title": "Hidden By You", "rows": [row(f"unhide:{i}", "action", re.split(r"[/\\\\]", i)[-1], "Shows it in the menu again.",
                                                       icon="videogame_asset") for i in _apart(data, menu)]}
    label, icon, help = KINDS[kind]
    if kind == "twice" and n:
        copies = data["twice"][int(n)]
        off, card = hidden(menu), _card(data["twice"][int(n)], hidden(menu))
        only = [c for c in copies if c["id"] not in off]
        return {"title": card["title"], "rows": [
            row("h-show", "header", "Which Copy The Menu Shows"),
            *[row(f"show:{i}", "action", c["file"], "The menu shows this copy, and hides the others.", icon="videogame_asset", card=card,
                  value="Shown" if len(only) == 1 and c is only[0] else "Hidden" if c["id"] in off else "")
              for i, c in enumerate(copies)],
            row("show-all", "action", "Every Copy", "None is hidden. Copies with the same name share one place in the lists, "
                "and Details, Version goes from one to the other.", icon="content_copy", card=card, value="" if len(only) < len(copies) else "Shown")]}
    if kind == "twice":
        off = hidden(menu)
        return {"title": label, "rows": [
            row(f"library/checkup/twice/{i}", "page", _card(c, off)["title"], help, icon=icon, card=_card(c, off),
                value=f"{_short_name(c[0]['system'])}, {len(c)} Copies") for i, c in enumerate(data["twice"])]}
    return {"title": label, "rows": [row(f"x:{g['id']}", "info", g["name"], f"{g['why']}.\n\n{help}", icon=icon,
                                         value=_short_name(g["system"]) if g.get("system") else "") for g in data[kind]]}


def do(menu: Path, rest: str, rid: str) -> dict:
    if rid == "check":
        scan(menu)
        return {}
    if rid.startswith("unhide:"):
        hide(menu, hidden(menu) - {rid.removeprefix("unhide:")})
        return {}
    copies = load()["twice"][int(rest.rpartition("/")[2])]
    ids = {c["id"] for c in copies}
    off = hidden(menu) - ids
    if rid != "show-all":
        off |= ids - {copies[int(rid.removeprefix("show:"))]["id"]}
    hide(menu, off)
    return {}
