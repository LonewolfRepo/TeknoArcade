"""TeknoArcade's Settings pages as data, for the menu (our ES-DE build) to draw as its own lists.

    python -m teknoarcade settings-api <request.json> <reply.json>

Request: {"page": id}, plus "set": {row id: value} (the page's changes, when it closes) or
"do": row id with "value" (an action, a pressed key, a finished controller setup).
Reply for a page: {"title": ..., "rows": [{"id", "type", "label", "help", ...}]}.
Reply for "do": {"message": [lines]} (shown in a box); "back": a page id prefix closes those pages.
A row's "card" is drawn beside it: {"title", "lines": [[icon, text, about it, true for the good one]]}.
Row types: page (opens its id), switch (value true/false), choice (value, choices [[value, label]]),
text, number, action (optional confirm, busy text), key (one key), wizard (steps [[id, prompt]]: press
each in turn, keys or pads), info (shown only), run (an outside window: windowsarcadeloader's tool, the
outputs viewer; the menu runs `settings-api run <id>` like a game).
Keys arrive as SDL names in lower case ("left ctrl"); pad inputs as {"guid", "name", "raw"} with raw
like pygame's (b3, h0.1, +a0)."""
from __future__ import annotations

import copy
import datetime
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from . import controls, feedback, launcher
from .controls import DEFAULT_KEYS, LONG, PANEL, PLAYERS, key_name, save_yaml, set_key, settings_path

SKIP_SECONDS = 6
# SDL key names (lower case) that differ from ours
SDL_KEYS = {**controls.PYGAME_KEYS, "keypad enter": "kpenter", "keypad .": "kpdot",
            **{f"keypad {d}": f"kp{d}" for d in range(10)}}


def row(id, type, label, help="", **kw) -> dict:
    return {"id": id, "type": type, "label": label, "help": help, **kw}


def _caps(s: str) -> str:
    """Every Word Capitalized, as the pages' own labels are: for names the emulators give."""
    return re.sub(r"(?<![\w'./:])[a-z]", lambda m: m[0].upper(), s)


def _settings() -> dict:
    return launcher.user_settings()


def _save(settings: dict) -> None:
    save_yaml(settings_path(), settings)


from . import achievements, addons_pages, backup, discs, players, themes  # noqa: E402  (they use row and the settings functions above)

MENU = Path()  # the menu's data folder: its requests come from there


# --- pages -------------------------------------------------------------------------------------
# the sections beside every page: id, name, what is in it, icon, color; a new group starts where the last value is True
SECTIONS = [("library", "Games", "Where your games come from, and each game's own settings", "videogame_asset", "3B82F6", True),
            ("addons", "Patches", "Changes people make for games: cheats, new looks, frames, button layouts", "tune", "8B4BC8", False),
            ("controls", "Controllers", "Who plays with what: arcade panel, gamepads, their buttons", "sports_esports", "2FA56C", True),
            ("controls/wheel", "Wheel & Pedals", "Calibrate the wheel and pedals, map its buttons, shift gears", "steering", "E0702A", False),
            ("controls/guns", "Light Guns", "Guns or the mouse, crosshair and recoil", "my_location", "D53F9A", False),
            ("display", "Display", "For every game. A game can have its own.", "desktop", "12A5B5", True),
            ("sound", "Sound", "How loud games and the menu play", "volume_up", "E5484D", False),
            ("menu", "Menu & Theme", "TeknoArcade's own look", "palette", "6E56CF", False),
            ("emulators", "Emulators", "What needs setting up first, then what's ready", "memory", "64748B", True),
            ("system", "Updates & Help", "New versions, linked cabinets, what went wrong", "support", "64748B", False)]
NAMES = {i: n for i, n, *_ in SECTIONS} | {"players": "Players", "backup": "Save Backup", "cheevos": "Achievements"}
SEARCHED = ["library", "addons", "controls", "controls/wheel", "controls/guns", "feedback", "display", "sound", "menu", "players", "backup",
            "emulators", "system", "lan"]
# everyday words for a setting, besides those on its row
WORDS = {"shape": "aspect ratio stretch widescreen fill black bars 4:3", "pixels": "filter blur bilinear smooth sharp",
         "scanlines": "scan lines retro filter shader old tv", "fps": "fps speed performance", "volume": "loud quiet mute audio",
         "display/theme": "colors dark look skin background", "menu/layout": "covers grid wall carousel list size corners", "library/browse": "roms import new games", "refresh": "scan roms covers images box art",
         "library/logos": "scraper screenscraper metadata pictures", "library/stores": "steam epic gog itch battle.net ubisoft ea pc games", "library/checkup": "duplicates broken missing damaged",
         "controls/players": "player order swap", "reset": "default", "feedback": "rumble ffb force feedback shake",
         "wheel-cal": "steering driving racing pedals", "guns.crosshair": "aim cursor", "update": "version new upgrade",
         "troubleshooting": "error log crash problem fix", "lan": "network link multiplayer firewall", "install": "download setup",
         "games": "per game options", "backup/browse": "cloud onedrive google drive dropbox sync", "discord": "friends status online playing"}


def _update_row() -> dict:  # looks on GitHub when pressed, not when the page opens
    return row("update", "action", "Update TeknoArcade", "Look for a new version on GitHub and install it",
               busy="Looking for a new version...")


