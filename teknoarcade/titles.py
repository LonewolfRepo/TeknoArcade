"""Games as the installed addons tell about them: the menu's Discover page and a game's More page (addons_pages.py).

An addon's list (addon_store.py) can hold, next to patches and themes:

    {"kind": "game", "id": "nes.robo-yard", "name": "Robo Yard", "system": "nes", "year": 2025, "players": "1-2",
     "rating": 4.6, "genres": ["Puzzle"], "maker": "...", "description": "...", "cover": "robo.png",
     "screenshots": ["1.png"], "trailers": [{"name": "Trailer", "url": "https://...", "picture": "t.png"}],
     "downloads": [{"name": "Version 1.2", "url": "robo.nes", "size": 40976, "sha256": "..."}]}
    {"kind": "list", "name": "Newest", "games": ["nes.robo-yard", ...]}           on Discover
    {"kind": "related", "name": "More Like This", "for": ["nes.robo-yard"], "games": [...]}   on those games' More page
    {"kind": "order", "name": "Play Order", "games": [...]}      on the More page of each game in it

A download is put in the ROM folder when the user asks for it and it is the file the list says; TeknoArcade itself lists
none. A game's id is its system and its name without spaces and signs. Lists are read whole, so an addon isn't told which game the user looks at; only its pictures are asked for
when they are shown. igdb.py gives the same from IGDB."""
from __future__ import annotations

import hashlib
import re
import shutil
import tempfile
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import addon_store, igdb, stores
from .launcher import LaunchError, data_home, load_data

MAX_PICTURE, KEPT = 10 << 20, 3000
MAX_GAME, ROW = 64 << 30, 60
NO_GET = ("pc", "windows-arcade")  # these start programs of Windows itself, so an addon can't bring them


def plain(name: str) -> str:
    """The name without its (USA) [!] tags."""
    return re.sub(r"\s*[\(\[].*?[\)\]]", "", str(name)).strip()


def key(name: str) -> str:
    """Two names of one game are the same here. The menu does the same (Titles::key in GuiMore.cpp): keep them alike."""
    flat = unicodedata.normalize("NFKD", plain(name)).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    flat = re.sub(r"^(the|an|a) |, (the|an|a)(?= |$)", "", flat.strip())
    return re.sub(r"[^a-z0-9]", "", flat)


def picture(url: str, base: str = "") -> dict | None:
    """Where a picture is and where it will be kept, None when the address isn't safe."""
    try:
        url = urllib.parse.urljoin(base, url) if isinstance(url, str) else ""
        ending = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    except ValueError:
        return None
    if not url.startswith("https://"):
        return None
    name = hashlib.sha1(url.encode()).hexdigest()[:20] + (ending if ending in (".png", ".jpg", ".jpeg", ".webp") else ".jpg")
    return {"url": url, "file": (data_home() / "cache" / "pictures" / name).as_posix()}


def title(system: str, name: str, year=None, players="", rating=0.0, genres=(), maker="", about="", cover="", base="") -> dict:
    from .settings_api import _short_name
    try:
        stars = min(5.0, max(0.0, float(rating or 0)))
    except (TypeError, ValueError):
        stars = 0.0
    players = str(players or "")[:20]
    if re.fullmatch(r"\d+(-\d+)?", players):
        players += " Player" if players == "1" else " Players"
    return {"system": system, "label": _short_name(system), "logo": load_data("systems.yaml").get(system, {}).get("theme", system),
            "name": str(name)[:120], "key": key(name), "year": str(year or "")[:4], "players": players, "rating": f"{stars:.1f}" if stars else "",
            "genres": [str(g)[:40] for g in genres if isinstance(g, str)][:4] if isinstance(genres, (list, tuple)) else [],
            "maker": str(maker or "")[:60], "about": str(about or "")[:1500], "cover": picture(cover, base)}


def _id(gid) -> str:
    system, _, name = str(gid).partition(".")
    return f"{system}.{key(name)}"


