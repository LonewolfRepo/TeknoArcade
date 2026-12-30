import pytest

from teknoarcade import game_settings, howto, settings_api
from test_addons import make, nes
from test_launcher import home, install  # noqa: F401  (home: the fixture)


def test_a_consoles_buttons_and_an_addons_layout(home):
    install(home, "retroarch", "retroarch")
    profile = nes(home)
    ask = lambda: settings_api.handle({"page": f"romhowto/{profile['rom']}"})
    page = ask()
    assert page["name"] == "Castlevania"
    assert page["panel"] == {"stick": "Move", "b4": "B Button", "b5": "A Button"} and page["tips"] == []
    assert page["keys"] == [["1P", "Start"], ["Coin", "Select"], ["Esc", "Quit To The Menu"]]
    make(home, "names", system="nes", game="Castlevania", guide={"controls": {"b4": "Whip", "b5": "Jump"}, "tips": [["Up + Whip", "Throw"]]})
    page = howto.page("x", {**profile, "addons": ["names", "two-button-top-row"]})
    assert page["panel"]["b4"] == "Whip" and page["tips"][0] == ["Up + Whip", "Throw"]
    settings_api._save({"addons": {"on": ["two-button-top-row"]}})
    page = howto.page("x", {**profile, "addons": ["names"]})
    assert page["panel"] == {"stick": "Move", "b1": "Whip", "b2": "Jump"}
    assert page["tips"][-1][0] == "2-Button Consoles On The Top Row"


def test_nothing_known(home):
    page = howto.page("x", {"id": "x", "name": "x", "system": "windows-arcade", "rom": "/none/x.windowsloader"})
    assert page["panel"] == {} and page["tips"][0][0] == "No Button Names Yet"
    page = howto.page("x", {**nes(home), "controls": "native"})
    assert page["panel"] == {} and page["tips"][0][0] == "The Emulator's Own Controls"


def test_mame(home, monkeypatch):
    monkeypatch.setattr(game_settings, "mame_inputs", lambda rom: {"types": ["joy"], "buttons": 2})
    page = howto.page("x", {"id": "x", "name": "x", "system": "mame", "rom": "/none/x.zip"})
    assert page["panel"] == {"stick": "Move", "b1": "Button 1", "b2": "Button 2"} and page["keys"][2][0] == "Coin + 1P"


@pytest.mark.parametrize("guide", [["b1"], {"controls": {"b9": "Jump"}}, {"controls": {"b1": "x" * 21}}, {"tips": ["Jump"]}, {"tips": [["a", {}]]}])
def test_guides_refused(home, guide):
    assert "guide" in make(home, "bad", guide=guide).problem
