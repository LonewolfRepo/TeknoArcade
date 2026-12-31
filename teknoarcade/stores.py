"""The stores' games: installed ones in the menu as one "PC Games" system, owned ones on Discover to install.

Each installed game becomes a small <roms>/pc/<Name>.pcgame file (JSON: how to start it), rewritten on
every library sync; files of games that were uninstalled are removed. Nothing in the stores' own folders
is changed. GOG, itch.io and EA games run their exe, the others start through their store's app.

Which games the user owns comes from what the stores keep on this PC: GOG Galaxy's database and Epic's catalog, both
read only and without a sign-in. Steam keeps no such list, so it takes the user's own web API key
(steamcommunity.com/dev/apikey), kept in <data>/stores.json and never in a backup: {"off": [store], "steam_key": key}.
Where each store keeps what: learned from Playnite's extensions (MIT), GOG-Galaxy-Export-Script and GLC."""
from __future__ import annotations

import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

EXT = ".pcgame"
NAMES = {"steam": "Steam", "epic": "Epic Games", "gog": "GOG", "itch": "itch.io", "battlenet": "Battle.net", "ubisoft": "Ubisoft Connect",
         "ea": "EA App"}
OWNED = ("steam", "epic", "gog")  # the ones that can say what the user owns
_NOT_GAMES = re.compile(r"redistributable|steamworks|proton|steam linux runtime|soundtrack|dedicated server|sdk$", re.I)


