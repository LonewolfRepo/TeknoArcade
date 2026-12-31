"""Discord status ("Playing Contra, NES") while a game runs, through the Discord app's local IPC.
Off until Settings > Players > Show My Game In Discord. Friends see it on the account the Discord app is signed in
to. `discord: {client_id: ...}` in settings.yaml uses another Discord application (discord.com/developers): its name
is what Discord shows above the game."""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading
import time
import uuid
from contextlib import contextmanager

CLIENT_ID = "1588288138818887885"  # TeknoArcade's Discord application: its public id, never its secret


def client_id(settings: dict) -> str:
    return str((settings.get("discord") or {}).get("client_id") or CLIENT_ID)


@contextmanager
def playing(settings: dict, game: str, system: str):
    """Discord shows the game while this lasts, if it's switched on. Discord never holds up the game's start."""
    if not (client_id(settings) and (settings.get("discord") or {}).get("show")):
        yield
        return
    presence = Presence(client_id(settings))
    ask = threading.Thread(target=presence.set, args=(game, system), daemon=True)
    ask.start()
    try:
        yield
    finally:
        ask.join(1)
        if not ask.is_alive():  # still waiting for Discord: the connection ends with this process
            presence.close()


class Presence:
    def __init__(self, client_id: str):
        self.client_id, self.conn = str(client_id), None

    def _open(self):
        if sys.platform.startswith("win"):
            return open(r"\\?\pipe\discord-ipc-0", "r+b", buffering=0)
        base = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"
        s = socket.socket(socket.AF_UNIX)
        s.connect(os.path.join(base, "discord-ipc-0"))
        return s.makefile("rwb", buffering=0)

    def _send(self, op: int, payload: dict) -> dict:
        data = json.dumps(payload).encode()
        self.conn.write(struct.pack("<ii", op, len(data)) + data)
        _, size = struct.unpack("<ii", self._read(8))
        return json.loads(self._read(size))

    def _read(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:  # an unbuffered pipe or socket can return part of it
            chunk = self.conn.read(n - len(buf))
            if not chunk:
                raise OSError("Discord closed the connection")
            buf += chunk
        return buf

    def set(self, details: str, state: str) -> bool:
        """True if Discord shows it; False (quietly) when Discord isn't running."""
        try:
            if self.conn is None:
                self.conn = self._open()
                self._send(0, {"v": 1, "client_id": self.client_id})
            self._send(1, {"cmd": "SET_ACTIVITY", "nonce": str(uuid.uuid4()), "args": {
                "pid": os.getpid(),
                # 2: "Playing <details>" in the friends list, not the application's name
                "activity": {"details": details[:128], "state": state[:128], "status_display_type": 2, "timestamps": {"start": int(time.time())}}}})
            return True
        except (OSError, ValueError, struct.error):
            self.conn = None
            return False

    def close(self) -> None:
        if self.conn:
            try:
                self.conn.close()  # Discord clears the status when the connection ends
            except OSError:
                pass
            self.conn = None
