"""One arcade panel for every emulator and core, players 1-4.

Each player has a stick and 8 buttons, top row B1-B4 and bottom row B5-B8, plus Start and Coin
(windowsarcadeloader's and MAME's panel; 6-button games use B1-B3 / B5-B7). Each panel button
sits on a fixed gamepad position, so a pad, a keyboard encoder (I-PAC style, as in modded
Arcade1Up panels) and a plain keyboard all mean the same thing in every emulator:

    top row:    B1 = X (west)   B2 = Y (north)   B3 = R1   B4 = L1
    bottom row: B5 = A (south)  B6 = B (east)    B7 = R2   B8 = L2
    Start = Start, Coin = Back/Select. Exit: Esc, or Coin + Start on a pad.

Settings (settings.yaml; a game profile's `controls` and `emulator_controls.<id>` override):
    controls:
      keyboard: {p1: {b1: lctrl, ...}, p2: {...}}         # changes from the defaults below
      pads: {<SDL GUID>: {name: ..., map: {b1: b2, up: h0.1, ...}}}   # from the setup screen
With nothing set, nothing is written and each emulator keeps its own defaults."""
from __future__ import annotations

PLAYERS = 4
PANEL = ["up", "down", "left", "right", "b1", "b2", "b3", "b4", "b5", "b6", "b7", "b8", "start", "coin"]
# Panel -> SDL GameController position (the name used in SDL mapping strings).
SDL = {"up": "dpup", "down": "dpdown", "left": "dpleft", "right": "dpright",
       "b1": "x", "b2": "y", "b3": "rightshoulder", "b4": "leftshoulder",
       "b5": "a", "b6": "b", "b7": "righttrigger", "b8": "lefttrigger", "start": "start", "coin": "back"}

# MAME / I-PAC keys (windowsarcadeloader's defaults). Keyboard encoders send these.
DEFAULT_KEYS = {
    "p1": {"up": "up", "down": "down", "left": "left", "right": "right",
           "b1": "lctrl", "b2": "lalt", "b3": "space", "b4": "c",
           "b5": "lshift", "b6": "z", "b7": "x", "b8": "v", "start": "1", "coin": "5"},
    "p2": {"up": "r", "down": "f", "left": "d", "right": "g",
           "b1": "a", "b2": "s", "b3": "q", "b5": "w", "start": "2", "coin": "6"},
    "p3": {"up": "i", "down": "k", "left": "j", "right": "l",
           "b1": "rctrl", "b2": "rshift", "b3": "enter", "start": "3", "coin": "7"},
    "p4": {"up": "kp8", "down": "kp2", "left": "kp4", "right": "kp6",
           "b1": "kp0", "b2": "kpdot", "b3": "kpenter", "start": "4", "coin": "8"},
}

# Our key names, as pygame names them (the controls screen) -> ours.
PYGAME_KEYS = {"left ctrl": "lctrl", "right ctrl": "rctrl", "left alt": "lalt", "right alt": "ralt",
               "left shift": "lshift", "right shift": "rshift", "return": "enter", "escape": "esc",
               "[.]": "kpdot", "enter": "kpenter", **{f"[{d}]": f"kp{d}" for d in range(10)}}

_RA_KEYS = {"lshift": "shift", "lctrl": "ctrl", "lalt": "alt", "esc": "escape", "kpdot": "kp_period",
            "kpenter": "kp_enter", **{str(d): f"num{d}" for d in range(10)},
            **{f"kp{d}": f"keypad{d}" for d in range(10)}}
# RetroPad names are SNES positions: its A is east, B south, X north, Y west.
_RA_BUTTONS = {"up": "up", "down": "down", "left": "left", "right": "right",
               "b1": "y", "b2": "x", "b3": "r", "b4": "l", "b5": "b", "b6": "a", "b7": "r2", "b8": "l2",
               "start": "start", "coin": "select"}
_EVDEV = {"lshift": "LEFTSHIFT", "rshift": "RIGHTSHIFT", "lctrl": "LEFTCTRL", "rctrl": "RIGHTCTRL",
          "lalt": "LEFTALT", "ralt": "RIGHTALT", "kpdot": "KPDOT", "kpenter": "KPENTER"}


def resolve(emu_id: str, profile: dict, settings: dict) -> dict | None:
    """{keyboard: {pN: {panel: key}}, pads: {...}} for this game, or None when nothing is set."""
    layers = [settings.get("controls") or {}, (settings.get("emulator_controls") or {}).get(emu_id) or {},
              profile.get("controls") or {}]
    if not any(layers):
        return None
    keyboard = {p: dict(keys) for p, keys in DEFAULT_KEYS.items()}
    pads: dict = {}
    for layer in layers:
        for p, keys in (layer.get("keyboard") or {}).items():
            keyboard.setdefault(p, {}).update(keys)
        pads.update(layer.get("pads") or {})
    return {"keyboard": keyboard, "pads": pads}


def sdl_mappings(pads: dict) -> str:
    """SDL_GAMECONTROLLERCONFIG lines: each configured panel seen as a standard gamepad."""
    lines = []
    for guid, pad in pads.items():
        binds = ",".join(f"{SDL[p]}:{raw}" for p, raw in pad.get("map", {}).items() if p in SDL and raw)
        lines.append(f"{guid},{pad.get('name', 'Arcade panel').replace(',', ' ')},{binds},")
    return "\n".join(lines)


def retroarch(controls: dict) -> dict:
    out = {}
    for p, keys in controls["keyboard"].items():
        n = p[1:]
        for panel, key in keys.items():
            if panel in _RA_BUTTONS:
                out[f"input_player{n}_{_RA_BUTTONS[panel]}"] = _RA_KEYS.get(key, key) if key else "nul"
    if controls["pads"]:
        out["input_joypad_driver"] = "sdl2"  # reads our SDL mappings
        out["input_enable_hotkey_btn"] = "4"  # SDL back (Coin) + start = exit, as on Batocera
        out["input_exit_emulator_btn"] = "6"
    return out


def wal(controls: dict) -> dict:
    """A windowsarcadeloader profile layer (`--profile`). `panel:bN` follows each game's own
    button table, so B5 is TMNT's attack and Street Fighter's light kick alike."""
    evdev = lambda k: "KEY_" + _EVDEV.get(k, k.upper())
    tables = {}
    for p, keys in controls["keyboard"].items():
        defaults = DEFAULT_KEYS.get(p, {})
        changed = {panel: key for panel, key in keys.items() if defaults.get(panel) != key}
        # only what changed: WAL already has its defaults, and a game's own extra keys
        # (TMNT's volume on C / V) stay unless the user takes that key
        table = {evdev(defaults[panel]): "none" for panel in changed if defaults.get(panel)}
        table.update({evdev(key): f"panel:{panel}" if panel.startswith("b") else panel
                      for panel, key in changed.items() if key})
        if table:
            tables[p] = table
    return {"input": {"keyboard": tables}} if tables else {}