def _entries(url: str, kind: str) -> list[dict]:
    return [e for e in (addon_store.cached(url) or {}).get("entries", []) if isinstance(e, dict) and e.get("kind") == kind]


def _games(url: str) -> dict[str, tuple[dict, dict]]:
    """id: (the game, its entry) of one addon."""
    known, out = load_data("systems.yaml"), {}
    for e in _entries(url, "game"):
        if e.get("system") in known and isinstance(e.get("name"), str) and key(e["name"]):
            t = title(e["system"], e["name"], e.get("year"), e.get("players"), e.get("rating"), e.get("genres") or (), e.get("maker"),
                      e.get("description"), e.get("cover"), url)
            out[_id(e.get("id") or f"{e['system']}.{e['name']}")] = (t, e)
    return out


def count(url: str) -> tuple[int, int]:
    """How many games and related lists an addon has."""
    return len(_games(url)), len(_entries(url, "related")) + len(_entries(url, "order"))


def _picked(ids, games: dict) -> list[tuple[str, dict]]:
    return [(i, games[i][0]) for i in map(_id, ids if isinstance(ids, list) else []) if i in games]


def _my_systems(roms: Path) -> list[str]:
    return [s for s in igdb.PLATFORMS if (roms / s).is_dir() and any(not f.name.startswith(".") for f in (roms / s).iterdir())]


def lists() -> list[tuple[str, str, str, list[dict], str, str]]:
    """The installed addons' game lists: key, name, whose, the games, who made it, its addon's address."""
    out = []
    for url in addon_store.urls():
        games, whose, by = _games(url), addon_store.shop_name(url), str((addon_store.cached(url) or {}).get("author") or "")
        named = [(str(e.get("name") or "Games")[:40], _picked(e.get("games"), games), str(e.get("author") or by)) for e in _entries(url, "list")]
        if not any(who == by and len(dict(got)) == len(games) for _, got, who in named):
            named.append(("All Games", [(i, t) for i, (t, _) in games.items()], by))
        for i, (name, got, who) in enumerate(named):
            if got:
                out.append((f"{addon_store.source_key(url)}-{i}", name, whose, [t for _, t in got], who, url))
    return out


def _from_stores() -> list[dict]:
    return [{**title("pc", g["name"], cover=g.get("cover") or "", about=f"You own this on {(shop := stores.NAMES[g['store']])}. It isn't installed on "
                     f"this PC yet: {shop} downloads it, and it is in your Library the next time TeknoArcade starts."), "store": shop}
            for g in stores.to_install()]


def _lists() -> list[tuple]:
    found = [l[:4] for l in lists()]  # key, name, whose, its games (None: IGDB's)
    if ready := _from_stores():
        found.insert(0, ("stores", "Ready To Install", "Games you own in your stores", ready))
    return found + ([(k, name, "IGDB", None) for k, (name, _) in igdb.LISTS.items()] if igdb.on() else [])


def _mine() -> list[str]:
    from .library import settings
    return _my_systems(Path(settings()["roms"]))


def _of(games: list[dict] | None, which: str, system: str, mine: list[str]) -> tuple[list, str, list[dict], str]:
    """One list for a system ("" is any): the systems to choose from, the one shown, its games, a note."""
    from .settings_api import _short_name
    known, note = load_data("systems.yaml"), ""
    if games is None:
        sids = sorted((s for s in igdb.PLATFORMS if s in known), key=lambda s: (s not in mine, _short_name(s).lower()))
        any_ = [["", "My Systems"]] if mine else []
        system = system if system in sids else "" if mine else sids[0]
        try:
            games = igdb.games(which, [system] if system else mine)
        except LaunchError as e:
            games, note = [], str(e)
    else:
        sids = sorted({t["system"] for t in games}, key=lambda s: _short_name(s).lower())
        any_ = [["", "Any"]]
        system = system if system in sids else ""
        games = [t for t in games if system in ("", t["system"])]
    return any_ + [[s, _short_name(s)] for s in sids], system, games, note


