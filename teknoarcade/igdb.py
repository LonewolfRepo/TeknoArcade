"""IGDB (igdb.com) as an addon: lists of games, ratings, related games, release order, screenshots and trailers.

IGDB wants a key. TeknoArcade's own is on a small server (igdb-server/) that asks for the app; while SERVER is empty the
user types one of their own: the Client ID and Secret of an app they registered at dev.twitch.tv, kept in settings.yaml
`igdb: {id, secret}`. Free for non-commercial use, 4 requests a second. With the server it is on until the user removes
it (`igdb: {off: true}`).
IGDB (or the server) sees which systems and games are asked about, so it is only asked when the user opens Discover or a game's
More page, and once for each of their games that has no description, rating or picture (fill). Its answers are kept in
<data>/cache/igdb, what fill found in <data>/igdb-games.json and the menu's own pictures."""
from __future__ import annotations

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from . import launcher
from .launcher import LaunchError

API, TOKEN = "https://api.igdb.com/v4/", "https://id.twitch.tv/oauth2/token"
SERVER = "https://igdb.teknoarcade.workers.dev"  # igdb-server/; empty: each user needs a key of their own
PICTURE = "https://images.igdb.com/igdb/image/upload/t_{}/{}.jpg"
ARCADE = 52
# our systems -> IGDB's platforms; every arcade system is one there
PLATFORMS = {
    "nes": [18, 99], "snes": [19, 58], "n64": [4], "gb": [33], "gbc": [22], "gba": [24], "nds": [20], "3ds": [37],
    "virtualboy": [87], "gamecube": [21], "wii": [5], "wiiu": [41], "mastersystem": [64], "megadrive": [29],
    "segacd": [78], "sega32x": [30], "saturn": [32], "dreamcast": [23], "gamegear": [35], "psx": [7], "ps2": [8],
    "ps3": [9], "psp": [38], "psvita": [46], "xbox": [11], "pcengine": [86], "pcenginecd": [150], "neogeo": [80, 79],
    "ngp": [119], "ngpc": [120], "wswan": [57], "wswanc": [123], "atari2600": [59], "atari7800": [60], "lynx": [61],
    "colecovision": [68], "intellivision": [67], "3do": [50], "msx": [27, 53], "c64": [15], "amiga500": [16],
    "dos": [13], "pc": [6], "mame": [ARCADE]}
_CARD = "name,platforms,cover.image_id,total_rating,first_release_date,game_type"
_FACTS = _CARD + ",summary,genres.name,game_modes.name,involved_companies.developer,involved_companies.company.name"
_MORE = ",".join([_FACTS, "alternative_names.name,total_rating_count,screenshots.image_id,videos.name,videos.video_id"] +
                 [f"{many}.{f}" for many in ("similar_games", "collections.games", "franchises.games") for f in _CARD.split(",")] +
                 ["collections.name", "franchises.name"])
_FILL = _FACTS + ",alternative_names.name,total_rating_count,screenshots.image_id,artworks.image_id,artworks.image_type.name"
_WHOLE = {None, 0, 4, 8, 9}  # game_type: games, standalone expansions, remakes, remasters; not mods, bundles, ports...


def on() -> bool:
    return _own_key() or bool(SERVER) and not _mine().get("off")


def _mine() -> dict:
    return launcher.user_settings().get("igdb") or {}


def _own_key() -> bool:
    return bool(_mine().get("id") and _mine().get("secret"))


def _folder():
    d = launcher.data_home() / "cache" / "igdb"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _post(url: str, body: bytes, headers: dict) -> object:
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "TeknoArcade", "Accept": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read(20 << 20))