def page(pid: str) -> dict:
    head, _, rest = pid.partition("/")
    if pid == "":
        # all of them at once, so going from one to the next doesn't wait
        pages = {i: finish(i, page(i)) for i in SEARCHED}
        need = sum(r["type"] == "info" for r in _until(pages["emulators"]["rows"], "h-ready"))
        rows = [row(i, "page", n, h, icon=ic, color=c, group=g, value=str(need) if i == "emulators" and need else "")
                for i, n, h, ic, c, g in SECTIONS]
        found = [{**r, "page": i, "where": pages[i]["title"], "words": WORDS.get(r["id"], "")} for i in SEARCHED for r in pages[i]["rows"]
                 if r["type"] != "header" and r.get("player", 1) == 1]
        return {"title": "Settings", "rows": rows, "pages": pages, "search": found}
    if head == "players":
        return players.page(MENU, rest)
    if head == "backup":
        return backup.page(rest)
    if head == "cheevos":
        return achievements.page(rest)
    if pid.startswith("library/match"):
        from . import match
        return match.page(MENU)
    if head == "romdiscs":
        return {"title": "", "rows": [], **discs.game(rest)}
    if head == "profile":  # what a player's profile in the menu doesn't know itself
        return {"title": "", "rows": [], **achievements.total(rest)}
    if head == "romcheevos":  # a game's, from its screen in the menu
        return {"title": "", "rows": [], **achievements.game(MENU, rest)}
    if pid == "controls":
        settings = _settings()
        fb = feedback.resolve({}, settings)
        cards = _player_cards(settings)
        changed = (settings.get("controls") or {}).get("keyboard") or {}
        rows = []
        for n, card in enumerate(cards, 1):
            rows += [row(f"h-p{n}", "header", f"{card['title']}: {card['name']}"),
                     row(f"keys/all/p{n}", "page", "Change Buttons", "Its keys, in every game. A game's own: Games > One Game's Settings",
                         value="Changed" if changed.get(f"p{n}") else "Standard"),
                     row("test-buttons", "action", "Test Buttons And Stick", "Press anything and see it light up"),
                     row(f"controls/setup/p{n}", "page", "Set Up Again" if card["used"] else "Set Up",
                         "Arcade panel, Arcade1Up encoder or gamepad: press each button once"),
                     row("controls/players", "page", "Give To Another Player", "Which player each controller is, in PC Arcade games",
                         value=card["title"])]
            for r in rows[-5:]:
                r["player"] = n
        return {"title": "Controllers", "cards": cards, "rows": rows + [
            row("h-all", "header", "All Controllers"),
            row("feedback", "page", "Vibration And Force", "How hard the wheel pushes back and pads shake",
                value=f"{fb['ffb']['gain']}%" if fb["ffb"]["enabled"] else "Off"),
            row("feedback/lights", "page", "Cabinet Lights", "Lamps and drive boards of a real cabinet",
                value="On" if fb["outputs"]["enabled"] else "Off"),
            row("controls/buttons", "page", "How The Buttons Work", "In the menu, and in games"),
            row("reset", "action", "Reset To Defaults", "Back to the standard arcade keys",
                confirm="Reset every control setting to the standard arcade keys?")]}
    if pid == "controls/buttons":
        return {"title": "How The Buttons Work", "rows": [
            row("buttons", "info", "The Buttons",
                "In the menu: B4 (bottom-left) is OK, B5 is Back, B1 adds a favorite, Start opens the menu. "
                "In a game every button is the game's own, and Coin + Start takes you back to the menu.",
                panel={**{p: "-" for p in PANEL}, "up": "Move", "down": "Move", "left": "Move", "right": "Move",
                       "b4": "OK", "b5": "Back", "b1": "Favorite", "start": "Menu", "coin": "+Start: exit"}, value="B4 OK, B5 Back")]}
    if pid == "controls/wheel":
        from . import wheels
        cal = _settings().get("wheels") or {}
        name = next(iter(cal), "")
        pads = _pads()
        btn = (cal.get(name) or {}).get("buttons", {})
        rows = [row("h-dev", "header", name or (pads[0] if pads else "No Wheel Connected"))]
        if not pads and not name:
            rows.append(row("none", "info", "Connect Your Wheel", "Plug the wheel in, then open this page again"))
        rows += [row("wheel-cal", "calibrate", "Calibrate Steering And Pedals",
                     "Turn and press when asked; the bars show what moves. PC Arcade games read the wheel through it.",
                     steps=[list(st) for st in wheels.STEPS], seconds=8, value=wheels.summary(cal.get(name))),
                 row("wheel-buttons", "wizard", "Wheel Buttons", "Press each button when asked. No such button? Wait, it skips.",
                     steps=[[b, f"PRESS {t.upper()}"] for b, t in wheels.BUTTONS], seconds=SKIP_SECONDS,
                     value=f"{len(btn)} Set" if name else ""),
                 row("h-shift", "header", "Gear Shifter"),
                 row("shift", "wizard", "Set Up Shift Up And Down", "Paddles or a sequential shifter. Every game reads them as "
                     "the gamepad's shift buttons.", steps=[[b, f"PRESS {t.upper()}"] for b, t in wheels.SHIFT],
                     seconds=SKIP_SECONDS, value="Set Up" if {"r1", "l1"} & set(btn) else "Not Set Up"),
                 row("h-pattern", "info", "H-Pattern Gears", "Each game names its own gears, so they are set per game. "
                     "Not in this version yet.", value="Later")]
        return {"title": "Wheel & Pedals", "rows": rows}
    if pid == "controls/guns":
        fb = feedback.resolve({}, _settings())
        wal = (_settings().get("wal") or {})
        return {"title": "Light Guns", "rows": [
            row("guns.enabled", "switch", "Light Guns", "Use a light gun, or the mouse, to aim in gun games", value=fb["guns"]["enabled"]),
            row("guns.mouse", "switch", "The Mouse Aims Too", "Off when only real guns should aim",
                value=bool((wal.get("input") or {}).get("guns_mouse", True))),
            row("guns.crosshair", "switch", "Crosshair", "A dot where the gun points",
                value=str((wal.get("env") or {}).get("WAL_CROSSHAIR", "0")) == "1"),
            row("guns.recoil", "switch", "Recoil", "Recoil on guns that have it", value=fb["guns"]["recoil"]),
            row("guns.recoil_ms", "choice", "Recoil Strength", "How long each recoil kick lasts", value=str(fb["guns"]["recoil_ms"]),
                choices=[[str(v), f"{v} ms"] for v in STEPS["recoil_ms"]]),
            row("h-adv", "header", "Advanced"),
            row("guns-aim", "info", "Aiming", "A Sinden or similar gun is aimed with its own software; the game's "
                "test menu (Games > One Game's Settings) can fine-tune it.")]}
    if pid.startswith("controls/setup"):
        node = _settings().get("controls") or {}
        return {"title": "Set Up A Controller", "rows": [
            row(f"p{n}", "wizard", f"Player {n}", "Press each button when asked. No such button? Wait, it skips.",
                steps=[[p, f"PLAYER {n}: PRESS {LONG[p].upper()}"] for p in PANEL], seconds=SKIP_SECONDS,
                panel=_panel(node, f"p{n}"))
            for n in range(1, PLAYERS + 1) if rest in ("setup", f"setup/p{n}")]}
    if pid == "controls/emulators":
        return {"title": "Keys For One Emulator", "rows": [
            row(f"keys/emu:{e}", "page", emu.get("name") or EMU_NAMES.get(e, e), "") for e, emu in launcher.load_data("emulators.yaml").items()]}
    if pid == "controls/games":
        paths = sorted((launcher.data_home() / "profiles").glob("*.yaml"))
        return {"title": "Keys For One Game", "rows": [
            row(f"keys/game:{p.stem}", "page", _profile_name(p), "") for p in paths]
            or [row("none", "info", "No Games Yet", "Add your games with Games > Add A Game Folder first")]}
    if head == "keys":
        layer, _, player = rest.partition("/")
        if not player:
            node = _layer(layer)[0]
            return {"title": _layer_title(layer), "rows": [
                row(f"keys/{layer}/p{n}", "page", f"Player {n}", PLAYER_HELP[n > 2], panel=_panel(node, f"p{n}"))
                for n in range(1, PLAYERS + 1)]}
        panel = _panel(_layer(layer)[0], player)
        return {"title": f"Player {player[1:]}", "panel": panel, "rows": [
            row(p, "key", LONG[p], "Press A, then the new key. A key used elsewhere swaps places." +
                ("" if player in DEFAULT_KEYS else " " + PLAYER_HELP[True]),
                value=panel[p], seconds=SKIP_SECONDS) for p in PANEL]}
    if pid == "controls/players":
        devices = _settings().get("wal", {}).get("input", {}).get("devices", {})
        names = sorted(set(_pads()) | set(devices))
        choices = [["0", "In connection order"]] + [[str(n), f"Player {n}"] for n in range(1, 5)]
        return {"title": "Players 1 To 4", "rows": [
            row(n, "choice", n, "Which player this controller is, in every game",
                value=str(devices.get(n, {}).get("player", 0)), choices=choices) for n in names]
            or [row("none", "info", "No Controllers", "Connect a wheel, gun or pad first")]}
    if head == "feedback":
        fb = feedback.resolve({}, _settings())
        rows = []
        for g, k, name, desc in FEEDBACK_ROWS:
            if (g == "outputs") != (rest == "lights"):
                continue
            v = fb[g][k]
            if k in STEPS:
                unit = " ms" if k == "recoil_ms" else "%"
                st = STEPS[k] if v in STEPS[k] else [v, *STEPS[k]]
                rows.append(row(f"{g}.{k}", "choice", name, desc.format(**fb[g]), value=str(v),
                                choices=[[str(s), f"{s}{unit}"] for s in st]))
            else:
                rows.append(row(f"{g}.{k}", "switch", name, desc.format(**fb[g]), value=bool(v)))
        return {"title": "Cabinet Lights" if rest else "Vibration And Force", "rows": rows}
    if pid == "library":
        from . import library
        n = len(library.settings()["folders"])
        from . import checkup
        last = checkup.load()
        look = sum(bool(last[k]) for k in checkup.KINDS) if last else 0
        done = launcher.data_home() / "last-refresh.txt"
        return {"title": "Games", "tiles": [
            {"page": "library/folders", "icon": "folder", "color": "3B82F6", "value": str(n), "label": "Game Folder" + "s" * (n != 1)},
            {"page": "library/logos", "icon": "image", "color": "12A5B5", "value": "covers", "label": "Games Without A Cover"},  # the menu counts
            {"page": "library/checkup", "icon": "content_copy", "color": "8B4BC8", "value": str(len(last["twice"])) if last else "?",
             "label": "Games You Have Twice"}], "rows": [
            row("h-lib", "header", "Library"),
            row("library/browse", "page", "Add A Game Folder", "Your original game files are never changed"),
            row("library/folders", "page", "Your Game Folders", "Change a folder's system, or take it out of the library", value=str(n)),
            row("library/stores", "page", "Your Stores", "Steam, Epic, GOG and other PC games, and PC games you add yourself", icon="download"),
            row("library/defaults", "page", "Default Game Folders",
                "One folder per system that TeknoArcade reads by itself: put games straight in them, no setup"),
            row("refresh", "action", "Refresh Games And Art", "Find new games and download box art, screenshots and title screens",
                busy="Finding games and art... This can take a few minutes the first time.",
                value=checkup._when(done.read_text(), datetime.datetime.now()) if done.exists() else ""),
            row("h-tidy", "header", "Tidy Up"),
            row("library/logos", "page", "Logos And Descriptions", "Download each game's logo and description from ScreenScraper"),
            row("library/checkup", "page", "Library Check-Up", "Copies of the same game, damaged or missing files, and games "
                "without a cover. It only looks: nothing is deleted from your disk.", icon="fact_check",
                value="Not Checked Yet" if not last else f"{look} To Look At" if look else "All Good"),
            row("h-each", "header", "Each Game"),
            row("games", "page", "One Game's Settings", "One game's own options, test menu, and its own controls. "
                "Anything set there is just for that game.", value="Choose A Game")]}
    if pid.startswith("library/stores"):
        from . import library, stores
        return stores.page(library.settings()["roms"], rest.partition("/")[2])
    if pid.startswith("library/checkup"):
        from . import checkup
        return checkup.page(MENU, rest.partition("/")[2])
    if pid == "library/logos":
        time = "It runs while this screen is open; a big library takes hours, and stopping keeps what is done."
        return {"title": "Logos And Descriptions", "rows": [
            row("logos", "action", "Only Missing", "Just the games that have no logo or no description yet. " + time,
                confirm="Download the missing logos and descriptions from ScreenScraper?"),
            row("logos-all", "action", "All Games", "Every game again, replacing the logos and descriptions you have. " + time,
                confirm="Download every game's logo and description again from ScreenScraper?")]}
    if pid == "library/folders":
        from . import library
        lib = library.settings()
        rows = []
        for f in lib["folders"]:  # no scan here: a folder's games are counted on its own page
            sid = lib["systems"].get(f)
            rows.append(row(f"library/folder/{f}", "page", Path(f).name or f, f"{f}\n"
                            "Select it to change its system or remove it from the library.",
                            value=_short_name(sid), heading=_system_name(sid, games=False), **_logo(sid)))
        return {"title": "Your Game Folders", "rows": rows or [
            row("none", "info", "No Folders Yet", "Add one with Games > Add A Game Folder")]}
    if pid == "library/defaults":
        from . import library
        roms, systems, emus = library.settings()["roms"], launcher.load_data("systems.yaml"), launcher.load_data("emulators.yaml")
        rows = []
        for sid in _system_order(systems):
            folder = roms / sid
            n = sum(1 for p in folder.iterdir() if not p.name.startswith(".")) if folder.is_dir() else 0
            emu = systems[sid].get("emulator", "")
            if not n and sid != "windows-arcade" and not _has_emulator(emu, emus):
                continue  # 100+ systems: show the ones this PC can play
            rows.append(row(f"default:{sid}", "info", systems[sid]["name"],
                            f"{folder}\nEmulator: {emus.get(emu, {}).get('name', emu)}. "
                            f"{'One folder per game. ' if sid == 'windows-arcade' else ''}{_games(n)} here now.",
                            value=str(folder.relative_to(roms.parent.parent)) if roms.parent.parent in folder.parents else str(folder),
                            heading=systems[sid]["name"], **_logo(sid)))
        return {"title": "Default Game Folders", "crumb": "Settings › Games", "rows": rows}
    if head == "library" and rest.startswith("folder/"):
        from . import library
        folder = rest[len("folder/"):]
        sid = library.settings()["systems"].get(folder)
        n = len(library.find_games(Path(folder), system=sid)) if Path(folder).is_dir() else 0
        return {"title": folder, "crumb": "Settings › Games", "rows": [
            row(f"library/system/{folder}", "page", "System", "Change the system this folder's games are for",
                value=_system_name(sid, games=False), heading=_system_name(sid, games=False), **_logo(sid)),
            row(f"remove:{folder}", "action", "Remove This Folder From The Library",
                f"The folder's {_games(n)} leave the menu.\nNothing is deleted: the folder and its games stay in {folder}. "
                "You can add it again any time.", icon="delete", heading="Remove From Library",
                confirm=f"Remove {folder} from the library? Its games leave the menu; no file is deleted.")]}
    if head == "library" and rest.startswith("system/"):
        from . import library
        folder = rest[len("system/"):]
        systems = launcher.load_data("systems.yaml")
        order = _system_order(systems)
        return {"title": "Which System?", "rows": [
            row(f"use:{sid}|{folder}", "action", systems[sid]["name"], _SYSTEM_HELP.get(sid, f"Its {systems[sid]['name']} games: "
                "only files this system can play count, the others in the folder are left out"),
                busy="Adding the folder: finding games and art... This can take a few minutes.",
                **({"confirm": f"{folder} is a whole drive or your whole user folder: every {systems[sid]['name']} game "
                               "anywhere in it would be added. Use it anyway?"} if library.broad(Path(folder)) else {}))
            for sid in order if sid in systems]}
    if head == "library" and rest.startswith("browse"):
        here = rest[len("browse/"):] if rest.startswith("browse/") else ""
        if not here:
            roots = [Path.home()] + ([Path(f"{d}:/") for d in "CDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{d}:/").exists()]
                                     if launcher.host_os() == "windows" else [Path("/")])
            return {"title": "Choose A Game Folder", "rows": [row(f"library/browse/{r}", "page", str(r)) for r in roots]}
        from . import library
        folder = Path(here)
        try:
            dirs = sorted((d for d in folder.iterdir() if d.is_dir() and not d.name.startswith(".")),
                          key=lambda d: d.name.lower())
        except OSError:
            dirs = []
        return {"title": folder.name or str(folder), "rows": [
            row(f"library/system/{folder}", "page", "Use This Folder", str(folder)),
            *[row(f"library/browse/{d}", "page", d.name) for d in dirs]]}
    if pid == "games":
        from . import game_settings, library
        games = game_settings.games(library.settings()["roms"])
        return {"title": "One Game's Settings", "rows": [row(f"games/{p.stem}", "page", n) for n, p, _ in games]
                or [row("none", "info", "No Games Yet", "Add a game folder with Games > Add A Game Folder first")]}
    if head == "games":
        name, _, profile, opts = _game(rest)
        rows = [row(f"keys/game:{rest}", "page", "Change Controls For This Game",
                    "Keys just for this game. Everything else uses Controllers."),
                addons_pages.game_row(rest, profile)]
        if _is_wal(profile):
            rows.append(row("test-menu", "action", "Open The Test Menu",
                            "The operator menu: coins, sound, calibration... F2 / R3 if it doesn't open",
                            busy="The game is running in its test menu..."))
        for i, o in enumerate(opts):
            v = o.get(profile)
            if o.kind == "bool":
                rows.append(row(f"o{i}", "switch", _caps(o.label), o.description, value=str(v) in ("1", "True", "true")))
            elif o.kind in ("choice", "number"):
                vals = [str(c) for c in o.choices] if o.kind == "choice" else \
                    [str(int(o.min + k * max(1, round((o.max - o.min) / 10)))) for k in range(11)
                     if o.min + k * max(1, round((o.max - o.min) / 10)) <= o.max]
                if str(v) not in vals:
                    vals.insert(0, str(v))
                rows.append(row(f"o{i}", "choice", _caps(o.label), o.description, value=str(v),
                                choices=[[c, _caps(o.show(c))] for c in vals]))
            else:
                rows.append(row(f"o{i}", "text", _caps(o.label), o.description, value="" if v is None else str(v)))
        if len(rows) == 2:
            rows.append(row("none", "info", "No Other Settings Of Its Own Here", "Its emulator's own menu has them (MAME: Tab, RetroArch: F1)"))
        return {"title": _game_title(name), "rows": rows}
    if head == "addons":
        return addons_pages.page(rest)
    if head == "howto":
        from . import howto
        name, _, profile = addons_pages._game(rest)
        return howto.page(_game_title(name), profile)
    if pid == "emulators":
        os_name = launcher.host_os()
        ready, need, optional = [], [], []
        for e, emu in launcher.load_data("emulators.yaml").items():
            state, how = _emulator_state(e, emu, os_name)
            if state.endswith(" Only"):
                continue  # can't run on this PC
            r = row(e, "info", emu.get("name") or EMU_NAMES.get(e, e), how, value=state, icon="videogame_asset")
            (ready if state == "Installed" else optional if emu.get("ship") == "user-download" else need).append(r)
        rows = [row("h-need", "header", "Need Setup"),
                row("install", "action", "Install The Missing Emulators", "From each project's official site",
                    confirm="Download and install the missing emulators?",
                    busy="Downloading the emulators... This can take a few minutes."), *need] if need else []
        return {"title": "Emulators", "rows": rows + [row("h-ready", "header", "Ready"), *ready] +
                ([row("h-opt", "header", "Optional: Tools You Get Yourself"), *optional] if optional else [])}
    if pid == "display/theme":
        return themes.page(MENU, "")
    if pid == "display":
        from . import display
        d = display.resolve(_settings())
        return {"title": "Display", "preview": True, "rows": [
            row("shape", "choice", "Picture Shape", "Fill The Screen doesn't work in RetroArch games yet", value=d["shape"], pictures=True,
                choices=[["keep", "Game's Own"], ["stretch", "Fill The Screen"], ["integer", "Whole Pixels"]]),
            row("h-look", "header", ""),
            row("smooth", "switch", "Smooth Pixels", "Off keeps the arcade's pixels crisp; on blurs them a little", value=d["pixels"] == "smooth"),
            row("scanlines", "switch", "CRT Scanlines", "An arcade monitor's look, in RetroArch and MAME games", value=d["scanlines"]),
            row("fps", "switch", "Show Frame Rate", "In RetroArch games", value=d["fps"])]}
    if pid == "menu":  # the menu adds its own: clock, screensaver
        return {"title": "Menu & Theme", "rows": [
            row("display/theme", "page", "Theme", "The menu's colors. A player can have their own: Players, then their name",
                value=themes.name(MENU, "") or "TeknoArcade"),
            row("menu/layout", "page", "Layout", "Covers, a list or one game at a time in the Library, and how large")]}
    if pid == "menu/layout":  # the menu's own rows
        return {"title": "Layout", "rows": []}
    if pid == "sound":
        from . import display
        d = display.resolve(_settings())
        return {"title": "Sound", "rows": [
            row("h-every", "header", "Games"),
            row("volume", "choice", "Game Volume", "The volume games start at, in RetroArch, MAME, Supermodel and PC Arcade games. A game can differ: Games > One Game's Settings",
                value=str(d["volume"]), choices=[[str(v), f"{v}%"] for v in (0, 25, 50, 60, 70, 80, 90, 100)])]}
    if pid == "system":
        return {"title": "Updates & Help", "rows": [
            _update_row(),
            row("lan", "page", "Linked Cabinets", "Several cabinets playing one game together"),
            row("troubleshooting", "page", "Troubleshooting", "What happened the last time a game started"),
            row("about", "info", "About", f"TeknoArcade, free and open source (GPL-3.0). Settings are kept in {settings_path()}.",
                value="Free And Open Source")]}
    if pid == "lan":
        return {"title": "Linked Cabinets", "rows": [
            row("allow-lan", "action", "Let The Emulators Through The Firewall",
                "For linked games on several PCs. Windows asks for permission once.",
                busy="Adding the firewall rules... Windows asks for permission.")]}
    if pid == "troubleshooting":
        log = launcher.log_path()
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()[-14:] if log.exists() else []
        return {"title": "Last Game Start", "rows": [row(f"l{i}", "info", line[:90]) for i, line in enumerate(lines)]
                or [row("none", "info", "No Game Has Been Started Yet")]}
    if pid == "update":
        return {"title": "Update", "rows": [_update_row()]}
    raise KeyError(pid)


