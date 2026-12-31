import json

from teknoarcade import launcher, settings_api
from test_addons import nes
from test_launcher import home, install  # noqa: F401  (home: the fixture)


def ask(menu, **request):
    (menu / "request.json").write_text(json.dumps(request))
    assert settings_api.main([str(menu / "request.json"), str(menu / "reply.json")]) == 0
    return json.loads((menu / "reply.json").read_text())


def test_player_pages(home, tmp_path):
    assert ask(tmp_path, page="players")["rows"][0]["label"] == "No Players Yet"
    store = tmp_path / "players" / "players.json"
    store.parent.mkdir()
    store.write_text(json.dumps({"current": "p2", "players": [{"id": "p1", "name": "Ana", "picture": "cat"},
                                                              {"id": "p2", "name": "Zoë", "picture": "owl"}]}), encoding="utf-8")
    assert [r["label"] for r in ask(tmp_path, page="players")["rows"]] == ["Ana", "Zoë", "Everyone", "Save Backup", "Show My Game In Discord"]
    ask(tmp_path, page="players/p1", set={"name": "  A name that is far too long ", "own_saves": True, "ask": False})
    data = json.loads(store.read_text(encoding="utf-8"))
    assert data["players"][0] == {"id": "p1", "name": "A name that is f", "picture": "cat", "own_saves": True}
    assert data["ask"] is False and data["current"] == "p2"
    assert ask(tmp_path, page="players/p1/picture", do="use:robot")["back"] == "players/p1/picture"
    assert ask(tmp_path, page="players/p1/picture")["crumb"].endswith("A name that is f")
    ask(tmp_path, page="players/p1", do="remove")
    assert [p["id"] for p in json.loads(store.read_text(encoding="utf-8"))["players"]] == ["p2"]
    assert "Something went wrong" in ask(tmp_path, page="players/p1")["message"][0]


def test_own_saves(home, monkeypatch):
    install(home, "retroarch", "retroarch")
    assert str(home / "saves") in launcher.prepare(nes(home), "linux").dirs
    monkeypatch.setenv("TEKNOARCADE_PLAYER", "p2")
    assert str(home / "players" / "p2" / "saves") in launcher.prepare(nes(home), "linux").dirs
    monkeypatch.setenv("TEKNOARCADE_PLAYER", "../x")
    assert str(home / "saves") in launcher.prepare(nes(home), "linux").dirs
