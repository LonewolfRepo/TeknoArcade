"""How To Play: a game's buttons on the panel, which the menu shows before the game starts and from its Details.

What is known comes, closest first, from an addon's `guide`, MAME's own list, the PC arcade loader's profile of the
game, or the buttons the console's own controller had."""
from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from . import addons, controls, launcher
from .launcher import LaunchError

_SONY = {"b1": "Square", "b2": "Triangle", "b4": "Cross", "b5": "Circle"}
_SEGA = {"b1": "A", "b4": "B", "b5": "C", "b7": "X", "b2": "Y", "b3": "Z"}
_NINTENDO = {"b4": "B", "b5": "A"}
_SNES = {**_NINTENDO, "b1": "Y", "b2": "X", "b7": "L", "b3": "R"}
# where the cores put a console's buttons on RetroArch's pad, as controls.py lays that pad on the panel
_CONSOLE = {**dict.fromkeys(["nes", "gb", "gbc", "virtualboy", "lynx"], _NINTENDO), **dict.fromkeys(["snes", "nds"], _SNES),
            "gba": {**_NINTENDO, "b7": "L", "b3": "R"}, **dict.fromkeys(["megadrive", "sega32x", "segacd"], _SEGA),
            **dict.fromkeys(["mastersystem", "gamegear"], {"b4": "1", "b5": "2"}),
            **dict.fromkeys(["pcengine", "pcenginecd"], {"b4": "II", "b5": "I"}), **dict.fromkeys(["ngp", "ngpc"], {"b4": "A", "b5": "B"}),
            "neogeo": {"b4": "A", "b5": "B", "b1": "C", "b2": "D"},
            "psx": {**_SONY, "b7": "L1", "b3": "R1", "b8": "L2", "b6": "R2"}, "psp": {**_SONY, "b7": "L", "b3": "R"}}
_MAME_STICK = {"joy": "Move", "doublejoy": "Move", "stick": "Move", "paddle": "Turn", "dial": "Turn", "trackball": "Roll",
               "lightgun": "Aim"}


def _known(emu: str, profile: dict) -> dict:
    """{"stick" or the game's button: what it is}, {} when nobody wrote it down."""
    if emu == "retroarch":
        names = _CONSOLE.get(profile["system"])
        return {"stick": "Move", **{b: f"{n} Button" if len(n) < 3 else n for b, n in names.items()}} if names else {}
    if emu == "mame":
        from .game_settings import mame_inputs
        try:
            inputs = mame_inputs(Path(profile.get("rom") or "").stem)
        except (LaunchError, OSError, subprocess.SubprocessError, ET.ParseError):
            return {}
        stick = next((_MAME_STICK[t] for t in inputs["types"] if t in _MAME_STICK), None)
        return {**({"stick": stick} if stick else {}), **{f"b{n}": f"Button {n}" for n in range(1, min(inputs["buttons"], 8) + 1)}}
    if emu == "windowsarcadeloader":
        from .game_settings import wal_system_profile
        try:
            exe = launcher.find_exe(emu, launcher.load_data("emulators.yaml")[emu], launcher.host_os())
        except LaunchError:
            return {}
        pad = ((wal_system_profile(Path(profile.get("rom") or "").stem, exe.parent).get("input") or {}).get("gamepad")) or {}
        pedals = {b: name for src, b in (("r2", "b6"), ("l2", "b8")) for name in [{"accel": "Gas", "brake": "Brake"}.get(str(pad.get(src)))] if name}
        return {"stick": "Steer", **pedals} if pedals else {}
    return {}


def page(name: str, profile: dict) -> dict:
    """`panel`: each used place's name; `keys` and `tips`: [what to press, what it does]. No panel: nothing is known."""
    system = launcher.load_data("systems.yaml").get(profile["system"], {})
    emu = profile.get("emulator", system.get("emulator"))
    profile, _ = addons.apply(profile)
    addon, settings = profile["addon"], launcher.user_settings()
    guide = addon.get("guide") or {}
    keys = controls.resolve(emu, profile, settings)
    names = {**_known(emu, profile), **(guide.get("controls") or {})} if keys else {}
    order = controls._swapped(addon.get("buttons") or {})
    panel = {p: names[g] for p, g in [("stick", "stick"), *order.items()] if g in names}
    tips = [list(t) for t in guide.get("tips") or []]
    if panel and addon.get("aim"):
        tips.append(["Player 2's Stick", ", ".join(f"{d.capitalize()}: {names.get(b, controls.LONG[b])}" for d, b in addon["aim"].items())])
    if panel and addon.get("layout"):
        tips.append([addon["layout"], "This button layout addon is on and shown here."])
    if not keys:
        tips.append(["The Emulator's Own Controls", "This game doesn't use TeknoArcade's button layout."])
    elif not panel:
        tips.append(["No Button Names Yet", "Nobody wrote down what this game's buttons do. An addon can: Addons, then "
                     "Make An Addon For This Game, and fill in its guide."])
    console = emu == "retroarch" and profile["system"] not in ("cps1", "cps2", "cps3", "neogeo")
    leave = "Coin + 1P" if keys and (keys["pads"] or emu == "mame") else "Esc"
    return {"title": "How To Play", "name": name, "rows": [], "panel": panel, "tips": tips,
            "keys": [["1P", "Start"], ["Coin", "Select"]] * console + [["1P", "Join The Game"], ["Coin", "Add A Credit"]] * (not console)
            + [[leave, "Quit To The Menu"]]}
