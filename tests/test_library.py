import json
import os
import shutil
from pathlib import Path

import pytest

from teknoarcade import library, verify


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", "")
    return tmp_path / "home"


def make(path: Path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_find_games(tmp_path):
    src = tmp_path / "games"
    make(src / "NES ROMS" / "Super Mario Bros.zip")
    make(src / "loose" / "Zelda.nes")
    make(src / "loose" / "readme.txt")
    make(src / "MAME" / "sf2.zip")
    make(src / "TMNT" / "tmnt.windowsloader")
    make(src / "TMNT" / "Data" / "level.zip")       # part of the dump, not a game
    make(src / "TMNT" / "BepInEx" / "plugin.zip")
    make(src / "TeknoArcade" / "tools.zip")          # "arcade" inside a word is no system
    make(src / "jre" / "legal" / "LICENSE.md")         # .md is Markdown unless the folder says Mega Drive
    make(src / "TeknoParrotUi-2" / "TeknoParrotUi.exe")  # an emulator's own install: its BIOS is no game
    make(src / "TeknoParrotUi-2" / "CrediarDolphin" / "Sys" / "Triforce" / "segaboot.gcm")
    found = {(s, p.relative_to(src).as_posix()) for s, p in library.find_games(src)}
    assert found == {("nes", "NES ROMS/Super Mario Bros.zip"), ("nes", "loose/Zelda.nes"),
                     ("mame", "MAME/sf2.zip"), ("windows-arcade", "TMNT")}


def test_best_match():
    names = ["Super Mario Bros. (Japan)", "Super Mario Bros. (World)", "Super Mario Bros. 3 (USA)"]
    assert library.best_match("Super Mario Bros.", names) == "Super Mario Bros. (World)"
    assert library.best_match("Super Mario Bros. 3 (USA) [!]", names) == "Super Mario Bros. 3 (USA)"
    assert library.best_match("Tetris", names) is None
    assert library._clean("Dr. Mario: A/B") == "Dr. Mario_ A_B"


def test_sync_links_without_copying(tmp_path, home):
    src = tmp_path / "games"
    rom = make(src / "NES ROMS" / "Super Mario Bros.zip")
    make(src / "TMNT" / "tmnt.windowsloader")
    roms = tmp_path / "roms"
    library.add_folder(src)
    library.add_folder(src)  # once only
    assert library.settings()["folders"] == [str(src.resolve())]
    added = library.sync(roms, log=lambda m: None)
    assert {(s, p.name) for s, p in added} == {("nes", "Super Mario Bros.zip"), ("windows-arcade", "TMNT")}
    linked = roms / "nes" / "Super Mario Bros.zip"
    assert linked.read_text() == "x" and linked.stat().st_ino == rom.stat().st_ino
    assert (roms / "windows-arcade" / "TMNT" / "tmnt.windowsloader").exists()
    assert library.sync(roms, log=lambda m: None) == []  # nothing new
    other = make(roms / "nes" / "Mine.zip")  # a game put there by hand stays
    old = make(src / "jre" / "LICENSE.md")  # linked by an older rule that no longer finds it
    (roms / "megadrive").mkdir()
    os.link(old, roms / "megadrive" / "LICENSE.md")
    assert library.remove_folder(str(src.resolve()), roms, log=print) == 3
    assert old.exists() and not (roms / "megadrive" / "LICENSE.md").exists()
    assert not linked.exists() and not (roms / "windows-arcade" / "TMNT").exists()
    assert rom.read_text() == "x" and (src / "TMNT" / "tmnt.windowsloader").exists() and other.exists()
    assert library.settings()["folders"] == []
    assert library.broad(Path.home()) and library.broad(Path("/")) and not library.broad(src)


def test_fetch_art(tmp_path, home, monkeypatch):
    roms, media = tmp_path / "roms", tmp_path / "media"
    make(roms / "nes" / "Super Mario Bros.zip")
    make(roms / "nes" / "Unknown Game.nes")
    monkeypatch.setattr(library, "listing", lambda playlist, kind: ["Super Mario Bros. (World)"])
    monkeypatch.setattr(library, "_get", lambda url: b"\x89PNG" + url.encode())
    assert library.fetch_art(roms, media, log=lambda m: None) == 3
    cover = media / "nes" / "covers" / "Super Mario Bros.png"
    assert cover.read_bytes().decode("latin1").endswith("Named_Boxarts/Super%20Mario%20Bros.%20%28World%29.png")
    assert library.fetch_art(roms, media, log=lambda m: None) == 0  # misses remembered, hits kept


def test_listing_and_symlinked_image(monkeypatch, home):
    pages = {
        f"{library.API}/Nintendo_-_Nintendo_Entertainment_System/git/trees/master":
            '{"tree": [{"path": "Named_Boxarts", "sha": "abc"}]}',
        f"{library.API}/Nintendo_-_Nintendo_Entertainment_System/git/trees/abc":
            '{"tree": [{"path": "Contra (USA).png"}, {"path": "Contra (Japan).png"}, {"path": "notes.txt"}]}',
        f"{library.RAW}/Nintendo_-_Nintendo_Entertainment_System/master/Named_Boxarts/Contra%20%28Japan%29.png":
            "Contra (USA).png",
        f"{library.RAW}/Nintendo_-_Nintendo_Entertainment_System/master/Named_Boxarts/Contra%20%28USA%29.png":
            "\x89PNG...",
    }
    monkeypatch.setattr(library, "_get", lambda url: pages[url].encode())
    nes = library.LIBRETRO["nes"]
    assert library.listing(nes, "Named_Boxarts") == ["Contra (USA)", "Contra (Japan)"]
    assert library.image(nes, "Named_Boxarts", "Contra (Japan)") == "\x89PNG...".encode()
    library._listings.clear()
    monkeypatch.setattr(library, "_get", lambda url: 1 / 0)  # no request: the list comes from the disk
    assert library.listing(nes, "Named_Boxarts") == ["Contra (USA)", "Contra (Japan)"]


def test_more_systems_from_folder_names(tmp_path):
    src = tmp_path / "games"
    make(src / "PlayStation Portable" / "Patapon.iso")
    make(src / "Master System" / "Alex Kidd.zip")
    make(src / "DOS" / "Doom.zip")
    make(src / "Dark Shadows" / "x.zip")  # not DOS
    make(src / "loose" / "Tetris.gb")
    found = {(s, p.name) for s, p in library.find_games(src)}
    assert found == {("psp", "Patapon.iso"), ("mastersystem", "Alex Kidd.zip"), ("dos", "Doom.zip"), ("gb", "Tetris.gb")}


def test_game_list_for_settings(tmp_path, home):
    from teknoarcade import game_settings
    roms = tmp_path / "roms"
    make(roms / "nes" / "Contra (U).zip")
    make(roms / "windows-arcade" / "TMNT" / "tmnt.windowsloader")
    make(home / "profiles" / "nes-contra-u.yaml", "name: Contra\nsystem: nes\nrom: x\n")
    names = [(n, p.name) for n, p, _ in game_settings.games(roms)]
    assert names == [("Contra", "nes-contra-u.yaml"), ("TMNT", "windows-arcade-tmnt.yaml")]


def test_game_list_one_entry_per_file(tmp_path, home):
    from teknoarcade import game_settings
    rom = make(tmp_path / "roms" / "nes" / "Mario.zip")
    for name in ("a-mario", "nes-mario"):
        make(home / "profiles" / f"{name}.yaml", f"name: {name}\nsystem: nes\nrom: {rom}\n")
    assert [n for n, _, _ in game_settings.games(tmp_path / "roms")] == ["a-mario"]


def test_store_games(tmp_path):
    import json
    import sqlite3
    from teknoarcade import stores
    steam = tmp_path / "Steam"
    make(steam / "steamapps" / "libraryfolders.vdf", '"libraryfolders"\n{\n "1"\n {\n  "path"  "%s"\n }\n}' %
         str(tmp_path / "Lib").replace("\\", "\\\\"))
    make(steam / "steamapps" / "appmanifest_620.acf", '"AppState"\n{\n "appid" "620"\n "name" "Portal 2"\n "StateFlags" "4"\n}')
    make(steam / "steamapps" / "appmanifest_228980.acf", '"AppState"\n{\n "appid" "228980"\n "name" "Steamworks Common Redistributables"\n "StateFlags" "4"\n}')
    make(tmp_path / "Lib" / "steamapps" / "appmanifest_70.acf", '"AppState"\n{\n "appid" "70"\n "name" "Half-Life: Source"\n "StateFlags" "4"\n}')
    make(tmp_path / "Lib" / "steamapps" / "appmanifest_99.acf", '"AppState"\n{\n "appid" "99"\n "name" "Downloading"\n "StateFlags" "1026"\n}')
    assert [g["id"] for g in stores.steam_games(steam)] == ["620", "70"]

    db = tmp_path / "butler.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE games (id INTEGER, title TEXT, cover_url TEXT)")
    con.execute("CREATE TABLE caves (id TEXT, game_id INTEGER, verdict TEXT)")
    con.execute("INSERT INTO games VALUES (1, 'Celeste', 'https://img/c.png'), (2, 'Tool', NULL)")
    con.execute("INSERT INTO caves VALUES ('a', 1, ?), ('b', 2, ?)",
                (json.dumps({"basePath": "C:/itch/celeste", "candidates": [{"path": "Celeste.exe"}]}),
                 json.dumps({"basePath": "C:/itch/tool", "candidates": [{"path": "readme.html"}]})))
    con.commit()
    con.close()
    itch = stores.itch_games(db)
    assert [(g["name"], Path(g["exe"]).name) for g in itch] == [("Celeste", "Celeste.exe")]

    roms = tmp_path / "roms"
    found = stores.steam_games(steam) + itch
    added = stores.sync(roms, log=lambda m: None, found=found)
    assert sorted(p.name for _, p in added) == ["Celeste.pcgame", "Half-Life Source.pcgame", "Portal 2.pcgame"]
    assert stores.sync(roms, log=lambda m: None, found=found) == []      # nothing new the second time
    (roms / "pc" / "Mine.pcgame").write_text('{"exe": "C:/games/mine.exe"}')  # the user's own: no store
    stores.sync(roms, log=lambda m: None, found=found[:1])               # the others were uninstalled
    assert sorted(p.name for p in (roms / "pc").iterdir()) == ["Mine.pcgame", "Portal 2.pcgame"]


