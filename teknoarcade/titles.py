"""Games as the installed addons tell about them: the menu's Discover page and a game's More page (addons_pages.py).

An addon's list (addon_store.py) can hold, next to patches and themes:

    {"kind": "game", "id": "nes.robo-yard", "name": "Robo Yard", "system": "nes", "year": 2025, "players": "1-2",
     "rating": 4.6, "genres": ["Puzzle"], "maker": "...", "description": "...", "cover": "robo.png",
     "screenshots": ["1.png"], "trailers": [{"name": "Trailer", "url": "https://...", "picture": "t.png"}]}
    {"kind": "list", "name": "Newest", "games": ["nes.robo-yard", ...]}           on Discover
    {"kind": "related", "name": "More Like This", "for": ["nes.robo-yard"], "games": [...]}   on those games' More page
    {"kind": "order", "name": "Play Order", "games": [...]}      on the More page of each game in it

Only facts and pictures: these games can't be downloaded. A game's id is its system and its name without spaces and
signs. Lists are read whole, so an addon isn't told which game the user looks at; only its pictures are asked for
when they are shown. igdb.py gives the same from IGDB."""
from __future__ import annotations

import hashlib
import re
import tempfile
import unicodedata
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import addon_store, igdb
from .launcher import LaunchError, data_home, load_data

MAX_PICTURE, KEPT = 10 << 20, 3000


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
        for i, (name, got, who) in enumerate([*named, *([("All Games", [(i, t) for i, (t, _) in games.items()], by)] if games else [])]):
            if got:
                out.append((f"{addon_store.source_key(url)}-{i}", name, whose, [t for _, t in got], who, url))
    return out


def discover(rest: str) -> dict:
    """Discover's games: rest is <list>/<system>, both may be empty."""
    which, _, system = rest.partition("/")
    found = [l[:4] for l in lists()]  # key, name, whose, its games (None: IGDB's)
    if igdb.on():
        found += [(k, name, "IGDB", None) for k, (name, _) in igdb.LISTS.items()]
    out = {"lists": [l[:3] for l in found], "list": "", "systems": [], "system": "", "games": [], "arcade": arcade(), "note": ""}
    if not found:
        return out
    known = load_data("systems.yaml")
    chosen = next((l for l in found if l[0] == which), found[0])
    from .library import settings
    from .settings_api import _short_name
    if chosen[3] is None:
        mine = _my_systems(Path(settings()["roms"]))
        sids = sorted((s for s in igdb.PLATFORMS if s in known), key=lambda s: (s not in mine, _short_name(s).lower()))
        out["systems"] = [["", "My Systems"]] if mine else []
        system = system if system in sids else "" if mine else sids[0]
        try:
            games = igdb.games(chosen[0], [system] if system else mine)
        except LaunchError as e:
            games, out["note"] = [], str(e)
    else:
        sids = sorted({t["system"] for t in chosen[3]}, key=lambda s: _short_name(s).lower())
        out["systems"] = [["", "Any"]]
        system = system if system in sids else ""
        games = [t for t in chosen[3] if system in ("", t["system"])]
    out["systems"] += [[s, _short_name(s)] for s in sids]
    return {**out, "list": chosen[0], "system": system, "games": games[:500]}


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
    return {"title": about, "rows": rows, "shots": shots, "trailers": trailers, "arcade": arcade(), "note": " ".join(notes),
            "sources": len(sources) + igdb.on()}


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
