import json
import subprocess
import sys

import pytest

from teknoarcade import addon_store, settings_api, themes
from test_addons import make, nes
from test_launcher import home, install  # noqa: F401  (home: the fixture)
from test_players import ask

DARK = {"background": "#0a1420", "surface": "#1c3550", "accent": "#0f766e", "accent_end": "#1d4ed8"}


@pytest.mark.parametrize("theme, more, why", [
    ({**DARK, "surface": "#f0f0f0"}, {}, "too light"), ({"background": "#000000"}, {}, "needs"), ("dark", {}, "list of colors"),
    ({**DARK, "picture": "../x.png"}, {}, "isn't in its folder"), ({**DARK, "picture": "p.png"}, {}, "PNG or JPEG"),
    (DARK, {"system": "nes"}, "can't be for a game"), (DARK, {"buttons": {"b1": "b4"}}, "can't be for a game")])
def test_themes_refused(home, theme, more, why):
    assert why in make(home, "bad", {"p.png": b"MZ"}, theme=theme, **more).problem


def test_choosing(home, tmp_path):
    a = make(home, "sky", {"p.png": b"\x89PNG\r\n\x1a\n"}, theme={**DARK, "picture": "p.png"})
    assert not a.problem
    (tmp_path / "players").mkdir()
    (tmp_path / "players" / "players.json").write_text(json.dumps({"current": "p1", "players": [{"id": "p1", "name": "Ana", "picture": "cat"}]}))
    labels = lambda pid: [(r["label"], r.get("value")) for r in ask(tmp_path, page=pid)["rows"] if r["type"] == "action"]
    assert labels("display/theme") == [("TeknoArcade", "Now"), ("Forest", ""), ("Midnight", ""), ("Neon Arcade", ""), ("sky", "")]
    ask(tmp_path, page="players/p1/theme", do="use:sky")
    ask(tmp_path, page="display/theme", do="use:forest")
    data = json.loads((tmp_path / "players" / "themes.json").read_text())
    assert data["p1"] == {"id": "sky", "name": "sky", **DARK, "picture": (a.folder / "p.png").resolve().as_posix()} and data[""]["id"] == "forest"
    assert next(r["value"] for r in ask(tmp_path, page="players/p1")["rows"] if r["label"] == "Theme") == "sky"
    assert next(r["value"] for r in ask(tmp_path, page="display")["rows"] if r["label"] == "Menu Theme") == "Forest"
    ask(tmp_path, page="display/theme", do="use:")
    ask(tmp_path, page="players/p1", do="remove")
    assert json.loads((tmp_path / "players" / "themes.json").read_text()) == {}


def test_in_the_store(home, monkeypatch):
    nes(home)
    url = "https://example.com/store.json"
    entry = {"kind": "addon", "id": "sky", "name": "Sky", "url": "sky.zip", "sha256": "0" * 64}
    text = json.dumps({"format": 1, "name": "Friends", "entries": [{**entry, "theme": {**DARK, "picture": "x"}},
                                                                   {**entry, "id": "b1", "name": "Swap", "category": "Controls"}]})
    addon_store._cache(url).parent.mkdir(parents=True)
    addon_store._cache(url).write_text(text)
    settings_api._save({"addons": {"stores": [url]}, "library": {"roms": str(home / "roms")}})
    items = settings_api.handle({"page": "addons/store"})["items"]
    assert [(i["name"], i["tab"], i["theme"]) for i in items] == [("Swap", "Controls", {}), ("Sky", "Themes", DARK)]
    assert settings_api.handle({"page": "addons/store/themes"})["items"] == items
    assert [i["name"] for i in settings_api.handle({"page": "addons/store/game/nes-castlevania-usa"})["items"]] == ["Swap"]


def test_the_program_starts():  # in a process of its own: the tests' import order hides a circle
    assert subprocess.run([sys.executable, "-c", "import teknoarcade.launcher"], capture_output=True, text=True).stderr == ""