def test_dump_known_by_its_exe(tmp_path, home):
    wal = home / "emulators" / "windowsarcadeloader"
    make(wal / "arcade-launcher.exe")
    make(wal / "systemprofiles" / "exe-index.yaml",
         "- {game: batman, exe: sdaemon.exe, size: 5, md5: x}\n- {game: other, exe: game.exe, size: 1, md5: y}\n")
    src = tmp_path / "Downloads"
    make(src / "Batman" / "sdaemon.exe", "12345")
    make(src / "Batman" / "Movies" / "intro.zip")
    make(src / "Fake" / "sdaemon.exe", "1234")  # another size: not Batman
    assert [(s, p.name) for s, p in library.find_games(src)] == [("windows-arcade", "Batman")]
    roms = tmp_path / "roms"
    library.sync(roms, log=lambda m: None, only=str(src))
    dump = roms / "windows-arcade" / "Batman"  # named after the game id
    assert verify.loader_exe(dump / "batman.windowsloader") == "sdaemon.exe"
    assert (dump / "Movies" / "intro.zip").exists() and (dump / "sdaemon.exe").read_text() == "12345"
    assert sorted(p.name for p in (src / "Batman").iterdir()) == ["Movies", "sdaemon.exe"]  # the dump untouched
    make(dump / "F" / "settings.dat", "the game's own save")  # written by the game on its first run
    assert library.remove_folder(str(src), roms, log=lambda m: None) == 1
    assert [p.name for p in dump.iterdir()] == ["F"] and (src / "Batman" / "Movies" / "intro.zip").exists()
    library.sync(roms, log=lambda m: None, only=str(src))  # added again: its save is still there
    assert (dump / "batman.windowsloader").exists() and (dump / "F" / "settings.dat").read_text() == "the game's own save"


