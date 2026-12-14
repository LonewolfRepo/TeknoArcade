from pathlib import Path

import pytest

from teknoarcade import library


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", "")
    return tmp_path / "home"


def make(path: Path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_find_games(tmp_path):
    src = tmp_path / "games"
    make(src / "NES ROMS" / "Super Mario Bros.zip")
    make(src / "loose" / "Zelda.nes")
    make(src / "loose" / "readme.txt")
    make(src / "MAME" / "sf2.zip")
    make(src / "TMNT" / "tmnt.windowsloader")
    make(src / "TMNT" / "Data" / "level.zip")       # part of the dump, not a game
    make(src / "TMNT" / "BepInEx" / "plugin.zip")
    found = {(s, p.relative_to(src).as_posix()) for s, p in library.find_games(src)}
    assert found == {("nes", "NES ROMS/Super Mario Bros.zip"), ("nes", "loose/Zelda.nes"),
                     ("mame", "MAME/sf2.zip"), ("windows-arcade", "TMNT")}


def test_best_match():
    names = ["Super Mario Bros. (Japan)", "Super Mario Bros. (World)", "Super Mario Bros. 3 (USA)"]
    assert library.best_match("Super Mario Bros.", names) == "Super Mario Bros. (World)"
    assert library.best_match("Super Mario Bros. 3 (USA) [!]", names) == "Super Mario Bros. 3 (USA)"
    assert library.best_match("Tetris", names) is None
    assert library._clean("Dr. Mario: A/B") == "Dr. Mario_ A_B"


def test_sync_links_without_copying(tmp_path, home):
    src = tmp_path / "games"
    rom = make(src / "NES ROMS" / "Super Mario Bros.zip")
    make(src / "TMNT" / "tmnt.windowsloader")
    roms = tmp_path / "roms"
    library.add_folder(src)
    library.add_folder(src)  # once only
    assert library.settings()["folders"] == [str(src.resolve())]
    added = library.sync(roms, log=lambda m: None)
    assert {(s, p.name) for s, p in added} == {("nes", "Super Mario Bros.zip"), ("windows-arcade", "TMNT")}
    linked = roms / "nes" / "Super Mario Bros.zip"
    assert linked.read_text() == "x" and linked.stat().st_ino == rom.stat().st_ino
    assert (roms / "windows-arcade" / "TMNT" / "tmnt.windowsloader").exists()
    assert library.sync(roms, log=lambda m: None) == []  # nothing new


def test_fetch_art(tmp_path, home, monkeypatch):
    roms, media = tmp_path / "roms", tmp_path / "media"
    make(roms / "nes" / "Super Mario Bros.zip")
    make(roms / "nes" / "Unknown Game.nes")
    monkeypatch.setattr(library, "listing", lambda playlist, kind: ["Super Mario Bros. (World)"])
    monkeypatch.setattr(library, "_get", lambda url: url.encode())
    assert library.fetch_art(roms, media, log=lambda m: None) == 3
    cover = media / "nes" / "covers" / "Super Mario Bros.png"
    assert "Named_Boxarts/Super%20Mario%20Bros.%20%28World%29.png" in cover.read_text()
    assert library.fetch_art(roms, media, log=lambda m: None) == 0  # misses remembered, hits kept
