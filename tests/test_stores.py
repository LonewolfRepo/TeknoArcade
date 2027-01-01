"""The stores' own files: what is installed, what the user owns, what is left to install."""
import base64
import json
import sqlite3

import pytest

from teknoarcade import igdb, settings_api, stores, titles


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "pd"))
    monkeypatch.setattr(igdb, "SERVER", "")
    return tmp_path


def _epic(home):
    data = home / "pd" / "Epic" / "EpicGamesLauncher" / "Data"
    (data / "Manifests").mkdir(parents=True)
    (data / "Catalog").mkdir()
    game = home / "games" / "Celeste"
    game.mkdir(parents=True)
    base = {"CatalogNamespace": "ns", "CatalogItemId": "item", "InstallLocation": str(game)}
    (data / "Manifests" / "a.item").write_text(json.dumps({**base, "AppName": "Salt", "DisplayName": "Celeste\u2122", "AppCategories": ["games"]}))
    (data / "Manifests" / "b.item").write_text(json.dumps({**base, "AppName": "Dlc", "DisplayName": "Extra", "AppCategories": ["addons"]}))
    (data / "Manifests" / "c.item").write_text("{broken")
    item = lambda title, app, **kw: {"title": title, "namespace": "ns", "categories": [{"path": "games"}],
                                     "releaseInfo": [{"appId": app, "platform": ["Windows"]}],
                                     "keyImages": [{"type": "DieselGameBoxTall", "url": f"https://e.test/{app}.jpg"}], **kw}
    (data / "Catalog" / "catcache.bin").write_bytes(base64.b64encode(json.dumps([
        item("Celeste", "Salt"), item("Alan Wake II", "Heron"), item("Some DLC", "D", mainGameItem={"id": "x"}), item("Plugin", "P", namespace="ue")]).encode()))


def _gog(home):
    f = home / "pd" / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db"
    f.parent.mkdir(parents=True)
    con = sqlite3.connect(f)
    con.executescript("CREATE TABLE GamePieceTypes(id, type); CREATE TABLE GamePieces(releaseKey, gamePieceTypeId, value);"
                      "CREATE TABLE ProductPurchaseDates(gameReleaseKey);"
                      "INSERT INTO GamePieceTypes VALUES (1,'title'),(2,'originalImages'),(3,'dlcs');"
                      "INSERT INTO ProductPurchaseDates VALUES ('gog_1'),('gog_2'),('steam_5');")
    con.executemany("INSERT INTO GamePieces VALUES (?,?,?)", [
        ("gog_1", 1, '{"title": "The Witcher 3"}'), ("gog_1", 2, '{"verticalCover": "https://g.test/w.webp"}'), ("gog_1", 3, '{"dlcs": ["gog_2"]}'),
        ("gog_2", 1, '{"title": "Hearts of Stone"}'), ("steam_5", 1, '{"title": "On Steam"}'), ("gog_9", 1, '{"title": "Not Mine"}')])
    con.commit()
    con.close()


def test_owned_games_are_on_discover_until_they_are_installed(home, monkeypatch):
    _epic(home)
    _gog(home)
    assert [(g["name"], g["id"]) for g in stores.epic_games()] == [("Celeste", "Salt")]
    assert "ns%3Aitem%3ASalt" in stores.epic_games()[0]["url"]
    assert stores.installed()[0]["cover"] == "https://e.test/Salt.jpg"
    assert [g["name"] for g in stores.to_install()] == ["Alan Wake II", "The Witcher 3"]
    first = settings_api.handle({"page": "addons/rows/"})["lists"]["rows"][0]
    assert first["key"] == "stores" and [(g["name"], g["store"]) for g in first["games"]] == [("Alan Wake II", "Epic Games"), ("The Witcher 3", "GOG")]
    opened = []
    monkeypatch.setattr(stores.os, "startfile", opened.append, raising=False)
    offer = titles.downloads("pc", "The Witcher 3")[0]
    assert offer["name"] == "Install With GOG" and "GOG" in titles.get("pc", "The Witcher 3", offer["key"])["message"][0]
    assert opened == ["goggalaxy://openGameView/1"]
    settings_api.handle({"page": "library/stores", "set": {"gog": False}})
    assert [g["name"] for g in stores.to_install()] == ["Alan Wake II"]


def test_battlenet_and_ea_games(home):
    folder = home / "games" / "ea"
    (folder / "__Installer").mkdir(parents=True)
    (folder / "Game.exe").write_text("")
    (folder / "__Installer" / "installerdata.xml").write_text(
        '<DiPManifest><contentIDs><contentID>77</contentID></contentIDs><gameTitles><gameTitle locale="en_US">Racer\u00ae</gameTitle></gameTitles>'
        "<runtime><launcher><filePath>[HKEY_LOCAL_MACHINE\\SOFTWARE\\EA\\Install Dir]Trial.exe</filePath><trial>1</trial></launcher>"
        "<launcher><filePath>[HKEY_LOCAL_MACHINE\\SOFTWARE\\EA\\Install Dir]Game.exe</filePath></launcher></runtime></DiPManifest>", encoding="utf-8")
    p = lambda name, folder, remove="", key="k": {"key": key, "name": name, "folder": str(folder), "remove": remove}
    ea = stores.ea_games([p("Racer", folder), p("Racer", folder, key="Steam App 5")])
    assert [(g["name"], g["id"], g["exe"]) for g in ea] == [("Racer", "77", str(folder / "Game.exe"))]
    remove = r'"C:\ProgramData\Battle.net\Agent\Blizzard Uninstaller.exe" --lang=enUS --uid=hs_beta --displayname="Hearthstone"'
    bnet = stores.battlenet_games([p("Battle.net", home), p("Hearthstone", folder, remove), p("Agent", folder, "Battle.net --uid=agent ")])
    assert [(g["name"], g["args"]) for g in bnet] == [("Hearthstone", '--exec="launch WTCG"')]


def test_the_steam_key_stays_out_of_what_is_said(home, monkeypatch):
    steam = home / "steam"
    (steam / "config").mkdir(parents=True)
    (steam / "config" / "loginusers.vdf").write_text('"users"\n{\n"76561190000000001"\n{\n"MostRecent" "0"\n}\n"76561190000000002"\n{\n"MostRecent" "1"\n}\n}')
    assert stores.steam_id(steam) == "76561190000000002"
    settings_api.handle({"page": "library/stores/steam", "set": {"steam_key": "SECRET"}})
    assert "SECRET" not in json.dumps(settings_api.handle({"page": "library/stores/steam"}))
    assert "SECRET" not in (home / "home" / "settings.yaml").read_text() if (home / "home" / "settings.yaml").exists() else True


def test_a_game_of_the_users_own(home):
    exe = home / "games" / "My Game" / "bin" / "game.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    roms = home / "home" / "roms"
    settings_api.handle({"page": "library/stores/add", "do": f"add:{exe}"})
    assert [f.stem for f in stores._mine(roms)] == ["My Game"]
    stores.sync(roms, found=[])
    assert [f.stem for f in stores._mine(roms)] == ["My Game"]  # a sync leaves it
    settings_api.handle({"page": "library/stores", "do": "remove:My Game.pcgame"})
    assert not stores._mine(roms)


def test_waiting_for_a_game_whose_launcher_closes_first():
    seen = iter([False, True, False, True, True, False, False, False, False])
    stores._wait(lambda: next(seen, False), start=5, gone=0.02, step=0.01)
