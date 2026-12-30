import datetime

from teknoarcade import checkup, settings_api
from test_launcher import home, install  # noqa: F401  (home: the fixture)
from test_players import ask


def test_check_up(home, tmp_path, monkeypatch):
    menu = tmp_path / "menu"
    menu.mkdir()
    install(home, "retroarch", "retroarch")
    nes = home / "roms" / "nes"
    nes.mkdir(parents=True)
    for name, data in {"Contra (USA).nes": b"one", "Contra (U) [!].nes": b"one", "Probotector.nes": b"one", "Duck (Europe).nes": b"d1",
                       "Duck (USA).nes": b"d2", "Quest (Disk 1).nes": b"q1", "Quest (Disk 2).nes": b"q2", "Empty.nes": b""}.items():
        (nes / name).write_bytes(data)
    (nes / "Lost.nes").symlink_to(home / "old" / "Lost.nes")
    (menu / "gamelists" / "nes").mkdir(parents=True)
    (menu / "gamelists" / "nes" / "gamelist.xml").write_text(
        '<?xml version="1.0"?>\n<alternativeEmulator/><gameList><game><path>./Probotector.nes</path>'
        "<lastplayed>20261201T101010</lastplayed></game></gameList>")
    (menu / "downloaded_media" / "nes" / "covers").mkdir(parents=True)
    (menu / "downloaded_media" / "nes" / "covers" / "Duck (USA).png").write_bytes(b"x")
    page = lambda pid, **more: ask(menu, page=f"library/checkup{pid}", **more)
    assert page("")["rows"][-1]["label"] == "Check My Library"
    page("", do="check")
    before = sorted(p.name for p in nes.iterdir())
    data = checkup.load()
    assert [[c["file"] for c in g] for g in data["twice"]] == [["Probotector.nes", "Contra (USA).nes", "Contra (U) [!].nes"],
                                                              ["Duck (USA).nes", "Duck (Europe).nes"]]
    assert [g["file"] for g in data["damaged"]] == ["Empty.nes"] and [g["name"] for g in data["gone"]] == ["Lost"]
    assert "No screenshot" in [g["why"] for g in data["art"] if g["file"] == "Duck (USA).nes"] and data["emulator"] == []
    rows = page("")["rows"]
    assert [r["value"] for r in rows if r["type"] != "header"][:4] == ["2 Games", "1 File", "1 Game", "8 Games"]
    assert rows[1]["card"]["lines"][0][3] is True and "the very same game" in rows[1]["card"]["lines"][1][2]
    page("/twice/0", do="show:1")
    assert (menu / "hidden-copies.txt").read_text() == "nes/Contra (U) [!].nes\nnes/Probotector.nes\n"
    assert [r.get("value") for r in page("/twice/0")["rows"][1:]] == ["Hidden", "Shown", "Hidden", ""]
    page("/twice/0", do="show-all")
    assert checkup.hidden(menu) == set() and sorted(p.name for p in nes.iterdir()) == before
    assert page("/damaged")["crumb"].endswith("Library Check-Up")


def test_when():
    now = datetime.datetime(2026, 12, 30, 9)
    assert checkup._when("2026-12-30T21:40", now) == "Today, 9:40 PM" and checkup._when("2026-12-01T00:05", now) == "Dec 1, 12:05 AM"
