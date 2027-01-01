import json

from teknoarcade import discs, launcher, library


def test_discs_of_one_game(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("TEKNOARCADE_PLAYER", raising=False)
    src, psx = tmp_path / "src" / "psx", tmp_path / "roms" / "psx"
    src.mkdir(parents=True)
    for n in (1, 2, 10):
        (src / f"Quest (USA) (Disc {n}).cue").write_text(f'FILE "Quest (USA) (Disc {n}).bin" BINARY\n')
        (src / f"Quest (USA) (Disc {n}).bin").write_bytes(b"x" * n)
    (src / "Alone (USA) (Disc 1).chd").write_bytes(b"a")
    (src / "Mine.m3u").write_text("#EXTM3U\nsub\\Mine (Disc 1).chd\n")
    library.sync(tmp_path / "roms", log=lambda *_: None, only=str(tmp_path / "src"))
    m3u = psx / "Quest (USA).m3u"
    assert m3u.read_text().splitlines() == [f"Quest (USA) (Disc {n}).cue" for n in (1, 2, 10)]
    assert (psx / "Quest (USA) (Disc 2).bin").is_file()  # a .cue is nothing without its tracks
    assert not (psx / "Alone (USA).m3u").exists() and (psx / "Mine.m3u").read_text() == "Mine (Disc 1).chd\n"

    assert discs.game(str(m3u))["at"] == 0 and [d["name"] for d in discs.game(str(m3u))["discs"]] == ["Disc 1", "Disc 2", "Disc 10"]
    record = launcher.data_home() / "saves" / "SwanStation" / "Quest (USA).ldci"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"version": "1.0", "image_index": 1, "image_path": "D:\\roms\\Quest (USA) (Disc 2).cue"}))
    assert discs.game(str(m3u))["at"] == 1
    discs.start(str(m3u), 2)
    assert json.loads(record.read_text()) == {"version": "1.0", "image_index": 2, "image_path": "D:\\roms\\Quest (USA) (Disc 10).cue"}
    # an emulator without playlists starts the disc's own file
    two = discs.game(str(src / "Quest (USA) (Disc 2).cue"))
    assert two["at"] == 1 and two["discs"][0]["path"].endswith("(Disc 1).cue")

    for f in psx.glob("Quest*Disc*"):
        f.unlink()
    discs.clean(tmp_path / "roms")
    assert not m3u.exists()
