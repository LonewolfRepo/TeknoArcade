import os

import pytest
import yaml

pygame = pytest.importorskip("pygame")
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

from teknoarcade import controls_ui  # noqa: E402


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path))
    return tmp_path


def keys(*names):
    for n in names:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.key.key_code(n), mod=0, unicode=""))


def test_keys_for_all_emulators_saved(home, monkeypatch):
    scr = controls_ui.Screen((640, 480))
    answers = iter(["down", "ok", "ok", "down", "ok", "back", "back"])  # menu, player 1, B1 -> B4 below
    monkeypatch.setattr(scr, "nav", lambda: next(answers))
    monkeypatch.setattr(controls_ui, "Screen", lambda size=None: scr)
    monkeypatch.setattr(scr, "capture", lambda **kw: ("key", "j"))
    controls_ui.main()
    saved = yaml.safe_load((home / "settings.yaml").read_text())
    assert saved["controls"]["keyboard"]["p1"]["b4"] == "j"


def test_moving_a_key_clears_its_old_button():
    layer = {}
    controls_ui.set_key(layer, "p1", "b1", "z")  # z was B5's default
    assert layer["keyboard"]["p1"] == {"b5": "", "b1": "z"}


def test_capture_reads_keyboard(home, monkeypatch):
    scr = controls_ui.Screen((640, 480))
    pygame.event.clear()
    keys("left shift")
    monkeypatch.setattr(pygame.event, "clear", lambda *a, **k: None)  # keep the key posted above
    assert scr.capture(timeout=1) == ("key", "lshift")


def test_esc_stops_the_setup_and_keeps_what_was_pressed(home, monkeypatch):
    scr = controls_ui.Screen((640, 480))
    got = iter([("key", "w"), ("key", "esc"), ("key", "never")])
    monkeypatch.setattr(scr, "capture", lambda **kw: next(got))
    settings = {}
    controls_ui.wizard(scr, settings, "p1")
    assert settings["controls"]["keyboard"]["p1"] == {"up": "w"}
    assert yaml.safe_load((home / "settings.yaml").read_text())["controls"]["keyboard"]["p1"]["up"] == "w"


def test_feedback_card_toggles_and_saves(home, monkeypatch):
    scr = controls_ui.Screen((640, 480))
    # main menu: card 5 (Force feedback & outputs); there: FFB off, strength 100 -> 25, outputs on, back, back
    picks = iter([4, 0, 1, 2, None, None])
    monkeypatch.setattr(scr, "menu", lambda *a, **k: next(picks))
    monkeypatch.setattr(controls_ui, "Screen", lambda size=None: scr)
    controls_ui.main()
    fb = yaml.safe_load((home / "settings.yaml").read_text())["feedback"]
    assert fb == {"ffb": {"enabled": False, "gain": 25}, "outputs": {"enabled": True, "port": 8000},
                  "guns": {"enabled": False, "recoil": True}}
