"""Discover and the More page: what addons and IGDB tell about games."""
import hashlib
import json
import urllib.error

import pytest

from teknoarcade import addon_store, igdb, launcher, settings_api, titles


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path))
    monkeypatch.setattr(igdb, "SERVER", "")  # no test asks the real one
    return tmp_path


def ask(page, **kw):
    return settings_api.handle({"page": page, **kw})


def test_names_of_one_game_are_the_same():
    same = ["Legend of Zelda, The - A Link to the Past (USA) [!]", "The Legend of Zelda: A Link to the Past"]
    assert len({titles.key(n) for n in same}) == 1
    assert titles.key("Pok\u00e9mon & Co") == titles.key("Pokemon and Co")
    assert titles.key("Contra") != titles.key("Super Contra")


def test_an_addon_gives_games_and_related_lists(home):
    url = "https://a.test/list.json"
    game = lambda name, **kw: {"kind": "game", "id": f"nes.{name}", "name": name, "system": "nes", **kw}
    cache = addon_store._cache(url)
    cache.parent.mkdir(parents=True)
    cache.write_text(json.dumps({"format": 1, "name": "Facts", "entries": [
        game("One", rating=9, players="1-2", cover="one.png"), game("Two", cover="http://a.test/two.png"), game("Three", rating="x"),
        {**game("Four"), "system": "nowhere"}, {"kind": "list", "name": "Newest", "games": ["nes.two", "nes.gone"]},
        {"kind": "related", "name": "Alike", "for": ["nes.one"], "games": ["nes.three"]},
        {"kind": "order", "name": "Order", "games": ["nes.two", "nes.one"]}]}))
    settings_api._save({"addons": {"stores": [url]}})
    d = ask("addons/discover//")["discover"]
    assert [l[1] for l in d["lists"]] == ["Newest", "All Games"] and [g["name"] for g in d["games"]] == ["Two"]
    every = ask(f"addons/discover/{d['lists'][1][0]}/nes")["discover"]["games"]
    assert [(g["name"], g["rating"], g["players"]) for g in every] == [("One", "5.0", "1-2 Players"), ("Two", "", ""), ("Three", "", "")]
    assert every[0]["cover"]["url"] == "https://a.test/one.png" and every[1]["cover"] is None  # not over http
    m = ask("addons/more/nes/One (USA)")["more"]
    assert [(r["name"], [g["name"] for g in r["games"]], r.get("here")) for r in m["rows"]] == [
        ("Alike", ["Three"], None), ("Order", ["Two", "One"], 1)]


def test_a_game_is_got_from_an_addon_and_checked(home, monkeypatch):
    url, data = "https://a.test/list.json", b"a game"
    sha = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(launcher, "find_exe", lambda *a: home / "menu" / "es-de")
    (home / "menu" / "ES-DE").mkdir(parents=True)
    monkeypatch.setattr(addon_store, "_fetch", lambda url, out, limit: (out.write(data), sha)[1])
    cache = addon_store._cache(url)
    cache.parent.mkdir(parents=True)
    down = [{"name": "Version: 2", "url": "robo.nes", "size": 6, "sha256": sha}, {"name": "Broken", "url": "b.nes", "sha256": "0" * 64},
            {"url": "robo.exe", "sha256": sha}, {"url": "http://a.test/robo.nes", "sha256": sha}, {"url": "robo.nes"}, "x"]
    cache.write_text(json.dumps({"format": 1, "name": "Shelf", "entries": [
        {"kind": "game", "name": "Robo Yard", "system": "nes", "year": 2025, "players": "1-2", "rating": 4.5, "description": "Push.", "downloads": down},
        {"kind": "game", "name": "Robo Yard", "system": "pc", "downloads": [{"url": "a.pcgame", "sha256": sha}]}]}))
    roms = home / "roms"
    settings_api._save({"addons": {"stores": [url]}, "library": {"roms": str(roms)}})
    offers = ask("addons/more/nes/Robo Yard")["more"]["downloads"]
    assert [(d["name"], d["from"], d["size"]) for d in offers] == [("Version: 2", "Shelf", "1 KB"), ("Broken", "Shelf", "")]
    assert ask("addons/more/pc/Robo Yard")["more"]["downloads"] == []
    bad = ask("addons/more/nes/Robo Yard", do="get", value=offers[1]["key"])
    assert "got" not in bad and list((roms / "nes").iterdir()) == []  # not the file the list says
    got = ask("addons/more/nes/Robo Yard", do="get", value=offers[0]["key"])["got"]
    assert got == (roms / "nes" / "Robo Yard (Version - 2).nes").as_posix()
    info = (home / "menu" / "ES-DE" / "gamelists" / "nes" / "gamelist.xml").read_text()
    assert all(t in info for t in ("<name>Robo Yard</name>", "<desc>Push.</desc>", "<rating>0.9</rating>", "20250101T000000", "<players>1-2</players>"))
    assert ask("addons/more/nes/Robo Yard", do="look")["got"] == got
    lists = ask("addons/rows/")["lists"]
    assert [(r["name"], r["from"], r["count"]) for r in lists["rows"]] == [("All Games", "Shelf", 2)]
    assert ask("addons/rows/snes")["lists"]["rows"] == []