def _reg(root: str, key: str, value: str | None = None):
    """A registry value (or a key's subkey names when value is None); None off Windows or when missing."""
    if not sys.platform.startswith("win"):
        return None
    import winreg
    try:
        with winreg.OpenKey(getattr(winreg, root), key) as k:
            if value is not None:
                return winreg.QueryValueEx(k, value)[0]
            return [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return None


def _vdf_pairs(text: str) -> list[tuple[str, str]]:
    """"key" "value" pairs of a Valve text file (libraryfolders.vdf, appmanifest_*.acf), in order."""
    return [(k.lower(), v.replace("\\\\", "\\")) for k, v in re.findall(r'"([^"]+)"\s+"([^"]*)"', text)]


def steam_games(steam: Path | None = None) -> list[dict]:
    steam = steam or Path(_reg("HKEY_CURRENT_USER", r"Software\Valve\Steam", "SteamPath")
                          or r"C:\Program Files (x86)\Steam")
    vdf = steam / "steamapps" / "libraryfolders.vdf"
    libraries = [steam] + ([Path(v) for k, v in _vdf_pairs(vdf.read_text(errors="replace")) if k == "path"]
                           if vdf.is_file() else [])
    games, seen = [], set()
    for lib in libraries:
        for acf in sorted((lib / "steamapps").glob("appmanifest_*.acf")):
            try:
                info = dict(_vdf_pairs(acf.read_text(errors="replace")))
            except OSError:
                continue
            appid, name = info.get("appid"), info.get("name")
            # StateFlags 4: fully installed (not downloading or half-uninstalled)
            if not appid or not name or appid in seen or not (str(info.get("stateflags", "")).isdigit() and int(info["stateflags"]) & 4) \
                    or appid == "228980" or _NOT_GAMES.search(name):
                continue
            seen.add(appid)
            games.append({"name": name, "store": "steam", "id": appid,
                          "cover": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900.jpg",
                          "screenshot": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg"})
    return games


def gog_games() -> list[dict]:
    key = r"SOFTWARE\WOW6432Node\GOG.com\Games"
    games = []
    for gid in _reg("HKEY_LOCAL_MACHINE", key) or []:
        get = lambda v: _reg("HKEY_LOCAL_MACHINE", rf"{key}\{gid}", v)
        name, exe = get("gameName"), get("exe")
        if name and exe and Path(exe).is_file():
            games.append({"name": name, "store": "gog", "id": gid, "exe": exe,
                          "args": get("launchParam") or "", "cwd": get("workingDir") or str(Path(exe).parent)})
    return games


def itch_games(db: Path | None = None) -> list[dict]:
    db = db or Path(os.environ.get("APPDATA", "")) / "itch" / "db" / "butler.db"
    if not db.is_file():
        return []
    games = []
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)  # read only: the itch app owns it
    try:
        rows = con.execute("SELECT g.id, g.title, g.cover_url, c.verdict FROM caves c JOIN games g ON g.id = c.game_id").fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        con.close()
    for gid, title, cover, verdict in rows:
        try:
            v = json.loads(verdict or "{}")
        except ValueError:
            continue
        exes = [c["path"] for c in v.get("candidates") or [] if str(c.get("path", "")).lower().endswith(".exe")]
        if title and v.get("basePath") and exes:
            exe = Path(v["basePath"]) / exes[0]
            games.append({"name": title, "store": "itch", "id": str(gid), "exe": str(exe), "args": "",
                          "cwd": str(exe.parent), **({"cover": cover} if cover else {})})
    return games


def _own_file() -> Path:
    from .launcher import data_home
    return data_home() / "stores.json"


def options() -> dict:
    try:
        return {"off": [], "steam_key": "", **json.loads(_own_file().read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return {"off": [], "steam_key": ""}


def _set(**changes) -> None:
    _own_file().parent.mkdir(parents=True, exist_ok=True)
    _own_file().write_text(json.dumps({**options(), **changes}), encoding="utf-8")


def _name(text: str) -> str:
    return re.sub(r"[\u2122\u00ae\u00a9]", "", str(text)).strip()


def _program_data() -> Path:
    return Path(os.environ.get("PROGRAMDATA") or r"C:\ProgramData")


def _programs() -> list[dict]:
    """Windows' list of installed programs, the parts used here."""
    found = []
    for root in ("HKEY_LOCAL_MACHINE", "HKEY_CURRENT_USER"):
        for base in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            for key in _reg(root, base) or []:
                found.append({"key": key, **{k: str(_reg(root, rf"{base}\{key}", v) or "") for k, v in (
                    ("name", "DisplayName"), ("folder", "InstallLocation"), ("remove", "UninstallString"))}})
    return found


def epic_games(data: Path | None = None) -> list[dict]:
    games = {}
    for f in sorted(((data or _program_data() / "Epic") / "EpicGamesLauncher" / "Data" / "Manifests").glob("*.item")):
        try:
            m = json.loads(f.read_text(encoding="utf-8", errors="replace"))
            kinds, name, app, folder = m.get("AppCategories") or [], _name(m["DisplayName"]), m["AppName"], m["InstallLocation"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if "addons" in kinds and "addons/launchable" not in kinds or any(str(k).startswith("plugins") for k in kinds) or \
                m.get("CatalogNamespace") == "ue" or not Path(folder).is_dir():
            continue
        whole = ":".join([m.get("CatalogNamespace") or "", m.get("CatalogItemId") or "", app])
        games[app] = {"name": name, "store": "epic", "id": app, "cwd": folder,
                      "url": f"com.epicgames.launcher://apps/{urllib.parse.quote(whole, safe='')}?action=launch&silent=true"}
    return list(games.values())


def ubisoft_games() -> list[dict]:
    key, games = r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs", []
    for gid in _reg("HKEY_LOCAL_MACHINE", key) or []:
        folder = Path(str(_reg("HKEY_LOCAL_MACHINE", rf"{key}\{gid}", "InstallDir") or "").replace("/", "\\"))
        if folder.name and folder.is_dir():
            games.append({"name": _name(folder.name), "store": "ubisoft", "id": gid, "cwd": str(folder), "url": f"uplay://launch/{gid}/0"})
    return games


# Battle.net's own names for its games: what its uninstall command says, and what starts them
_BATTLENET = {"wow": "WoW", "diablo3": "D3", "s2": "S2", "s1": "S1", "hs_beta": "WTCG", "heroes": "Hero", "prometheus": "Pro", "viper": "VIPR",
              "odin": "ODIN", "w3": "W3", "lazarus": "LAZR", "zeus": "ZEUS", "wlby": "WLBY", "osi": "OSI", "rtro": "RTRO", "fore": "FORE",
              "anbs": "ANBS", "auks": "AUKS", "fen": "Fen", "d1": "D1", "w1r": "W1R", "w2r": "W2R", "w1": "W1", "w2": "W2"}


def battlenet_games(programs: list[dict] | None = None) -> list[dict]:
    programs = _programs() if programs is None else programs
    client = next((str(Path(p["folder"]) / "Battle.net.exe") for p in programs if p["name"] == "Battle.net" and p["folder"]), "")
    games = {}
    for p in programs:
        uid = re.search(r"Battle\.net.*--uid=(\S+)", p["remove"])
        # its ids can have a language or a test version after them: hs_beta, diablo3_engb
        code = uid and max((k for k in _BATTLENET if uid[1].lower() == k or uid[1].lower().startswith(k + "_")), key=len, default=None)
        if client and code and Path(p["folder"]).is_dir() and not p["name"].endswith(("Test", "Beta")):
            games.setdefault(code, {"name": _name(p["name"]), "store": "battlenet", "id": _BATTLENET[code], "exe": client,
                                    "args": f'--exec="launch {_BATTLENET[code]}"', "cwd": p["folder"]})
    return list(games.values())


def ea_games(programs: list[dict] | None = None) -> list[dict]:
    """Games with EA's installer in their folder; its file names the exe, which opens the EA app by itself."""
    games = {}
    for p in _programs() if programs is None else programs:
        folder = Path(p["folder"]) if p["folder"] else None
        if not folder or p["key"].startswith("Steam App") or not (folder / "__Installer" / "installerdata.xml").is_file():
            continue
        try:
            root = ET.parse(folder / "__Installer" / "installerdata.xml").getroot()
        except (OSError, ET.ParseError):
            continue
        titles = {g.get("locale"): g.text for g in root.iter("gameTitle")}
        exes = [folder / (l.findtext("filePath") or "").rpartition("]")[2].replace("\\", "/").lstrip("/") for l in root.iter("launcher")
                if l.findtext("filePath") and (l.findtext("trial") or "0") != "1"]
        exe = next((e for e in exes if e.is_file()), None)
        gid = next((c.text for c in root.iter("contentID") if c.text), p["key"])
        if exe:
            games[gid] = {"name": _name(titles.get("en_US") or p["name"]), "store": "ea", "id": gid, "exe": str(exe), "args": "", "cwd": str(exe.parent)}
    return list(games.values())


FINDERS = {"steam": steam_games, "gog": gog_games, "itch": itch_games, "epic": epic_games, "battlenet": battlenet_games,
           "ubisoft": ubisoft_games, "ea": ea_games}


def installed(log=print) -> list[dict]:
    found, off = [], options()["off"]
    for store, finder in FINDERS.items():
        try:
            found += finder() if store not in off else []
        except (OSError, sqlite3.Error) as e:  # one store's unreadable files must not stop the others
            log(f"{NAMES[store]}: {e}")
    covers = {(g["store"], g["id"]): g["cover"] for g in _owned_here()} if any(g["store"] in ("gog", "epic") for g in found) else {}
    return [{**g, "cover": c} if not g.get("cover") and (c := covers.get((g["store"], g["id"]))) else g for g in found]


# --- what the user owns --------------------------------------------------------------------------
def steam_id(steam: Path) -> str:
    """The account that signed in to Steam last."""
    try:
        pairs = re.findall(r'"(\d{17})"\s*\{([^}]*)\}', (steam / "config" / "loginusers.vdf").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""
    return max(pairs, key=lambda p: (dict(_vdf_pairs(p[1])).get("mostrecent") == "1", dict(_vdf_pairs(p[1])).get("timestamp", "")), default=("",))[0]


def _steam_folder() -> Path:
    return Path(_reg("HKEY_CURRENT_USER", r"Software\Valve\Steam", "SteamPath") or r"C:\Program Files (x86)\Steam")


def steam_owned(key: str, steam: Path | None = None, hours: float = 24) -> list[dict]:
    """Asked from Steam once a day; the old answer when it can't be."""
    from .launcher import LaunchError, data_home
    kept = data_home() / "cache" / "steam-owned.json"
    try:
        old = json.loads(kept.read_text(encoding="utf-8"))
        if time.time() - kept.stat().st_mtime < hours * 3600:
            return old
    except (OSError, ValueError):
        old = None
    who = steam_id(steam or _steam_folder())
    if not who:
        raise LaunchError("Sign in to the Steam app on this PC first.")
    url = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?" + urllib.parse.urlencode(
        {"key": key, "steamid": who, "format": "json", "include_appinfo": "true", "include_played_free_games": "true"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "TeknoArcade"}), timeout=30) as r:
            got = (json.load(r).get("response") or {}).get("games") or []
    except urllib.error.HTTPError as e:  # its message would name the address, which has the key
        if old is not None and e.code not in (401, 403):
            return old
        raise LaunchError("Steam doesn't know this web API key." if e.code in (401, 403) else f"Steam answered with an error ({e.code}).") from None
    except (OSError, ValueError, AttributeError):
        if old is not None:
            return old
        raise LaunchError("Steam didn't answer. Check the internet connection.") from None
    games = [{"name": _name(g["name"]), "store": "steam", "id": str(g["appid"]),
              "cover": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{g['appid']}/library_600x900.jpg"}
             for g in got if g.get("name") and g.get("appid") and not _NOT_GAMES.search(g["name"])]
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps(games), encoding="utf-8")
    return games


def gog_owned(db: Path | None = None) -> list[dict]:
    db = db or _program_data() / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db"
    if not db.is_file():
        return []
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)  # read only: Galaxy owns it
    try:
        rows = con.execute("SELECT p.releaseKey, t.type, p.value FROM GamePieces p JOIN GamePieceTypes t ON t.id = p.gamePieceTypeId "
                           "WHERE p.releaseKey IN (SELECT gameReleaseKey FROM ProductPurchaseDates) AND p.releaseKey LIKE 'gog\\_%' ESCAPE '\\' "
                           "AND t.type IN ('title', 'originalTitle', 'originalImages', 'dlcs')").fetchall()
    finally:
        con.close()
    pieces: dict[str, dict] = {}
    dlcs = set()
    for release, kind, value in rows:
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            continue
        if isinstance(value, dict):
            pieces.setdefault(release, {})[kind] = value
            dlcs |= set(value.get("dlcs") or []) if kind == "dlcs" else set()
    games = []
    for release, p in pieces.items():
        name = (p.get("title") or {}).get("title") or (p.get("originalTitle") or {}).get("title")
        if name and release not in dlcs:
            cover = (p.get("originalImages") or {}).get("verticalCover")
            games.append({"name": _name(name), "store": "gog", "id": release.removeprefix("gog_"), "cover": cover or ""})
    return games


def epic_owned(file: Path | None = None) -> list[dict]:
    file = file or _program_data() / "Epic" / "EpicGamesLauncher" / "Data" / "Catalog" / "catcache.bin"
    if not file.is_file():
        return []
    try:
        items = json.loads(base64.b64decode(file.read_bytes()).decode("utf-8", errors="replace"))
    except ValueError:
        return []
    games = []
    for i in items if isinstance(items, list) else []:
        if not isinstance(i, dict) or i.get("namespace") == "ue" or (i.get("mainGameItem") or {}).get("id"):
            continue  # an Unreal Engine asset, or something added to a game
        paths = {c.get("path") for c in i.get("categories") or [] if isinstance(c, dict)}
        app = next((r["appId"] for r in i.get("releaseInfo") or [] if r.get("appId") and "Windows" in (r.get("platform") or ["Windows"])), None)
        if app and i.get("title") and (not paths or "games" in paths or "applications" in paths) and not _NOT_GAMES.search(i["title"]):
            pictures = {k.get("type"): k.get("url") for k in i.get("keyImages") or []}
            games.append({"name": _name(i["title"]), "store": "epic", "id": app, "cover": pictures.get("DieselGameBoxTall") or ""})
    return games


def _owned_here() -> list[dict]:
    """What Epic's and GOG's files say; one that can't be read says nothing."""
    found = []
    for ask in (epic_owned, gog_owned):
        try:
            found += ask()
        except (OSError, sqlite3.Error):
            pass
    return found


def owned() -> list[dict]:
    from .launcher import LaunchError
    opts = options()
    try:
        steam = steam_owned(opts["steam_key"]) if opts["steam_key"] else []
    except LaunchError:  # Check It says why
        steam = []
    return [g for g in steam + _owned_here() if g["store"] not in opts["off"]]


def to_install() -> list[dict]:
    """Owned, and not on this PC in any store."""
    from .titles import key
    have = installed(log=lambda m: None)
    ids, names = {(g["store"], g["id"]) for g in have}, {key(g["name"]) for g in have}
    left = {}
    for g in owned():
        if (g["store"], g["id"]) not in ids and key(g["name"]) not in names:
            left.setdefault(key(g["name"]), g)
    return sorted(left.values(), key=lambda g: g["name"].lower())


def install(store: str, gid: str) -> None:
    """The store's own window for installing this game."""
    if not re.fullmatch(r"[\w.-]+", gid):
        raise KeyError(gid)
    os.startfile({"steam": f"steam://install/{gid}", "epic": f"com.epicgames.launcher://apps/{gid}?action=install",
                  "gog": f"goggalaxy://openGameView/{gid}"}[store])

def _filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .") or "game"


def _ours(path: Path) -> bool:
    """A .pcgame file sync wrote (it names its store), not one the user made."""
    try:
        return "store" in json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False


def sync(roms: Path, log=print, found: list[dict] | None = None) -> list[tuple[str, Path]]:
    """Write a .pcgame file per installed store game and remove those of uninstalled ones; what was added."""
    if found is None:
        found = installed(log)
    folder = roms / "pc"
    wanted, added = {}, []
    for game in found:
        path = folder / f"{_filename(game['name'])}{EXT}"
        if path.name.lower() in wanted:  # the same game in two stores: the first one found
            continue
        wanted[path.name.lower()] = path
        text = json.dumps(game, indent=1)
        if not path.is_file():
            added.append(("pc", path))
            log(f"added pc/{path.name} ({game['store']})")
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    for old in folder.glob(f"*{EXT}") if folder.is_dir() else []:
        if old.name.lower() not in wanted and _ours(old):
            old.unlink()
            log(f"removed pc/{old.name} (uninstalled)")
    return added


def fetch_art(roms: Path, media: Path, log=print) -> int:
    """Store covers and screenshots for PC games that have none yet; how many were saved."""
    saved = 0
    for f in sorted((roms / "pc").glob(f"*{EXT}")) if (roms / "pc").is_dir() else []:
        game = json.loads(f.read_text(encoding="utf-8"))
        for kind, key in (("covers", "cover"), ("screenshots", "screenshot")):
            url, target = game.get(key), media / "pc" / kind / f"{f.stem}.jpg"
            if not url or target.exists():
                continue
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "TeknoArcade"}), timeout=20) as r:
                    data = r.read()
            except OSError as e:
                log(f"art: {f.stem}: {e}")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            saved += 1
    return saved