def test_remove_keeps_teknoarcades_own_games(tmp_path, home):
    roms = tmp_path / "roms"
    mine = home / "games" / "TMNT"  # a set-up copy inside TeknoArcade's own folder
    make(mine / "tmnt.windowsloader")
    (roms / "windows-arcade").mkdir(parents=True)
    os.symlink(mine, roms / "windows-arcade" / "TMNT")
    assert library.remove_folder(str(tmp_path), roms, log=lambda m: None) == 0
    assert (roms / "windows-arcade" / "TMNT").exists()


def test_sync_skips_a_game_the_menu_has(tmp_path, home):
    wal = home / "emulators" / "windowsarcadeloader"
    make(wal / "arcade-launcher.exe")
    make(wal / "systemprofiles" / "exe-index.yaml", "- {game: tmnt, exe: TMNT.exe, size: 3, md5: x}\n")
    roms = tmp_path / "roms"
    make(roms / "windows-arcade" / "TMNT" / "tmnt.windowsloader", "TMNT.exe")  # the set-up copy
    src = tmp_path / "Downloads"
    make(src / "TMNT (1.59)" / "TMNT.exe", "abc")  # the original download of the same game
    assert library.sync(roms, log=lambda m: None, only=str(src)) == []


def test_extra_files_found_for_every_game(tmp_path, home):
    wal = home / "emulators" / "windowsarcadeloader"
    make(wal / "arcade-launcher.exe")
    make(wal / "systemprofiles" / "exe-index.yaml", "- {game: jla, exe: JLA.exe, size: 3, md5: x}\n")
    make(wal / "systemprofiles" / "globalvr" / "jla.yaml",
         'files:\n  ir50_32.dll: "{dump}/System Files/ir50_32.dll"\n  x.dll: "{payloads}/x.dll"\n')
    src = tmp_path / "Downloads"
    make(src / "JLA" / "JLA.exe", "abc")
    roms = tmp_path / "roms"
    library.sync(roms, log=lambda m: None, only=str(src))
    dump = roms / "windows-arcade" / "JLA"  # no profile name: the download folder's
    assert library.fill_extras(dump, log=lambda m: None) == ["System Files/ir50_32.dll"]  # nowhere yet
    make(library.extras_dir() / "IR50_32.DLL", "codec")  # dropped once, any case
    assert library.fill_extras(dump, log=lambda m: None) == []
    assert (dump / "System Files" / "ir50_32.dll").read_text() == "codec"
    assert not (src / "JLA" / "System Files").exists()  # the download untouched
    make(library.extras_dir() / "ir41_32.ax", "indeo 4")  # Indeo XP's name: any game's movies get it
    library.fill_extras(dump, log=lambda m: None)
    assert (dump / "ir41_32.dll").read_text() == "indeo 4" and not (src / "JLA" / "ir41_32.dll").exists()


