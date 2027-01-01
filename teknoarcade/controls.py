"""One arcade panel for every emulator and core, players 1-4.

Each player has a stick, 8 buttons, Start and Coin, numbered like MAME and I-PAC panels:

    stick   B1 B2 B3 (B7)        top row
            B4 B5 B6 (B8)        bottom row

Button N is the game's own button N (Punch, Attack...); 2- and 3-button games use the top row.
On a pad or a gamepad-encoder panel the buttons sit on fixed positions:
    top X Y RB, bottom A B RT, B7/B8 = LB/LT, Start, Back = Coin.
The keyboard keys are MAME's, which keyboard encoders (I-PAC, modded Arcade1Up panels) send.
Players 3 and 4 use pads. Exit: Esc, or Coin + Start on a pad.

On by default for every game; `controls: native` in a profile keeps the emulator's own.
Changes (settings.yaml; `emulator_controls.<id>` and a profile's `controls` override):
    controls:
      keyboard: {p1: {b1: lctrl, ...}, p2: {...}}
      pads: {<SDL GUID>: {name: ..., map: {b1: b2, up: h0.1, ...}}}   # from the setup screen"""
from __future__ import annotations

from pathlib import Path

import yaml

PLAYERS = 4
PANEL = ["up", "down", "left", "right", "b1", "b2", "b3", "b4", "b5", "b6", "b7", "b8", "start", "coin"]
# Panel -> SDL GameController position (the name used in SDL mapping strings).
SDL = {"up": "dpup", "down": "dpdown", "left": "dpleft", "right": "dpright",
       "b1": "x", "b2": "y", "b3": "rightshoulder", "b4": "a", "b5": "b", "b6": "righttrigger",
       "b7": "leftshoulder", "b8": "lefttrigger", "start": "start", "coin": "back"}

DEFAULT_KEYS = {
    "p1": {"up": "up", "down": "down", "left": "left", "right": "right",
           "b1": "lctrl", "b2": "lalt", "b3": "space", "b4": "lshift", "b5": "z", "b6": "x",
           "b7": "c", "b8": "v", "start": "1", "coin": "5"},
    "p2": {"up": "r", "down": "f", "left": "d", "right": "g",
           "b1": "a", "b2": "s", "b3": "q", "b4": "w", "b5": "i", "b6": "k",
           "b7": "j", "b8": "l", "start": "2", "coin": "6"},
}
# windowsarcadeloader's own default keys, all cleared so only ours are live (its player 3
# keys I J K L would collide with player 2's B5-B8).
WAL_DEFAULT_KEYS = {
    "p1": "UP DOWN LEFT RIGHT LEFTCTRL LEFTALT SPACE C LEFTSHIFT Z X V 1 5",
    "p2": "R F D G A S Q W 2 6",
    "p3": "I K J L RIGHTCTRL RIGHTSHIFT ENTER 3 7",
    "p4": "KP8 KP2 KP4 KP6 KP0 KPDOT KPENTER 4 8",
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
               "b1": "y", "b2": "x", "b3": "r", "b4": "b", "b5": "a", "b6": "r2", "b7": "l", "b8": "l2",
               "start": "start", "coin": "select"}
# RetroArch hotkeys on keys the panel uses (rewind R, fullscreen F, slow motion E...): off.
_RA_HOTKEYS_OFF = ["input_rewind", "input_toggle_fullscreen", "input_reset",
                   "input_frame_advance", "input_movie_record_toggle", "input_shader_next", "input_shader_prev",
                   "input_hold_slowmotion", "input_toggle_slowmotion", "input_cheat_index_plus",
                   "input_cheat_index_minus", "input_cheat_toggle", "input_hold_fast_forward",
                   "input_toggle_fast_forward", "input_netplay_game_watch", "input_ai_service"]
_EVDEV = {"lshift": "LEFTSHIFT", "rshift": "RIGHTSHIFT", "lctrl": "LEFTCTRL", "rctrl": "RIGHTCTRL",
          "lalt": "LEFTALT", "ralt": "RIGHTALT", "kpdot": "KPDOT", "kpenter": "KPENTER", "esc": "ESC"}