FEEDBACK_ROWS = [("ffb", "enabled", "Force Feedback", "Wheels and guns that push back"),
                 ("ffb", "gain", "Force Feedback Strength", "Of the wheel's full force"),
                 ("outputs", "enabled", "Cabinet Outputs", "Lamps, recoil and drive board on TCP {port}, for MAMEHooker"),
                 ("ffb", "constant", "Steering Force", "Wheel push from the road and crashes, % of strength"),
                 ("ffb", "spring", "Centering Spring", "Pull back to the center, % of strength"),
                 ("ffb", "damper", "Damper", "Heavy steering, % of strength"),
                 ("ffb", "vibration", "Rumble", "Shaking (and pad rumble), % of strength"),
                 ("ffb", "invert", "Reverse Force Direction", "Turn on if the wheel pushes the wrong way"),
                 ]
STEPS = {"gain": [25, 50, 75, 100], "recoil_ms": [5, 10, 20, 40],
         **{e: [0, 50, 100, 150, 200] for e in feedback.EFFECTS}}


EMU_NAMES = {"retroarch": "RetroArch", "mame": "MAME", "flycast": "Flycast", "supermodel": "Supermodel",
             "pcsx2": "PCSX2", "pcsx2x6": "PCSX2 X6 (Taito Type X6)", "windowsarcadeloader": "Windows Arcade Loader",
             "xbased": "xbased (Chihiro)", "wangan-arcade-loader": "Wangan Arcade Loader", "dolphin": "Dolphin",
             "lindbergh-loader": "Lindbergh Loader", "segatools": "segatools", "micetools": "micetools",
             "rconfig": "RConfig", "jconfig": "JConfig", "gameloader-rh": "GameLoader All RH",
             "spice2x": "spice2x", "openparrot": "OpenParrot", "es-de": "ES-DE (the menu)", "cemu": "Cemu",
             "azahar": "Azahar", "rpcs3": "RPCS3", "vita3k": "Vita3K", "xemu": "xemu"}


