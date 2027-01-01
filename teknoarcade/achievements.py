"""Achievements from RetroAchievements.org, won in the games that RetroArch plays.

RetroArch signs in with the player's name and password and does the winning; the list of a game's achievements comes
from the site's web API, which wants the player's web API key (its control panel, under Keys). Each player has their own
account, in <data>/achievements/accounts.json: apart from settings.yaml, so Save Backup never copies a password.
The site sees which games are looked at and played with an account; nothing is asked without one."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from . import launcher

API = "https://retroachievements.org/API/API_"
BADGE = "https://media.retroachievements.org/Badge/"
# our systems -> the site's console numbers (rcheevos' rc_consoles.h); the arcade systems are one there
CONSOLES = {"megadrive": 1, "n64": 2, "snes": 3, "gb": 4, "gba": 5, "gbc": 6, "nes": 7, "pcengine": 8, "segacd": 9,
            "sega32x": 10, "mastersystem": 11, "psx": 12, "lynx": 13, "ngp": 14, "ngpc": 14, "gamegear": 15, "nds": 18,
            "atari2600": 25, "cps1": 27, "cps2": 27, "cps3": 27, "neogeo": 27, "virtualboy": 28, "msx": 29, "saturn": 39,
            "psp": 41, "3do": 43, "colecovision": 44, "intellivision": 45, "atari7800": 51, "wswan": 53, "wswanc": 53,
            "pcenginecd": 76}
# their files are hashed in ways of their own (parts of a disc): these are found by name
DISCS = {9, 12, 18, 39, 41, 43, 76}
WEEK, SOON = 7 * 86400, 300


class Problem(Exception):
    pass


def _folder() -> Path:
    return launcher.data_home() / "achievements"


def _accounts() -> dict:
    try:
        return json.loads((_folder() / "accounts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def account(player: str) -> dict:
    return _accounts().get(player) or {}


def _keep(player: str, **changes) -> None:
    all_ = _accounts()
    all_[player] = {**(all_.get(player) or {}), **changes}
    path = _folder() / "accounts.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.touch(mode=0o600)
    new.write_text(json.dumps(all_), encoding="utf-8")
    new.replace(path)


def retroarch() -> dict:
    """RetroArch's settings for the player who starts a game (the menu names them in TEKNOARCADE_WHO)."""
    mine = account(os.environ.get("TEKNOARCADE_WHO", ""))
    if not (mine.get("on", True) and mine.get("user") and mine.get("password")):
        return {"cheevos_enable": "false"}
    for old in _folder().glob("won-*.json"):  # this game may change them
        old.unlink(missing_ok=True)
    return {"cheevos_enable": "true", "cheevos_username": mine["user"], "cheevos_password": mine["password"],
            "cheevos_hardcore_mode_enable": "true" if mine.get("hardcore") else "false"}


# --- the site ----------------------------------------------------------------------------------
def _ask(what: str, key: str, **about):
    url = f"{API}{what}.php?" + urllib.parse.urlencode({"y": key, **about})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "TeknoArcade"}), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:  # its message would name the address, which has the key
        raise Problem("RetroAchievements doesn't know this web API key." if e.code in (401, 403, 419) else
                      "RetroAchievements has no player with this name." if e.code == 404 else
                      f"RetroAchievements answered with an error ({e.code}).") from None
    except (OSError, ValueError):
        raise Problem("RetroAchievements didn't answer. Check the internet connection.") from None


def _kept(name: str, age: float, ask):
    """An answer kept for a while; the old one when the site can't be asked."""
    path = _folder() / name
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        if time.time() - path.stat().st_mtime < age:
            return old
    except (OSError, ValueError):
        old = None
    try:
        new = ask()
    except Problem:
        if old is None:
            raise
        return old
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(new), encoding="utf-8")
    return new


