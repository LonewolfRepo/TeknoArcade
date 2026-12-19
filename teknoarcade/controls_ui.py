"""Full-screen message window (pygame) shown between the menu and a game: a runtime to install, a game
that failed to start. Settings live in the menu itself (settings_api.py); this is not a settings screen."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pygame
import yaml

from . import controls, feedback, launcher
from .controls import KEY_NAMES, LONG, key_name, save_yaml, set_key, settings_path  # noqa: F401

LABEL = {"b1": "B1", "b2": "B2", "b3": "B3", "b4": "B4", "b5": "B5", "b6": "B6", "b7": "B7", "b8": "B8",
         "up": "Up", "down": "Down", "left": "Left", "right": "Right", "start": "Start", "coin": "Coin"}
TOP, BOTTOM = (22, 26, 44), (6, 7, 12)
CARD, CARD_HI, FG, DIM, ACCENT = (34, 39, 62), (255, 176, 32), (240, 242, 248), (140, 146, 170), (255, 176, 32)
# arcade button caps, by position
CAPS = {"b1": (226, 60, 60), "b2": (250, 200, 40), "b3": (60, 190, 90), "b7": (60, 130, 230),
        "b4": (226, 60, 60), "b5": (250, 200, 40), "b6": (60, 190, 90), "b8": (60, 130, 230)}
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


class Screen:
    def __init__(self, size=None):
        pygame.init()
        pygame.joystick.init()
        flags = pygame.FULLSCREEN if size is None else 0
        self.win = pygame.display.set_mode(size or (0, 0), flags)
        pygame.display.set_caption("TeknoArcade")
        if sys.platform == "win32":  # started from the menu: come in front of it, or it waits on a hidden screen
            try:
                import ctypes
                hwnd = pygame.display.get_wm_info()["window"]
                ctypes.windll.user32.ShowWindow(hwnd, 5)
                ctypes.windll.user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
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

    def nav(self, timeout=None):
        """Blocks for one of: up, down, left, right, ok, back ('back' once timeout seconds pass)."""
        end = time.monotonic() + timeout if timeout else None
        keys = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
                pygame.K_RETURN: "ok", pygame.K_KP_ENTER: "ok", pygame.K_ESCAPE: "back", pygame.K_BACKSPACE: "back",
                pygame.K_LSHIFT: "ok", pygame.K_z: "back"}  # P1's B4 / B5 on an I-PAC: the menu's OK / Back
        while end is None or time.monotonic() < end:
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
        return "back"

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
        x, y, room = int(60 * self.u), int(150 * self.u), self.win.get_width() - int(120 * self.u)
        for n, line in enumerate(lines):
            font = self.f_item if n == 0 else self.f_text
            out = []
            for word in line.split(" "):  # wrap to the screen's width, by the font's own measure
                if out and font.size(f"{out[-1]} {word}")[0] <= room:
                    out[-1] += f" {word}"
                else:
                    out.append(word)
            for part in out or [""]:
                self.text(font, part, FG if n == 0 else DIM, (x, y))
                y += int(44 * self.u)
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