def resolve(emu_id: str, profile: dict, settings: dict) -> dict | None:
    """{keyboard: {pN: {panel: key}}, pads: {...}} for this game; None for `controls: native`."""
    game = profile.get("controls")
    if game == "native" or (settings.get("emulator_controls") or {}).get(emu_id) == "native":
        return None
    layers = [settings.get("controls") or {}, (settings.get("emulator_controls") or {}).get(emu_id) or {},
              game or {}]
    keyboard = {p: dict(keys) for p, keys in DEFAULT_KEYS.items()}
    pads: dict = {}
    for n, layer in enumerate(layers):
        if n == len(layers) - 1:  # an addon's button layout, except for a player whose keys the game has its own
            order = _swapped((profile.get("addon") or {}).get("buttons") or {})
            own = layer.get("keyboard") or {}
            keyboard = {p: keys if own.get(p) else {order.get(b, b): k for b, k in keys.items()} for p, keys in keyboard.items()}
            pads = {g: {**pad, "map": {order.get(b, b): r for b, r in (pad.get("map") or {}).items()}} for g, pad in pads.items()}
            aim = (profile.get("addon") or {}).get("aim") or {}  # player 2's stick presses player 1's buttons
            stick = {d: keyboard["p2"][d] for d in aim if keyboard["p2"].get(d)}
            keyboard["p1"] = {**keyboard["p1"], **{aim[d]: key for d, key in stick.items()}}
            keyboard["p2"] = {**keyboard["p2"], **dict.fromkeys(stick, "")}
        for p, keys in (layer.get("keyboard") or {}).items():
            keyboard.setdefault(p, {}).update(keys)
        pads.update(layer.get("pads") or {})
    return {"keyboard": keyboard, "pads": pads}


def _swapped(buttons: dict) -> dict:
    """{panel button: the game's button it acts as} for all eight: each pair swaps, so none loses its job."""
    order = {b: b for b in PANEL if b[1:].isdigit()}
    for panel, game in buttons.items():
        other = next(b for b, g in order.items() if g == game)
        order[panel], order[other] = game, order[panel]
    return order


def sdl_mappings(pads: dict) -> str:
    """SDL_GAMECONTROLLERCONFIG lines: each configured panel seen as a standard gamepad."""
    lines = []
    for guid, pad in pads.items():
        binds = ",".join(f"{SDL[p]}:{raw}" for p, raw in pad.get("map", {}).items() if p in SDL and raw)
        lines.append(f"{guid},{pad.get('name', 'Arcade panel').replace(',', ' ')},{binds},")
    return "\n".join(lines)


def retroarch(controls: dict) -> dict:
    out = {key: "nul" for key in _RA_HOTKEYS_OFF}
    for p, keys in controls["keyboard"].items():
        for panel, key in keys.items():
            if panel in _RA_BUTTONS:
                out[f"input_player{p[1:]}_{_RA_BUTTONS[panel]}"] = _RA_KEYS.get(key, key) if key else "nul"
    if controls["pads"]:
        out["input_joypad_driver"] = "sdl2"  # reads our SDL mappings
        out["input_enable_hotkey_btn"] = "4"  # SDL back (Coin) + start = exit, as on Batocera
        out["input_exit_emulator_btn"] = "6"
        out["input_pause_toggle_btn"] = "2"  # Coin + B1 (SDL X) pauses, as MAME
        out["input_disk_eject_toggle_btn"] = "11"  # Coin + Up opens and closes the disc drive, Coin + Right is the next disc
        out["input_disk_next_btn"] = "14"
    out["input_disk_eject_toggle"], out["input_disk_next"] = "home", "end"  # the same on a keyboard
    out["input_pause_toggle"] = "p"  # P pauses (no panel key uses it)
    return out


# windowsarcadeloader gamepad sources -> game buttons
_WAL_PAD = {"x": "b1", "y": "b2", "r1": "b3", "a": "b4", "b": "b5", "r2": "b6", "l1": "b7", "l2": "b8",
            "start": "start", "back": "coin"}