def _token(cid: str, secret: str, fresh: bool = False) -> str:
    kept = _folder() / "token.json"
    who = hashlib.sha256(f"{cid}\n{secret}".encode()).hexdigest()
    try:
        t = json.loads(kept.read_text(encoding="utf-8"))
        if not fresh and t["who"] == who and t["until"] > time.time() + 60:
            return t["token"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    form = urllib.parse.urlencode({"client_id": cid, "client_secret": secret, "grant_type": "client_credentials"})
    try:
        got = _post(TOKEN, form.encode(), {})
        token, until = str(got["access_token"]), time.time() + int(got["expires_in"])
    except urllib.error.HTTPError as e:
        raise LaunchError("Twitch didn't accept this Client ID and Secret." if e.code in (400, 401, 403) else
                          f"Twitch didn't answer: {e}") from None
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as e:
        raise LaunchError(f"Twitch didn't answer: {getattr(e, 'reason', None) or e}") from None
    kept.write_text(json.dumps({"who": who, "token": token, "until": until}), encoding="utf-8")
    return token


def _ask(body: str, days: int = 30) -> list[dict]:
    """Games from IGDB, kept for some days; the old answer when it can't be asked."""
    kept = _folder() / (hashlib.sha1(body.encode()).hexdigest()[:20] + ".json")
    if kept.exists() and time.time() - kept.stat().st_mtime < days * 86400:
        return json.loads(kept.read_text(encoding="utf-8"))
    k, problem = _mine(), None
    try:
        token = _token(str(k["id"]), str(k["secret"])) if _own_key() else ""
        for turn in range(4):
            try:
                got = _post(API + "games", body.encode(), {"Client-ID": str(k["id"]), "Authorization": f"Bearer {token}"}) if token else \
                    _post(SERVER, body.encode(), {"Content-Type": "text/plain"})
                if not isinstance(got, list):
                    raise ValueError("not a list of games")
                kept.write_text(json.dumps(got), encoding="utf-8")
                return got
            except urllib.error.HTTPError as e:
                problem = f"IGDB didn't answer: {e}"
                if token and e.code == 401 and turn == 0:
                    token = _token(str(k["id"]), str(k["secret"]), fresh=True)
                elif e.code == 429:
                    time.sleep(0.5 * (turn + 1))
                else:
                    break
    except LaunchError as e:
        problem = str(e)
    except (OSError, ValueError, http.client.HTTPException) as e:
        problem = f"IGDB didn't answer: {getattr(e, 'reason', None) or e}"
    if kept.exists():
        return json.loads(kept.read_text(encoding="utf-8"))
    raise LaunchError(problem or "IGDB didn't answer.")


def install(value: str) -> None:
    if SERVER and not value:
        _save(None)
        return
    cid, _, secret = (v.strip() for v in value.partition("\n"))
    if not cid or not secret:
        raise LaunchError("IGDB needs your Client ID and Client Secret. Choose Install on the Addons page to type them.")
    _token(cid, secret, fresh=True)  # says so when they are wrong
    _save({"id": cid, "secret": secret})


def _save(keys: dict | None) -> None:
    from . import settings_api
    settings = launcher.user_settings()
    settings.pop("igdb", None)
    settings_api._save({**settings, "igdb": keys} if keys else settings)


def remove() -> None:
    _save({"off": True} if SERVER else None)
    forget()
    (_folder() / "token.json").unlink(missing_ok=True)


def forget() -> None:
    for f in _folder().glob("*.json"):
        if f.name != "token.json":
            f.unlink(missing_ok=True)


def source() -> dict:
    return {"key": "igdb", "url": "https://www.igdb.com", "tab": "Official", "installed": on(), "name": "IGDB", "version": "",
            "author": "igdb.com", "description": "Missing descriptions and pictures, related games, ratings, trailers and popular lists. " + (
                "TeknoArcade's server asks for you, so IGDB doesn't see who looks at what." if SERVER else
                "Needs your own free key from dev.twitch.tv. IGDB sees which games you look at."), "needs_key": not SERVER,
            "gives": [["Games", None], ["Related Lists", None]]}


def _title(g: dict, sids: list[str]) -> dict | None:
    """One of IGDB's games as titles.py's, on the first of these systems it is for."""
    from . import titles
    if not isinstance(g, dict) or not g.get("name") or g.get("game_type") not in _WHOLE:
        return None
    on_these = g.get("platforms") or []
    sid = next((s for s in sids if set(PLATFORMS.get(s, [ARCADE])) & set(on_these)), None)
    if sid is None:
        return None
    modes = [m.get("name") for m in g.get("game_modes") or []]
    cover = (g.get("cover") or {}).get("image_id")
    return titles.title(
        sid, g["name"], year=time.gmtime(g["first_release_date"]).tm_year if g.get("first_release_date", -1) >= 0 else None,
        players="" if not modes else "1 Player" if modes == ["Single player"] else "Multiplayer",
        rating=(g.get("total_rating") or 0) / 20, genres=[x["name"] for x in g.get("genres") or [] if x.get("name")],
        maker=next((c["company"]["name"] for c in g.get("involved_companies") or [] if c.get("developer") and c.get("company")), ""),
        about=g.get("summary") or "", cover=PICTURE.format("cover_big_2x", cover) if cover else "")


LISTS = {"igdb-popular": ("Popular", "where platforms = ({}) & total_rating_count > 0 & version_parent = null; sort total_rating_count desc"),
         "igdb-top": ("Top Rated", "where platforms = ({}) & total_rating_count > 9 & version_parent = null; sort total_rating desc")}


def games(which: str, sids: list[str]) -> list[dict]:
    ids = sorted({i for s in sids for i in PLATFORMS.get(s, [ARCADE])})
    got = _ask(f"fields {_FACTS}; {LISTS[which][1].format(','.join(map(str, ids)))}; limit 200;", days=7)
    return [t for g in got if (t := _title(g, sids))]


def _search(sid: str, name: str, fields: str) -> list[dict]:
    from . import titles
    ids = PLATFORMS.get(sid, [ARCADE])
    words = titles.plain(name).replace("\\", " ").replace('"', " ").strip()[:120]
    return _ask(f'search "{words}"; fields {fields}; where platforms = ({",".join(map(str, ids))}); limit 20;') if words else []


def _find(sid: str, name: str, fields: str) -> dict | None:
    """One game, None when IGDB has none of exactly this name on this system."""
    from . import titles
    key = titles.key(name)
    found = _search(sid, name, fields)
    same = [g for g in found if titles.key(g.get("name", "")) == key] or \
           [g for g in found if any(titles.key(a.get("name", "")) == key for a in g.get("alternative_names") or [])]
    return max(same, key=lambda g: g.get("total_rating_count") or 0, default=None)


def more(sid: str, name: str) -> dict | None:
    """Everything about one game."""
    from . import titles
    g = _find(sid, name, _MORE)
    if not g:
        return None
    order = [sid] + [s for s in PLATFORMS if s != sid]
    rows = []
    alike = [t for x in g.get("similar_games") or [] if (t := _title(x, order))]
    if alike:
        rows.append({"name": "More Like This", "from": "IGDB", "games": alike})
    for series in [*(g.get("collections") or []), *(g.get("franchises") or [])]:
        dated = {titles.key(x["name"]): x for x in sorted(series.get("games") or [], key=lambda x: -(x.get("first_release_date") or 0))
                 if x.get("first_release_date") is not None and x.get("name")}  # the first release of each name
        line = [(x, t) for x in sorted(dated.values(), key=lambda x: x["first_release_date"]) if (t := _title(x, order))]
        here = next((i for i, (x, _) in enumerate(line) if titles.key(x["name"]) == titles.key(g["name"])), None)
        if here is not None and len(line) > 1:
            rows.append({"name": f"Release Order \u00b7 {series.get('name', '')}", "from": "IGDB", "games": [t for _, t in line], "here": here})
            break  # one is enough: franchises mostly repeat the series
    return {"title": _title({**g, "game_type": None}, [sid]), "rows": rows,
            "shots": [titles.picture(PICTURE.format("720p", s["image_id"])) for s in g.get("screenshots") or [] if s.get("image_id")],
            "trailers": [{"name": v.get("name") or "Trailer", "from": "IGDB, On YouTube",
                          "url": "https://www.youtube.com/watch?v=" + urllib.parse.quote(v["video_id"]),
                          "picture": titles.picture(f"https://i.ytimg.com/vi/{urllib.parse.quote(v['video_id'])}/hqdefault.jpg")}
                         for v in g.get("videos") or [] if v.get("video_id")]}


def _facts_file() -> Path:
    return launcher.data_home() / "igdb-games.json"


def facts() -> dict:
    """What fill() found: "system/file" -> {"for": the name it asked, "tags": for the menu's list}. {} tags: IGDB doesn't have it."""
    try:
        got = json.loads(_facts_file().read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _remember(key: str, fact: dict) -> dict:
    """Read again first: fill and the user's own choice (match.py) can write at the same time."""
    known = {**facts(), key: fact}
    tmp = _facts_file().with_suffix(".part")
    tmp.write_text(json.dumps(known), encoding="utf-8")
    tmp.replace(_facts_file())
    return known


def _pictures(g: dict, t: dict, media: Path, stem: str) -> None:
    """The game's cover, a screenshot and its logo, into the menu's own pictures."""
    from . import titles
    titles.keep(t["cover"], media / "covers" / stem)
    shot = next((s["image_id"] for s in g.get("screenshots") or [] if s.get("image_id")), None)
    titles.keep(shot and titles.picture(PICTURE.format("720p", shot)), media / "screenshots" / stem)
    logo = next((a["image_id"] for a in g.get("artworks") or [] if a.get("image_id") and
                 (a.get("image_type") or {}).get("name") in ("Game logo (color)", "Game logo (white)")), None)
    titles.keep(logo and titles.picture(PICTURE.format("720p", logo).replace(".jpg", ".png")), media / "marquees" / stem)


def candidates(sid: str, name: str) -> list[tuple[dict, dict]]:
    """(IGDB's game, ours as titles.title()) for the user to choose from."""
    return [(g, t) for g in _search(sid, name, _FILL) if g.get("id") and (t := _title(g, [sid]))][:8]


def fill(data: Path, log=print) -> int:
    """Ask once about each game in the menu's lists without a description, rating or picture; how many were found.
    Pictures go to the menu's own; the texts into its lists at the next start (esde.write_gamelists), as the open menu writes those."""
    from . import library, titles
    known, found, failed = facts(), 0, 0
    for path in sorted((data / "gamelists").glob("*/gamelist.xml")):
        sid, media = path.parent.name, data / "downloaded_media" / path.parent.name
        if sid == "teknoarcade":
            continue
        try:
            games = [g for g in ET.parse(path).getroot().iter("game") if g.findtext("path")]
        except (OSError, ET.ParseError):
            continue
        named = library.mame_titles([Path(g.findtext("path")).stem for g in games]) if library.LIBRETRO.get(sid) == "MAME" else {}
        for g in games:
            rel = g.findtext("path").removeprefix("./")
            stem = Path(rel).with_suffix("").as_posix()
            name = g.findtext("name") or Path(rel).stem
            name = named.get(Path(rel).stem, name) if name == Path(rel).stem else name
            key = f"{sid}/{rel}"
            if known.get(key, {}).get("for") == name or g.findtext("desc") and g.findtext("rating") and all(
                    titles.has(media / kind / stem) for kind in ("covers", "screenshots", "marquees")):
                continue
            if not on():  # removed while this ran
                return found
            try:  # MAME gives both names of some games: Puzzle Bobble / Bust-A-Move
                got = next((x for n in titles.plain(name).split(" / ") if (x := _find(sid, n, _FILL))), None)
            except LaunchError as e:
                failed += 1
                if failed == 3:
                    log(f"igdb: {e}")
                    return found  # offline: the rest next time
                continue
            failed = 0
            t = _title({**got, "game_type": None}, [sid]) if got else None
            if t:
                _pictures(got, t, media, stem)
                found += 1
            known = _remember(key, {"for": name, "tags": titles.tags(t) if t else {}})
            time.sleep(0.5)  # one key serves everybody, at 4 requests a second
    return found