def discover(rest: str) -> dict:
    """One game list, whole: rest is <list>/<system>, both may be empty."""
    which, _, system = rest.partition("/")
    found = _lists()
    out = {"lists": [l[:3] for l in found], "list": "", "systems": [], "system": "", "games": [], "arcade": arcade(), "note": ""}
    if not found:
        return out
    chosen = next((l for l in found if l[0] == which), found[0])
    systems, system, games, note = _of(chosen[3], chosen[0], system, _mine())
    return {**out, "list": chosen[0], "systems": systems, "system": system, "games": games[:500], "note": note}


def rows(system: str) -> dict:
    """Discover's games: the start of every list, an addon's together."""
    mine, out, choices, notes = _mine(), [], {}, []
    for which, name, whose, held in _lists():
        systems, shown, games, note = _of(held, which, system, mine)
        choices.update((s, n) for s, n in systems if s)
        if note and note not in notes:
            notes.append(note)
        if games and (not system or shown == system):
            out.append({"key": which, "name": name, "from": whose, "count": min(len(games), 500), "games": games[:ROW]})
    return {"rows": out, "systems": [["", "Any"], *([s, n] for s, n in sorted(choices.items(), key=lambda c: (c[0] not in mine, c[1].lower())))],
            "system": system if system in choices else "", "arcade": arcade(), "note": " ".join(notes)}


def arcade() -> list[str]:
    """The systems that are one for matching a game to the ones the user has: an arcade game may be under any of them."""
    return [s for s in load_data("systems.yaml") if s not in igdb.PLATFORMS or s in ("mame", "neogeo")]


def more(rest: str) -> dict:
    """One game's More page: rest is <system>/<name>, as the menu knows them."""
    system, _, name = rest.partition("/")
    me = f"{system}.{key(name)}"
    about, rows, shots, trailers, notes = None, [], [], [], []
    sources = [(addon_store.shop_name(u), u, _games(u)) for u in addon_store.urls()]
    everything = {i: g for _, _, games in reversed(sources) for i, g in games.items()}
    for whose, url, games in sources:
        if me in games:
            t, e = games[me]
            about = about or t
            shots += [p for s in (e.get("screenshots") if isinstance(e.get("screenshots"), list) else [])[:20] if (p := picture(s, url))]
            for v in (e.get("trailers") if isinstance(e.get("trailers"), list) else [])[:20]:
                if isinstance(v, dict) and str(v.get("url") or "").startswith("https://"):
                    trailers.append({"name": str(v.get("name") or "Trailer")[:80], "from": whose, "url": v["url"], "picture": picture(v.get("picture"), url)})
        for e in _entries(url, "related") + _entries(url, "order"):
            got = _picked(e.get("games"), everything)
            row = {"name": str(e.get("name") or "Related")[:80], "from": whose, "games": [t for _, t in got]}
            if e["kind"] == "order":
                here = next((n for n, (i, _) in enumerate(got) if i == me), None)
                if here is not None and len(got) > 1:
                    rows.append({**row, "here": here})
            elif got and me in map(_id, e.get("for") if isinstance(e.get("for"), list) else []):
                rows.append(row)
    if igdb.on():
        try:
            found = igdb.more(system, name)
            if found:
                about = about or found["title"]
                rows += found["rows"]
                shots += found["shots"]
                trailers += found["trailers"]
            else:
                notes.append("IGDB doesn't know this game by this name.")
        except LaunchError as e:
            notes.append(str(e))
    return {"title": about, "rows": rows, "shots": shots, "trailers": trailers, "arcade": arcade(),
            "downloads": [{k: d[k] for k in ("key", "name", "from", "size")} for d in downloads(system, name)], "note": " ".join(notes),
            "sources": len(sources) + igdb.on()}