def wal(controls: dict, game_keys: dict | None = None, game_pad: dict | None = None) -> dict:
    """A windowsarcadeloader profile layer (`--profile`), merged last: its default keys cleared,
    ours bound straight to the game's buttons (bN = the game's button N). game_keys: the game's own
    keyboard table (its loader profile); a key it gives a wheel, pedal or other analog stays (Batman's
    arrows steer and drive: our arrows-as-joystick made them its volume buttons)."""
    evdev = lambda k: "KEY_" + _EVDEV.get(k, k.upper())
    tables = {p: {f"KEY_{k}": "none" for k in keys.split()} for p, keys in WAL_DEFAULT_KEYS.items()}
    for p, keys in controls["keyboard"].items():
        tables.setdefault(p, {}).update({evdev(key): panel for panel, key in keys.items() if key})
    analog = lambda t: isinstance(t, str) and t.lstrip("+-") not in PANEL and t != "none"
    for p, keys in (game_keys or {}).items():
        for key, target in (keys or {}).items():
            if analog(target):
                tables.setdefault(p, {})[key] = target
    pad = dict(_WAL_PAD)
    driving = "accel" in (game_pad or {}).values()  # its whole pad table then: shifts on the shoulder buttons...
    pad.update({src: t for src, t in (game_pad or {}).items() if driving or analog(t)})  # Batman's triggers: gas and brake
    # a panel button pushed off its place (shift up on b6, by a pedal on its trigger) moves to a d-pad
    # direction the game leaves free: a stick-steered game has no use for them
    free = [d for d in ("dpright", "dpleft", "dpup", "dpdown") if d not in (game_pad or {})]
    for button in [_WAL_PAD[src] for src in ("r2", "l2", *(_WAL_PAD if driving else ()))]:
        if free and button not in pad.values():
            pad[free.pop(0)] = button
    return {"input": {"keyboard": tables, "gamepad": pad}}


# MAME input ports per panel button, and its key code names.
_MAME_PORTS = {"up": "JOYSTICK_UP", "down": "JOYSTICK_DOWN", "left": "JOYSTICK_LEFT", "right": "JOYSTICK_RIGHT",
               **{f"b{n}": f"BUTTON{n}" for n in range(1, 9)}}
_MAME_KEYS = {"lctrl": "LCONTROL", "rctrl": "RCONTROL", "lalt": "LALT", "ralt": "RALT", "lshift": "LSHIFT",
              "rshift": "RSHIFT", "esc": "ESC", "kpdot": "DEL_PAD", "kpenter": "ENTER_PAD",
              **{f"kp{d}": f"{d}_PAD" for d in range(10)}}
# Pads by position, as MAME numbers an XInput pad's buttons: 1 A, 2 B, 3 X, 4 Y, 5 LB, 6 RB.
# shortcut: RT/LT (B6/B8) stay keyboard-only on MAME until checked against a real pad.
# shortcut: START/SELECT are the XInput names (Windows' default joystick provider); SDL builds
# (Linux) name them BUTTON8/BUTTON7, check there when a Linux cabinet is tested.
_MAME_PAD = {"b1": "BUTTON3", "b2": "BUTTON4", "b3": "BUTTON6", "b4": "BUTTON1", "b5": "BUTTON2",
             "b7": "BUTTON5", "up": "HAT1UP", "down": "HAT1DOWN", "left": "HAT1LEFT", "right": "HAT1RIGHT",
             "start": "START", "coin": "SELECT"}
# MAME's own menu (DIP switches, cheats, BIOS...), exit and pause from player 1's pad, as Batocera:
# Coin + B7 / Coin + Start / Coin + B1.
_MAME_UI = {"UI_CONFIGURE": "KEYCODE_TAB OR JOYCODE_1_SELECT JOYCODE_1_BUTTON5",
            "UI_CANCEL": "KEYCODE_ESC OR JOYCODE_1_SELECT JOYCODE_1_START",
            "UI_PAUSE": "KEYCODE_P OR JOYCODE_1_SELECT JOYCODE_1_BUTTON3"}


def _mame_key(key: str) -> str:
    return f"KEYCODE_{_MAME_KEYS.get(key, key.upper())}"


