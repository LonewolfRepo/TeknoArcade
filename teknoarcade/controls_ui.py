"""Full-screen controls screen, driven by keyboard or any pad / arcade panel.

Up/Down move, Enter or pad button 1 picks, Esc or pad button 2 goes back."""
from __future__ import annotations

import time
from pathlib import Path

import pygame
import yaml

from . import controls, launcher

LABEL = {"b1": "B1 (top 1)", "b2": "B2 (top 2)", "b3": "B3 (top 3)", "b4": "B4 (bottom 1)",
         "b5": "B5 (bottom 2)", "b6": "B6 (bottom 3)", "b7": "B7 (top 4)", "b8": "B8 (bottom 4)",
         "up": "Up", "down": "Down", "left": "Left", "right": "Right", "start": "Start", "coin": "Coin"}
BG, FG, DIM, HI = (16, 18, 28), (235, 235, 240), (130, 135, 150), (255, 190, 40)
SKIP_SECONDS = 6


class Screen:
    def __init__(self, size=None):
        pygame.init()
        pygame.joystick.init()
        flags = pygame.FULLSCREEN if size is None else 0
        self.win = pygame.display.set_mode(size or (0, 0), flags)
        pygame.display.set_caption("TeknoArcade controls")
        h = self.win.get_height()
        self.big, self.font = pygame.font.Font(None, h // 12), pygame.font.Font(None, h // 20)
        self.pads = {}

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
        """Blocks for one of: up, down, ok, back."""
        while True:
            for e in self.events():
                if e.type == pygame.KEYDOWN:
                    k = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_RETURN: "ok",
                         pygame.K_KP_ENTER: "ok", pygame.K_ESCAPE: "back", pygame.K_BACKSPACE: "back"}.get(e.key)
                    if k:
                        return k
                elif e.type == pygame.JOYHATMOTION and e.value[1]:
                    return "up" if e.value[1] > 0 else "down"
                elif e.type == pygame.JOYAXISMOTION and e.axis == 1 and abs(e.value) > 0.6:
                    return "up" if e.value < 0 else "down"
                elif e.type == pygame.JOYBUTTONDOWN and e.button in (0, 1):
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
    def page(self, title, lines, selected=None, hint=""):
        w, h = self.win.get_size()
        self.win.fill(BG)
        self.win.blit(self.big.render(title, True, FG), (w // 12, h // 12))
        y = h // 4
        for i, line in enumerate(lines):
            color = HI if i == selected else FG
            label, _, value = line.partition("\t")  # "label\tvalue": value in a second column
            self.win.blit(self.font.render(("> " if i == selected else "  ") + label, True, color), (w // 12, y))
            if value:
                self.win.blit(self.font.render(value, True, color), (w // 12 + w // 3, y))
            y += self.font.get_height() + 6
        self.win.blit(self.font.render(hint, True, DIM), (w // 12, h - h // 8))
        pygame.display.flip()

    def menu(self, title, items, hint="Enter / button 1: choose    Esc / button 2: back"):
        """Index of the chosen item, or None for back."""
        i = 0
        while True:
            self.page(title, [str(x) for x in items], i, hint)
            k = self.nav()
            if k == "back":
                return None
            if k == "ok":
                return i
            i = (i + (1 if k == "down" else -1)) % len(items)


# --- settings files --------------------------------------------------------------------------
def settings_path() -> Path:
    return launcher.data_home() / "settings.yaml"


def save_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def set_key(layer: dict, player: str, panel: str, key: str) -> None:
    """Bind key to panel for player; a key moved from another button of that player is cleared."""
    table = layer.setdefault("keyboard", {}).setdefault(player, {})
    for other, k in {**controls.DEFAULT_KEYS.get(player, {}), **table}.items():
        if k == key and other != panel:
            table[other] = ""
    table[panel] = key


def wizard(scr: Screen, settings: dict, player: str) -> None:
    """Press every panel input in turn on the controller for this player: a pad or panel
    encoder (Arcade1Up, zero-delay, I-PAC in pad mode) or a keyboard encoder."""
    layer = settings.setdefault("controls", {})
    n = player[1:]
    for panel in controls.PANEL:
        scr.page(f"Player {n}: press {LABEL[panel]}",
                 [f"Press {LABEL[panel]} on the controller for player {n}.",
                  f"No such button? Wait {SKIP_SECONDS} seconds to skip it."],
                 hint="B1-B3: top row left to right.  B4-B6: bottom row.  B7/B8: a 4th column.")
        got = scr.capture(timeout=SKIP_SECONDS)
        pygame.time.wait(400)  # let go of it: a held stick or button must not answer the next prompt
        if got is None:
            continue
        if got[0] == "key":
            set_key(layer, player, panel, got[1])
        else:
            _, guid, name, raw = got
            pad = layer.setdefault("pads", {}).setdefault(guid, {"name": name, "map": {}})
            pad["map"][panel] = raw
    save_yaml(settings_path(), settings)


def edit_keys(scr: Screen, layer: dict, title: str, save) -> None:
    pi = scr.menu(f"{title}: which player?", [f"Player {i}" for i in range(1, controls.PLAYERS + 1)])
    if pi is None:
        return
    player = f"p{pi + 1}"
    i = 0
    while True:
        keys = {**controls.DEFAULT_KEYS.get(player, {}), **(layer.get("keyboard", {}).get(player) or {})}
        lines = [f"{LABEL[p]}\t{keys.get(p) or '-'}" for p in controls.PANEL]
        scr.page(f"{title}, player {pi + 1}", lines, i, "Enter: press a new key    Esc: back (saved)")
        k = scr.nav()
        if k == "back":
            return
        if k == "ok":
            scr.page(f"Press the key for {LABEL[controls.PANEL[i]]}", [], hint=f"Wait {SKIP_SECONDS} s to cancel")
            got = scr.capture(keyboard_only=True, timeout=SKIP_SECONDS)
            if got:
                set_key(layer, player, controls.PANEL[i], got[1])
                save()
        else:
            i = (i + (1 if k == "down" else -1)) % len(controls.PANEL)


def main(size=None) -> int:
    scr = Screen(size)
    settings = launcher.user_settings()
    save = lambda: save_yaml(settings_path(), settings)
    while True:
        choice = scr.menu("TeknoArcade controls", [
            "Set up a controller or arcade panel (press each button)",
            "Keys for all emulators",
            "Keys for one emulator",
            "Keys for one game",
            "Reset all controls to the defaults",
            "Exit"])
        if choice in (None, 5):
            return 0
        if choice == 0:
            pi = scr.menu("Set up which player?", [f"Player {i}" for i in range(1, controls.PLAYERS + 1)])
            if pi is not None:
                wizard(scr, settings, f"p{pi + 1}")
        elif choice == 1:
            edit_keys(scr, settings.setdefault("controls", {}), "All emulators", save)
        elif choice == 2:
            ids = list(launcher.load_data("emulators.yaml"))
            ei = scr.menu("Which emulator?", ids)
            if ei is not None:
                layer = settings.setdefault("emulator_controls", {}).setdefault(ids[ei], {})
                edit_keys(scr, layer, ids[ei], save)
        elif choice == 3:
            paths = sorted((launcher.data_home() / "profiles").glob("*.yaml"))
            if not paths:
                scr.page("No games yet", ["Run 'teknoarcade scan <roms folder>' first."], hint="Any key: back")
                scr.nav()
                continue
            gi = scr.menu("Which game?", [p.stem for p in paths])
            if gi is not None:
                profile = yaml.safe_load(paths[gi].read_text(encoding="utf-8")) or {}
                edit_keys(scr, profile.setdefault("controls", {}), paths[gi].stem,
                          lambda: save_yaml(paths[gi], profile))
        elif choice == 4:
            if scr.menu("Reset every control setting?", ["No", "Yes, reset"]) == 1:
                settings.pop("controls", None)
                settings.pop("emulator_controls", None)
                save()
