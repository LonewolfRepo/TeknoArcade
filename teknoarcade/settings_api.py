"""TeknoArcade's Settings pages as data, for the menu (our ES-DE build) to draw as its own lists.

    python -m teknoarcade settings-api <request.json> <reply.json>

Request: {"page": id}, plus "set": {row id: value} (the page's changes, when it closes) or
"do": row id with "value" (an action, a pressed key, a finished controller setup).
Reply for a page: {"title": ..., "rows": [{"id", "type", "label", "help", ...}]}.
Reply for "do": {"message": [lines]} (shown in a box); "back": a page id prefix closes those pages.
Row types: page (opens its id), switch (value true/false), choice (value, choices [[value, label]]),
text, number, action (optional confirm, busy text), key (one key), wizard (steps [[id, prompt]]: press
each in turn, keys or pads), info (shown only), run (an outside window: windowsarcadeloader's tool, the
outputs viewer; the menu runs `settings-api run <id>` like a game).
Keys arrive as SDL names in lower case ("left ctrl"); pad inputs as {"guid", "name", "raw"} with raw
like pygame's (b3, h0.1, +a0)."""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

from . import controls, feedback, launcher
from .controls import DEFAULT_KEYS, LONG, PANEL, PLAYERS, key_name, save_yaml, set_key, settings_path

SKIP_SECONDS = 6
# SDL key names (lower case) that differ from ours
SDL_KEYS = {**controls.PYGAME_KEYS, "keypad enter": "kpenter", "keypad .": "kpdot",
            **{f"keypad {d}": f"kp{d}" for d in range(10)}}


def row(id, type, label, help="", **kw) -> dict:
    return {"id": id, "type": type, "label": label, "help": help, **kw}


def _settings() -> dict:
    return launcher.user_settings()


def _save(settings: dict) -> None:
    save_yaml(settings_path(), settings)


# --- pages -------------------------------------------------------------------------------------
ROOT = [("controls", "Controls", "Controllers, keys, wheels and guns, players"),
        ("feedback", "Force feedback & outputs", "Wheel force feedback, cabinet lamps and recoil, light guns"),
        ("library", "Game library", "Your game folders, with box art, screenshots and title screens"),
        ("games", "Game settings", "Free play, volume, screen, cheats, linked cabinets... for one game"),
        ("emulators", "Emulators", "Install the emulators that are missing, from their official sites"),
        ("lan", "Linked cabinets", "Let the emulators through the Windows firewall, for linked games"),
        ("troubleshooting", "Troubleshooting", "What happened the last time a game started"),
        ("update", "Update", "Get the newest TeknoArcade")]