def mame_ctrlr(controls: dict, windows: bool = False) -> str:
    """A MAME controller file (-ctrlr): every player's keys plus pad N by position. Steering and the pedals of
    an Xbox pad are MAME's own defaults (left stick, triggers). windows: MAME reads PlayStation and Switch
    pads through DirectInput there, which has the triggers as buttons 7 and 8, Select and Start as 9 and 10.
    shortcut: those pads' gas and brake are on/off, and a PlayStation pad's face buttons are one place round."""
    dinput = {"start": "BUTTON10", "coin": "BUTTON9"} if windows else {}
    ports = []
    for p, keys in sorted(controls["keyboard"].items()):
        n = p[1:]
        for panel, key in keys.items():
            if panel in ("start", "coin"):
                port = f"START{n}" if panel == "start" else f"COIN{n}"
            else:
                port = f"P{n}_{_MAME_PORTS[panel]}"
            seq = [_mame_key(key)] if key else []
            if panel in _MAME_PAD:
                seq.append(f"JOYCODE_{n}_{_MAME_PAD[panel]}")
            if panel in dinput:
                seq.append(f"JOYCODE_{n}_{dinput[panel]}")
            types = [port]
            if panel in ("up", "down", "left", "right") and n in "12":  # two-stick games: player 2's stick aims
                types.append(f"P1_JOYSTICK{'LEFT' if n == '1' else 'RIGHT'}_{panel.upper()}")
            ports += [f'      <port type="{t}"><newseq type="standard">{" OR ".join(seq) or "NONE"}</newseq></port>' for t in types]
        for pedal, panel, button in (("PEDAL", "b1", "BUTTON8"), ("PEDAL2", "b2", "BUTTON7")) if windows else ():
            seq = ([_mame_key(keys[panel])] if keys.get(panel) else []) + [f"JOYCODE_{n}_{button}"]
            ports.append(f'      <port type="P{n}_{pedal}"><newseq type="increment">{" OR ".join(seq)}</newseq></port>')
    ui = dict(_MAME_UI) if controls["pads"] else {}
    p1 = controls["keyboard"].get("p1") or {}
    if p1.get("coin") and p1.get("start"):  # Coin + Start leaves the game on the keyboard too
        ui["UI_CANCEL"] = ui.get("UI_CANCEL", "KEYCODE_ESC") + f" OR {_mame_key(p1['coin'])} {_mame_key(p1['start'])}"
    ports += [f'      <port type="{t}"><newseq type="standard">{seq}</newseq></port>' for t, seq in ui.items()]
    body = "\n".join(ports)
    return ('<?xml version="1.0"?>\n<mameconfig version="10">\n  <system name="default">\n    <input>\n'
            f"{body}\n    </input>\n  </system>\n</mameconfig>\n")


# Supermodel (Model 3): its inputs per panel position, for player 1 and (suffix 2) player 2.
# Fighting (Virtua Fighter 3, Fighting Vipers 2): Punch Kick Guard Escape on B1-B4 top row first;
# soccer (Virtua Striker 2): short pass, long pass, shoot.
_SM_INPUTS = {"up": ["InputJoyUp"], "down": ["InputJoyDown"], "left": ["InputJoyLeft"], "right": ["InputJoyRight"],
              "b1": ["InputPunch", "InputShortPass"], "b2": ["InputKick", "InputLongPass"],
              "b3": ["InputGuard", "InputShoot"], "b4": ["InputEscape"]}
_SM_KEYS = {"lctrl": "LEFTCTRL", "rctrl": "RIGHTCTRL", "lalt": "LEFTALT", "ralt": "RIGHTALT",
            "lshift": "LEFTSHIFT", "rshift": "RIGHTSHIFT", "esc": "ESCAPE", "enter": "RETURN",
            **{f"kp{d}": f"KEYPAD{d}" for d in range(10)}}
# A pad's buttons as Supermodel numbers them (XInput order, 1-based): A B X Y LB RB Back Start.
_SM_PAD = {"b1": "BUTTON3", "b2": "BUTTON4", "b3": "BUTTON6", "b4": "BUTTON1", "b5": "BUTTON2", "b7": "BUTTON5",
           "start": "BUTTON8", "coin": "BUTTON7", "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT"}