def _md5(rom: Path, console: int) -> str | None:
    """The game's hash as the site makes it (rcheevos' hash_rom.c), None when it is found by name."""
    if console == 27:
        return hashlib.md5(rom.stem.encode()).hexdigest()
    if console in DISCS or rom.suffix.lower() in (".7z", ".m3u", ".chd"):
        return None
    try:
        if rom.suffix.lower() == ".zip":
            with zipfile.ZipFile(rom) as z:
                data = z.read(next(i for i in z.infolist() if not i.is_dir()))
        else:
            data = rom.read_bytes()
    except (OSError, StopIteration, zipfile.BadZipFile):
        return None
    if console == 2 and data[:1] in (b"\x37", b"\x40"):
        n = 2 if data[:1] == b"\x37" else 4
        data = data[:len(data) // n * n]
        flipped = bytearray(len(data))
        for i in range(n):
            flipped[i::n] = data[n - 1 - i::n]
        data = bytes(flipped)
    skip = 16 if data[:4] == b"NES\x1a" and console == 7 else \
        512 if console == 3 and len(data) % 0x2000 == 512 or console == 8 and len(data) & 512 else \
        64 if console == 13 and data[:5] == b"LYNX\0" else 128 if console == 51 and data[1:10] == b"ATARI7800" else 0
    return hashlib.md5(data[skip:]).hexdigest()


def _game_id(system: str, rom: Path, name: str, key: str) -> int | None:
    console = CONSOLES[system]
    games = _kept(f"games-{console}.json", WEEK, lambda: [
        {"id": g["ID"], "title": g["Title"], "hashes": g.get("Hashes") or []} for g in _ask("GetGameList", key, i=console, h=1, f=1)])
    md5 = _md5(rom, console)
    if md5:
        return next((g["id"] for g in games if md5 in g["hashes"]), None)
    from .titles import key as same
    return next((g["id"] for g in games if same(g["title"]) == same(name)), None)


def _won(date: str) -> str:
    then = datetime.datetime.strptime(date, "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc).astimezone()
    days = (datetime.datetime.now().astimezone().date() - then.date()).days
    return "Won Today" if days <= 0 else "Won Yesterday" if days == 1 else f"Won {days} Days Ago" if days < 60 else \
        f"Won {then.strftime('%B')} {then.day}, {then.year}"


def total(player: str) -> dict:
    """How many a player has won in all, for their profile: {} when there is no account or no answer."""
    mine = account(player)
    if not (mine.get("user") and mine.get("key")):
        return {}
    try:
        # shortcut: the first 500 games; ask for the next ones when somebody has played more
        user = re.sub(r"\W", "_", mine["user"])
        got = _kept(f"won-{user}-all.json", SOON,
                    lambda: _ask("GetUserCompletionProgress", mine["key"], u=mine["user"], c=500))
        field = "NumAwardedHardcore" if mine.get("hardcore") else "NumAwarded"
        return {"won": sum(int(g.get(field) or 0) for g in got.get("Results") or [])}
    except (Problem, AttributeError, TypeError, ValueError):
        return {}


def game(menu: Path, rom: str) -> dict:
    """A game's achievements for its page: {"state": "ok", ...}, or why there are none to show."""
    from . import game_settings, players, titles
    who = players.load(menu).get("current") or ""
    mine = account(who)
    if not (mine.get("on", True) and mine.get("user") and mine.get("key")):
        return {"state": "off"}
    real = Path(rom).resolve()
    from . import library
    profile = next((p for _, _, p in game_settings.games(library.settings()["roms"]) if p.get("rom") and Path(p["rom"]).resolve() == real), None)
    if profile is None:
        return {"state": "none"}
    system = profile["system"]
    if system not in CONSOLES or (profile.get("emulator") or launcher.load_data("systems.yaml")[system]["emulator"]) != "retroarch":
        return {"state": "none"}
    try:
        gid = _game_id(system, Path(rom), profile["name"], mine["key"])
        if not gid:
            return {"state": "none"}
        user = re.sub(r"\W", "_", mine["user"])
        got = _kept(f"won-{user}-{int(gid)}.json", SOON, lambda: _ask("GetGameInfoAndUserProgress", mine["key"], g=gid, u=mine["user"]))
    except Problem as e:
        return {"state": "problem", "message": str(e)}
    all_ = got.get("Achievements") or {}  # an empty list for none
    all_ = sorted(all_.values() if isinstance(all_, dict) else all_, key=lambda a: (a.get("DisplayOrder") or 0, a["ID"]))
    date = "DateEarnedHardcore" if mine.get("hardcore") else "DateEarned"
    won = sorted((a for a in all_ if a.get(date)), key=lambda a: a[date], reverse=True)
    items = [{"name": a["Title"], "about": a.get("Description") or "", "points": int(a.get("Points") or 0),
              "won": _won(a[date]) if a.get(date) else "",
              "picture": titles.picture(f"{BADGE}{a['BadgeName']}{'' if a.get(date) else '_lock'}.png")}
             for a in won + [a for a in all_ if not a.get(date)]]
    return {"state": "ok" if items else "none", "user": mine["user"], "won": len(won), "total": len(items),
            "points": sum(i["points"] for i in items if i["won"]), "of": sum(i["points"] for i in items), "items": items}


# --- the page ----------------------------------------------------------------------------------
def page(player: str) -> dict:
    from .settings_api import row
    mine = account(player)
    ready = mine.get("user") and mine.get("password")
    rows = [row("h-account", "header", "Your RetroAchievements.org Account"),
            row("user", "text", "User Name", "Make a free account at retroachievements.org first", value=mine.get("user", ""), icon="person_add"),
            row("password", "text", "Password", ("Saved. Type a new one to change it. " if mine.get("password") else "") +
                "RetroArch signs in with it. It stays on this PC, and is never in a backup", value="", icon="edit"),
            row("key", "text", "Web API Key", ("Saved. Type a new one to change it. " if mine.get("key") else "") +
                "For the list on a game's page. It is on the site's settings page, under Keys", value="", icon="edit")]
    rows.append(row("check", "action", "Check It", "Asks the site for your points", icon="fact_check", busy="Asking RetroAchievements..."))
    return {"title": "Achievements", "about": "Goals to win in console and arcade games that RetroArch plays.", "rows": [
        *([row("on", "switch", "Win Achievements", "RetroArch shows a message when you win one. The site sees which games you play",
               value=mine.get("on", True), icon="star"),
           row("hardcore", "switch", "Hardcore", "Counts for more on the site, but games start without save states and cheats",
               value=bool(mine.get("hardcore")), icon="bolt")] if ready else []), *rows]}


def apply(player: str, changes: dict) -> None:
    good = {k: bool(v) if k in ("on", "hardcore") else str(v).strip() for k, v in changes.items()
            if k in ("on", "hardcore", "user") or k in ("password", "key") and str(v).strip()}
    if any('"' in v or "\n" in v for v in good.values() if isinstance(v, str)):
        raise ValueError('RetroArch can\'t use a name or password with a " in it')
    if good:
        _keep(player, **good)


def do(player: str, rid: str) -> dict:
    if rid != "check":
        raise KeyError(rid)
    mine = account(player)
    if not (mine.get("user") and mine.get("key")):
        return {"message": ["Fill in your user name and web API key first."]}
    try:
        got = _ask("GetUserProfile", mine["key"], u=mine["user"])
    except Problem as e:
        return {"message": [str(e)]}
    return {"message": [f"Connected: {got.get('User') or mine['user']} has "
                        f"{int(got.get('TotalPoints') or 0) + int(got.get('TotalSoftcorePoints') or 0)} points.",
                        "The password is tried when a game starts."]}