def test_runtimes_from_profile_tricks(tmp_path, home):
    from teknoarcade import runtimes
    wal = home / "emulators" / "windowsarcadeloader"
    make(wal / "arcade-launcher.exe")
    make(wal / "systemprofiles" / "unis" / "after-dark.yaml", "tricks: [d3dx9_43, vcrun2008]\nprefix_tricks: [dotnet20]\n")
    dump = tmp_path / "AD"
    make(dump / "after-dark.windowsloader", "GamePlayer.exe")
    verbs = library.wal_profile(dump)["tricks"]
    assert runtimes.for_verbs(verbs + ["vcrun2019", "vcrun2022"]) == ["vcrun2008", "dotnet35", "vcrun2022"]


def test_runtimes_wal_reported(tmp_path, home):
    from teknoarcade import runtimes
    log = "x\nlauncher: runtimes: install on this PC if the game needs them: physx: NVIDIA PhysX System Software; vcrun2005: the Visual C++ 2005 redistributable\n"
    assert runtimes.from_log(log) == ["physx", "vcrun2005"]
    assert runtimes.from_log("nothing") == []
    runtimes.remember("windows-arcade-jla", ["physx"])
    assert runtimes.remembered("windows-arcade-jla") == ["physx"]


def test_physx_not_offered_when_the_game_has_its_own(tmp_path, monkeypatch):
    from teknoarcade import runtimes
    monkeypatch.setattr(runtimes, "installed", lambda k: False)
    make(tmp_path / "JLA" / "PhysXCore.dll")
    assert runtimes.missing(["physx", "vcrun2008"], tmp_path / "JLA") == ["vcrun2008"]
    # the loader names PhysX for every game: only a game importing PhysXLoader.dll gets it
    (tmp_path / "MKDX").mkdir()
    (tmp_path / "MKDX" / "game.exe").write_bytes(b"MZ d3d10.dll")
    assert runtimes.missing(["physx"], tmp_path / "MKDX") == []
    (tmp_path / "Batman").mkdir()
    (tmp_path / "Batman" / "game.exe").write_bytes(b"MZ PhysXLoader.dll")
    assert runtimes.missing(["physx"], tmp_path / "Batman") == ["physx"]