def supermodel(controls: dict) -> dict:
    """Supermodel.ini [Global] input lines for players 1 and 2: keys, plus pad N by position."""
    out = {}
    for p in ("p1", "p2"):
        n, keys = p[1:], controls["keyboard"].get(p, {})
        for panel in PANEL:
            names = {"start": [f"InputStart{n}"], "coin": [f"InputCoin{n}"]}.get(
                panel, [f"{i}{'2' if n == '2' else ''}" for i in _SM_INPUTS.get(panel, [])])
            key = keys.get(panel)
            seq = ([f"KEY_{_SM_KEYS.get(key, key.upper())}"] if key else []) + \
                  ([f"JOY{n}_{_SM_PAD[panel]}"] if panel in _SM_PAD else [])
            for name in names:
                out[name] = f'"{",".join(seq) or "NONE"}"'
    return out


def supermodel_driving(controls: dict, sdl_pads: bool) -> dict:
    """Supermodel.ini lines for the Model 3 racers on player 1's pad: left stick steers, right trigger gas,
    left trigger brake, RB / LB shift. sdl_pads: this Supermodel can read every pad by position (Xbox,
    PlayStation, Switch) with the triggers apart; an older one keeps its own input system."""
    keys = controls["keyboard"].get("p1", {})

    def line(panel, pad=None):
        key = keys.get(panel)
        return '"%s"' % (",".join(([f"KEY_{_SM_KEYS.get(key, key.upper())}"] if key else []) + ([f"JOY1_{pad}"] if pad else [])) or "NONE")
    return {**({"InputSystem": '"sdlgamepad"'} if sdl_pads else {}),
            "InputSteering": '"JOY1_XAXIS"', "InputJoy1XDeadZone": "10",  # percent: a thumbstick's rest is loose
            "InputSteeringLeft": line("left"), "InputSteeringRight": line("right"),
            "InputAccelerator": line("up", "RZAXIS_POS"), "InputBrake": line("down", "ZAXIS_POS"),
            "InputGearShiftUp": line("b3", _SM_PAD["b3"]), "InputGearShiftDown": line("b7", _SM_PAD["b7"]),
            # Supermodel's defaults have the four gears on LB, RB, Back and Start too
            **{f"InputGearShift{n}": f'"KEY_{k}"' for n, k in zip("1234", "QWER")},
            **{f"InputVR{n}": line(b, _SM_PAD[b]) for n, b in zip("1234", ("b1", "b2", "b4", "b5"))},
            "InputViewChange": line("b1", _SM_PAD["b1"]), "InputMusicSelect": line("b2", _SM_PAD["b2"]),
            "InputHandBrake": line("b4", _SM_PAD["b4"]), "InputRearBrake": line("b5", _SM_PAD["b5"])}


# Flycast (NAOMI, NAOMI 2, Atomiswave): its arcade mapping files, SDL scancodes -> its inputs.
# NAOMI buttons 1-6 are its A B C X Y Z; Coin is D, Service and Test the second d-pad's up/down.
_FLY_INPUTS = {"up": "btn_dpad1_up", "down": "btn_dpad1_down", "left": "btn_dpad1_left", "right": "btn_dpad1_right",
               "b1": "btn_a", "b2": "btn_b", "b3": "btn_c", "b4": "btn_x", "b5": "btn_y", "b6": "btn_z",
               "start": "btn_start", "coin": "btn_d"}
_SCANCODES = {**{chr(c): c - 93 for c in range(ord("a"), ord("z") + 1)},
              **{str(d): 29 + d for d in range(1, 10)}, "0": 39, "enter": 40, "esc": 41, "tab": 43, "space": 44,
              "right": 79, "left": 80, "down": 81, "up": 82, "lctrl": 224, "lshift": 225, "lalt": 226,
              "rctrl": 228, "rshift": 229, "ralt": 230, "f1": 58, "f2": 59,
              **{f"kp{d}": 88 + d for d in range(1, 10)}, "kp0": 98, "kpdot": 99, "kpenter": 88}
