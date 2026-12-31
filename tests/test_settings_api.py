import yaml
from pathlib import Path

from teknoarcade import settings_api


def test_pages_keys_wizard_and_feedback(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path))
    for pid in ["", "controls", "controls/setup", "keys/all", "keys/all/p1", "feedback", "library", "lan"]:
        assert settings_api.handle({"page": pid})["rows"], pid
    settings_api.handle({"page": "keys/all/p1", "do": "b1", "value": "Left Shift"})  # SDL's name
    settings_api.handle({"page": "controls/setup", "do": "p2",
                         "value": {"b2": "keypad 1", "up": {"guid": "03ab", "name": "Panel", "raw": "h0.1"}}})
    settings_api.handle({"page": "feedback", "set": {"ffb.gain": "50", "guns.enabled": True}})
    saved = yaml.safe_load((tmp_path / "settings.yaml").read_text())
    assert saved["controls"]["keyboard"]["p1"]["b1"] == "lshift"
    assert saved["controls"]["keyboard"]["p1"]["b4"] == "lctrl"  # swapped, none left without a key
    assert saved["controls"]["keyboard"]["p2"]["b2"] == "kp1"
    assert saved["controls"]["pads"]["03ab"]["map"]["up"] == "h0.1"
    assert saved["feedback"] == {"ffb": {"gain": 50}, "guns": {"enabled": True}}
    assert "message" in settings_api.handle({"page": "nope"})


def test_a_folder_is_added_with_its_system(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    games = tmp_path / "Mixed"
    (games / "sub").mkdir(parents=True)
    (games / "sub" / "Contra.zip").write_text("x")  # no hint in its name: NES because the user said so
    (games / "Track.col").write_text("x")  # not an NES file
    page = settings_api.handle({"page": f"library/system/{games}"})
    assert page["title"] == "Which System?" and page["rows"][0]["label"] == "PC Arcade"
    monkeypatch.setattr("teknoarcade.__main__.sync_library", lambda *a, **k: None)
    settings_api.handle({"page": f"library/system/{games}", "do": f"use:nes|{games}"})
    from teknoarcade import library
    lib = library.settings()
    assert lib["systems"] == {str(games.resolve()): "nes"}
    assert library.sync(tmp_path / "roms", log=lambda m: None) == [("nes", tmp_path / "roms" / "nes" / "Contra.zip")]
    folder_row = settings_api.handle({"page": "library/folders"})["rows"][0]
    assert folder_row["heading"] == "Nintendo Entertainment System" and folder_row["help"].startswith(str(games.resolve()))
    page = settings_api.handle({"page": f"library/folder/{games.resolve()}"})
    assert [r["label"] for r in page["rows"]] == ["System", "Remove This Folder From The Library"]
    assert page["rows"][1]["icon"] == "delete" and "Nothing is deleted" in page["rows"][1]["help"]
    defaults = settings_api.handle({"page": "library/defaults"})["rows"]
    assert defaults[0]["label"] == "PC Arcade" and defaults[0]["help"].split("\n")[0].endswith(str(Path("roms", "windows-arcade")))
    # picking another system relinks the folder's games there
    settings_api.handle({"page": f"library/system/{games.resolve()}", "do": f"use:snes|{games.resolve()}"})
    assert library.settings()["systems"] == {str(games.resolve()): "snes"}


def test_groups_display_sound_guns_and_wheel(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path))
    from teknoarcade import display, wheels
    assert [r["label"] for r in settings_api.handle({"page": ""})["rows"]] == \
        ["Games", "Patches", "Controllers", "Wheel & Pedals", "Light Guns", "Display", "Sound", "Menu & Theme", "Emulators", "Updates & Help"]
    for pid in ["library", "library/logos", "library/folders", "controls", "controls/buttons", "controls/setup/p2", "controls/wheel", "controls/guns",
                "menu", "feedback", "feedback/lights",
                "display", "sound", "emulators", "system"]:
        assert settings_api.handle({"page": pid})["rows"], pid
    settings_api.handle({"page": "display", "set": {"shape": "stretch", "smooth": True, "scanlines": True}})
    settings_api.handle({"page": "sound", "set": {"volume": "50"}})
    settings_api.handle({"page": "controls/guns", "set": {"guns.enabled": True, "guns.mouse": False, "guns.crosshair": True}})
    rest = {"name": "G29", "rest": 0}
    settings_api.handle({"page": "controls/wheel", "do": "wheel-cal", "value": {
        "left": {**rest, "axis": 0, "value": -32768}, "right": {**rest, "axis": 0, "value": 32767},
        "gas": {"name": "G29", "axis": 2, "rest": 32767, "value": -32768}}})
    settings_api.handle({"page": "controls/wheel", "do": "shift",
                         "value": {"r1": {"guid": "x", "name": "G29", "raw": "b4"}, "l1": {"guid": "x", "name": "G29", "raw": "h0.4"}}})
    saved = yaml.safe_load((tmp_path / "settings.yaml").read_text())
    assert saved["display"] == {"shape": "stretch", "pixels": "smooth", "scanlines": True} and saved["sound"] == {"volume": 50}
    assert saved["wal"] == {"input": {"guns_mouse": False}, "env": {"WAL_CROSSHAIR": "1"}}
    assert saved["wheels"]["G29"] == {"steering": {"axis": 0, "left": -32768, "center": 0, "right": 32767},
                                      "gas": {"axis": 2, "rest": 32767, "full": -32768},
                                      "buttons": {"r1": "button4", "l1": "hat0down"}}
    d = display.resolve(saved)
    assert display.mame_args(d)[:3] == ["-nokeepaspect", "-filter", "-volume"] and display.wal_env(d)["WAL_VOLUME"] == "50"
    path, text = wheels.file(tmp_path / "wal", saved["wheels"])
    assert path.name == "wheels.yaml" and yaml.safe_load(text)["G29"]["steering"]["right"] == 32767


