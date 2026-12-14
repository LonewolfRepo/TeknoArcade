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
    answers = iter(["ok", "down", "ok", "ok", "down", "ok", "back", "back", "back"])  # Controls, keys, player 1, B1 -> B4
    monkeypatch.setattr(scr, "nav", lambda: next(answers))
    monkeypatch.setattr(controls_ui, "Screen", lambda size=None: scr)
    monkeypatch.setattr(scr, "capture", lambda **kw: ("key", "j"))
    controls_ui.main()
    saved = yaml.safe_load((home / "settings.yaml").read_text())
    assert saved["controls"]["keyboard"]["p1"]["b4"] == "j"


def test_a_taken_key_swaps_and_esc_is_refused():
    layer = {}
    controls_ui.set_key(layer, "p1", "b1", "z")  # z was B5's: B5 gets B1's L Ctrl
    assert layer["keyboard"]["p1"] == {"b5": "lctrl", "b1": "z"}
    assert controls_ui.set_key(layer, "p1", "coin", "esc") is False
    assert "coin" not in layer["keyboard"]["p1"]


def test_capture_reads_keyboard(home, monkeypatch):
    scr = controls_ui.Screen((640, 480))
    pygame.event.clear()
    keys("left shift")
    monkeypatch.setattr(pygame.event, "clear", lambda *a, **k: None)  # keep the key posted above
    assert scr.capture(timeout=1) == ("key", "lshift")


def test_setup_saves_only_when_kept(home, monkeypatch):
    scr = controls_ui.Screen((640, 480))
    got = iter([("key", "w"), ("key", "esc")])
    monkeypatch.setattr(scr, "capture", lambda **kw: next(got))
    answers = iter(["back"])
    monkeypatch.setattr(scr, "nav", lambda: next(answers))
    settings = {}
    controls_ui.wizard(scr, settings, "p1")
    assert settings == {} and not (home / "settings.yaml").exists()  # discarded
    got = iter([("key", "w"), ("key", "esc")])
    answers = iter(["ok"])
    controls_ui.wizard(scr, settings, "p1")
    assert settings["controls"]["keyboard"]["p1"]["up"] == "w"
    assert yaml.safe_load((home / "settings.yaml").read_text())["controls"]["keyboard"]["p1"]["up"] == "w"


def test_library_add_folder(home, tmp_path, monkeypatch):
    from teknoarcade import __main__ as cli, library
    games = tmp_path / "games"
    (games / "NES ROMS").mkdir(parents=True)
    monkeypatch.setattr(controls_ui.Path, "home", classmethod(lambda cls: games))
    synced = []
    monkeypatch.setattr(cli, "sync_library", lambda *a, **k: synced.append(k))
    scr = controls_ui.Screen((640, 480))
    # main: Game library; library: Add; picker: home, NES ROMS, Use this folder; message; back, back
    answers = iter(["down"] * 2 + ["ok", "ok", "ok", "down", "down", "ok", "ok", "ok", "back", "back"])
    monkeypatch.setattr(scr, "nav", lambda: next(answers))
    monkeypatch.setattr(controls_ui, "Screen", lambda size=None: scr)
    controls_ui.main()
    assert library.settings()["folders"] == [str(games / "NES ROMS")]
    assert synced == [{"art": True}]


def test_troubleshooting_shows_the_last_launch(home, monkeypatch):
    (home / "logs").mkdir()
    (home / "logs" / "last-launch.log").write_text("cmd: retroarch\nexit code: 1\n")
    scr = controls_ui.Screen((640, 480))
    shown = []
    monkeypatch.setattr(scr, "message", lambda title, lines, crumb="": shown.append(lines))
    answers = iter(["down"] * 6 + ["ok", "ok", "back"])
    monkeypatch.setattr(scr, "nav", lambda: next(answers))
    monkeypatch.setattr(controls_ui, "Screen", lambda size=None: scr)
    controls_ui.main()
    assert shown[0] == ["cmd: retroarch", "exit code: 1"]


def test_first_run_can_be_skipped_and_runs_once(home, monkeypatch):
    scr = controls_ui.Screen((640, 480))
    answers = iter(["down", "down", "down", "ok"])  # straight to "Done"
    monkeypatch.setattr(scr, "nav", lambda: next(answers))
    monkeypatch.setattr(controls_ui, "Screen", lambda size=None: scr)
    controls_ui.first_run()
    assert yaml.safe_load((home / "settings.yaml").read_text())["setup_done"] is True


def test_one_page_then_back_to_the_menu(home, monkeypatch):
    (home / "logs").mkdir()
    (home / "logs" / "last-launch.log").write_text("exit code: 0\n")
    scr = controls_ui.Screen((640, 480))
    shown = []
    monkeypatch.setattr(scr, "message", lambda title, lines, crumb="": shown.append(title))
    monkeypatch.setattr(scr, "nav", lambda: "ok")
    monkeypatch.setattr(controls_ui, "Screen", lambda size=None: scr)
    assert controls_ui.main(page="troubleshooting") == 0 and shown == ["Last game start"]