# A pad's triggers are the racers' pedals (Crazy Taxi, 18 Wheeler).
# shortcut: so button 6 is on no pad button (6-button fighters); give it one when somebody misses it.
_FLY_PEDALS = {"b6": "trigger_right", "b8": "trigger_left"}
_FLY_HAT = {"1": 0, "4": 1, "8": 2, "2": 3}  # SDL's hat bits: up, down, left, right in Flycast's order


def _flycast_pad(raw: dict) -> dict:
    """A pad's mapping file sections. Flycast counts a pad's own buttons and axes, which is how the pad was
    set up ({panel: b3, h0.1, +a2}). The left stick (axes 0 and 1 on every pad) steers."""
    digital, triggers, combo = [], [], []
    analog = [(f"{axis}{sign}", f"axis_{way}") for axis, sign, way in
              ((0, "-", "left"), (0, "+", "right"), (1, "-", "up"), (1, "+", "down"))]
    for panel, src in raw.items():
        action = f"btn_{_FLY_PEDALS[panel]}" if panel in _FLY_PEDALS else _FLY_INPUTS.get(panel)
        if not action or not src:
            continue
        if src[0] == "b":
            digital.append((src[1:], action))
        elif src[0] == "h":
            hat, _, bit = src[1:].partition(".")
            digital.append((((int(hat) + 1) << 8) | _FLY_HAT[bit], action))
        elif panel in _FLY_PEDALS:
            triggers.append(src[2:] + ("~" if src[0] == "-" else ""))
            analog.append((f"{src[2:]}+", f"axis_{_FLY_PEDALS[panel]}"))
        else:  # a stick used as the lever: a combo of one, so the same axis can steer too
            combo.append((f"{src[2:]}{src[0]}", action))
    return {"digital": digital, "analog": analog, "combo": combo, "triggers": triggers}


def flycast(controls: dict) -> dict[str, str]:
    """Flycast mapping files (name -> text) for arcade games: the keyboard for every player, and one file
    per pad name. A pad's binds have no port suffix: Flycast applies them to that pad's own port."""
    def mapping(name, digital, analog=(), combo=(), triggers=()):
        head = f"[emulator]\nmapping_name = {name}\nversion = {4 if combo else 3}\n"
        if triggers:
            head += f"triggers = {','.join(triggers)}\n"
        return head + "".join(f"\n[{section}]\n" + "".join(f"bind{n} = {code}:{action}\n" for n, (code, action) in enumerate(binds))
                              for section, binds in (("digital", digital), ("analog", analog), ("combo", combo)) if binds)
    keys = [(_SCANCODES["f1"], "btn_dpad2_up"), (_SCANCODES["f2"], "btn_dpad2_down"),
            (_SCANCODES["esc"], "btn_escape"), (_SCANCODES["p"], "btn_pause")]
    for p, panel in sorted(controls["keyboard"].items()):
        port = "" if p == "p1" else str(int(p[1:]) - 1)  # Flycast: no suffix for port 0, then 1-3
        keys += [(_SCANCODES[k], _FLY_INPUTS[b] + port) for b, k in panel.items()
                 if b in _FLY_INPUTS and k in _SCANCODES]
    files = {"SDL_Keyboard_arcade.cfg": mapping("Keyboard", keys)}
    for pad in controls["pads"].values():
        if not pad.get("map"):
            continue  # not set up: Flycast's own layout, which steers with the stick too
        name = pad.get("name", "Arcade panel")
        safe = "".join("-" if c in '/\\:?*|"<>' else c for c in name)
        files[f"SDL_{safe}_arcade.cfg"] = mapping(name, **_flycast_pad(pad["map"]))
    return files


# Windows virtual-key codes of our key names (segatools, spice2x).
_VK = {**{chr(c): c - 32 for c in range(ord("a"), ord("z") + 1)}, **{str(d): 0x30 + d for d in range(10)},
       **{f"f{n}": 0x6F + n for n in range(1, 13)}, **{f"kp{d}": 0x60 + d for d in range(10)},
       "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "space": 0x20, "enter": 0x0D, "kpenter": 0x0D,
       "esc": 0x1B, "tab": 0x09, "lshift": 0xA0, "rshift": 0xA1, "lctrl": 0xA2, "rctrl": 0xA3, "lalt": 0xA4,
       "ralt": 0xA5, "kpdot": 0x6E, "pageup": 0x21, "pagedown": 0x22}