def _emulator_state(e: str, emu: dict, os_name: str) -> tuple[str, str]:
    """(the short state, beside the name; what to do, shown when the row is highlighted)."""
    exes = emu.get("exe") or {}
    exe = exes.get("windows" if emu.get("windows_only") else os_name)
    where = emu.get("homepage") or "its author's own page"
    if not exe:
        other = "Linux" if "linux" in exes else "Windows"
        return f"{other} Only", f"This one runs on {other} only, so there is nothing to install on this PC."
    folder = launcher.data_home() / "emulators" / e
    try:
        found = launcher.find_exe(e, emu, os_name)
        return "Installed", f"TeknoArcade uses {found}."
    except launcher.LaunchError:
        pass
    place = (f"Put {exe} (with the files that came with it) in this folder:\n{folder}\n"
             f"Or keep it where it is and name its folder in settings.yaml: emulator_dirs: {{{e}: <its folder>}}.")
    if (emu.get("download") or {}).get(os_name):
        return "Not Installed", ("\"Install The Missing Emulators\" at the top downloads it from its official site.\n"
                                 "To install it by hand instead: " + place)
    if emu.get("ship") == "user-download":
        return "Closed Tool", (f"Download it yourself from {where}: its author doesn't let "
                                               f"others hand it out, so TeknoArcade can't fetch it.\n" + place)
    return "No Download Yet", f"Get it from {where}.\n" + place