def _size(size) -> str:
    size = size if isinstance(size, int) and size > 0 else 0
    return "" if not size else f"{size / (1 << 30):.1f} GB" if size >= 1 << 30 else f"{size / (1 << 20):.1f} MB" if size >= 1 << 20 else \
        f"{max(1, round(size / 1024))} KB"


def _endings(system: str) -> set[str]:
    return {e.lower() for e in load_data("systems.yaml").get(system, {}).get("extensions") or []}


def downloads(system: str, name: str) -> list[dict]:
    """Where the installed addons say this game can be downloaded.
    shortcut: a game is one file (a disc as .chd, not .cue and .bin); take a list of files if addons need it."""
    out, me = [], f"{system}.{key(name)}"
    if system == "pc":
        return [{"key": f"{g['store']}:{g['id']}", "name": f"Install With {stores.NAMES[g['store']]}", "from": stores.NAMES[g["store"]], "size": ""}
                for g in stores.to_install() if key(g["name"]) == key(name)]
    for url in addon_store.urls() if system not in NO_GET else []:
        listed = _games(url).get(me, ({}, {}))[1].get("downloads")
        for d in (listed if isinstance(listed, list) else [])[:20]:
            try:
                at = urllib.parse.urljoin(url, d["url"])
                file = re.split(r"[/\\]", urllib.parse.unquote(urllib.parse.urlsplit(at).path))[-1]
                sha = str(d["sha256"]).lower()
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if at.startswith("https://") and re.fullmatch(r"[0-9a-f]{64}", sha) and Path(file).suffix.lower() in _endings(system):
                out.append({"key": hashlib.sha1(f"{at} {sha}".encode()).hexdigest()[:16], "name": str(d.get("name") or "")[:60],
                            "from": addon_store.shop_name(url), "size": _size(d.get("size")), "url": at, "sha256": sha, "file": file})
    return out


def _file_name(text: str) -> str:
    """text without what a file name can't have on Windows"""
    return re.sub(r"\s+", " ", re.sub(r'[<>"/\\|?*\x00-\x1f]', " ", str(text).replace(":", " -"))).strip(" .")


def _folder(system: str) -> Path:
    from .library import settings
    if system not in load_data("systems.yaml"):
        raise KeyError(system)
    folder = Path(settings()["roms"]) / system
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _here(system: str, name: str) -> Path | None:
    """The user's copy of this game."""
    from .library import mame_titles
    files = [f for f in _folder(system).rglob("*") if f.suffix.lower() in _endings(system) and not f.name.startswith(".")]
    names = mame_titles([f.stem for f in files]) if files and system in arcade() else {}
    return next((f for f in files if key(names.get(f.stem, f.stem)) == key(name)), None)


def look(system: str, name: str) -> dict:
    """Whether the user has put this game in its folder: by its name, else the file that came last, in the last hour."""
    if found := _here(system, name):
        _tell(system, name, found)
    else:
        files = [(f.stat().st_ctime, f) for f in _folder(system).rglob("*") if f.suffix.lower() in _endings(system)]
        when, found = max(files, default=(0, None))
        if time.time() - when > 3600:
            return {"message": [f"No new game in the {system} folder yet."]}
    return {"message": ["It is in your library."], "got": found.as_posix()}