def test_pc_dump_data_files_are_no_console_games(tmp_path, home):
    make(tmp_path / "MKDX" / "MKDXUSA.teknoparrot" / "Data" / "stage" / "JR_HIT.col")  # a track's collision mesh
    make(tmp_path / "Coleco" / "Frogger.col")
    assert library.find_games(tmp_path) == [("colecovision", tmp_path / "Coleco" / "Frogger.col")]


def test_teknoparrot_dump_with_another_exe_revision(tmp_path, home):
    wal = home / "emulators" / "windowsarcadeloader"
    make(wal / "arcade-launcher.exe")
    make(wal / "systemprofiles" / "exe-index.yaml", "- {game: mario-kart-arcade-gp-dx, exe: MK_AGP3_FINAL.exe, size: 9, md5: x}\n")
    make(tmp_path / "MKDXUSA.teknoparrot" / "MK_AGP3_FINAL.exe", "other")
    make(tmp_path / "Other" / "MK_AGP3_FINAL.exe", "other")  # outside a TeknoParrot dump: size must match
    assert library.find_games(tmp_path) == [("windows-arcade", tmp_path / "MKDXUSA.teknoparrot")]
    make(wal / "systemprofiles" / "globalvr" / "jla.yaml", 'name: "Justice League: Heroes United"\n')
    assert library._wal_name("jla") == "Justice League - Heroes United"
    assert library._wal_name("mario-kart-arcade-gp-dx") == "Mario Kart Arcade Gp Dx"  # no profile: its id


def test_a_game_moved_to_another_system_stays_there(tmp_path, home):
    src, roms = tmp_path / "Downloads", tmp_path / "roms"
    make(src / "Coleco" / "Game.col")
    assert [d for _, d in library.sync(roms, log=lambda m: None, only=str(src))] == [roms / "colecovision" / "Game.col"]
    (roms / "msx").mkdir()
    (roms / "colecovision" / "Game.col").rename(roms / "msx" / "Game.col")  # the user's fix: really an MSX game
    assert library.sync(roms, log=lambda m: None, only=str(src)) == []