PLAYER_HELP = {False: "Its own keyboard keys (and a pad).",
               True: "Players 3 and 4 play on pads, so they have no keys until you give them some."}


def _panel(node: dict, player: str) -> dict:
    """This player's keys on the drawn panel; "-" where it has none."""
    keys = {**DEFAULT_KEYS.get(player, {}), **((node.get("keyboard") or {}).get(player) or {})}
    return {p: key_name(keys[p]) if keys.get(p) else "-" for p in PANEL}


def _layer_title(layer: str) -> str:
    kind, _, name = layer.partition(":")
    if kind == "game":
        return _game_title(_profile_name(launcher.data_home() / "profiles" / f"{name}.yaml"))
    return "All Emulators" if kind == "all" else \
        launcher.load_data("emulators.yaml").get(name, {}).get("name") or EMU_NAMES.get(name, name)


def _profile_name(path: Path) -> str:
    try:
        return launcher.load_profile(path)["name"]
    except (launcher.LaunchError, OSError, ValueError, KeyError):  # a damaged profile: its file's name
        return path.stem.replace("-", " ").title()


def _game_title(name: str) -> str:
    """The name without its (USA) [!] tags, as the menu shows it."""
    return re.sub(r"\s*(\([^()]*\)|\[[^\[\]]*\])", "", name).strip() or name


