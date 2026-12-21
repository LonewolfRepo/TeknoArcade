"""Installed Steam, GOG and itch.io games in the menu, as one "PC Games" system.

Each installed game becomes a small <roms>/pc/<Name>.pcgame file (JSON: how to start it), rewritten on
every library sync; files of games that were uninstalled are removed. Nothing in the stores' own folders
is changed. Steam games start through Steam (steam://rungameid), GOG and itch.io games run their exe.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

EXT = ".pcgame"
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
        if name and exe and Path(exe).is_file():  # shortcut: no art for GOG games yet, needs GOG's API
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
        found = []
        for finder in (steam_games, gog_games, itch_games):
            try:
                found += finder()
            except OSError as e:  # one store's unreadable files must not stop the others
                log(f"{finder.__name__}: {e}")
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


def launch(path: Path) -> int:
    """Start a .pcgame and return when the game has closed, so the menu comes back after it."""
    game = json.loads(Path(path).read_text(encoding="utf-8"))
    if game["store"] == "steam":
        os.startfile(f"steam://rungameid/{game['id']}")
        deadline = time.monotonic() + 120  # Steam may start, update or ask to log in first
        while time.monotonic() < deadline and not _steam_running(game["id"]):
            time.sleep(1)
        while _steam_running(game["id"]):
            time.sleep(2)
        return 0
    args = game.get("args") or ""
    return subprocess.call(f'"{game["exe"]}" {args}'.strip(), cwd=game.get("cwd") or None)