def _steam_running(appid: str) -> bool:
    return bool(_reg("HKEY_CURRENT_USER", rf"Software\Valve\Steam\Apps\{appid}", "Running"))


def _runs_in(folder: Path) -> bool:
    """Is a program from this folder running?"""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    pids, got = (wintypes.DWORD * 8192)(), wintypes.DWORD()
    k.K32EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(got))
    inside = str(folder).rstrip("\\").lower() + "\\"
    for pid in pids[:got.value // 4]:
        if handle := k.OpenProcess(0x1000, False, pid):  # PROCESS_QUERY_LIMITED_INFORMATION
            path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            ok = k.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
            k.CloseHandle(handle)
            if ok and path.value.lower().startswith(inside):
                return True
    return False


def _wait(running, start: float = 180, gone: float = 10, step: float = 2) -> None:
    """Until a game has started and closed. Its launcher may close before the game opens, so it is gone for a while first."""
    deadline = time.monotonic() + start  # a store may start, update or ask to log in first
    while not running():
        if time.monotonic() > deadline:
            return
        time.sleep(step)
    left = None
    while left is None or time.monotonic() - left < gone:
        left = None if running() else left or time.monotonic()
        time.sleep(step)


def launch(path: Path) -> int:
    """Start a .pcgame and return when the game has closed, so the menu comes back after it."""
    game = json.loads(Path(path).read_text(encoding="utf-8"))
    store, folder = game.get("store"), game.get("cwd") or None  # a file without a store: a game the user added
    if store == "steam":
        os.startfile(f"steam://rungameid/{game['id']}")
        _wait(lambda: _steam_running(game["id"]), start=120, gone=0)
        return 0
    if game.get("url"):
        os.startfile(game["url"])
        _wait(lambda: _runs_in(folder))
        return 0
    code = subprocess.call(f'"{game["exe"]}" {game.get("args") or ""}'.strip(), cwd=folder)
    if store in ("battlenet", "ea"):  # what ran only asked the store's app to start the game
        _wait(lambda: _runs_in(folder), start=120 if store == "battlenet" else 60)
        return 0
    return code


# --- the pages -----------------------------------------------------------------------------------
def _mine(roms: Path) -> list[Path]:
    return [f for f in sorted((roms / "pc").glob(f"*{EXT}")) if not _ours(f)] if (roms / "pc").is_dir() else []


def _title_of(exe: Path) -> str:
    """A name for a game from its exe, or its folder when the exe says nothing."""
    plain = re.sub(r"(?i)[-_ ]?(win(32|64)?|x64|x86|shipping|launcher|release)\b", "", exe.stem)
    if len(plain) < 4 or re.fullmatch(r"(?i)game|start|play|main|client|run", plain):
        plain = next((p.name for p in exe.parents if not re.fullmatch(r"(?i)bin(aries)?|win(32|64)|x64|x86|game|", p.name)), plain)
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", plain).replace("_", " ").strip() or exe.stem


def page(roms: Path, rest: str) -> dict:
    from .launcher import host_os
    from .settings_api import row
    opts = options()
    kind, _, inside = rest.partition("/")
    if kind == "add":
        if not inside:
            roots = [Path.home()] + [Path(f"{d}:/") for d in "CDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{d}:/").exists()] if host_os() == "windows" \
                else [Path.home(), Path("/")]
            return {"title": "Choose The Game's Program", "rows": [row(f"library/stores/add/{r}", "page", str(r), icon="folder") for r in roots]}
        here = Path(inside)
        try:
            all_ = sorted((f for f in here.iterdir() if not f.name.startswith(".")), key=lambda f: f.name.lower())
        except OSError:
            all_ = []
        rows = [row(f"add:{f}", "action", f.name, f"Adds it to PC Games as {_title_of(f)}", icon="videogame_asset") for f in all_
                if f.suffix.lower() == ".exe"] + [row(f"library/stores/add/{f}", "page", f.name, icon="folder") for f in all_ if f.is_dir()]
        return {"title": here.name or str(here), "rows": rows or [row("none", "info", "No Programs Here")]}
    if kind == "steam":
        rows = [row("steam_key", "text", "Web API Key", ("Saved. Type a new one to change it. " if opts["steam_key"] else "") + "Steam gives you "
                    "one at steamcommunity.com/dev/apikey. It stays on this PC, and is never in a backup", value="", icon="edit"),
                row("check", "action", "Check It", "Asks Steam which games you own", icon="fact_check", busy="Asking Steam...")]
        if opts["steam_key"]:
            rows.append(row("forget", "action", "Forget The Key", "Only installed Steam games show then", icon="delete",
                            confirm="Forget your Steam web API key?"))
        return {"title": "Steam", "about": "With a key of your own, the games you own and haven't installed show on Discover.", "rows": rows}
    count: dict[str, int] = {}
    for g in installed(log=lambda m: None):
        count[g["store"]] = count.get(g["store"], 0) + 1
    has: dict[str, int] = {}
    for g in owned():
        has[g["store"]] = has.get(g["store"], 0) + 1

    def about(s: str) -> str:
        return (f"{has[s]} games are yours, {count.get(s, 0)} installed. The others are on Discover" if has.get(s) else
                f"{count[s]} installed" if count.get(s) else "None found on this PC")
    rows = [row("h-owned", "header", "All Your Games, Installed Or Not")]
    for s in OWNED:
        need = "" if has.get(s) or s == "steam" else {"epic": ". Sign in to the Epic Games app once", "gog": ". Sign in to GOG Galaxy once"}[s]
        rows.append(row(s, "switch", NAMES[s], about(s) + need, value=s not in opts["off"], icon="storefront"))
        if s == "steam":
            rows.append(row("library/stores/steam", "page", "Steam's List Of Your Games", "Steam only tells which games you own with a key",
                            value="Connected" if opts["steam_key"] else "Not Connected", icon="key"))
    rows += [row("h-installed", "header", "Installed Games Only"),
             *[row(s, "switch", n, about(s), value=s not in opts["off"], icon="storefront") for s, n in NAMES.items() if s not in OWNED],
             row("h-mine", "header", "Your Own"),
             row("library/stores/add", "page", "Add A PC Game Yourself", "Choose the game's program", icon="add"),
             *[row(f"remove:{f.name}", "action", f.stem, "Takes it out of PC Games. The game stays on your disk", icon="delete",
                   confirm=f"Take {f.stem} out of PC Games?", value="Remove") for f in _mine(roms)]]
    return {"title": "Your Stores", "about": "Games you own, in one place. TeknoArcade reads what the stores keep on this PC; no password is asked.", "rows": rows}