def _layer(layer: str, settings: dict | None = None):
    """(the controls dict to change, a function that saves it)."""
    kind, _, name = layer.partition(":")
    if kind == "game":
        import yaml
        path = launcher.data_home() / "profiles" / f"{name}.yaml"
        profile = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(profile.get("controls"), dict):
            profile["controls"] = {}  # was "native": editing keys turns the layout on for it
        return profile["controls"], lambda: save_yaml(path, profile)
    settings = settings if settings is not None else _settings()
    node = settings.setdefault("controls", {}) if kind == "all" else \
        settings.setdefault("emulator_controls", {}).setdefault(name, {})
    return node, lambda: _save(settings)


def _until(rows: list[dict], rid: str) -> list[dict]:
    return rows[:next((i for i, r in enumerate(rows) if r["id"] == rid), 0)]


def _player_cards(settings: dict) -> list[dict]:
    """What each of players 1 to 4 plays with: the pads given to a player, the others in connection order, the panel."""
    given = ((settings.get("wal") or {}).get("input") or {}).get("devices") or {}
    pads, seats = _pads(), {}
    for name in pads:
        if (n := (given.get(name) or {}).get("player")) and n not in seats:
            seats[n] = name
    for name in [p for p in pads if p not in seats.values()]:
        if (n := next((n for n in range(1, PLAYERS + 1) if n not in seats), None)):
            seats[n] = name
    cards = []
    for n in range(1, PLAYERS + 1):
        panel = f"p{n}" in DEFAULT_KEYS
        name = seats.get(n) or ("Arcade Panel" if panel else "Empty")
        wheel = name in (settings.get("wheels") or {})
        cards.append({"title": f"Player {n}", "name": name, "used": name != "Empty", "state": "Ready" if name != "Empty" else "Connect One",
                      "icon": ("steering" if wheel else "sports_esports") if n in seats else "videogame_asset" if panel else "add_circle"})
    return cards


def _pads() -> list[str]:
    try:
        import os
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame
        pygame.joystick.init()
        return [pygame.joystick.Joystick(i).get_name() for i in range(pygame.joystick.get_count())]
    except Exception:  # no pygame (the ui extra) or no joystick support
        return []


def _game(stem: str):
    from . import game_settings, library
    for name, path, profile in game_settings.games(library.settings()["roms"]):
        if path.stem == stem:
            return name, path, profile, game_settings.options_for(profile)
    raise KeyError(stem)


def _by_rom(pid: str) -> str:
    """rom/<file>, romkeys/<file>, romaddons/<file> and romhowto/<file>, a game's pages opened from the menu's
    Details: its games/, keys/game:, addons/game/ or howto/ page. Any other page id as it is."""
    head, _, rom = pid.partition("/")
    if head not in ("rom", "romkeys", "romaddons", "romhowto"):
        return pid
    from . import game_settings, library
    real = Path(rom).resolve()
    for _, path, profile in game_settings.games(library.settings()["roms"]):
        if profile.get("rom") and Path(profile["rom"]).resolve() == real:
            if head == "romkeys" and not path.exists():
                game_settings.save(path, profile)  # its keys are kept in its profile
            return {"rom": "games/", "romkeys": "keys/game:", "romaddons": "addons/game/", "romhowto": "howto/"}[head] + path.stem
    raise KeyError(rom)


def _is_wal(profile: dict) -> bool:
    system = launcher.load_data("systems.yaml").get(profile["system"], {})
    return profile.get("emulator", system.get("emulator")) == "windowsarcadeloader"


def our_key(sdl_name: str) -> str:
    name = sdl_name.lower()
    return SDL_KEYS.get(name, name)


# --- changes -----------------------------------------------------------------------------------
def apply(pid: str, changes: dict) -> None:
    """A page's switches, choices and texts, as they were when it closed."""
    head, _, rest = pid.partition("/")
    if head == "feedback":
        settings = _settings()
        fb = settings.setdefault("feedback", {})
        for rid, value in changes.items():
            g, k = rid.split(".")
            fb.setdefault(g, {})[k] = int(value) if k in STEPS else bool(value)
        _save(settings)
    elif pid in ("display", "sound"):
        settings = _settings()
        node = settings.setdefault(pid, {})
        for rid, value in changes.items():
            if rid == "smooth":
                rid, value = "pixels", "smooth" if value else "sharp"
            node[rid] = int(value) if rid == "volume" else (bool(value) if isinstance(value, bool) else value)
        _save(settings)
    elif pid == "controls/guns":
        settings = _settings()
        fb = settings.setdefault("feedback", {})
        wal = settings.setdefault("wal", {})
        for rid, value in changes.items():
            if rid == "guns.mouse":
                wal.setdefault("input", {})["guns_mouse"] = bool(value)
            elif rid == "guns.crosshair":
                wal.setdefault("env", {})["WAL_CROSSHAIR"] = "1" if value else "0"
            else:
                g, k = rid.split(".")
                fb.setdefault(g, {})[k] = int(value) if k in STEPS else bool(value)
        _save(settings)
    elif pid == "controls/players":
        settings = _settings()
        devices = settings.setdefault("wal", {}).setdefault("input", {}).setdefault("devices", {})
        for name, player in changes.items():
            if int(player):
                devices[name] = {**devices.get(name, {}), "player": int(player)}
            else:
                devices.pop(name, None)
        _save(settings)
    elif pid.startswith("library/stores"):
        from . import stores
        stores.apply(rest.partition("/")[2], changes)
    elif head == "addons":
        addons_pages.apply(rest, changes)
    elif head == "players":
        players.apply(MENU, rest, changes)
    elif head == "cheevos":
        achievements.apply(rest, changes)
    elif pid == "backup":
        backup.apply(changes)
    elif head == "games":
        from . import game_settings
        _, path, profile, opts = _game(rest)
        for rid, value in changes.items():
            o = opts[int(rid[1:])]
            if o.kind == "bool":
                value = ("1" if value else "0") if isinstance(o.default, str) else bool(value)
            elif o.kind == "number" and not isinstance(o.default, str):
                value = int(float(value))
            elif o.kind == "choice":
                value = next((c for c in o.choices if str(c) == str(value)), value)
            o.set(profile, value)
        game_settings.save(path, profile)
    else:
        raise KeyError(pid)


