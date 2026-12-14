import socket
import time

from teknoarcade import outputs


def test_parse_keeps_unfinished_line():
    found, rest = outputs.parse("mame_start = sf2\rlamp0 = 1\rlamp1 =")
    assert found == [("mame_start", "sf2"), ("lamp0", "1")]
    assert rest == "lamp1 ="


def test_hub_reads_a_mame_style_server():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    seen = []
    hub = outputs.Hub(port=server.getsockname()[1], on_change=lambda n, v: seen.append((n, v))).start()
    conn, _ = server.accept()
    conn.sendall(b"mame_start = sf2\rGun1Recoil = 1\rGun1Recoil = 0\rStart1Lamp = 1\r")
    for _ in range(50):
        if len(seen) >= 4:
            break
        time.sleep(0.05)
    hub.stop()
    conn.close()
    server.close()
    assert ("Gun1Recoil", "0") in seen and hub.values["Start1Lamp"] == "1"