def apply(rest: str, changes: dict) -> None:
    if rest == "steam":
        if key := str(changes.get("steam_key") or "").strip():
            _forget_steam()
            _set(steam_key=key)
        return
    off = {s for s in options()["off"] if s not in changes} | {s for s, on in changes.items() if s in NAMES and not on}
    _set(off=sorted(off))


def _forget_steam() -> None:
    from .launcher import data_home
    (data_home() / "cache" / "steam-owned.json").unlink(missing_ok=True)


def do(roms: Path, rest: str, rid: str) -> dict:
    from .launcher import LaunchError
    if rid == "check":
        key = options()["steam_key"]
        if not key:
            return {"message": ["Fill in your web API key first."]}
        try:
            n = len(steam_owned(key, hours=0))
        except LaunchError as e:
            return {"message": [str(e)]}
        return {"message": [f"Steam says you own {n} games. The ones that aren't installed are on Discover." if n else
                            "The key works, but Steam names no games. Your profile's game details may be private."]}
    if rid == "forget":
        _set(steam_key="")
        _forget_steam()
        return {"message": ["Forgotten."]}
    if rid.startswith("add:"):
        exe = Path(rid[4:])
        to = roms / "pc" / f"{_filename(_title_of(exe))}{EXT}"
        if to.exists():
            return {"message": [f"PC Games already has {to.stem}."]}
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_text(json.dumps({"name": to.stem, "exe": str(exe), "args": "", "cwd": str(exe.parent)}, indent=1), encoding="utf-8")
        return {"message": [f"{to.stem} is in PC Games the next time TeknoArcade starts."], "back": "library/stores/add"}
    if rid.startswith("remove:"):
        file = roms / "pc" / Path(rid[7:]).name
        if file in _mine(roms):
            file.unlink()
        return {"message": [f"{file.stem} leaves PC Games the next time TeknoArcade starts."]}
    raise KeyError(rid)