def do(pid: str, rid: str, value=None) -> dict:
    head, _, rest = pid.partition("/")
    if pid.startswith("library/match/"):
        from . import match
        return match.do(MENU, pid.removeprefix("library/match/"), rid, str(value or ""))
    if head == "romdiscs":
        discs.start(rest, int(value))
        return {"message": []}
    if head == "addons":
        return addons_pages.do(rest, rid, value)
    if head == "players":
        return players.do(MENU, rest, rid)
    if head == "backup":
        return backup.do(MENU, rest, rid)
    if pid.startswith("library/stores"):
        from . import library, stores
        return stores.do(library.settings()["roms"], rest.partition("/")[2], rid)
    if head == "cheevos":
        return achievements.do(rest, rid)
    if pid == "display/theme":
        return themes.do(MENU, "", rid)
    if head == "keys":
        layer, _, player = rest.partition("/")
        node, save = _layer(layer)
        key = our_key(value)
        if not set_key(node, player, rid, key):
            return {"message": ["Esc can't be used: it leaves the game."]}
        save()
        return {}
    if pid.startswith("controls/setup"):
        settings = _settings()
        draft = copy.deepcopy(settings.get("controls") or {})
        got = 0
        for panel, inp in (value or {}).items():
            if isinstance(inp, str):
                got += set_key(draft, rid, panel, our_key(inp))
            elif isinstance(inp, dict):
                pad = draft.setdefault("pads", {}).setdefault(inp["guid"], {"name": inp.get("name", ""), "map": {}})
                pad["map"][panel] = inp["raw"]
                got += 1
        settings["controls"] = draft
        _save(settings)
        return {"message": [f"Player {rid[1:]}: {got} of {len(PANEL)} inputs set and saved."]}
    if rid in ("wheel-cal", "wheel-buttons", "shift"):
        from . import wheels
        settings = _settings()
        cal = settings.setdefault("wheels", {})
        if rid == "wheel-cal":
            name, got = wheels.calibration(value or {})
            if not name or not got:
                return {"message": ["Nothing moved, so nothing was saved. Is the wheel connected?"]}
            cal[name] = {**{k: v for k, v in (cal.get(name) or {}).items() if k == "buttons"}, **got}
            done = f"{name}: {wheels.summary(cal[name])} saved."
        else:
            got = {b: inp for b, inp in (value or {}).items() if isinstance(inp, dict)}
            if not got:
                return {"message": ["No wheel button was pressed, so nothing was saved."]}
            name = next(iter(got.values())).get("name", "")
            buttons = cal.setdefault(name, {}).setdefault("buttons", {})
            buttons.update({b: wheels.source(inp["raw"]) for b, inp in got.items()})
            done = f"{name}: {len(got)} buttons saved."
        _save(settings)
        return {"message": [done, "PC Arcade games get it when they start."]}
    if rid == "reset":
        settings = _settings()
        settings.pop("controls", None)
        settings.pop("emulator_controls", None)
        _save(settings)
        return {"message": ["Controls are back to the standard arcade keys."]}
    if pid.startswith("library/checkup"):
        from . import checkup
        return checkup.do(MENU, rest.partition("/")[2], rid)
    if rid.startswith("remove:"):
        from . import library
        n = library.remove_folder(rid[7:])
        return {"message": [f"Taken out of the library ({_games(n)} left the menu). Restart TeknoArcade to see it."]}
    if rid == "refresh" or rid.startswith("use:"):
        from . import esde, library
        from .__main__ import profile_names, sync_library
        only = None
        if rid.startswith("use:"):
            sid, _, folder = rid[4:].partition("|")
            if str(Path(folder).resolve()) in library.settings()["folders"]:
                library.remove_folder(str(Path(folder).resolve()))  # a new system: its old system's links go first
            library.add_folder(folder, sid)
            only = str(Path(folder).resolve())  # the new folder only: the others were scanned when added
        try:
            exe = launcher.find_exe("es-de", launcher.load_data("emulators.yaml")["es-de"], launcher.host_os())
        except launcher.LaunchError:
            exe = None
        sync_library(esde.default_path(exe), None, profile_names(launcher.data_home() / "profiles"), art=True, only=only)
        (launcher.data_home() / "last-refresh.txt").write_text(datetime.datetime.now().isoformat(timespec="minutes"))
        reply = {"message": ["Library updated. Restart TeknoArcade to see new games in the menu."]}
        return {**reply, "back": "library/"} if rid.startswith("use:") else reply
    if rid in ("logos", "logos-all"):  # the menu does these itself
        return {"message": ["This needs a newer TeknoArcade menu."]}
    if rid == "test-menu":
        _, _, profile, _ = _game(rest)
        try:
            launcher.run(launcher.prepare(profile, test_menu=True))
        except launcher.LaunchError as e:
            return {"message": ["The game can't start.", str(e)]}
        return {}
    if rid == "install":
        from .installer import setup
        problems = setup(log=lambda m: None)
        return {"message": ["All installed."] if not problems else [p[:110] for p in problems[:12]]}
    if rid == "allow-lan":
        from .installer import allow_lan
        try:
            done = allow_lan(log=lambda m: None)
            return {"message": [f"Allowed: {', '.join(done)}" if done else "Nothing to do here.",
                                "The rules are named TeknoArcade ..."]}
        except Exception as e:  # declined the prompt, or no PowerShell
            return {"message": ["The firewall rules weren't added.", str(e)[:110]]}
    if rid == "update":
        from .installer import update_self
        repo = Path(__file__).resolve().parent.parent
        try:
            if not (repo / ".git").exists():
                raise OSError("not a checkout")
            changed = update_self(repo)
        except (OSError, subprocess.SubprocessError):
            return {"message": ["Couldn't update. Check the internet connection, then try again."]}
        return {"message": ["Updated. Restart TeknoArcade to use it." if changed else "TeknoArcade is up to date."]}
    raise KeyError(f"{pid} {rid}")


def run(rid: str) -> int:
    """An outside window, which the menu waits for like a game."""
    if rid == "outputs":
        from . import outputs
        return outputs.view(outputs.Hub(port=int(feedback.resolve({}, _settings())["outputs"]["port"])).start())
    if rid == "wal-setup":
        exe = launcher.find_exe("windowsarcadeloader", launcher.load_data("emulators.yaml")["windowsarcadeloader"],
                                launcher.host_os())
        return subprocess.call([str(exe), "gui", "--root", str(exe.parent)], cwd=exe.parent, env={**os.environ, **launcher.curl_env()})
    raise KeyError(rid)


_SYSTEM_HELP = {"windows-arcade": "Each folder inside it, or the folder itself, is one game. TeknoArcade reads the game's "
                                   "program only to pick its fixes. Nothing else in the folder is treated as a game."}


def _system_name(sid: str | None, games: bool = True) -> str:
    if not sid:
        return "Systems Found By File Type" if not games else "Systems found by file type (added before you picked systems)"
    name = launcher.load_data("systems.yaml").get(sid, {}).get("name", sid)
    return f"{name} games" if games else name


def _games(n: int) -> str:
    return f"{n} game" if n == 1 else f"{n} games"


