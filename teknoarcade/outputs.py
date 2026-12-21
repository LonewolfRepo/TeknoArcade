"""Outputs hub: reads a game's cabinet outputs (lamps, gun recoil, drive board, force feedback)
from MAME's network protocol, which MAME (`-output network`) and windowsarcadeloader
(WAL_OUTPUTS) serve on TCP port 8000, one `name = value` line each (CR-terminated).

`teknoarcade outputs` shows them live on screen, so they can be checked without hardware, and
can forward each change to an LED board on a serial port (an Arduino reading `name=value\\n`)."""
from __future__ import annotations

import socket
import threading
import time


def parse(buffer: str) -> tuple[list[tuple[str, str]], str]:
    """Complete `name = value` lines in buffer, and the unfinished rest."""
    *lines, rest = buffer.replace("\n", "\r").split("\r")
    found = []
    for line in lines:
        name, sep, value = line.partition("=")
        if sep and name.strip():
            found.append((name.strip(), value.strip()))
    return found, rest


class Hub:
    """Keeps the latest value of every output; reconnects while the game restarts."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8000, on_change=None):
        self.host, self.port, self.on_change = host, port, on_change
        self.values: dict[str, str] = {}
        self.changed: dict[str, float] = {}  # name -> time of its last change, for flashes
        self.connected = False
        self._stop = threading.Event()

    def start(self) -> "Hub":
        threading.Thread(target=self._run, name="outputs", daemon=True).start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                with socket.create_connection((self.host, self.port), timeout=2) as sock:
                    sock.settimeout(0.5)
                    self.connected, rest = True, ""
                    while not self._stop.is_set():
                        try:
                            data = sock.recv(4096)
                        except socket.timeout:
                            continue
                        if not data:
                            break  # the game quit: wait for the next one
                        found, rest = parse(rest + data.decode("ascii", "replace"))
                        for name, value in found:
                            self.set(name, value)
            except OSError:
                pass
            self.connected = False
            self._stop.wait(1)

    def set(self, name: str, value: str) -> None:
        if name in ("mame_start", "mame_stop"):
            self.values.clear()  # a new game: its own outputs
        if self.values.get(name) != value:
            self.values[name] = value
            self.changed[name] = time.monotonic()
            if self.on_change:
                try:
                    self.on_change(name, value)
                except OSError:
                    pass  # an unplugged LED board must not drop the game's connection


def serial_sink(port: str, baud: int = 115200):
    """on_change for an LED board on a serial port (needs pyserial)."""
    import serial  # optional: pip install pyserial

    link = serial.Serial(port, baud, timeout=0)
    return lambda name, value: link.write(f"{name}={value}\n".encode("ascii", "replace"))


def view(hub: Hub, size=None, screen=None) -> int:
    """Full-screen live view: every output as a lamp (on / off) or a level bar."""
    import pygame

    from .controls_ui import ACCENT, CARD, DIM, FG, Screen

    scr = screen or Screen(size)
    u = scr.u
    clock = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE) or \
                    (e.type == pygame.JOYBUTTONDOWN and e.button == 1):
                hub.stop()
                return 0
        scr.frame("Outputs", "Force feedback and outputs", hints=(("Esc", "Back"),))
        status = (f"Connected to the game on port {hub.port}" if hub.connected else
                  f"Waiting for a game with outputs on (port {hub.port})...")
        scr.text(scr.f_text, status, DIM, (int(60 * u), int(116 * u)))
        w, _ = scr.win.get_size()
        cols = max(1, (w - int(120 * u)) // int(230 * u))
        now = time.monotonic()
        for i, (name, value) in enumerate(sorted(list(hub.values.items()))):  # list(): one step, while the reader thread adds
            x = int(60 * u) + (i % cols) * int(230 * u)
            y = int(160 * u) + (i // cols) * int(76 * u)
            box = pygame.Rect(x, y, int(216 * u), int(64 * u))
            pygame.draw.rect(scr.win, CARD, box, border_radius=int(12 * u))
            try:
                level = float(value)
            except ValueError:
                level = 0.0
            flash = now - hub.changed.get(name, 0) < 0.15  # recoil pulses are short: keep them visible
            lit = level != 0 or flash
            centre = (box.x + int(30 * u), box.centery)
            pygame.draw.circle(scr.win, ACCENT if lit else (70, 74, 92), centre, int(15 * u))
            scr.text(scr.f_small, name[:18], FG, (box.x + int(56 * u), box.y + int(10 * u)))
            scr.text(scr.f_small, value[:12], DIM, (box.x + int(56 * u), box.y + int(34 * u)))
        if not hub.values and hub.connected:
            scr.text(scr.f_item, "No outputs yet: they appear as the game uses them.", FG, (int(60 * u), int(170 * u)))
        pygame.display.flip()
        clock.tick(30)
