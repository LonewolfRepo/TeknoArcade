"""Full-screen controls screen, driven by keyboard or any pad / arcade panel.

Up/Down move, Enter or pad button 1 picks, Esc or pad button 2 goes back."""
from __future__ import annotations

import time
from pathlib import Path

import pygame
import yaml

from . import controls, feedback, launcher

LABEL = {"b1": "B1", "b2": "B2", "b3": "B3", "b4": "B4", "b5": "B5", "b6": "B6", "b7": "B7", "b8": "B8",
         "up": "Up", "down": "Down", "left": "Left", "right": "Right", "start": "Start", "coin": "Coin"}
LONG = {**{f"b{n}": f"Button {n}" for n in range(1, 9)}, "up": "Stick up", "down": "Stick down",
        "left": "Stick left", "right": "Stick right", "start": "Start", "coin": "Coin"}
TOP, BOTTOM = (22, 26, 44), (6, 7, 12)
CARD, CARD_HI, FG, DIM, ACCENT = (34, 39, 62), (255, 176, 32), (240, 242, 248), (140, 146, 170), (255, 176, 32)
# arcade button caps, by position
CAPS = {"b1": (226, 60, 60), "b2": (250, 200, 40), "b3": (60, 190, 90), "b7": (60, 130, 230),
        "b4": (226, 60, 60), "b5": (250, 200, 40), "b6": (60, 190, 90), "b8": (60, 130, 230)}
KEY_NAMES = {"lctrl": "L Ctrl", "rctrl": "R Ctrl", "lalt": "L Alt", "ralt": "R Alt", "lshift": "L Shift",
             "rshift": "R Shift", "space": "Space", "enter": "Enter", "esc": "Esc", "up": "Up", "down": "Down",
             "left": "Left", "right": "Right", "kpdot": "Num .", "kpenter": "Num Enter",
             **{f"kp{d}": f"Num {d}" for d in range(10)}}
SKIP_SECONDS = 6


def _sounds() -> dict:
    """Short navigation clicks, made here (no sound files to ship); none without audio."""
    import array
    import math
    try:
        pygame.mixer.init(22050, -16, 1)
    except pygame.error:
        return {}

    def tone(freq, ms, volume=0.25):
        n = int(22050 * ms / 1000)
        samples = array.array("h", (int(32767 * volume * math.sin(2 * math.pi * freq * k / 22050) * (1 - k / n))
                                    for k in range(n)))
        return pygame.mixer.Sound(buffer=samples.tobytes())

    try:
        return {"move": tone(1400, 25, 0.15), "ok": tone(880, 70), "back": tone(520, 70)}
    except pygame.error:
        return {}


def key_name(key: str | None) -> str:
    return KEY_NAMES.get(key, key.upper() if key else "none")


