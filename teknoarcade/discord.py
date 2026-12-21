"""Discord status ("Playing Contra, NES") while a game runs, through the Discord app's local IPC.
Off unless settings.yaml has `discord: {client_id: <your Discord application's id>}` (any app made at
discord.com/developers works: its name is what Discord shows above the game)."""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import time
import uuid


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
                "activity": {"details": details, "state": state, "timestamps": {"start": int(time.time())}}}})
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