def get(system: str, name: str, which: str) -> dict:
    """Download one of downloads(), check it and put it in the system's folder."""
    if have := _here(system, name):
        return {"message": ["You already have it."], "got": have.as_posix()}
    d = next((d for d in downloads(system, name) if d["key"] == which), None)
    if d is None:
        raise LaunchError("Your addons don't have this download any more.")
    if system == "pc":
        store, _, gid = which.partition(":")
        stores.install(store, gid)
        return {"message": [f"{stores.NAMES[store]} is open behind the menu. The game is in your library the next time TeknoArcade starts."]}
    folder = _folder(system)
    # MAME and FBNeo know a game by its file's name; elsewhere the name is how the menu finds the game again
    file = _file_name(d["file"]) if system in arcade() else \
        _file_name(plain(name) + (f" ({d['name']})" if d["name"] else "")) + Path(d["file"]).suffix.lower()
    to = folder / file
    if to.exists():
        raise LaunchError(f"There is another file called {file} in the {system} folder.")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".get-", suffix=".part", delete=False) as f:  # same drive: a rename at the end
            tmp = Path(f.name)
            if addon_store._fetch(d["url"], f, MAX_GAME) != d["sha256"]:
                raise LaunchError("The download isn't the file the addon lists, so it wasn't kept.")
        tmp.rename(to)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    _tell(system, name, to)
    return {"message": [f"{plain(name)} is in your library."], "got": to.as_posix()}


def _tell(system: str, name: str, file: Path) -> None:
    """What Discover said about the game, for the menu's list of the user's own games; what is there stays."""
    from . import esde, launcher
    try:
        exe = launcher.find_exe("es-de", load_data("emulators.yaml")["es-de"], launcher.host_os())
    except LaunchError:
        exe = None
    data = esde.default_path(exe).parent.parent
    t = more(f"{system}/{name}")["title"] or title(system, name)
    path = data / "gamelists" / system / "gamelist.xml"
    try:
        root = ET.parse(path).getroot() if path.exists() else ET.Element("gameList")
    except ET.ParseError:
        return  # the menu will say so; the game is in its folder all the same
    rel = "./" + file.relative_to(_folder(system)).as_posix()
    game = next((g for g in root.iter("game") if g.findtext("path") == rel), None)
    if game is None:
        game = ET.SubElement(root, "game")
        ET.SubElement(game, "path").text = rel
    esde.fill(game, {"name": plain(t["name"]), **tags(t)})
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(root)
    path.write_text('<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    keep(t["cover"], data / "downloaded_media" / system / "covers" / file.stem)


def tags(t: dict) -> dict:
    """What a title() says about its game, as the menu's game lists have it."""
    return {"desc": t["about"], "rating": str(round(float(t["rating"]) / 5, 2)) if t["rating"] else "",
            "releasedate": f"{t['year']}0101T000000" if t["year"] else "", "developer": t["maker"],
            "genre": ", ".join(t["genres"]), "players": "".join(re.findall(r"^[\d-]+", t["players"]))}


def has(to: Path) -> bool:
    """Is there a picture of this name (without its ending)?"""
    return any(to.with_name(to.name + e).exists() for e in (".png", ".jpg", ".webp"))


def keep(p: dict | None, to: Path) -> bool:
    """Download a picture() into the menu's own pictures, as this name (without its ending); one that is there stays."""
    if not p or has(to):
        return False
    fetch([p["url"]])
    kept = Path(p["file"])
    if not kept.exists():
        return False
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(kept, to.with_name(to.name + kept.suffix.replace("jpeg", "jpg")))
    return True


def fetch(urls) -> None:
    """Download these pictures to where picture() said; one that fails stays away."""
    folder = data_home() / "cache" / "pictures"
    folder.mkdir(parents=True, exist_ok=True)

    def one(url) -> None:
        p = picture(url)
        if not p or (to := Path(p["file"])).exists():
            return
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=folder, prefix=".", delete=False) as f:
                tmp = Path(f.name)
                addon_store._fetch(url, f, MAX_PICTURE)
            head = tmp.read_bytes()[:12]
            if head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) or head[:4] == b"RIFF" and head[8:] == b"WEBP":
                tmp.replace(to)
        except (LaunchError, OSError):
            pass
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, (urls if isinstance(urls, list) else [])[:60]))
    kept = sorted(folder.iterdir(), key=lambda f: f.stat().st_mtime)
    for old in kept[:max(0, len(kept) - KEPT)]:
        old.unlink(missing_ok=True)
