import json
import zipfile

import pytest

from teknoarcade import backup, launcher
from test_addons import nes
from test_launcher import home, install  # noqa: F401  (home: the fixture)
from test_players import ask


def play(profile, save, text):
    launch = launcher.prepare(profile, "linux")
    with backup.after(profile, launch):
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(text)


def test_saves_after_a_game_and_back(home, tmp_path, monkeypatch):
    install(home, "retroarch", "retroarch")
    profile, save = nes(home), home / "saves" / "game.srm"
    times = iter(f"2026-01-0{n} 10-00-00" for n in range(1, 9))
    real = backup.datetime.datetime

    class Clock(real):
        def strftime(self, how):
            return next(times) if how == backup.WHEN else super().strftime(how)
    monkeypatch.setattr(backup.datetime, "datetime", Clock)
    play(profile, save, "level 1")
    play(profile, save, "level 1")  # written again, the same: no new copy
    play(profile, save, "level 2!")
    rows = ask(tmp_path, page="backup")["rows"]
    game = next(r for r in rows if r["id"].startswith("backup/game/"))
    assert "2 copies" in game["help"]
    copies = ask(tmp_path, page=game["id"])["rows"]
    ask(tmp_path, page=game["id"], do=copies[-1]["id"])
    assert save.read_text() == "level 1"
    ask(tmp_path, page="backup", set={"keep": "2"})
    play(profile, save, "level three")
    assert len(ask(tmp_path, page=game["id"])["rows"]) == 2


def test_a_backup_cant_write_elsewhere(home, tmp_path):
    bad = tmp_path / "2026-01-01 10-00-00.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("data/../../out.txt", "x")
    with pytest.raises(ValueError):
        backup._put_back(bad)
    assert not (tmp_path / "out.txt").exists()


def test_everything_back_on_another_pc(home, tmp_path, monkeypatch):
    menu, folder = tmp_path / "menu", tmp_path / "drive"
    (menu / "players").mkdir(parents=True)
    (menu / "players" / "players.json").write_text(json.dumps({"players": []}))
    (menu / "request.json").write_text("{}")
    folder.mkdir()
    ask(menu, page="backup/browse/" + str(folder), do=f"use:{folder}")
    ask(menu, page="backup", do="now")
    ask(menu, page="backup", do="all")
    (menu / "players" / "players.json").write_text("changed")
    backup.bring_back(menu)
    assert json.loads((menu / "players" / "players.json").read_text()) == {"players": []}
    assert backup.options()["folder"] == folder / "TeknoArcade Saves"
    assert not (launcher.data_home() / "bring-back.txt").exists()