def test_pc_arcade_folder_chosen_by_the_user(tmp_path, home):
    wal = home / "emulators" / "windowsarcadeloader"
    make(wal / "arcade-launcher.exe")
    make(wal / "systemprofiles" / "exe-index.yaml", "- {game: jla, exe: JLA.exe, size: 9, md5: x}\n")
    make(tmp_path / "Arcade" / "Justice League" / "JLA.exe", "another revision")
    make(tmp_path / "Arcade" / "Justice League" / "Data" / "x.col")
    make(tmp_path / "Arcade" / "Not a game" / "readme.txt")
    assert library.find_games(tmp_path / "Arcade", system="windows-arcade") == [("windows-arcade", tmp_path / "Arcade" / "Justice League")]
    assert library.find_games(tmp_path / "Arcade" / "Justice League", system="windows-arcade") == [("windows-arcade", tmp_path / "Arcade" / "Justice League")]


def test_pc_arcade_saves_never_written_into_the_dump(tmp_path, home, monkeypatch):
    src = tmp_path / "Downloads"
    dump = src / "Batman"
    make(dump / "batman.windowsloader", "sdaemon.exe")
    make(dump / "sdaemon.exe", "a big game file")
    score = make(dump / "RuntimeData" / "ScoreTable.txt", "old scores")
    roms = tmp_path / "roms"
    library.add_folder(src)
    library.sync(roms, log=lambda m: None)
    mine = roms / "windows-arcade" / "Batman"
    assert (mine / "sdaemon.exe").stat().st_ino == (dump / "sdaemon.exe").stat().st_ino  # big: linked
    assert not (mine / "RuntimeData").is_symlink()
    (mine / "RuntimeData" / "ScoreTable.txt").write_text("new scores")  # the game saving
    assert score.read_text() == "old scores"  # the user's dump untouched
    # an older version's mirror (the folder linked, the small file hard linked): repaired, scores kept
    shutil.rmtree(mine / "RuntimeData")
    os.symlink(dump / "RuntimeData", mine / "RuntimeData", target_is_directory=True)
    marker = mine / "batman.windowsloader"
    marker.write_text("\n".join(l for l in marker.read_text().splitlines() if l != library._LAYOUT) + "\n")
    (mine / "sdaemon.exe").unlink()
    shutil.copy2(dump / "sdaemon.exe", mine / "sdaemon.exe")  # an older version's copy of game data: linked again
    library.sync(roms, log=lambda m: None)
    assert not (mine / "RuntimeData").is_symlink() and (mine / "RuntimeData" / "ScoreTable.txt").read_text() == "old scores"
    assert (mine / "sdaemon.exe").stat().st_nlink == 2 and (dump / "sdaemon.exe").read_text() == "a big game file"  # game data: linked
    # taken out: links and untouched copies go, what the game changed stays, the dump stays whole
    (mine / "RuntimeData" / "ScoreTable.txt").write_text("played")
    library.remove_folder(str(src.resolve()), roms, log=lambda m: None)
    assert (mine / "RuntimeData" / "ScoreTable.txt").read_text() == "played" and not (mine / "sdaemon.exe").exists()
    assert score.read_text() == "old scores" and (dump / "sdaemon.exe").exists()


def test_pc_arcade_covers(tmp_path, home, monkeypatch):
    roms, media = tmp_path / "roms", tmp_path / "media"
    for name in ("Batman", "Justice League Heroes United", "Mine"):
        make(roms / "windows-arcade" / name / f"{name[:3].lower()}.windowsloader", "game.exe\n")
    make(roms / "windows-arcade" / "Mine" / "cover.png", "my picture")
    tree = {"tree": [{"path": "Icons/Batman.png"}, {"path": "Icons/JusticeLeague.png"}, {"path": "README.md"}]}
    monkeypatch.setattr(library, "_get", lambda url: json.dumps(tree).encode() if "api.github" in url else url.encode())
    assert library.wal_art(roms, media, log=lambda m: None) == 3
    covers = media / "windows-arcade" / "covers"
    assert (covers / "Batman" / "bat.png").read_text().endswith("/Icons/Batman.png")
    assert (covers / "Justice League Heroes United" / "jus.png").read_text().endswith("/Icons/JusticeLeague.png")
    assert (covers / "Mine" / "min.png").read_text() == "my picture"     # the user's own picture wins
    assert library.wal_art(roms, media, log=lambda m: None) == 0         # nothing new the second time
