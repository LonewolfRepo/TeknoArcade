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
    assert page["title"] == "Which system?" and page["rows"][0]["label"] == "PC Arcade"
    monkeypatch.setattr("teknoarcade.__main__.sync_library", lambda *a, **k: None)
    settings_api.handle({"page": f"library/system/{games}", "do": f"use:nes|{games}"})
    from teknoarcade import library
    lib = library.settings()
    assert lib["systems"] == {str(games.resolve()): "nes"}
    assert library.sync(tmp_path / "roms", log=lambda m: None) == [("nes", tmp_path / "roms" / "nes" / "Contra.zip")]
    folder_row = settings_api.handle({"page": "library"})["rows"][3]
    assert folder_row["heading"] == "Nintendo Entertainment System" and folder_row["help"].startswith(str(games.resolve()))
    page = settings_api.handle({"page": f"library/folder/{games.resolve()}"})
    assert [r["label"] for r in page["rows"]] == ["System", "Remove this folder from the library"]
    assert page["rows"][1]["icon"] == "delete" and "Nothing is deleted" in page["rows"][1]["help"]
    defaults = settings_api.handle({"page": "library/defaults"})["rows"]
    assert defaults[0]["label"] == "PC Arcade" and defaults[0]["help"].split("\n")[0].endswith(str(Path("roms", "windows-arcade")))
    # picking another system relinks the folder's games there
    settings_api.handle({"page": f"library/system/{games.resolve()}", "do": f"use:snes|{games.resolve()}"})
    assert library.settings()["systems"] == {str(games.resolve()): "snes"}