def test_game_files_stop_at_a_game_folder(tmp_path):
    from teknoarcade.game_settings import _game_files
    (tmp_path / "JLA" / "data" / "deep").mkdir(parents=True)
    (tmp_path / "JLA" / "jla.windowsloader").touch()
    (tmp_path / "JLA" / "data" / "deep" / "other.windowsloader").touch()  # inside a game: not searched
    (tmp_path / "Batman").mkdir()
    (tmp_path / "Batman" / "batman.windowsloader").touch()
    assert [p.name for p in _game_files(tmp_path, {".windowsloader"})] == ["batman.windowsloader", "jla.windowsloader"]


def test_wheel_calibration_reaches_supermodel():
    from teknoarcade import wheels
    cal = {"steering": {"axis": 0, "left": -32768, "center": 0, "right": 32767},
           "gas": {"axis": 2, "rest": 32767, "full": -32768}, "brake": {"axis": 5, "rest": -32768, "full": 32767},
           "buttons": {"r1": "button4", "l1": "button5"}}
    assert wheels.supermodel({"G29": cal}) == {
        "InputSteering": '"JOY1_XAXIS"', "InputAccelerator": '"JOY1_ZAXIS_INV"', "InputBrake": '"JOY1_RZAXIS"',
        "InputGearShiftUp": '"JOY1_BUTTON5"', "InputGearShiftDown": '"JOY1_BUTTON6"'}
    assert wheels.supermodel(None) == {}


def test_driving_game_keeps_its_arrow_keys():
    from teknoarcade import controls
    panel = {"keyboard": {"p1": {"up": "up", "down": "down", "left": "left", "right": "right", "b1": "lctrl"}}}
    batman = {"p1": {"KEY_LEFT": "-lx", "KEY_RIGHT": "lx", "KEY_UP": "accel", "KEY_DOWN": "brake", "KEY_PAGEUP": "up"}}
    keys = controls.wal(panel, batman)["input"]["keyboard"]["p1"]
    assert keys["KEY_UP"] == "accel" and keys["KEY_LEFT"] == "-lx" and keys["KEY_LEFTCTRL"] == "b1"
    assert controls.wal(panel)["input"]["keyboard"]["p1"]["KEY_UP"] == "up"  # a joystick game: our panel
    pad = controls.wal(panel, batman, {"r2": "accel", "l2": "brake"})["input"]["gamepad"]
    assert pad["r2"] == "accel" and pad["l2"] == "brake" and pad["a"] == "b4"
    assert pad["dpright"] == "b6" and pad["dpleft"] == "b8"  # shift up / down still on the pad
    nfs = controls.wal(panel, None, {"r2": "accel", "l2": "brake", "dpdown": "b4"})["input"]["gamepad"]
    assert nfs["dpright"] == "b6" and nfs["dpdown"] == "b4"  # the game's own d-pad button stays its own
    sega = controls.wal(panel, None, {"r2": "accel", "l2": "brake", "r1": "b1", "l1": "b2", "y": "b3"})["input"]["gamepad"]
    assert sega["r1"] == "b1" and sega["l1"] == "b2" and sega["y"] == "b3"  # it shifts on the shoulder buttons
    assert set(controls._WAL_PAD.values()) <= set(sega.values())  # and no button is lost
    aim = controls.wal(panel, None, {"r1": "b1"})["input"]["gamepad"]
    assert aim["r1"] == "b3"  # not a driving game: our panel


def test_a_games_pages_open_by_its_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    from teknoarcade import library
    rom = library.settings()["roms"] / "nes" / "Contra (USA).nes"
    rom.parent.mkdir(parents=True)
    rom.write_bytes(b"x")
    assert settings_api.handle({"page": f"rom/{rom}"})["title"] == "Contra"
    keys = settings_api.handle({"page": f"romkeys/{rom}"})
    assert keys["title"] == "Contra"
    assert [r["label"] for r in keys["rows"]] == [f"Player {n}" for n in range(1, 5)]
    assert "went wrong" in settings_api.handle({"page": "rom/nothing"})["message"][0]


def test_all_sections_come_at_once_with_what_search_finds(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path))
    monkeypatch.setattr(settings_api, "_pads", lambda: ["Pad A", "Pad B", "Pad C"])
    reply = settings_api.handle({"page": ""})
    assert all(r["id"] in reply["pages"] for r in reply["rows"]) and "players" in reply["pages"]
    crt = next(r for r in reply["search"] if r["id"] == "scanlines")
    assert crt["page"] == "display" and crt["type"] == "switch" and crt["where"] == "Display" and "retro" in crt["words"]
    # a pad given to a player sits there; the others follow in connection order
    settings_api.handle({"page": "controls/players", "set": {"Pad C": "1"}})
    cards = settings_api.handle({"page": "controls"})["cards"]
    assert [c["name"] for c in cards] == ["Pad C", "Pad A", "Pad B", "Empty"]