def test_igdb_needs_a_key_and_is_asked_once(home, monkeypatch):
    asked = []
    game = lambda i, name, when, on, **kw: {"id": i, "name": name, "first_release_date": when, "platforms": on, "game_type": 0, **kw}
    series = [game(1, "One", 100, [18]), game(2, "Two", 200, [29]), game(3, "One Mod", 300, [18]) | {"game_type": 5}]

    def post(url, body, headers):
        asked.append(url)
        if url == igdb.TOKEN:
            if b"wrong" in body:
                raise urllib.error.HTTPError(url, 403, "no", {}, None)
            return {"access_token": "t", "expires_in": 5000}
        return [game(1, "One", 100, [18], similar_games=[game(9, "Nine", 1, [18]), game(8, "Eight", 1, [48])],
                     collections=[{"name": "Ones", "games": series}])]
    monkeypatch.setattr(igdb, "_post", post)
    assert "Client ID" in ask("addons/source/igdb", do="install")["message"][0] and not igdb.on()
    assert "didn't accept" in ask("addons/source/igdb", do="install", value="id\nwrong")["message"][0] and not igdb.on()
    assert "installed" in ask("addons/source/igdb", do="install", value="id\nsecret")["message"][0] and igdb.on()
    rows = ask("addons/more/nes/One (USA)")["more"]["rows"]
    assert [(r["name"], [(g["name"], g["system"]) for g in r["games"]]) for r in rows] == [
        ("More Like This", [("Nine", "nes")]), ("Release Order \u00b7 Ones", [("One", "nes"), ("Two", "megadrive")])]
    before = len(asked)
    ask("addons/more/nes/One")
    assert len(asked) == before  # its answer was kept
    ask("addons/source/igdb", do="remove")
    assert not igdb.on() and "igdb" not in launcher.user_settings()


def test_igdb_through_the_server_needs_no_key(home, monkeypatch):
    asked = []
    monkeypatch.setattr(igdb, "SERVER", "https://server.test/")
    monkeypatch.setattr(igdb, "_post", lambda url, body, headers: asked.append((url, headers)) or [
        {"name": "One", "platforms": [18], "game_type": 0, "first_release_date": 100}])
    assert igdb.on() and [g["name"] for g in igdb.games("igdb-popular", ["nes"])] == ["One"]
    assert [url for url, _ in asked] == ["https://server.test/"] and "Authorization" not in asked[0][1]
    ask("addons/source/igdb", do="remove")
    assert not igdb.on()
    ask("addons/source/igdb", do="install")
    assert igdb.on()


def test_an_authors_page_and_following(home):
    url, sha = "https://a.test/list.json", "0" * 64
    theme = {"background": "#0b1a2c", "surface": "#1d3a5c", "accent": "#0f766e", "accent_end": "#2563eb"}
    look = lambda i, who: {"kind": "addon", "id": i, "name": i, "author": who, "url": "x.zip", "sha256": sha, "theme": theme}
    cache = addon_store._cache(url)
    cache.parent.mkdir(parents=True)
    cache.write_text(json.dumps({"format": 1, "name": "Club", "author": "Hal", "description": "Hello", "entries": [
        look("neon", "Mia"), look("wood", "Joe"), {"kind": "game", "id": "nes.one", "name": "One", "system": "nes"},
        {"kind": "list", "name": "Mine", "author": "Mia", "games": ["nes.one"]}]}))
    settings_api._save({"addons": {"stores": [url]}})
    a = ask("addons/author/mia")["author"]
    assert (a["name"], [i["name"] for i in a["items"]], [l["name"] for l in a["lists"]], a["similar"], a["shops"]) == (
        "Mia", ["neon"], ["Mine"], ["Joe"], ["Club"])
    hal = ask("addons/author/Hal")["author"]
    assert hal["about"] == "Hello" and [l["name"] for l in hal["lists"]] == ["All Games"] and not hal["followed"]
    ask("addons/author/Mia", do="follow", value=True)
    assert ask("addons/store")["following"] == ["Mia"] and ask("addons/author/mia")["author"]["followed"]
    ask("addons/author/mia", do="follow", value=False)
    assert ask("addons/store")["following"] == []


def test_igdb_fills_the_gaps_once(home, tmp_path, monkeypatch):
    from teknoarcade import esde
    lists, roms, asked = tmp_path / "gamelists" / "nes", tmp_path / "roms", []
    (roms / "nes").mkdir(parents=True)
    lists.mkdir(parents=True)
    for n in ("One (USA)", "Mine", "Gone"):
        (roms / "nes" / f"{n}.nes").write_text("x")
    (lists / "gamelist.xml").write_text("<gameList>" + "".join(
        f"<game><path>./{n}.nes</path><name>{n}</name>{d}</game>" for n, d in
        (("One (USA)", ""), ("Mine", "<desc>My words</desc>"), ("Gone", ""))) + "</gameList>")
    monkeypatch.setattr(igdb, "SERVER", "https://server.test/")
    monkeypatch.setattr(igdb.time, "sleep", lambda s: None)
    monkeypatch.setattr(igdb, "_post", lambda url, body, headers: asked.append(body) or [
        {"name": n, "platforms": [18], "summary": "Theirs", "total_rating": 80, "cover": {"image_id": "c"}} for n in ("One", "Mine")])
    monkeypatch.setattr(addon_store, "_fetch", lambda url, f, most: f.write(b"\xff\xd8\xff"))
    assert igdb.fill(tmp_path) == 2 and len(asked) == 3
    assert igdb.fill(tmp_path) == 0 and len(asked) == 3  # what IGDB doesn't have isn't asked again either
    assert (tmp_path / "downloaded_media" / "nes" / "covers" / "One (USA).jpg").exists()
    esde.write_gamelists(tmp_path, roms, {})
    text = (lists / "gamelist.xml").read_text()
    assert text.count("Theirs") == 1 and "My words" in text and text.count("<rating>0.8</rating>") == 2
