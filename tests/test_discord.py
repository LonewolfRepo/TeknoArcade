import json
import socket
import struct
import threading

import pytest

from teknoarcade import discord
from teknoarcade.discord import Presence


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="unix socket fake")
def test_presence_handshake_and_activity(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr("sys.platform", "linux")
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "discord-ipc-0"))
    server.listen(1)
    got = []

    def discord():
        conn, _ = server.accept()
        f = conn.makefile("rwb", buffering=0)
        for _ in range(2):
            op, size = struct.unpack("<ii", f.read(8))
            got.append((op, json.loads(f.read(size))))
            reply = b"{}"
            f.write(struct.pack("<ii", 1, len(reply)) + reply)

    t = threading.Thread(target=discord)
    t.start()
    p = Presence("123")
    assert p.set("Contra", "Nintendo Entertainment System")
    t.join(5)
    p.close()
    assert got[0] == (0, {"v": 1, "client_id": "123"})
    assert got[1][1]["args"]["activity"]["details"] == "Contra"


def test_no_discord_running_is_quiet(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(Presence, "_open", lambda self: (_ for _ in ()).throw(FileNotFoundError()))
    assert Presence("123").set("Contra", "NES") is False


def test_only_shown_when_switched_on(monkeypatch):
    shown = []
    monkeypatch.setattr(Presence, "set", lambda self, *what: shown.append((self.client_id, *what)))
    for settings in ({}, {"discord": {"client_id": 5}}, {"discord": {"client_id": 5, "show": True}}):
        with discord.playing(settings, "Contra", "NES"):
            pass
    assert shown == [("5", "Contra", "NES")]