# The cabinet's switches on the same keys as windowsarcadeloader: Service F1, Test F2, card F4.
_SERVICE, _TEST, _CARD = "f1", "f2", "f4"


def segatools(controls: dict, wheel: str | None = None) -> dict:
    """segatools.ini sections (SEGA Nu / ALLS): coin on player 1's Coin key, service, test and the
    Aime card on the keys every other loader uses; a calibrated wheel read by DirectInput (Initial D Zero; wheel = its name, which segatools matches as part of the device name).
    shortcut: game buttons stay on the pad's XInput layout; map them per game family (io4) once one is tested."""
    coin = controls["keyboard"].get("p1", {}).get("coin")
    out = {"io3": {"test": hex(_VK[_TEST]), "service": hex(_VK[_SERVICE])},
           "aime": {"scan": hex(_VK[_CARD])}}
    if coin in _VK:
        out["io3"]["coin"] = hex(_VK[coin])
    if wheel:
        out["io3"]["mode"] = "dinput"
        out["dinput"] = {"deviceName": wheel}
    return out


# spice2x (Konami PC): panel -> its button names, per game; every game also gets Service, Test, Coin.
_SPICE = {
    "Pop'n Music": {f"b{n}": f"Button {n}" for n in range(1, 9)},
    "Winning Eleven": {"start": "Start", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
                       **{f"b{n}": f"Button {c}" for n, c in zip(range(1, 7), "ABCDEF")}},
    "Silent Scope: Bone Eater": {"start": "Start", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
                                 "b1": "Gun Pressed", "b2": "Scope Left", "b3": "Scope Right"},
    "Chase Chase Jokers": {"up": "Joystick Up", "down": "Joystick Down", "left": "Joystick Left",
                           "right": "Joystick Right", "b1": "Dash", "b2": "Action", "b3": "Jump", "b4": "Slide",
                           "b5": "Special"},
    "Mahjong Fight Club": {"up": "Joystick Up", "down": "Joystick Down", "b1": "Joystick Enter", "start": "Select"},
    "Road Fighters 3D": {"left": "Wheel Left", "right": "Wheel Right", "up": "Accelerate", "down": "Brake",
                         "b1": "View", "b2": "Auto Lever Up", "b3": "Auto Lever Down"},
}
# every spice2x game (its games/*/io.cpp) -> the name of its coin button; None: it has none
_SPICE_COIN = {
    **dict.fromkeys(["Beatstream", "Card Connect", "Chase Chase Jokers", "Dance Dance Revolution", "DANCERUSH",
                     "HELLO! Pop'n Music", "Beatmania IIDX", "Jubeat", "Mahjong Fight Girl", "Metal Gear",
                     "Nostalgia", "Otoca D'or", "Polaris Chord", "Pop'n Music", "Quiz Magic Academy",
                     "Road Fighters 3D", "Steel Chronicle", "Scotto", "Sound Voltex", "Tenkaichi Shogikai",
                     "Silent Scope: Bone Eater", "DANCE aROUND", "Winning Eleven"], "Coin Mech"),
    **dict.fromkeys(["GitaDora", "Mahjong Fight Club", "QuizKnock STADIUM"], "Coin"),
    **dict.fromkeys(["Bishi Bashi Channel", "Busou Shinki: Armored Princess Battle Conductor", "Dance Evolution",
                     "FutureTomTom", "LovePlus", "Museca", "Ongaku Paradise", "Reflec Beat"]),
}


# Road Fighters 3D on the first XInput pad, by spice2x's own numbers (its rawinput/xinput.h): left stick,
# triggers; Y view, RB / LB shift, Back coin.
_XINPUT1 = ";XINPUT;0"
_RF3D_AXES = {"Wheel": 2, "Accelerate": 1, "Brake": 0}
_RF3D_PAD = {"View": 13, "Auto Lever Up": 9, "Auto Lever Down": 8, "Coin Mech": 5}