def page(pid: str) -> dict:
    head, _, rest = pid.partition("/")
    if pid == "":
        rows = [row(i, "page", n, h) for i, n, h in ROOT]
        for r in rows:  # what is inside, shown beside the row (cheap pages only)
            if r["id"] in ("controls", "feedback"):
                r["items"] = [x["label"] for x in page(r["id"])["rows"]]
        return {"title": "Settings", "rows": rows}
    if pid == "controls":
        return {"title": "Controls", "rows": [
            row("buttons", "info", "How the buttons work",
                "In the menu: B4 (bottom-left) is OK, B5 is Back, B1 adds a favorite, Start opens the menu. "
                "In a game every button is the game's own, and Coin + Start takes you back to the menu.",
                panel={**{p: "-" for p in PANEL}, "up": "Move", "down": "Move", "left": "Move", "right": "Move",
                       "b4": "OK", "b5": "Back", "b1": "Favorite", "start": "Menu", "coin": "+Start: exit"}, value="B4 OK, B5 Back"),
            row("controls/setup", "page", "Set up a controller", "Arcade panel, Arcade1Up encoder or gamepad: press each button once"),
            row("keys/all", "page", "Keys for all emulators", "One layout for every game"),
            row("controls/emulators", "page", "Keys for one emulator", "Only that emulator's games"),
            row("controls/games", "page", "Keys for one game", "Just this game"),
            row("controls/players", "page", "Controllers per player", "Which wheel, gun or pad is player 1, 2, 3 or 4"),
            row("wal-setup", "run", "Wheel, shifter & gun setup", "Calibrate a wheel and pedals, map a shifter or a gun (PC arcade games)"),
            row("reset", "action", "Reset to defaults", "Back to the standard arcade keys",
                confirm="Reset every control setting to the standard arcade keys?")]}
    if pid == "controls/setup":
        node = _settings().get("controls") or {}
        return {"title": "Set up a controller", "rows": [
            row(f"p{n}", "wizard", f"Player {n}", "Press each button when asked. No such button? Wait, it skips.",
                steps=[[p, f"PLAYER {n}: PRESS {LONG[p].upper()}"] for p in PANEL], seconds=SKIP_SECONDS,
                panel=_panel(node, f"p{n}"))
            for n in range(1, PLAYERS + 1)]}
    if pid == "controls/emulators":
        return {"title": "Keys for one emulator", "rows": [
            row(f"keys/emu:{e}", "page", emu.get("name") or EMU_NAMES.get(e, e), "") for e, emu in launcher.load_data("emulators.yaml").items()]}
    if pid == "controls/games":
        paths = sorted((launcher.data_home() / "profiles").glob("*.yaml"))
        return {"title": "Keys for one game", "rows": [
            row(f"keys/game:{p.stem}", "page", p.stem.replace("-", " ").title(), "") for p in paths]
            or [row("none", "info", "No games yet", "Add your games under Game library first")]}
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
        return {"title": "Controllers per player", "rows": [
            row(n, "choice", n, "Which player this controller is, in every game",
                value=str(devices.get(n, {}).get("player", 0)), choices=choices) for n in names]
            or [row("none", "info", "No controllers", "Connect a wheel, gun or pad first")]}
    if pid == "feedback":
        fb = feedback.resolve({}, _settings())
        rows = []
        for g, k, name, desc in FEEDBACK_ROWS:
            v = fb[g][k]
            if k in STEPS:
                unit = " ms" if k == "recoil_ms" else "%"
                st = STEPS[k] if v in STEPS[k] else [v, *STEPS[k]]
                rows.append(row(f"{g}.{k}", "choice", name, desc.format(**fb[g]), value=str(v),
                                choices=[[str(s), f"{s}{unit}"] for s in st]))
            else:
                rows.append(row(f"{g}.{k}", "switch", name, desc.format(**fb[g]), value=bool(v)))
        rows.append(row("outputs", "run", "Watch outputs live", "Start a game, then see its lamps, recoil and force feedback here"))
        return {"title": "Force feedback & outputs", "rows": rows}
    if pid == "library":
        from . import library
        lib = library.settings()
        rows = [row("library/browse", "page", "Add a game folder", "Games are linked into the menu, never copied or changed"),
                row("library/defaults", "page", "Default game folders",
                    "One folder per system that TeknoArcade reads by itself: put games straight in them, no setup"),
                row("refresh", "action", "Refresh games and art", "Find new games and download box art, screenshots and title screens",
                    busy="Finding games and art... This can take a few minutes the first time.")]
        for f in lib["folders"]:
            sid = lib["systems"].get(f)
            n = len(library.find_games(Path(f), system=sid)) if Path(f).is_dir() else 0
            rows.append(row(f"library/folder/{f}", "page", f, f"{f}\n{_games(n)} in the menu from this folder.\n"
                            "Select it to change its system or remove it from the library.",
                            value=_short_name(sid), heading=_system_name(sid, games=False), **_logo(sid)))
        return {"title": "Game library", "rows": rows}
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
        return {"title": "Default game folders", "crumb": "Settings › Game library", "rows": rows}
    if head == "library" and rest.startswith("folder/"):
        from . import library
        folder = rest[len("folder/"):]
        sid = library.settings()["systems"].get(folder)
        n = len(library.find_games(Path(folder), system=sid)) if Path(folder).is_dir() else 0
        return {"title": folder, "crumb": "Settings › Game library", "rows": [
            row(f"library/system/{folder}", "page", "System", "Change the system this folder's games are for",
                value=_system_name(sid, games=False), heading=_system_name(sid, games=False), **_logo(sid)),
            row(f"remove:{folder}", "action", "Remove this folder from the library",
                f"The folder's {_games(n)} leave the menu.\nNothing is deleted: the folder and its games stay in {folder}. "
                "You can add it again any time.", icon="delete", heading="Remove from library",
                confirm=f"Remove {folder} from the library? Its games leave the menu; no file is deleted.")]}
    if head == "library" and rest.startswith("system/"):
        from . import library
        folder = rest[len("system/"):]
        systems = launcher.load_data("systems.yaml")
        order = _system_order(systems)
        return {"title": "Which system?", "rows": [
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
            return {"title": "Choose a game folder", "rows": [row(f"library/browse/{r}", "page", str(r)) for r in roots]}
        from . import library
        folder = Path(here)
        try:
            dirs = sorted((d for d in folder.iterdir() if d.is_dir() and not d.name.startswith(".")),
                          key=lambda d: d.name.lower())
        except OSError:
            dirs = []
        return {"title": folder.name or str(folder), "rows": [
            row(f"library/system/{folder}", "page", "Use this folder", str(folder)),
            *[row(f"library/browse/{d}", "page", d.name) for d in dirs]]}
    if pid == "games":
        from . import game_settings, library
        games = game_settings.games(library.settings()["roms"])
        return {"title": "Game settings", "rows": [row(f"games/{p.stem}", "page", n) for n, p, _ in games]
                or [row("none", "info", "No games yet", "Add a game folder under Game library first")]}
    if head == "games":
        name, _, profile, opts = _game(rest)
        rows = []
        if _is_wal(profile):
            rows.append(row("test-menu", "action", "Open the test menu",
                            "The operator menu: coins, sound, calibration... F2 / R3 if it doesn't open",
                            busy="The game is running in its test menu..."))
        for i, o in enumerate(opts):
            v = o.get(profile)
            if o.kind == "bool":
                rows.append(row(f"o{i}", "switch", o.label, o.description, value=str(v) in ("1", "True", "true")))
            elif o.kind in ("choice", "number"):
                vals = [str(c) for c in o.choices] if o.kind == "choice" else \
                    [str(int(o.min + k * max(1, round((o.max - o.min) / 10)))) for k in range(11)
                     if o.min + k * max(1, round((o.max - o.min) / 10)) <= o.max]
                if str(v) not in vals:
                    vals.insert(0, str(v))
                rows.append(row(f"o{i}", "choice", o.label, o.description, value=str(v),
                                choices=[[c, o.show(c)] for c in vals]))
            else:
                rows.append(row(f"o{i}", "text", o.label, o.description, value="" if v is None else str(v)))
        return {"title": name, "rows": rows or [row("none", "info", "No settings of its own here",
                                                     "Its emulator's own menu has them (MAME: Tab, RetroArch: F1)")]}
    if pid == "emulators":
        rows = [row("install", "action", "Install the missing emulators", "From each project's official site",
                    confirm="Download and install the missing emulators?",
                    busy="Downloading the emulators... This can take a few minutes.")]
        os_name = launcher.host_os()
        for e, emu in launcher.load_data("emulators.yaml").items():
            state, how = _emulator_state(e, emu, os_name)
            rows.append(row(e, "info", emu.get("name") or EMU_NAMES.get(e, e), how, value=state, icon="videogame_asset"))
        return {"title": "Emulators", "rows": rows}
    if pid == "lan":
        return {"title": "Linked cabinets", "rows": [
            row("allow-lan", "action", "Let the emulators through the firewall",
                "For linked games on several PCs. Windows asks for permission once.",
                busy="Adding the firewall rules... Windows asks for permission.")]}
    if pid == "troubleshooting":
        log = launcher.log_path()
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()[-14:] if log.exists() else []
        return {"title": "Last game start", "rows": [row(f"l{i}", "info", line[:90]) for i, line in enumerate(lines)]
                or [row("none", "info", "No game has been started yet")]}
    if pid == "update":
        from .installer import update_available
        repo = Path(__file__).resolve().parent.parent
        newer = (repo / ".git").exists() and update_available(repo)
        return {"title": "Update", "rows": [
            row("update", "action", "Update now" if newer else "TeknoArcade is up to date",
                "Restart TeknoArcade after updating" if newer else "Checked on GitHub just now",
                busy="Updating TeknoArcade...")]}
    raise KeyError(pid)


FEEDBACK_ROWS = [("ffb", "enabled", "Force feedback", "Wheels and guns that push back"),
                 ("ffb", "gain", "Force feedback strength", "Of the wheel's full force"),
                 ("outputs", "enabled", "Cabinet outputs", "Lamps, recoil and drive board on TCP {port}, for MAMEHooker"),
                 ("ffb", "constant", "Steering force", "Wheel push from the road and crashes, % of strength"),
                 ("ffb", "spring", "Centering spring", "Pull back to the center, % of strength"),
                 ("ffb", "damper", "Damper", "Heavy steering, % of strength"),
                 ("ffb", "vibration", "Rumble", "Shaking (and pad rumble), % of strength"),
                 ("ffb", "invert", "Reverse force direction", "Turn on if the wheel pushes the wrong way"),
                 ("guns", "enabled", "Light guns", "Use a light gun or the mouse as a gun"),
                 ("guns", "recoil", "Gun recoil", "Recoil on guns that have it"),
                 ("guns", "recoil_ms", "Recoil strength", "How long each recoil kick lasts")]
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
        return f"{other} only", f"This one runs on {other} only, so there is nothing to install on this PC."
    folder = launcher.data_home() / "emulators" / e
    try:
        found = launcher.find_exe(e, emu, os_name)
        return "Installed", f"TeknoArcade uses {found}."
    except launcher.LaunchError:
        pass
    place = (f"Put {exe} (with the files that came with it) in this folder:\n{folder}\n"
             f"Or keep it where it is and name its folder in settings.yaml: emulator_dirs: {{{e}: <its folder>}}.")
    if (emu.get("download") or {}).get(os_name):
        return "Not installed", ("\"Install the missing emulators\" at the top downloads it from its official site.\n"
                                 "To install it by hand instead: " + place)
    if emu.get("ship") == "user-download":
        return "Closed tool", (f"Download it yourself from {where}: its author doesn't let "
                                               f"others hand it out, so TeknoArcade can't fetch it.\n" + place)
    return "No download yet", f"Get it from {where}.\n" + place


PLAYER_HELP = {False: "Its own keyboard keys (and a pad).",
               True: "Players 3 and 4 play on pads, so they have no keys until you give them some."}


def _panel(node: dict, player: str) -> dict:
    """This player's keys on the drawn panel; "-" where it has none."""
    keys = {**DEFAULT_KEYS.get(player, {}), **((node.get("keyboard") or {}).get(player) or {})}
    return {p: key_name(keys[p]) if keys.get(p) else "-" for p in PANEL}


def _layer_title(layer: str) -> str:
    kind, _, name = layer.partition(":")
    return {"all": "All emulators", "emu": name, "game": name.replace("-", " ").title()}[kind]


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
    if pid == "feedback":
        settings = _settings()
        fb = settings.setdefault("feedback", {})
        for rid, value in changes.items():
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
    if head == "keys":
        layer, _, player = rest.partition("/")
        node, save = _layer(layer)
        key = our_key(value)
        if not set_key(node, player, rid, key):
            return {"message": ["Esc can't be used: it leaves the game."]}
        save()
        return {}
    if pid == "controls/setup":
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
    if rid == "reset":
        settings = _settings()
        settings.pop("controls", None)
        settings.pop("emulator_controls", None)
        _save(settings)
        return {"message": ["Controls are back to the standard arcade keys."]}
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
        reply = {"message": ["Library updated. Restart TeknoArcade to see new games in the menu."]}
        return {**reply, "back": "library/"} if rid.startswith("use:") else reply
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
        repo = Path(__file__).resolve().parent.parent
        ok = (repo / ".git").exists() and subprocess.call(["git", "-C", str(repo), "pull", "--ff-only"],
                                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        return {"message": ["Updated. Restart TeknoArcade to use it." if ok else
                            "Couldn't update. Run: python -m teknoarcade update"]}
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
        return "Systems found by file type" if not games else "Systems found by file type (added before you picked systems)"
    name = launcher.load_data("systems.yaml").get(sid, {}).get("name", sid)
    return f"{name} games" if games else name


def _games(n: int) -> str:
    return f"{n} game" if n == 1 else f"{n} games"


def _short_name(sid: str | None) -> str:
    """A system's name short enough for the end of a row: PC Arcade, NES."""
    if not sid:
        return "Any system"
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


ICONS = {"controls": "sports_esports", "feedback": "bolt", "library": "photo_library", "games": "tune",
         "emulators": "download", "lan": "lan", "troubleshooting": "bug_report", "update": "system_update",
         "controls/setup": "sports_esports", "controls/emulators": "keyboard", "controls/games": "keyboard",
         "controls/players": "groups", "wal-setup": "settings_input_component", "reset": "restart_alt",
         "up": "north", "down": "south", "left": "west", "right": "east", "start": "label", "coin": "label",
         "ffb.enabled": "bolt", "ffb.gain": "speed", "outputs.enabled": "lightbulb", "ffb.constant": "swap_horiz",
         "ffb.spring": "adjust", "ffb.damper": "water_drop", "ffb.vibration": "vibration", "ffb.invert": "sync_alt",
         "guns.enabled": "my_location", "guns.recoil": "my_location", "guns.recoil_ms": "timer",
         "outputs": "sensors", "library/browse": "create_new_folder", "refresh": "refresh", "install": "download",
         "allow-lan": "lan", "test-menu": "settings", "buttons": "videogame_asset"}


def icon(r: dict) -> str:
    rid = r["id"]
    if rid in ICONS:
        return ICONS[rid]
    for prefix, name in (("keys/", "keyboard"), ("library/browse/", "folder"), ("use:", "sports_esports"), ("library/system/", "sports_esports"), ("library/folder/", "folder"),
                         ("default:", "folder"), ("remove:", "delete"),
                         ("games/", "videogame_asset")):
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
        path = ["Settings", "Controls"] + ([_layer_title(layer)] if player else [])
    elif head == "controls" and rest:
        path = ["Settings", "Controls"]
    else:
        path = ["Settings"] + ([dict((i, n) for i, n, _ in ROOT)[head]] if rest and head in dict(
            (i, n) for i, n, _ in ROOT) else [])
    return "  \u203a  ".join(path)


def handle(request: dict) -> dict:
    pid = request.get("page", "")
    try:
        if "do" in request:
            return do(pid, request["do"], request.get("value"))
        if request.get("set"):
            apply(pid, request["set"])
        reply = page(pid)
        reply["crumb"] = crumb(pid)
        for r in reply["rows"]:
            r.setdefault("icon", icon(r))
        return reply
    except (KeyError, launcher.LaunchError, OSError) as e:
        return {"title": "Settings", "message": [f"Something went wrong: {e}"], "rows": []}


def main(argv: list[str]) -> int:
    if argv[:1] == ["run"]:
        try:
            return run(argv[1])
        except launcher.LaunchError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    request = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    Path(argv[1]).write_text(json.dumps(handle(request)), encoding="utf-8")
    return 0