class Screen:
    def __init__(self, size=None):
        pygame.init()
        pygame.joystick.init()
        flags = pygame.FULLSCREEN if size is None else 0
        self.win = pygame.display.set_mode(size or (0, 0), flags)
        pygame.display.set_caption("TeknoArcade settings")
        w, h = self.win.get_size()
        self.u = min(w / 1280, h / 720)  # layout unit: sizes are designed for 1280x720
        fonts = "segoeui,helveticaneue,helvetica,arial,dejavusans"
        self.f_title = pygame.font.SysFont(fonts, int(44 * self.u), bold=True)
        self.f_item = pygame.font.SysFont(fonts, int(28 * self.u), bold=True)
        self.f_text = pygame.font.SysFont(fonts, int(21 * self.u))
        self.f_small = pygame.font.SysFont(fonts, int(17 * self.u), bold=True)
        icons = Path(__file__).parent / "data" / "fonts" / "MaterialIcons-Regular.ttf"  # Apache-2.0
        self.f_icon = pygame.font.Font(str(icons), int(30 * self.u)) if icons.exists() else None
        self.bg = pygame.Surface((w, h))
        for y in range(h):  # vertical gradient, drawn once
            t = y / h
            pygame.draw.line(self.bg, [int(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)], (0, y), (w, y))
        self.pads = {}
        self.sfx = _sounds()

    # --- input ---------------------------------------------------------------------------
    def events(self):
        for e in pygame.event.get():
            if e.type == pygame.JOYDEVICEADDED:
                j = pygame.joystick.Joystick(e.device_index)
                self.pads[j.get_instance_id()] = j
            elif e.type == pygame.JOYDEVICEREMOVED:
                self.pads.pop(e.instance_id, None)
            elif e.type == pygame.QUIT:
                raise SystemExit(0)
            else:
                yield e

    def nav(self):
        """Blocks for one of: up, down, left, right, ok, back."""
        keys = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
                pygame.K_RETURN: "ok", pygame.K_KP_ENTER: "ok", pygame.K_ESCAPE: "back", pygame.K_BACKSPACE: "back"}
        while True:
            for e in self.events():
                if e.type == pygame.KEYDOWN and e.key in keys:
                    return keys[e.key]
                if e.type == pygame.JOYHATMOTION and e.value != (0, 0):
                    x, y = e.value
                    return "up" if y > 0 else "down" if y < 0 else "right" if x > 0 else "left"
                if e.type == pygame.JOYAXISMOTION and e.axis in (0, 1) and abs(e.value) > 0.6:
                    return ("left", "right") [e.value > 0] if e.axis == 0 else ("up", "down")[e.value > 0]
                if e.type == pygame.JOYBUTTONDOWN and e.button in (0, 1):
                    return "ok" if e.button == 0 else "back"
            pygame.time.wait(10)

    def capture(self, keyboard_only=False, timeout=None):
        """The next key ('key', name) or pad input ('pad', guid, name, raw); None on timeout."""
        end = time.monotonic() + timeout if timeout else None
        pygame.event.clear()
        while end is None or time.monotonic() < end:
            for e in self.events():
                if e.type == pygame.KEYDOWN:
                    name = pygame.key.name(e.key)
                    return ("key", controls.PYGAME_KEYS.get(name, name))
                if keyboard_only or not hasattr(e, "instance_id") or e.instance_id not in self.pads:
                    continue
                j = self.pads[e.instance_id]
                raw = None
                if e.type == pygame.JOYBUTTONDOWN:
                    raw = f"b{e.button}"
                elif e.type == pygame.JOYHATMOTION and e.value != (0, 0):
                    x, y = e.value  # SDL hat bits: 1 up, 2 right, 4 down, 8 left
                    raw = f"h{e.hat}.{1 if y > 0 else 4 if y < 0 else 2 if x > 0 else 8}"
                elif e.type == pygame.JOYAXISMOTION and abs(e.value) > 0.6:
                    raw = f"{'-' if e.value < 0 else '+'}a{e.axis}"
                if raw:
                    return ("pad", j.get_guid(), j.get_name(), raw)
            pygame.time.wait(10)
        return None

    # --- drawing -------------------------------------------------------------------------
    def text(self, font, s, color, pos, anchor="topleft"):
        img = font.render(s, True, color)
        rect = img.get_rect(**{anchor: pos})
        self.win.blit(img, rect)
        return rect

    def frame(self, title, crumb="", hints=(("Enter", "Select"), ("Esc", "Back"))):
        """Background, header and the button hints along the bottom."""
        u, (w, h) = self.u, self.win.get_size()
        self.win.blit(self.bg, (0, 0))
        x = self.text(self.f_small, "TEKNOARCADE", ACCENT, (int(60 * u), int(34 * u))).right
        if crumb:
            self.text(self.f_small, f"  /  {crumb.upper()}", DIM, (x, int(34 * u)))
        self.text(self.f_title, title, FG, (int(60 * u), int(60 * u)))
        self.hints([({"Enter": "A", "Esc": "B"}.get(k, k), what) for k, what in hints])

    def menu(self, title, items, crumb="", start=0):
        """A Batocera-style menu: a centered box, the title on top, one row per item ("title" or
        ("title", "description"); "Name: value" shows the value on the right), the selected
        item's description under the rows. Index of the chosen item, or None for back."""
        items = [(x, "") if isinstance(x, str) else x for x in items]
        icons = [x[2] if len(x) > 2 else None for x in items]
        items = [x[:2] for x in items]
        i, u = start, self.u
        w, h = self.win.get_size()
        row = int(54 * u)
        box_w = min(w - int(80 * u), max(int(760 * u), w // 2))
        visible = max(1, int((h - 300 * u) // row))
        shown = min(visible, len(items))
        box_h = int(86 * u) + shown * row + int(70 * u)
        box = pygame.Rect((w - box_w) // 2, max(int(40 * u), (h - box_h) // 2 - int(20 * u)), box_w, box_h)
        def draw(i, first, hl_y):
            self.win.blit(self.bg, (0, 0))
            pygame.draw.rect(self.win, (24, 26, 34), box, border_radius=int(10 * u))
            self.text(self.f_item, title.upper(), FG, (box.centerx, box.y + int(40 * u)), "center")
            if crumb:
                self.text(self.f_small, crumb.upper(), DIM, (box.centerx, box.y - int(10 * u)), "midbottom")
            pygame.draw.line(self.win, (60, 64, 80), (box.x + int(20 * u), box.y + int(78 * u)),
                             (box.right - int(20 * u), box.y + int(78 * u)), max(1, int(2 * u)))
            hl = pygame.Rect(box.x + int(12 * u), int(hl_y), box_w - int(24 * u), row - int(4 * u))
            pygame.draw.rect(self.win, ACCENT, hl, border_radius=int(6 * u))
            y = box.y + int(86 * u)
            for n, (name, desc) in enumerate(items[first:first + visible], first):
                r = pygame.Rect(box.x + int(12 * u), y, box_w - int(24 * u), row - int(4 * u))
                on = abs(r.y - hl_y) < row / 2
                label, sep, value = name.partition(": ")
                color = BOTTOM if on else FG
                x = r.x + int(22 * u)
                if icons[n] and self.f_icon:
                    self.text(self.f_icon, chr(ICONS[icons[n]]), color, (x, r.centery), "midleft")
                    x += int(46 * u)
                self.text(self.f_item, label.upper(), color, (x, r.centery), "midleft")
                if sep:
                    self.text(self.f_item, value.upper(), color, (r.right - int(22 * u), r.centery), "midright")
                elif not on:
                    self.text(self.f_item, "›", DIM, (r.right - int(22 * u), r.centery), "midright")
                y += row
            if items[i][1]:
                self.text(self.f_text, items[i][1], DIM, (box.centerx, box.bottom - int(36 * u)), "center")
            self.hints((("A", "Select"), ("B", "Back")))
            pygame.display.flip()

        row_y = lambda i, first: box.y + int(86 * u) + (i - first) * row
        first = min(max(0, i - visible + 1), max(0, len(items) - visible))
        shown_y = row_y(i, first)
        while True:
            first = min(max(first, i - visible + 1), i)  # scroll only as far as needed
            target = row_y(i, first)
            # the highlight slides to its row (about 0.1 s), as Batocera's does
            for step in range(1, 7) if shown_y != target else ():
                t = step / 6
                draw(i, first, shown_y + (target - shown_y) * (1 - (1 - t) ** 3))
                pygame.time.wait(16)
            shown_y = target
            draw(i, first, target)
            k = self.nav()
            if k == "back":
                self.sound("back")
                return None
            if k == "ok":
                self.sound("ok")
                return i
            if k in ("up", "down"):
                self.sound("move")
                i = (i + (1 if k == "down" else -1)) % len(items)

    def sound(self, name):
        if self.sfx.get(name):
            self.sfx[name].play()

    def hints(self, hints):
        """Pad-style help along the bottom, centered: round button glyphs with their action."""
        u, (w, h) = self.u, self.win.get_size()
        parts = [(self.f_small.render(k, True, BOTTOM), self.f_text.render(what.upper(), True, FG)) for k, what in hints]
        r = int(15 * u)
        size = lambda g: max(2 * r, g.get_width() + int(14 * u))  # a round glyph, or a key cap for "ESC"
        total = sum(size(g) + int(10 * u) + t.get_width() + int(36 * u) for g, t in parts)
        x, y = (w - total) // 2, h - int(44 * u)
        for glyph, label in parts:
            cap = pygame.Rect(x, y - r, size(glyph), 2 * r)
            pygame.draw.rect(self.win, FG, cap, border_radius=r)
            self.win.blit(glyph, glyph.get_rect(center=cap.center))
            x += cap.width + int(10 * u)
            self.win.blit(label, label.get_rect(midleft=(x, y)))
            x += label.get_width() + int(36 * u)

    def message(self, title, lines, crumb=""):
        self.frame(title, crumb, hints=())
        for n, line in enumerate(lines):
            self.text(self.f_item if n == 0 else self.f_text, line, FG if n == 0 else DIM,
                      (int(60 * self.u), int((150 + 44 * n) * self.u)))
        pygame.display.flip()

    # --- the arcade panel --------------------------------------------------------------------
    def layout(self):
        """Screen position of every panel input: stick on the left, two rows of buttons."""
        u, (w, h) = self.u, self.win.get_size()
        cx, cy = w // 2, int(h * 0.56)
        sx, gap = cx - int(330 * u), int(118 * u)
        pos = {"up": (sx, cy - int(92 * u)), "down": (sx, cy + int(92 * u)),
               "left": (sx - int(92 * u), cy), "right": (sx + int(92 * u), cy),
               "coin": (cx - int(80 * u), cy - int(200 * u)), "start": (cx + int(40 * u), cy - int(200 * u))}
        x0 = cx - int(130 * u)
        for col, (top, bottom) in enumerate((("b1", "b4"), ("b2", "b5"), ("b3", "b6"), ("b7", "b8"))):
            x = x0 + col * gap
            lift = int((0, -18, -18, -6)[col] * u)  # the classic slight curve of a cabinet panel
            pos[top] = (x, cy - int(50 * u) + lift)
            pos[bottom] = (x - int(26 * u), cy + int(70 * u) + lift)
        return pos

    def panel(self, title, keys, selected=None, crumb="", note="", hints=(("Enter", "Change"), ("Esc", "Back"))):
        u = self.u
        self.frame(title, crumb, hints)
        if note:
            self.text(self.f_text, note, DIM, (int(60 * u), int(116 * u)))
        pos = self.layout()
        stick = (pos["up"][0], pos["left"][1])
        pygame.draw.circle(self.win, CARD, stick, int(120 * u))
        pygame.draw.circle(self.win, (12, 12, 18), stick, int(26 * u))
        pygame.draw.circle(self.win, (200, 30, 40), stick, int(40 * u))  # ball top
        r = int(40 * u)
        for p, (x, y) in pos.items():
            on = p == selected
            if p.startswith("b"):
                if on:
                    pygame.draw.circle(self.win, FG, (x, y), r + int(9 * u))
                pygame.draw.circle(self.win, [c // 2 for c in CAPS[p]], (x, y + int(5 * u)), r)
                pygame.draw.circle(self.win, CAPS[p], (x, y), r)
                self.text(self.f_item, LABEL[p], BOTTOM, (x, y), "center")
                label_y = y + r + int(8 * u)
            elif p in ("start", "coin"):
                box = pygame.Rect(0, 0, int(96 * u), int(40 * u))
                box.center = (x, y)
                if on:
                    pygame.draw.rect(self.win, FG, box.inflate(int(14 * u), int(14 * u)), border_radius=int(16 * u))
                pygame.draw.rect(self.win, (90, 96, 120), box, border_radius=int(12 * u))
                self.text(self.f_small, LABEL[p].upper(), FG, box.center, "center")
                label_y = box.bottom + int(6 * u)
            else:
                arrow = {"up": ((0, -1), (-1, 0), (1, 0)), "down": ((0, 1), (-1, 0), (1, 0)),
                         "left": ((-1, 0), (0, -1), (0, 1)), "right": ((1, 0), (0, -1), (0, 1))}[p]
                s = int(16 * u)
                tip, a, b = arrow
                pts = [(x + tip[0] * s, y + tip[1] * s), (x + a[0] * s, y + a[1] * s), (x + b[0] * s, y + b[1] * s)]
                pygame.draw.polygon(self.win, ACCENT if on else FG, pts)
                label_y = y + int(18 * u) if p != "up" else y - int(46 * u)
            pill = self.f_small.render(key_name(keys.get(p)), True, BOTTOM if on else FG)
            box = pill.get_rect(midtop=(x, label_y)).inflate(int(16 * u), int(8 * u))
            pygame.draw.rect(self.win, ACCENT if on else CARD, box, border_radius=int(10 * u))
            self.win.blit(pill, pill.get_rect(center=box.center))
        pygame.display.flip()


def move(pos: dict, current: str, direction: str) -> str:
    """The nearest panel input from current in that direction (cursor moves over the panel)."""
    dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[direction]
    x0, y0 = pos[current]
    best, score = current, None
    for p, (x, y) in pos.items():
        ax, ay = x - x0, y - y0
        along = ax * dx + ay * dy
        if p == current or along <= 0:
            continue
        s = along + 2.5 * abs(ax * dy - ay * dx)  # prefer straight ahead over diagonal
        if score is None or s < score:
            best, score = p, s
    return best


# --- settings files --------------------------------------------------------------------------
def settings_path() -> Path:
    return launcher.data_home() / "settings.yaml"


def save_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def set_key(layer: dict, player: str, panel: str, key: str) -> bool:
    """Bind key to panel for player. A key already on another button swaps with it, so no
    button is left without a key. Esc is never bound: it quits games."""
    if key == "esc":
        return False
    table = layer.setdefault("keyboard", {}).setdefault(player, {})
    current = {**controls.DEFAULT_KEYS.get(player, {}), **table}
    for other, k in current.items():
        if k == key and other != panel:
            table[other] = current.get(panel, "")
    table[panel] = key
    return True


def wizard(scr: Screen, settings: dict, player: str) -> None:
    """Press every panel input in turn on the controller for this player: a pad or panel
    encoder (Arcade1Up, zero-delay, I-PAC in pad mode) or a keyboard encoder. Nothing is saved
    until the result is shown and kept."""
    import copy

    draft = copy.deepcopy(settings.get("controls") or {})
    n = player[1:]
    for panel in controls.PANEL:
        keys = {**controls.DEFAULT_KEYS.get(player, {}), **(draft.get("keyboard", {}).get(player) or {})}
        scr.panel(f"Press {LONG[panel]}", keys, panel, crumb=f"Set up player {n}",
                  note=f"On the controller for player {n}. No such button? Wait {SKIP_SECONDS} seconds.",
                  hints=(("ESC", "Stop here"),))
        got = scr.capture(timeout=SKIP_SECONDS)
        pygame.time.wait(400)  # let go of it: a held stick or button must not answer the next prompt
        if got == ("key", "esc"):
            break
        if got is None:
            continue
        if got[0] == "key":
            set_key(draft, player, panel, got[1])
        else:
            _, guid, name, raw = got
            pad = draft.setdefault("pads", {}).setdefault(guid, {"name": name, "map": {}})
            pad["map"][panel] = raw
    keys = {**controls.DEFAULT_KEYS.get(player, {}), **(draft.get("keyboard", {}).get(player) or {})}
    scr.panel(f"Player {n}: keep this?", keys, None, crumb=f"Set up player {n}",
              note="Enter keeps it. Esc throws it away and keeps your old controls.",
              hints=(("Enter", "Keep"), ("Esc", "Discard")))
    while (k := scr.nav()) not in ("ok", "back"):
        pass
    if k == "ok":
        settings["controls"] = draft
        save_yaml(settings_path(), settings)


def pick_player(scr: Screen, crumb: str) -> str | None:
    pi = scr.menu("Which player?", [(f"Player {i}", ("Keyboard and pad" if i <= 2 else "Pad")) 
                                    for i in range(1, controls.PLAYERS + 1)], crumb)
    return None if pi is None else f"p{pi + 1}"


def edit_keys(scr: Screen, layer: dict, title: str, save) -> None:
    player = pick_player(scr, title)
    if player is None:
        return
    current = "b1"
    while True:
        keys = {**controls.DEFAULT_KEYS.get(player, {}), **(layer.get("keyboard", {}).get(player) or {})}
        scr.panel(f"Player {player[1:]} keys", keys, current, crumb=title,
                  note="Move to a button, press Enter, then press its new key. Saved as you go.")
        k = scr.nav()
        if k == "back":
            return
        if k == "ok":
            scr.panel(f"Press the new key for {LONG[current]}", keys, current, crumb=title,
                      note=f"Waiting {SKIP_SECONDS} seconds...", hints=(("ESC", "Cancel"),))
            got = scr.capture(keyboard_only=True, timeout=SKIP_SECONDS)
            if got and set_key(layer, player, current, got[1]):
                save()
        else:
            scr.sound("move")
            current = move(scr.layout(), current, k)


FEEDBACK_DEFAULTS = feedback.DEFAULT
GAINS = [25, 50, 75, 100]


def feedback_menu(scr: Screen, settings: dict, save) -> None:
    """Force feedback, cabinet outputs and light guns: settings.yaml `feedback`, read by the launcher."""
    fb = settings.setdefault("feedback", {})
    for group, values in FEEDBACK_DEFAULTS.items():
        fb[group] = {**values, **(fb.get(group) or {})}
    onoff = lambda v: "On" if v else "Off"
    rows = [("ffb", "enabled", "Force feedback", "Wheels and guns that push back"),
            ("ffb", "gain", "Force feedback strength", "Enter: 25, 50, 75 or 100%"),
            ("outputs", "enabled", "Cabinet outputs", "Lamps, recoil and drive board on TCP {port}, for MAMEHooker"),
            ("ffb", "constant", "Steering force", "Wheel push from the road and crashes, % of strength"),
            ("ffb", "spring", "Centering spring", "Pull back to the center, % of strength"),
            ("ffb", "damper", "Damper", "Heavy steering, % of strength"),
            ("ffb", "vibration", "Rumble", "Shaking (and pad rumble), % of strength"),
            ("ffb", "invert", "Reverse force direction", "Turn on if the wheel pushes the wrong way"),
            ("guns", "enabled", "Light guns", "Use a light gun or the mouse as a gun"),
            ("guns", "recoil", "Gun recoil", "Recoil on guns that have it"),
            ("guns", "recoil_ms", "Recoil strength", "How long each recoil kick lasts")]
    steps = {"gain": GAINS, "recoil_ms": [5, 10, 20, 40], **{e: [0, 50, 100, 150, 200] for e in feedback.EFFECTS}}
    unit = lambda k: " ms" if k == "recoil_ms" else "%"
    i = 0
    while True:
        items = [(f"{name}: {fb[g][k]}{unit(k)}" if k in steps else f"{name}: {onoff(fb[g][k])}", desc.format(**fb[g]))
                 for g, k, name, desc in rows]
        items.append(("Watch outputs live", "Start a game, then see its lamps, recoil and force feedback here"))
        i = scr.menu("Force feedback & outputs", items, "Controls", start=i)
        if i is None:
            return
        if i == len(rows):
            from . import outputs
            outputs.view(outputs.Hub(port=int(fb["outputs"]["port"])).start(), screen=scr)
            continue
        g, k = rows[i][:2]
        if k in steps:  # a hand-set value outside the steps goes back to the first
            st = steps[k]
            fb[g][k] = st[(st.index(fb[g][k]) + 1) % len(st)] if fb[g][k] in st else st[0]
        else:
            fb[g][k] = not fb[g][k]
        save()


def type_text(scr, title, value, crumb):
    """Typed text (keyboard): Enter keeps it, Esc cancels (None)."""
    value = str(value or "")
    while True:
        scr.message(title, [value + "_", "Type, then Enter. Esc cancels."], crumb)
        for e in scr.events():
            if e.type != pygame.KEYDOWN:
                continue
            if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return value
            if e.key == pygame.K_ESCAPE:
                return None
            if e.key == pygame.K_BACKSPACE:
                value = value[:-1]
            elif e.unicode and e.unicode.isprintable():
                value += e.unicode
        pygame.time.wait(10)


def game_settings_menu(scr):
    from . import game_settings, library
    games = game_settings.games(library.settings()["roms"])
    if not games:
        scr.message("No games yet", ["Add a game folder under Game library first."], "Game settings")
        scr.nav()
        return
    gi = 0
    while True:
        gi = scr.menu("Which game?", [g[0] for g in games], "Game settings", start=gi or 0)
        if gi is None:
            return
        name, path, profile = games[gi]
        opts = game_settings.options_for(profile)
        system = launcher.load_data("systems.yaml").get(profile["system"], {})
        if profile.get("emulator", system.get("emulator")) == "windowsarcadeloader":
            opts = [None, *opts]  # None: the test menu action
        if not opts:
            scr.message(name, ["This game has no settings of its own here.",
                               "Its emulator's own menu has them (MAME: Tab, RetroArch: F1)."], "Game settings")
            scr.nav()
            continue
        i = 0
        while True:
            items = [("Open the test menu", "The operator menu: coins, sound, calibration... F2 / R3 if it doesn't open")
                     if o is None else (f"{o.label}: {o.show(o.get(profile))}", o.description) for o in opts]
            i = scr.menu(name, items, "Game settings", start=i)
            if i is None:
                break
            o = opts[i]
            if o is None:
                try:
                    launcher.run(launcher.prepare(profile, test_menu=True))
                except launcher.LaunchError as e:
                    scr.message("The game can't start", [str(e)], name)
                    scr.nav()
                continue
            value = type_text(scr, o.label, o.get(profile), name) if o.kind == "text" else o.next(o.get(profile))
            if value is not None:
                o.set(profile, value)
                game_settings.save(path, profile)


def pick_folder(scr, crumb):
    """Browse to a folder with the arrows; the chosen folder, or None."""
    here = None  # None: the drives (Windows) or / and home
    while True:
        if here is None:
            roots = [Path.home()] + ([Path(f"{d}:/") for d in "CDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{d}:/").exists()]
                                     if launcher.host_os() == "windows" else [Path("/")])
            dirs, items = roots, [str(r) for r in roots]
        else:
            try:
                dirs = sorted((d for d in here.iterdir() if d.is_dir() and not d.name.startswith(".")),
                              key=lambda d: d.name.lower())
            except OSError:
                dirs = []
            items = [("Use this folder", str(here)), ("Up one folder", "")] + [d.name for d in dirs]
        i = scr.menu("Choose a game folder", items, crumb)
        if i is None:
            return None
        if here is None:
            here = dirs[i]
        elif i == 0:
            return here
        elif i == 1:
            here = None if here.parent == here else here.parent
        else:
            here = dirs[i - 2]


def library_menu(scr):
    from . import esde, library
    from .__main__ import profile_names, sync_library
    choice = 0
    while True:
        folders = library.settings()["folders"]
        choice = scr.menu("Game library", start=choice or 0, items=[
            ("Add a game folder", "Games are linked into the menu, never copied or changed"),
            ("Refresh games and art", "Find new games and download box art, screenshots and title screens"),
            *[(f, "A library folder") for f in folders]])
        if choice is None:
            return
        if choice == 0:
            folder = pick_folder(scr, "Game library")
            if folder is None:
                continue
            library.add_folder(folder)
        if choice in (0, 1):
            scr.message("Updating the library", ["Finding games and art...", "This can take a few minutes the first time."],
                        "Game library")
            try:
                exe = launcher.find_exe("es-de", launcher.load_data("emulators.yaml")["es-de"], launcher.host_os())
            except launcher.LaunchError:
                exe = None
            sync_library(esde.default_path(exe), None, profile_names(launcher.data_home() / "profiles"), art=True)
            scr.message("Library updated", ["New games and art are in the menu.", "Restart the menu to see them."],
                        "Game library")
            scr.nav()


def open_wal_setup(scr):
    """windowsarcadeloader's own tool: wheel calibration (all its games read wheels through it),
    the shifter and gun mapping per game."""
    import subprocess
    try:
        exe = launcher.find_exe("windowsarcadeloader", launcher.load_data("emulators.yaml")["windowsarcadeloader"],
                                launcher.host_os())
    except launcher.LaunchError as e:
        scr.message("Not installed", [str(e)], "Wheel, shifter & gun setup")
        scr.nav()
        return
    scr.message("Wheel, shifter & gun setup", ["Opening the setup tool:", "Wheel calibration: calibrate wheels and pedals.",
                                               "A game's Controls: map a shifter or a gun.", "Close it to come back here."])
    subprocess.call([str(exe), "gui", "--root", str(exe.parent)], cwd=exe.parent)


def players_menu(scr, settings, save):
    """Pin a device (wheel, gun, pad) to a player: windowsarcadeloader's input.devices, every game."""
    devices = settings.setdefault("wal", {}).setdefault("input", {}).setdefault("devices", {})
    while True:
        names = sorted({j.get_name() for j in scr.pads.values()} | set(devices))
        if not names:
            scr.message("No controllers", ["Connect a wheel, gun or pad first."], "Controllers per player")
            scr.nav()
            return
        show = lambda n: f"Player {devices[n]['player']}" if n in devices else "In connection order"
        i = scr.menu("Controllers per player", [(f"{n}: {show(n)}", "Enter: next player") for n in names], "Controls")
        if i is None:
            return
        n = names[i]
        player = devices.get(n, {}).get("player", 0) + 1
        if player > 4:
            devices.pop(n, None)
        else:
            devices[n] = {**devices.get(n, {}), "player": player}
        save()


def first_run(size=None) -> None:
    """The first start: controller, game folder, emulators, then the menu. Each step can be skipped."""
    scr = Screen(size)
    settings = launcher.user_settings()
    steps = ["Set up your controller", "Add your games", "Download emulators", "Done: open the menu"]
    step = 0
    while step < len(steps) - 1:
        i = scr.menu("Welcome to TeknoArcade", [(f"{n + 1}. {s}", "Next step" if n == step else "")
                                                 for n, s in enumerate(steps)], "First start", start=step)
        if i is None or i == len(steps) - 1:
            break
        if i == 0:
            wizard(scr, settings, "p1")
        elif i == 1:
            folder = pick_folder(scr, "First start")
            if folder:
                from . import library
                library.add_folder(folder)
        elif i == 2:
            from . import installer
            scr.message("Downloading emulators", ["From each project's official site.", "This can take a few minutes."],
                        "First start")
            problems = installer.setup()
            scr.message("Emulators", problems or ["All installed."], "First start")
            scr.nav()
        step = max(step, i + 1)
    settings = launcher.user_settings()  # what the steps saved
    settings["setup_done"] = True
    save_yaml(settings_path(), settings)


# Material Icons code points (data/fonts): the small picture left of a Settings row
ICONS = {"controls": 0xea28, "keyboard": 0xe312, "tune": 0xe429, "bolt": 0xea0b, "library": 0xe413,
         "players": 0xe7fb, "wheel": 0xea2d, "lan": 0xeb2f, "update": 0xe62a, "reset": 0xf053,
         "help": 0xe868, "download": 0xf090, "apps": 0xe5c3}


def update_label() -> str:
    from .installer import update_available
    repo = Path(__file__).resolve().parent.parent
    return "Update available!" if (repo / ".git").exists() and update_available(repo) else "Update TeknoArcade"


def controls_menu(scr, settings, save) -> None:
    """Everything about buttons: one controller, keys per emulator or game, who is which player."""
    choice = 0
    while True:
        choice = scr.menu("Controls", start=choice or 0, crumb="Settings", items=[
            ("Set up a controller", "Arcade panel, Arcade1Up encoder or gamepad: press each button once", "controls"),
            ("Keys for all emulators", "One layout for every game", "keyboard"),
            ("Keys for one emulator", "Only that emulator's games", "keyboard"),
            ("Keys for one game", "Just this game", "keyboard"),
            ("Controllers per player", "Which wheel, gun or pad is player 1, 2, 3 or 4", "players"),
            ("Wheel, shifter & gun setup", "Calibrate a wheel and pedals, map a shifter or a gun (PC arcade games)", "wheel"),
            ("Reset to defaults", "Back to the standard arcade keys", "reset")])
        if choice is None:
            return
        if choice == 0:
            player = pick_player(scr, "Set up a controller")
            if player:
                wizard(scr, settings, player)
        elif choice == 1:
            edit_keys(scr, settings.setdefault("controls", {}), "All emulators", save)
        elif choice == 2:
            ids = list(launcher.load_data("emulators.yaml"))
            ei = scr.menu("Which emulator?", ids, "Keys for one emulator")
            if ei is not None:
                layer = settings.setdefault("emulator_controls", {}).setdefault(ids[ei], {})
                edit_keys(scr, layer, ids[ei], save)
        elif choice == 3:
            paths = sorted((launcher.data_home() / "profiles").glob("*.yaml"))
            if not paths:
                scr.message("No games yet", ["Add your games first.", "Then they show up here."], "Keys for one game")
                scr.nav()
                continue
            gi = scr.menu("Which game?", [p.stem.replace("-", " ").title() for p in paths], "Keys for one game")
            if gi is not None:
                profile = yaml.safe_load(paths[gi].read_text(encoding="utf-8")) or {}
                if not isinstance(profile.get("controls"), dict):
                    profile["controls"] = {}  # was "native": editing keys turns the layout on for it
                edit_keys(scr, profile["controls"], paths[gi].stem, lambda: save_yaml(paths[gi], profile))
        elif choice == 4:
            players_menu(scr, settings, save)
        elif choice == 5:
            open_wal_setup(scr)
        elif choice == 6:
            if scr.menu("Reset every control setting?", ["No", "Yes, reset"], "Reset") == 1:
                settings.pop("controls", None)
                settings.pop("emulator_controls", None)
                save()


PAGES = ["controls", "feedback", "library", "games", "emulators", "lan", "troubleshooting", "update"]


def main(size=None, page: str | None = None) -> int:
    """TeknoArcade's Settings: the one place for all of its settings, one row each. With page (the
    menu's own Settings rows open one), just that page, then back to the menu."""
    scr = Screen(size)
    settings = launcher.user_settings()
    save = lambda: save_yaml(settings_path(), settings)
    update = update_label() if page in (None, "update") else ""  # it asks GitHub: only when shown
    choice = 0
    while True:
        choice = PAGES.index(page) if page else scr.menu("Settings", start=choice or 0, items=[
            ("Controls", "Controllers, keys, wheels and guns, players", "controls"),
            ("Force feedback & outputs", "Wheel force feedback, cabinet lamps and recoil, light guns", "bolt"),
            ("Game library", "Your game folders, with box art, screenshots and title screens", "library"),
            ("Game settings", "Free play, volume, screen, cheats, linked cabinets... for one game", "tune"),
            ("Emulators", "Install the emulators that are missing, from their official sites", "download"),
            ("Linked cabinets (LAN)", "Let the emulators through the Windows firewall, for linked games", "lan"),
            ("Troubleshooting", "What happened the last time a game started", "help"),
            (update, "Get the newest TeknoArcade", "update")])  # Esc / B leaves
        if choice is None:
            return 0
        if page and choice == 7 and update != "Update available!":
            scr.message("Update", ["TeknoArcade is up to date."], "Update")
            scr.nav()
            return 0
        if choice == 0:
            controls_menu(scr, settings, save)
        elif choice == 1:
            feedback_menu(scr, settings, save)
        elif choice == 2:
            library_menu(scr)
        elif choice == 3:
            game_settings_menu(scr)
        elif choice == 4:
            if scr.menu("Download and install the missing emulators?", ["No", "Yes, install"], "Emulators") == 1:
                from .installer import setup
                scr.message("Emulators", ["Downloading... this can take a few minutes."], "Emulators")
                problems = setup(log=lambda m: None)
                scr.message("Emulators", ["All installed."] if not problems else [p[:110] for p in problems[:12]], "Emulators")
                scr.nav()
        elif choice == 5:
            from .installer import allow_lan
            try:
                done = allow_lan(log=lambda m: None)
                lines = [f"Allowed: {', '.join(done)}" if done else "Nothing to do here.",
                         "Windows asked for permission; the rules are named TeknoArcade ..."]
            except Exception as e:  # declined the prompt, or no PowerShell
                lines = ["The firewall rules weren't added.", str(e)[:110]]
            scr.message("Linked cabinets", lines, "LAN")
            scr.nav()
        elif choice == 6:
            log = launcher.log_path()
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()[-14:] if log.exists() else \
                ["No game has been started yet."]
            scr.message("Last game start", [line[:110] for line in lines], "Troubleshooting")
            scr.nav()
        elif choice == 7:
            import subprocess
            repo = Path(__file__).resolve().parent.parent
            ok = (repo / ".git").exists() and subprocess.call(["git", "-C", str(repo), "pull", "--ff-only"]) == 0
            scr.message("Update", ["Updated. Restart TeknoArcade to use it." if ok else
                                   "Couldn't update. Run: python -m teknoarcade update"], "Update")
            scr.nav()
        if page:
            return 0