def spice2x(controls: dict, existing: str | None = None, game: str | None = None) -> str:
    """Our spice2x config (its -cfgpath file, one per game): the buttons on the panel's keys, player 1
    (keyboard); only `game` (spice2x's name for it) when the profile names it. Anything else in the file
    stays, and so does a button bound to a pad or an axis in spice2x's own configurator.
    shortcut: keyboard only, but for Road Fighters 3D on an XInput pad; other pads are bound by device path
    in spice2x's own configurator."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(existing) if existing else ET.Element("games")
    keys = controls["keyboard"].get("p1", {})
    for name, coin in _SPICE_COIN.items():
        if game and name != game:
            continue
        node_ = next((g for g in root.iter("game") if g.get("name") == name), None)
        if node_ is None:
            node_ = ET.SubElement(root, "game", name=name)
        buttons = node_.find("buttons")
        if buttons is None:
            buttons = ET.SubElement(node_, "buttons")
        wanted = {"Service": _SERVICE, "Test": _TEST, **({coin: keys.get("coin")} if coin else {}),
                  **{b: keys.get(panel) for panel, b in _SPICE.get(name, {}).items()}}
        for bname, key in wanted.items():
            if key not in _VK:
                continue
            node = next((b for b in buttons.iter("button") if b.get("name") == bname), None)
            if node is None:
                node = ET.SubElement(buttons, "button", name=bname)
            elif node.get("devid"):
                continue  # the user's pad or analog binding
            node.set("vkey", str(_VK[key]))
            node.set("devid", "")  # the keyboard
            node.set("analogtype", "0")  # a plain key, not an axis direction
        if name == "Road Fighters 3D" and not any(a.get("devid") for a in node_.iter("analog")):  # else already set, or the user's
            analogs = node_.find("analogs")
            if analogs is None:
                analogs = ET.SubElement(node_, "analogs")
            for aname, index in _RF3D_AXES.items():
                node = next((a for a in analogs if a.get("name") == aname), None)
                if node is None:
                    node = ET.SubElement(analogs, "analog", name=aname)
                node.set("index", str(index))
                node.set("devid", _XINPUT1)
            for bname, vkey in _RF3D_PAD.items():  # a second node of a name is another way to press it
                ET.SubElement(buttons, "button", name=bname, vkey=str(vkey), devid=_XINPUT1, analogtype="0")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


LONG = {**{f"b{n}": f"Button {n}" for n in range(1, 9)}, "up": "Stick Up", "down": "Stick Down",
        "left": "Stick Left", "right": "Stick Right", "start": "Start", "coin": "Coin"}
KEY_NAMES = {"lctrl": "L Ctrl", "rctrl": "R Ctrl", "lalt": "L Alt", "ralt": "R Alt", "lshift": "L Shift",
             "rshift": "R Shift", "space": "Space", "enter": "Enter", "esc": "Esc", "up": "Up", "down": "Down",
             "left": "Left", "right": "Right", "kpdot": "Num .", "kpenter": "Num Enter",
             **{f"kp{d}": f"Num {d}" for d in range(10)}}


def key_name(key: str | None) -> str:
    return KEY_NAMES.get(key, key.upper() if key else "none")


# --- settings files (the Settings screen and the menu's Settings pages) ---
def settings_path() -> Path:
    return _data_home() / "settings.yaml"


def save_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def set_key(layer: dict, player: str, panel: str, key: str) -> bool:
    """Bind key to panel for player. A key already on another of this player's buttons swaps with it
    (that button gets this one's old key, or none if it had none). Never bound: Esc (quits games) and
    the cabinet switches Service, Test and card (F1, F2, F4)."""
    if key in ("esc", _SERVICE, _TEST, _CARD):
        return False
    table = layer.setdefault("keyboard", {}).setdefault(player, {})
    current = {**DEFAULT_KEYS.get(player, {}), **table}
    for other, k in current.items():
        if k == key and other != panel:
            table[other] = current.get(panel, "")
    table[panel] = key
    return True


def _data_home() -> Path:
    from .launcher import data_home  # launcher imports this module
    return data_home()