def _short_name(sid: str | None) -> str:
    """A system's name short enough for the end of a row: PC Arcade, NES."""
    if not sid:
        return "Any System"
    name = launcher.load_data("systems.yaml").get(sid, {}).get("name", sid)
    return name if len(name) <= 16 else sid.upper()


def _system_order(systems: dict) -> list[str]:
    first = ["windows-arcade", "nes", "snes", "megadrive", "mame", "triforce"]  # the mockup's order, then the rest by name
    return [k for k in first if k in systems] + sorted((k for k in systems if k not in first), key=lambda k: systems[k]["name"].lower())


def _has_emulator(emu: str, emus: dict) -> bool:
    try:
        return bool(emu) and emu in emus and bool(launcher.find_exe(emu, emus[emu], launcher.host_os()))
    except launcher.LaunchError:
        return False


def _logo(sid: str | None) -> dict:
    """The side tile's picture: the system's logo from the menu's theme, as its home screen shows it."""
    if not sid:
        return {}
    from . import esde
    try:
        exe = launcher.find_exe("es-de", launcher.load_data("emulators.yaml")["es-de"], launcher.host_os())
    except (launcher.LaunchError, KeyError):
        return {}
    theme = launcher.load_data("systems.yaml").get(sid, {}).get("theme", sid)
    logo = esde.default_path(exe).parent.parent / "themes" / "elementerial-es-de" / "_inc" / "systems" / "logos" / f"{theme}.webp"
    return {"image": str(logo)} if logo.is_file() else {}


ICONS = {"players": "people", "backup": "save", "cheevos": "star", "discord": "groups", "addons": "download", "controls": "sports_esports", "feedback": "bolt", "library": "photo_library", "games": "tune",
         "display": "tv", "sound": "volume_up", "system": "settings", "about": "about", "library/folders": "folder",
         "library/defaults": "folder", "controls/wheel": "steering",
         "controls/guns": "my_location", "wheel-cal": "steering", "wheel-buttons": "radio_button_checked",
         "shift": "shifter", "h-pattern": "shifter", "shape": "tv", "smooth": "tv", "scanlines": "tv", "fps": "speed",
         "volume": "volume_up", "guns.mouse": "my_location", "guns.crosshair": "my_location", "guns-aim": "info",
         "emulators": "download", "lan": "lan", "troubleshooting": "bug_report", "update": "system_update",
         "controls/setup": "sports_esports", "controls/emulators": "keyboard", "controls/games": "keyboard",
         "controls/players": "groups", "wal-setup": "settings_input_component", "reset": "restart_alt",
         "up": "north", "down": "south", "left": "west", "right": "east", "start": "label", "coin": "label",
         "ffb.enabled": "bolt", "ffb.gain": "speed", "outputs.enabled": "lightbulb", "ffb.constant": "swap_horiz",
         "ffb.spring": "adjust", "ffb.damper": "water_drop", "ffb.vibration": "vibration", "ffb.invert": "sync_alt",
         "guns.enabled": "my_location", "guns.recoil": "my_location", "guns.recoil_ms": "timer",
         "outputs": "sensors", "library/browse": "create_new_folder", "refresh": "refresh", "library/logos": "photo_library", "logos": "download", "logos-all": "refresh", "install": "download",
         "allow-lan": "lan", "test-menu": "settings", "buttons": "videogame_asset"}


def icon(r: dict) -> str:
    rid = r["id"]
    if rid in ICONS:
        return ICONS[rid]
    for prefix, name in (("keys/", "keyboard"), ("library/browse/", "folder"), ("use:", "sports_esports"), ("library/system/", "sports_esports"), ("library/folder/", "folder"),
                         ("default:", "folder"), ("remove:", "delete"),
                         ("games/", "videogame_asset"), ("addons/", "download")):
        if rid.startswith(prefix):
            return name
    if rid[:1] == "b" and rid[1:].isdigit():
        return "radio_button_checked"
    return {"wizard": "sports_esports", "info": "info", "switch": "tune", "choice": "tune", "text": "label",
            "action": "settings", "run": "settings", "page": "settings"}.get(r["type"], "settings")


def crumb(pid: str) -> str:
    """Where a page is, as the path above its title."""
    if pid == "":
        return ""
    head, _, rest = pid.partition("/")
    if head == "keys":
        layer, _, player = rest.partition("/")
        path = (["Settings", "Games", "One Game's Settings"] if layer.startswith("game:") else
                ["Settings", "Controllers"]) + ([_layer_title(layer)] if player else [])
    elif pid in NAMES:
        path = ["Settings"]
    elif head == "controls" and rest:
        path = ["Settings", "Controllers"]
    elif head == "feedback":
        path = ["Settings", "Controllers"]
    elif head == "games":
        path = ["Settings", "Games"] + (["One Game's Settings"] if rest else [])
    elif head == "addons":
        path = ["Settings", "Addons" if rest.startswith(("source", "store")) else "Patches"]
    elif head == "players" and "/" in rest:
        path = ["Settings", "Players", players._find(players.load(MENU), rest.partition("/")[0])["name"]]
    elif pid.startswith("library/checkup/"):
        path = ["Settings", "Games", "Library Check-Up"] + (["Same Game Twice"] if rest.count("/") == 2 else [])
    elif pid == "display/theme":
        path = ["Settings", "Menu & Theme"]
    elif pid in ("lan", "troubleshooting", "update"):
        path = ["Settings", "Updates & Help"]
    else:
        path = ["Settings"] + ([NAMES[head]] if rest and head in NAMES else [])
    return "  \u203a  ".join(path)


def finish(pid: str, reply: dict) -> dict:
    reply["crumb"] = crumb(pid)
    if pid in NAMES:
        reply.setdefault("about", next((h for i, _, h, *_ in SECTIONS if i == pid), "Who plays: names, pictures, own favorites and saves"))
    for r in reply["rows"]:
        r.setdefault("icon", icon(r))
    return reply


def handle(request: dict) -> dict:
    pid = request.get("page", "")
    try:
        pid = _by_rom(pid)
        if "do" in request:
            return do(pid, request["do"], request.get("value"))
        if request.get("set"):
            apply(pid, request["set"])
        return finish(pid, page(pid))
    except (KeyError, ValueError, zipfile.BadZipFile, launcher.LaunchError, OSError) as e:
        return {"title": "Settings", "message": [f"Something went wrong: {e}"], "rows": []}


def main(argv: list[str]) -> int:
    if argv[:1] == ["run"]:
        try:
            return run(argv[1])
        except launcher.LaunchError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    global MENU
    MENU = Path(argv[0]).resolve().parent
    request = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    Path(argv[1]).write_text(json.dumps(handle(request)), encoding="utf-8")
    return 0
