import hashlib
import json

from teknoarcade import achievements, launcher
from test_addons import nes
from test_launcher import home, install  # noqa: F401  (home: the fixture)
from test_players import ask


def test_a_games_achievements(home, tmp_path, monkeypatch):
    install(home, "retroarch", "retroarch")
    rom = home / "roms" / "nes" / "Contra (USA).nes"
    rom.parent.mkdir(parents=True, exist_ok=True)
    rom.write_bytes(b"NES\x1a" + bytes(12) + b"game")
    monkeypatch.setattr("teknoarcade.library.settings", lambda: {"roms": home / "roms", "folders": [], "systems": {}})
    asked = []

    def site(what, key, **about):
        asked.append((what, key))
        if what == "GetGameList":
            return [{"ID": 1, "Title": "Other", "Hashes": ["x"]},
                    {"ID": 2, "Title": "Contra", "Hashes": [hashlib.md5(b"game").hexdigest()]}]
        assert about == {"g": 2, "u": "ana"}
        return {"Achievements": {"7": {"ID": 7, "Title": "One", "Points": 5, "BadgeName": "70", "DisplayOrder": 1},
                                 "8": {"ID": 8, "Title": "Two", "Points": 10, "BadgeName": "80", "DateEarned": "2025-01-02 03:04:05"}}}
    monkeypatch.setattr(achievements, "_ask", site)
    assert ask(tmp_path, page=f"romcheevos/{rom}")["state"] == "off" and not asked
    ask(tmp_path, page="cheevos/", set={"user": "ana", "password": "pw", "key": "k"})
    page = ask(tmp_path, page="cheevos/")
    assert "pw" not in json.dumps(page)
    got = ask(tmp_path, page=f"romcheevos/{rom}")
    assert (got["state"], got["won"], got["total"], got["points"], got["of"]) == ("ok", 1, 2, 10, 15)
    assert got["items"][0]["name"] == "Two" and got["items"][0]["won"].startswith("Won January")
    ask(tmp_path, page=f"romcheevos/{rom}")
    assert len(asked) == 2  # the second time from what was kept


def test_retroarch_signs_in_only_the_player_with_an_account(home, monkeypatch):
    install(home, "retroarch", "retroarch")
    achievements.apply("p1", {"user": "ana", "password": "pw"})

    def config():
        return next(t for f, t in launcher.prepare(nes(home), "linux").files.items() if f.endswith("retroarch.cfg"))
    assert 'cheevos_enable = "false"' in config()
    monkeypatch.setenv("TEKNOARCADE_WHO", "p1")
    assert 'cheevos_username = "ana"' in config() and 'cheevos_hardcore_mode_enable = "false"' in config()


def test_n64_byte_orders_have_one_hash(tmp_path):
    big = bytes([0x80, 0x37, 0x12, 0x40, 1, 2, 3, 4])
    swapped = {".z64": big, ".v64": bytes(big[i ^ 1] for i in range(8)), ".n64": bytes(big[i ^ 3] for i in range(8))}
    found = set()
    for ending, data in swapped.items():
        (tmp_path / f"g{ending}").write_bytes(data)
        found.add(achievements._md5(tmp_path / f"g{ending}", 2))
    assert found == {hashlib.md5(big).hexdigest()}


def test_total_for_a_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path))
    assert achievements.total("p1") == {}
    achievements._keep("p1", user="Ana", key="k")
    monkeypatch.setattr(achievements, "_ask", lambda *a, **k: {"Results": [{"NumAwarded": 5, "NumAwardedHardcore": 1}, {"NumAwarded": 7}]})
    assert achievements.total("p1") == {"won": 12}
