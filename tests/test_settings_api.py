import yaml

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
