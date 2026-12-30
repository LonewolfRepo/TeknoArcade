import os
import stat
from pathlib import Path

import pytest
import yaml

from teknoarcade import launcher, scanner
from teknoarcade.__main__ import main

EXAMPLES = Path(__file__).parent.parent / "examples" / "profiles"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TEKNOARCADE_WINE", "wine")
    monkeypatch.setenv("PATH", "")  # only emulators we install below are found
    return tmp_path / "home"


def install(home, emu_id, exe):
    exe = exe[0] if isinstance(exe, list) else exe
    p = home / "emulators" / emu_id / exe
    p.parent.mkdir(parents=True, exist_ok=True)
    # both names: tests prepare for a given OS, the UI for the host's
    for name in {exe, exe if "." in exe else exe + ".exe"}:
        (p.parent / name).write_text("")
        (p.parent / name).chmod((p.parent / name).stat().st_mode | stat.S_IEXEC)
    if emu_id == "retroarch":
        add_cores(p.parent)
    return p


def add_cores(folder):
    (folder / "cores").mkdir(exist_ok=True)
    for system in launcher.load_data("systems.yaml").values():
        core = system.get("core")
        for c in [core] if isinstance(core, str) else core or []:
            for ext in ("so", "dll"):
                (folder / "cores" / f"{c}_libretro.{ext}").touch()


def test_retroarch_command_and_append_config(home):
    exe = install(home, "retroarch", "retroarch")
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "street-fighter-ii.yaml"), "linux")
    cfg = str(home / "run" / "street-fighter-ii" / "retroarch.cfg")
    assert launch.cmd == [str(exe), "-f", "-c", cfg, "-L", str(exe.parent / "cores" / "fbneo_libretro.so"),
                          "/games/roms/cps1/sf2.zip"]
    # our own config: no remaps or binds from another frontend's retroarch.cfg
    assert 'video_fullscreen = "true"' in launch.files[cfg]
    assert 'auto_remaps_enable = "false"' in launch.files[cfg]
    assert f'cheat_database_path = "{home}' in launch.files[cfg]  # ours, not the install's
    assert "input_remapping_directory" in launch.files[cfg] and "street-fighter-ii" in launch.files[cfg]


def test_windows_core_is_a_dll(home):
    install(home, "retroarch", "retroarch.exe")
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "super-mario-world.yaml"), "windows")
    assert launch.cmd[5].endswith("snes9x_libretro.dll")


def test_supermodel_ini_gets_pad_mapping_and_keeps_user_keys(home):
    exe = install(home, "supermodel", "supermodel")
    ini = exe.parent / "Config" / "Supermodel.ini"
    ini.parent.mkdir()
    ini.write_text("[Global]\nInputCoin1 = \"KEY_5\"\nXResolution = 1920\n")
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "daytona-usa-2.yaml"), "linux")
    out = launch.files[str(ini)]
    assert "XResolution = 1920" in out           # user's own key kept
    assert 'InputCoin1 = "KEY_5,JOY1_BUTTON7"' in out  # the panel's replaces the old mapping
    launcher.write_files(launch)
    assert Path(str(ini) + ".orig").read_text().startswith("[Global]")  # original backed up once


def test_windows_only_loader_runs_under_wine_with_own_prefix(home):
    install(home, "spice2x", "spice64.exe")
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "sound-voltex.yaml"), "linux")
    assert launch.cmd[0] == "wine" and launch.cmd[1].endswith("spice64.exe")
    assert launch.env["WINEPREFIX"] == str(home / "wine" / "sound-voltex")
    assert launch.cwd == "/games/arcade/SDVX/contents"
    assert any("not verified" in w for w in launch.warnings)


def test_windowsarcadeloader_uses_its_batocera_command(home):
    exe = install(home, "windowsarcadeloader", "arcade-launcher")
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "tmnt.yaml"), "linux")
    assert launch.cmd[:5] == [str(exe), "run", "/games/arcade/TMNT/tmnt.windowsloader", "--root", str(exe.parent)]
    assert "WINEPREFIX" not in launch.env  # it manages Wine itself
    assert not launch.warnings


def test_linux_only_loader_refused_on_windows(home):
    with pytest.raises(launcher.LaunchError, match="only runs on linux"):
        launcher.prepare(launcher.load_profile(EXAMPLES / "outrun-2-sp-sdx.yaml"), "windows")


def test_missing_emulator_says_where_to_put_it(home):
    with pytest.raises(launcher.LaunchError, match="not installed"):
        launcher.prepare(launcher.load_profile(EXAMPLES / "crazy-taxi.yaml"), "linux")


def test_every_example_profile_prepares(home):
    emulators = launcher.load_data("emulators.yaml")
    for emu_id, emu in emulators.items():
        for exe in emu["exe"].values():
            install(home, emu_id, exe)
    for p in EXAMPLES.glob("*.yaml"):
        prof = launcher.load_profile(p)
        system = launcher.load_data("systems.yaml")[prof["system"]]
        platforms = emulators[system["emulator"]].get("platforms", ["linux", "windows"])
        assert launcher.prepare(prof, platforms[0]).cmd


def test_scan_finds_games_and_never_overwrites_profiles(tmp_path, home):
    roms = tmp_path / "roms"
    (roms / "snes").mkdir(parents=True)
    (roms / "snes" / "Super Mario World (USA).sfc").write_text("")
    (roms / "snes" / "readme.txt").write_text("")
    dump = roms / "windows-arcade" / "TMNT"
    dump.mkdir(parents=True)
    (dump / "tmnt.windowsloader").write_text("TMNT.exe\n")
    games = scanner.scan(roms)
    assert {g["system"] for g in games} == {"snes", "windows-arcade"}
    out = home / "profiles"
    assert len(scanner.write_profiles(games, out)) == 2
    edited = out / "snes-super-mario-world-usa.yaml"
    edited.write_text("name: mine\nsystem: snes\n")
    assert scanner.write_profiles(games, out) == []
    assert yaml.safe_load(edited.read_text())["name"] == "mine"


def test_cli_dry_run(home, capsys):
    install(home, "flycast", "flycast.exe" if launcher.host_os() == "windows" else "flycast")
    assert main(["launch", str(EXAMPLES / "crazy-taxi.yaml"), "--dry-run"]) == 0
    assert "window:fullscreen=yes" in capsys.readouterr().out


def test_emulator_already_installed_elsewhere_is_used(tmp_path, home):
    elsewhere = tmp_path / "polycade" / "retroarch"
    exe = elsewhere / "retroarch"
    exe.parent.mkdir(parents=True, exist_ok=True)
    add_cores(elsewhere)
    exe.write_text("")
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.yaml").write_text(yaml.safe_dump({"emulator_dirs": {"retroarch": str(elsewhere)}}))
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "street-fighter-ii.yaml"), "linux")
    assert launch.cmd[0] == str(exe)


def test_user_emulator_settings_apply_to_every_game_and_games_override_them(tmp_path, home):
    install(home, "retroarch", "retroarch")
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.yaml").write_text(yaml.safe_dump(
        {"emulator_settings": {"retroarch": {"input_player1_a": "x", "video_fullscreen": "false"}}}))
    prof = launcher.load_profile(EXAMPLES / "street-fighter-ii.yaml")
    prof["settings"] = {"input_player1_a": "z"}
    cfg = next(iter(launcher.prepare(prof, "linux").files.values()))
    assert 'video_fullscreen = "false"' in cfg      # user's setting beats our default
    assert 'input_player1_a = "z"' in cfg           # the game's beats the user's


def test_esde_systems_launch_through_teknoarcade(home, tmp_path, capsys):
    out = tmp_path / "es_systems.xml"
    assert main(["esde", "--out", str(out), "--roms", str(tmp_path / "roms")]) == 0
    assert (tmp_path / "roms" / "teknoarcade" / "settings.teknoarcade").exists()
    xml = out.read_text()
    assert "<name>nes</name>" in xml and ".NES" in xml and ".nes" in xml
    assert "-m teknoarcade launch %ROM% --system windows-arcade" in xml
    assert "-m teknoarcade %BASENAME%" in xml
    assert "<name>lindbergh</name>" not in xml  # folder-based, no files to list


def test_launch_game_file_uses_folder_as_system(home, tmp_path, capsys):
    install(home, "retroarch", "retroarch.exe" if launcher.host_os() == "windows" else "retroarch")
    rom = tmp_path / "roms" / "nes" / "Super Mario Bros.nes"
    rom.parent.mkdir(parents=True)
    rom.write_text("")
    assert main(["launch", str(rom), "--dry-run"]) == 0
    assert "mesen_libretro" in capsys.readouterr().out
    assert main(["launch", str(rom), "--system", "nope", "--dry-run"]) == 2


def settings(home, body):
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.yaml").write_text(yaml.safe_dump(body))


def test_native_controls_keep_the_emulators_own(home):
    install(home, "retroarch", "retroarch")
    prof = {**launcher.load_profile(EXAMPLES / "street-fighter-ii.yaml"), "controls": "native"}
    launch = launcher.prepare(prof, "linux")
    assert "input_player1_b" not in next(iter(launch.files.values()))
    assert "SDL_GAMECONTROLLERCONFIG" not in launch.env


def test_panel_to_retroarch_keys_and_pads(home):
    install(home, "retroarch", "retroarch")
    settings(home, {"controls": {"keyboard": {"p1": {"b4": "j"}},
                                 "pads": {"03000000aaaa": {"name": "Arcade1Up P1", "map": {"b4": "b0", "up": "h0.1"}}}}})
    cfg = next(iter(launcher.prepare(launcher.load_profile(EXAMPLES / "street-fighter-ii.yaml"), "linux").files.values()))
    assert 'input_player1_b = "j"' in cfg            # B4, bottom-left = RetroPad B (south)
    assert 'input_player1_y = "ctrl"' in cfg         # B1, top-left: left Ctrl
    assert 'input_rewind = "nul"' in cfg             # R is player 2's up
    assert 'input_player2_start = "num2"' in cfg
    assert 'input_joypad_driver = "sdl2"' in cfg
    env = launcher.prepare(launcher.load_profile(EXAMPLES / "street-fighter-ii.yaml"), "linux").env
    assert env["SDL_GAMECONTROLLERCONFIG"] == "03000000aaaa,Arcade1Up P1,a:b0,dpup:h0.1,"


def test_panel_to_windowsarcadeloader_layer(home):
    install(home, "windowsarcadeloader", "arcade-launcher")
    settings(home, {"emulator_controls": {"windowsarcadeloader": {"keyboard": {"p2": {"b6": "e"}}}}})
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "tmnt.yaml"), "linux")
    assert launch.cmd[-2] == "--profile"
    layer = yaml.safe_load(launch.files[launch.cmd[-1]])["input"]
    assert layer["keyboard"]["p1"]["KEY_LEFTCTRL"] == "b1"      # the game's button 1
    assert layer["keyboard"]["p2"]["KEY_E"] == "b6"
    assert layer["keyboard"]["p3"]["KEY_I"] == "none"           # WAL's player 3 key, now player 2's B5
    assert layer["keyboard"]["p2"]["KEY_I"] == "b5"
    assert layer["gamepad"]["x"] == "b1" and layer["gamepad"]["back"] == "coin"


def test_panel_to_mame_controller_file(home):
    install(home, "mame", "mame")
    launch = launcher.prepare({"id": "sf2", "name": "SF2", "system": "mame", "rom": "/roms/mame/sf2.zip"}, "linux")
    i = launch.cmd.index("-ctrlr")
    cfg = launch.files[str(Path(launch.cmd[launch.cmd.index("-ctrlrpath") + 1]) / "teknoarcade.cfg")]
    assert launch.cmd[i + 1] == "teknoarcade"
    assert '<port type="P1_BUTTON1"><newseq type="standard">KEYCODE_LCONTROL OR JOYCODE_1_BUTTON3</newseq>' in cfg
    assert '<port type="COIN2"><newseq type="standard">KEYCODE_6 OR JOYCODE_2_SELECT</newseq>' in cfg
    assert "UI_CONFIGURE" not in cfg  # pads only: a keyboard has Tab
    assert "PEDAL" not in cfg
    from teknoarcade import controls
    win = controls.mame_ctrlr(controls.resolve("mame", {}, {}), windows=True)  # PlayStation and Switch pads
    assert '<port type="P1_PEDAL"><newseq type="increment">KEYCODE_LCONTROL OR JOYCODE_1_BUTTON8</newseq>' in win
    assert "KEYCODE_5 OR JOYCODE_1_SELECT OR JOYCODE_1_BUTTON9<" in win
    import xml.etree.ElementTree as ET
    ET.fromstring(cfg)  # well-formed


def test_feedback_reaches_each_emulator(home):
    install(home, "windowsarcadeloader", "arcade-launcher")
    install(home, "mame", "mame")
    settings(home, {"feedback": {"outputs": {"enabled": True}, "guns": {"enabled": True}, "ffb": {"gain": 60}}})
    launch = launcher.prepare(launcher.load_profile(EXAMPLES / "initial-d-zero.yaml"), "linux")  # controls: native
    layer = yaml.safe_load(launch.files[launch.cmd[-1]])
    assert layer["input"]["ffb"] == {"enabled": True, "gain": 60, "invert": False, "gain_constant": 100,
                                     "gain_spring": 100, "gain_damper": 100, "gain_vibration": 100}
    assert layer["env"]["WAL_OUTPUTS_RECOIL_ON"] == "10"
    assert layer["input"]["guns_enabled"] is True and "keyboard" not in layer["input"]
    assert layer["env"]["WAL_OUTPUTS"] == "1"
    mame = launcher.prepare({"id": "sf2", "name": "SF2", "system": "mame", "rom": "/roms/mame/sf2.zip"}, "linux")
    assert mame.cmd[mame.cmd.index("-output") + 1] == "network"


def test_esde_gamelists_get_readable_names_and_keep_scraped_ones(home, tmp_path):
    from teknoarcade import esde
    roms = tmp_path / "roms"
    (roms / "windows-arcade" / "TMNT").mkdir(parents=True)
    (roms / "windows-arcade" / "TMNT" / "teenage-mutant-ninja-turtles.windowsloader").write_text("x")
    (roms / "windows-arcade" / "TMNT" / "UnityPlayer.dll").write_text("")  # part of the dump, no game
    (roms / "nes").mkdir()
    (roms / "nes" / "Super Mario Bros.zip").write_text("")
    appdata = tmp_path / "ES-DE"
    scraped = appdata / "gamelists" / "nes" / "gamelist.xml"
    scraped.parent.mkdir(parents=True)
    scraped.write_text('<gameList><game><path>./Super Mario Bros.zip</path><name>SMB (scraped)</name></game></gameList>')
    esde.write(appdata / "custom_systems" / "es_systems.xml", roms, {})
    arcade = (appdata / "gamelists" / "windows-arcade" / "gamelist.xml").read_text()
    assert "<name>Teenage Mutant Ninja Turtles</name>" in arcade and "UnityPlayer" not in arcade
    assert "SMB (scraped)" in scraped.read_text() and scraped.read_text().count("<game>") == 1
    assert "<name>Settings</name>" in (appdata / "gamelists" / "teknoarcade" / "gamelist.xml").read_text()
    (roms / "teknoarcade" / "controls.teknoarcade").touch()  # an earlier version's entry
    esde.write(appdata / "custom_systems" / "es_systems.xml", roms, {})
    assert "controls" not in (appdata / "gamelists" / "teknoarcade" / "gamelist.xml").read_text()
    assert (appdata / "downloaded_media" / "teknoarcade" / "covers" / "settings.png").stat().st_size > 1000
    assert "<nogamecount>true</nogamecount>" in (appdata / "gamelists" / "teknoarcade" / "gamelist.xml").read_text()
    assert "nogamecount" not in (appdata / "gamelists" / "nes" / "gamelist.xml").read_text()


def test_profile_core_missing_falls_back_to_the_systems(home):
    exe = install(home, "retroarch", "retroarch")
    for f in (exe.parent / "cores").glob("nestopia_*"):
        f.unlink()  # a profile saved with Polycade's RetroArch, which had Nestopia only
    launch = launcher.prepare({"id": "m", "name": "Mario", "system": "nes", "rom": "/r/mario.zip", "core": "nestopia"},
                              "linux")
    assert launch.cmd[launch.cmd.index("-L") + 1].endswith("mesen_libretro.so")
    assert any("no nestopia core: using mesen" in w for w in launch.warnings)


def test_first_installed_core_is_used(home):
    exe = install(home, "retroarch", "retroarch")
    for f in (exe.parent / "cores").glob("mesen_*"):
        f.unlink()  # like Polycade's RetroArch: Nestopia only
    launch = launcher.prepare({"id": "m", "name": "Mario", "system": "nes", "rom": "/r/mario.zip"}, "linux")
    assert launch.cmd[launch.cmd.index("-L") + 1].endswith("nestopia_libretro.so")
    for f in (exe.parent / "cores").glob("*"):
        f.unlink()
    with pytest.raises(launcher.LaunchError, match="no mesen or nestopia or fceumm core"):
        launcher.prepare({"id": "m", "name": "Mario", "system": "nes", "rom": "/r/mario.zip"}, "linux")


def test_panel_to_supermodel(home):
    install(home, "supermodel", "supermodel")
    launch = launcher.prepare({"id": "vf3", "name": "Virtua Fighter 3", "system": "model3", "rom": "/r/vf3.zip"}, "linux")
    ini = next(v for k, v in launch.files.items() if k.endswith("Supermodel.ini"))
    assert 'InputPunch = "KEY_LEFTCTRL,JOY1_BUTTON3"' in ini
    assert 'InputKick2 = "KEY_S,JOY2_BUTTON4"' in ini
    assert 'InputStart1 = "KEY_1,JOY1_BUTTON8"' in ini and 'InputCoin2 = "KEY_6,JOY2_BUTTON7"' in ini


def test_model3_racers_on_a_pad(home):
    exe = install(home, "supermodel", "supermodel")
    game = {"id": "d2", "name": "Daytona USA 2", "system": "model3", "rom": "/r/daytona2.zip"}
    ini = lambda: next(v for k, v in launcher.prepare(game, "linux").files.items() if k.endswith("Supermodel.ini"))
    old = ini()
    assert 'InputAccelerator = "KEY_UP,JOY1_RZAXIS_POS"' in old and 'InputBrake = "KEY_DOWN,JOY1_ZAXIS_POS"' in old
    assert 'InputSteering = "JOY1_XAXIS"' in old and 'InputGearShiftUp = "KEY_SPACE,JOY1_BUTTON6"' in old
    assert "InputSystem" not in old  # a Supermodel without it wouldn't start
    exe.write_bytes(b"..sdl\0sdlgamepad\0..")
    assert 'InputSystem = "sdlgamepad"' in ini()
    settings(home, {"wheels": {"G29": {"steering": {"axis": 0, "left": -32768, "center": 0, "right": 32767}}}})
    assert "InputSystem" not in ini()  # a calibrated wheel is read by its own axes


def test_game_settings_reach_the_loader(home, tmp_path):
    from teknoarcade import game_settings
    exe = install(home, "windowsarcadeloader", "arcade-launcher")
    sp = exe.parent / "systemprofiles" / "nesica" / "dbz.yaml"
    sp.parent.mkdir(parents=True)
    sp.write_text(yaml.safe_dump({"splitscreen": True, "env": {"WAL_CROSSHAIR": "1", "WAL_NESICA_CARD_ID": "70"},
                                  "options": [{"title": "Card", "options": [
                                      {"key": "WAL_NESICA_CARD_ID", "label": "Card number", "kind": "text"},
                                      {"key": "WAL_FREEPLAY", "label": "Free play (game)", "kind": "bool"}]}]}))
    profile = {"id": "windows-arcade-dbz", "name": "DBZ", "system": "windows-arcade", "rom": "/g/DBZ/dbz.windowsloader"}
    opts = {o.path: o for o in game_settings.options_for(profile)}
    assert opts["wal.env.WAL_CROSSHAIR"].default == "1"           # the game's default
    assert opts["wal.env.WAL_FREEPLAY"].label == "Free play (game)"
    assert "wal.env.WAL_SPLITSCREEN" in opts
    card = opts["wal.env.WAL_NESICA_CARD_ID"]
    card.set(profile, "1234")
    opts["wal.env.WAL_FREEPLAY"].set(profile, opts["wal.env.WAL_FREEPLAY"].next("1"))
    opts["wal.env.WAL_CROSSHAIR"].set(profile, "1")                # its default: not kept
    assert profile["wal"]["env"] == {"WAL_NESICA_CARD_ID": "1234", "WAL_FREEPLAY": "0"}
    launch = launcher.prepare(profile, "linux")
    layer = yaml.safe_load(launch.files[launch.cmd[-1]])
    assert layer["env"]["WAL_NESICA_CARD_ID"] == "1234" and layer["env"]["WAL_FREEPLAY"] == "0"
    assert "keyboard" in layer["input"]  # merged, not replaced

def test_classic_arcade_boards_run_on_mame(home):
    from teknoarcade import library
    exe = install(home, "mame", "mame")
    boards = ["stv", "model1", "segas32", "hikaru", "namcos11", "namcos12", "namcos21", "namcos22", "namcos23",
              "hornet", "viper", "konamim2", "cojag", "harddriv", "hng64", "psikyo", "taitotz", "taitojc", "taitopjc",
              "taitofx1", "taitogn", "midzeus", "vegas", "midvunit", "seibuspi", "gaelco3d", "cobra"]
    systems = launcher.load_data("systems.yaml")
    for board in boards:
        assert systems[board]["emulator"] == "mame" and ".zip" in systems[board]["extensions"]
        assert library.LIBRETRO[board] == "MAME"
        launch = launcher.prepare({"id": board, "name": board, "system": board, "rom": f"/roms/{board}/game.zip"}, "linux")
        assert launch.cmd[:4] == [str(exe), "game", "-rompath", str(Path(f"/roms/{board}"))]


def test_run_logs_the_games_output(home):
    import sys
    code = launcher.run(launcher.Launch(cmd=[sys.executable, "-c", "print('hello'); raise SystemExit(3)"], cwd=None, env={}))
    log = launcher.log_path().read_text()
    assert code == 3 and "hello" in log and "exit code: 3" in log


def test_mame_dip_switches(home, monkeypatch):
    from teknoarcade import game_settings
    install(home, "mame", "mame")
    xml = ('<mame><machine name="sf2"><dipswitch name="Coinage" tag=":DSWA" mask="7">'
           '<dipvalue name="1C/1C" value="7" default="yes"/><dipvalue name="Free Play" value="0"/></dipswitch></machine></mame>')
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, xml, ""))
    profile = {"id": "sf2", "name": "SF2", "system": "mame", "rom": "/roms/mame/sf2.zip"}
    cheat, opt = game_settings.options_for(profile)
    assert opt.label == "Coinage" and opt.show(opt.get(profile)) == "1C/1C"
    opt.set(profile, opt.next(opt.get(profile)))
    assert opt.show(opt.get(profile)) == "Free Play"
    launch = launcher.prepare(profile, "linux")
    cfg = next(v for k, v in launch.files.items() if k.endswith("sf2.cfg"))
    assert 'tag=":DSWA"' in cfg and 'defvalue="7"' in cfg and 'value="0"' in cfg
    assert launch.cmd[-5:] == ["-ctrlrpath", launch.cmd[-4], "-ctrlr", "teknoarcade"][-5:] or "-plugin" in launch.cmd


def test_retroarch_crt_look(home):
    exe = install(home, "retroarch", "retroarch")
    preset = exe.parent / "shaders" / "shaders_glsl" / "crt" / "crt-easymode.glslp"
    preset.parent.mkdir(parents=True)
    preset.touch()
    profile = {"id": "m", "name": "Mario", "system": "nes", "rom": "/r/m.zip", "retroarch": {"crt": True},
               "settings": {"video_scale_integer": "true"}}
    cfg = next(v for k, v in launcher.prepare(profile, "linux").files.items() if k.endswith("retroarch.cfg"))
    assert f'video_shader = "{preset}"' in cfg and 'video_scale_integer = "true"' in cfg


def test_test_menu_and_players(home):
    install(home, "windowsarcadeloader", "arcade-launcher")
    settings(home, {"wal": {"input": {"devices": {"Logitech G29": {"player": 2}}}}})
    profile = {"id": "tmnt", "name": "TMNT", "system": "windows-arcade", "rom": "/g/TMNT/tmnt.windowsloader"}
    launch = launcher.prepare(profile, "linux", test_menu=True)
    script = launch.cmd[launch.cmd.index("--input-script") + 1]
    assert launch.files[script].startswith("1.0 p1 test")
    layer = yaml.safe_load(launch.files[launch.cmd[launch.cmd.index("--profile") + 1]])
    assert layer["input"]["devices"] == {"Logitech G29": {"player": 2}} and layer["input"]["pad_layout"] is False


def test_more_arcade_boards_run_on_mame(home):
    from teknoarcade import library
    exe = install(home, "mame", "mame")
    systems = launcher.load_data("systems.yaml")
    for board in ["taitoz", "taitoair", "namcofl", "gticlub", "plygonet", "iteagle", "crystal", "gaelco4", "vp101",
                  "mediagx"]:
        assert systems[board]["emulator"] == "mame" and library.LIBRETRO[board] == "MAME"
        launch = launcher.prepare({"id": board, "name": board, "system": board, "rom": f"/roms/{board}/game.zip"}, "linux")
        assert launch.cmd[:4] == [str(exe), "game", "-rompath", str(Path(f"/roms/{board}"))]


def test_retroarch_bezel(home):
    install(home, "retroarch", "retroarch")
    profile = {"id": "m", "name": "Mario", "system": "nes", "rom": "/r/Mario.zip", "retroarch": {"bezel": True}}
    launch = launcher.prepare(profile, "linux")
    cfg = next(v for k, v in launch.files.items() if k.endswith("retroarch.cfg"))
    assert 'input_overlay_enable = "true"' in cfg
    overlay = next(v for k, v in launch.files.items() if k.endswith("bezel.cfg"))
    assert "_default.png" in overlay
    png = (home / "bezels" / "_default.png").read_bytes()
    assert png.startswith(b"\x89PNG") and len(png) < 200_000
    own = home / "bezels" / "nes" / "Mario.png"
    own.parent.mkdir(parents=True)
    own.write_bytes(png)
    launch = launcher.prepare(profile, "linux")
    assert "nes/Mario.png" in next(v for k, v in launch.files.items() if k.endswith("bezel.cfg"))


def test_panel_to_flycast_naomi(home):
    install(home, "flycast", "flycast")
    launch = launcher.prepare({"id": "ct", "name": "Crazy Taxi", "system": "naomi", "rom": "/r/crzytaxi.zip"}, "linux")
    kb = next(v for k, v in launch.files.items() if k.endswith("SDL_Keyboard_arcade.cfg"))
    assert "224:btn_a\n" in kb          # P1 B1 (L Ctrl) = NAOMI button 1
    assert "22:btn_b1\n" in kb          # P2 B2 (S) = player 2's button 2
    assert "34:btn_d\n" in kb and "59:btn_dpad2_down" in kb  # coin 5, test F2
    dc = launcher.prepare({"id": "sa", "name": "Shenmue", "system": "dreamcast", "rom": "/r/s.chd"}, "linux")
    assert not any(k.endswith(".cfg") and "mappings" in k for k in dc.files)


def test_cheats_per_game(home):
    install(home, "mame", "mame")
    launch = launcher.prepare({"id": "sf", "name": "SF2", "system": "mame", "rom": "/r/sf2.zip", "mame": {"cheats": True}}, "linux")
    assert "-cheat" in launch.cmd
    assert "-cheat" not in launcher.prepare({"id": "sf", "name": "SF2", "system": "mame", "rom": "/r/sf2.zip"}, "linux").cmd


def test_lan_rules_name_each_emulator():
    from pathlib import Path
    from teknoarcade.installer import lan_rules
    rule = lan_rules([Path("C:/E/mame/mame.exe")])[0]
    assert 'name="TeknoArcade mame"' in rule and "program=" in rule and "action=allow" in rule


def test_esde_start_screen_is_teknoarcade(tmp_path):
    from teknoarcade import esde
    graphics = tmp_path / "resources" / "graphics"
    graphics.mkdir(parents=True)
    (graphics / "splash.svg").write_text("es-de")
    assert esde.brand(tmp_path / "ES-DE.exe") == ["splash.svg", "window_icon_256.png"]
    assert "TEKNO" not in (graphics / "splash.svg").read_text() and (graphics / "splash.svg.es-de").read_text() == "es-de"
    assert esde.brand(tmp_path / "ES-DE.exe") == []  # already ours: the backup stays ES-DE's


def test_all_games_and_favorites_collections(tmp_path):
    from teknoarcade import esde
    f = tmp_path / "es_settings.xml"
    f.write_text('<string name="CollectionSystemsAuto" value="recent" />\n<string name="Theme" value="x" />\n')
    assert esde.collections(f)
    assert '<string name="CollectionSystemsAuto" value="recent,all,favorites" />' in f.read_text()
    assert '<string name="StartupSystem" value="all" />' in f.read_text()
    assert '<string name="StartupView" value="system" />' in f.read_text()
    assert 'name="Theme"' in f.read_text() and not esde.collections(f)
    f.write_text(f.read_text().replace('value="all" />', 'value="nes" />'))
    assert not esde.collections(f) and 'value="nes"' in f.read_text()  # the user's own start system


def test_theme_touches_stay_in_its_custom_folders(tmp_path):
    from teknoarcade import esde
    (tmp_path / "theme.xml").write_text("<theme/>")
    assert len(esde.customize(tmp_path)) == 6 and esde.customize(tmp_path) == []
    assert "imageFit" in (tmp_path / "theme-customizations/metadata-custom/auto-allgames.xml").read_text()
    assert (tmp_path / "theme.xml").read_text() == "<theme/>"
    assert "<theme>teknoarcade</theme>" in esde.systems_xml()


def test_menu_build_knows_the_settings_command(tmp_path):
    from teknoarcade import esde
    f = tmp_path / "es_settings.xml"
    esde.set_command(f, "C:/Py/python.exe")
    esde.set_command(f, "C:/Py/python.exe")
    assert f.read_text().count("TeknoArcadeCommand") == 1 and "&quot;C:/Py/python.exe&quot; -m teknoarcade" in f.read_text()


def test_curl_env_lets_windowsarcadeloader_download_when_revocation_servers_are_blocked(home):
    from pathlib import Path
    env = launcher.curl_env()
    assert (Path(env["CURL_HOME"]) / "_curlrc").read_text() == "ssl-revoke-best-effort\n"


def test_the_menu_opens_once(tmp_path):
    from teknoarcade import esde
    first = esde.only_one(tmp_path / "new" / "menu.lock")
    assert first and esde.only_one(tmp_path / "new" / "menu.lock") is None
    first.close()  # the first one ended
    assert esde.only_one(tmp_path / "new" / "menu.lock")


def test_menu_exe_renamed_or_stock(tmp_path, monkeypatch):
    from teknoarcade import launcher
    monkeypatch.setattr(launcher, "data_home", lambda: tmp_path)
    monkeypatch.setattr(launcher, "user_settings", lambda: {})
    emu = {"exe": {"windows": ["TeknoArcadeUI.exe", "ES-DE.exe"]}}
    d = tmp_path / "emulators" / "es-de"; d.mkdir(parents=True); (d / "ES-DE.exe").touch()
    assert launcher.find_exe("es-de", emu, "windows") == d / "ES-DE.exe"
    (d / "TeknoArcadeUI.exe").touch()
    assert launcher.find_exe("es-de", emu, "windows") == d / "TeknoArcadeUI.exe"


def test_program_alone_missing_points_at_antivirus(home):
    # the folder's other files there, the program gone (Avast quarantined arcade-launcher.exe)
    emu = {"exe": {"windows": "arcade-launcher.exe"}}
    folder = launcher.data_home() / "emulators" / "wal"
    folder.mkdir(parents=True)
    (folder / "payloads").mkdir()
    with pytest.raises(launcher.LaunchError, match="antivirus"):
        launcher.find_exe("wal", emu, "windows")


def test_first_start_skips_the_cabinet_wheel_calibration(tmp_path):
    from teknoarcade import first_run
    settings = tmp_path / "RuntimeData" / "LocalSettings.txt"
    settings.parent.mkdir()
    settings.write_bytes(b"[x]\n; Calibration.JammaWheel.Min=10\n; Calibration.JammaWheel.NeedToCalibrate2=true\n"
                         b"checksum=0x00000000\n")  # bytes: the same LF line ends on every OS
    out = first_run.files(tmp_path, "batman")[str(settings)].decode("latin-1")
    assert "\nCalibration.JammaWheel.Min=160\n" in out and "NeedToCalibrate2=false" in out
    head = out.rpartition("checksum=")[0]
    assert out.endswith(f"checksum=0x{sum(b for b in head.encode() if b > 0x20):08x}\n")
    assert "JammaGas" not in out  # only keys the file already names
    settings.write_bytes(out.encode("latin-1"))
    assert first_run.files(tmp_path, "batman") == {}  # set up once: left alone after
    assert first_run.files(tmp_path, "tmnt") == {}


def test_a_key_another_game_set_leaves_the_shared_ini(home):
    exe = install(home, "supermodel", "supermodel")
    ini = exe.parent / "Config" / "Supermodel.ini"
    ini.parent.mkdir()
    ini.write_text("[Global]\nXResolution = 1920\n")
    game = launcher.load_profile(EXAMPLES / "daytona-usa-2.yaml")
    launcher.write_files(launcher.prepare({**game, "settings": {"Throttle": "on"}}, "linux"))
    assert "Throttle = on" in ini.read_text()
    launcher.write_files(launcher.prepare(game, "linux"))  # the next game doesn't set it
    assert "Throttle" not in ini.read_text() and "XResolution = 1920" in ini.read_text()  # the user's stays


def test_non_ascii_names_round_trip(tmp_path):
    games = [{"id": "nes-ecco", "name": "Pokémon ’95 ポケモン", "system": "nes", "rom": "/r/p.nes"}]
    path = scanner.write_profiles(games, tmp_path)[0]
    assert launcher.load_profile(path)["name"] == "Pokémon ’95 ポケモン"


def test_scan_ids_multi_disc_and_nested(tmp_path):
    psx = tmp_path / "psx"
    (psx / "FF7").mkdir(parents=True)
    for n in (1, 2):
        (psx / "FF7" / f"FF7 (Disc {n}).cue").write_text("")
    (psx / "FF7" / "FF7.m3u").write_text("FF7 (Disc 1).cue\nFF7 (Disc 2).cue\n")
    (tmp_path / "nes" / "sub").mkdir(parents=True)
    (tmp_path / "nes" / "Street Fighter II.nes").write_text("")
    (tmp_path / "nes" / "sub" / "Street-Fighter II.nes").write_text("")
    games = scanner.scan(tmp_path)
    assert [g["name"] for g in games if g["system"] == "psx"] == ["FF7"]  # its discs aren't games of their own
    ids = [g["id"] for g in games if g["system"] == "nes"]
    assert len(set(ids)) == 2 and "nes-street-fighter-ii" in ids
    nested = scanner.profile_for_file(tmp_path / "nes" / "sub" / "Street-Fighter II.nes", None, tmp_path / "p")
    assert nested["system"] == "nes"


def test_segatools_and_spice2x_get_panel_keys(home, tmp_path):
    install(home, "segatools", "inject.exe")
    game = tmp_path / "idz"
    game.mkdir()
    (game / "segatools.ini").write_text("[vfs]\namfs=amfs\n")
    prof = {"id": "idz", "name": "Initial D Zero", "system": "sega-nu", "emulator": "segatools", "game_dir": str(game),
            "args": ["-d", "-k", "idzhook.dll", "amdaemon.exe"]}
    launch = launcher.prepare(prof, "windows")
    ini = launch.files[str(game / "segatools.ini")]
    assert "amfs = amfs" in ini and "coin = 0x35" in ini and "scan = 0x73" in ini

    install(home, "spice2x", "spice64.exe")
    launch = launcher.prepare({**prof, "id": "popn", "emulator": "spice2x", "system": "konami-pc", "args": []}, "windows")
    cfg = launch.cmd[launch.cmd.index("-cfgpath") + 1]
    assert cfg.endswith("spicetools.xml") and 'name="Coin Mech" vkey="53"' in launch.files[cfg]


def test_segatools_needs_args_and_openparrot_32bit(home, tmp_path):
    install(home, "segatools", "inject.exe")
    prof = {"id": "x", "name": "X", "system": "sega-nu", "emulator": "segatools", "game_dir": str(tmp_path)}
    with pytest.raises(launcher.LaunchError, match="needs its args"):
        launcher.prepare(prof, "windows")

    exe = install(home, "openparrot", "OpenParrotLoader64.exe")
    game = tmp_path / "game.exe"
    pe = bytearray(512); pe[0:2] = b"MZ"; pe[0x3C] = 0x80; pe[0x80:0x86] = b"PE\0\0\x4c\x01"
    game.write_bytes(bytes(pe))
    prof = {"id": "g", "name": "G", "system": "pc-arcade", "emulator": "openparrot", "game_dir": str(tmp_path), "exe": "game.exe"}
    with pytest.raises(launcher.LaunchError, match="OpenParrotLoader.exe and OpenParrot.dll is missing"):
        launcher.prepare(prof, "windows")
    (exe.parent / "OpenParrotLoader.exe").touch(); (exe.parent / "OpenParrot.dll").touch()
    cmd = launcher.prepare(prof, "windows").cmd
    assert cmd[0] == str(exe.parent / "OpenParrotLoader.exe") and cmd[1].endswith("OpenParrot.dll")
    assert cmd[2] == str(game)
    assert not launcher._pe_32bit(Path(__file__))  # not an exe
    game.write_bytes(bytes(pe).replace(b"\x4c\x01", b"\x64\x86"))  # x64
    cmd = launcher.prepare(prof, "windows").cmd
    assert cmd[0] == str(exe) and cmd[1].endswith("OpenParrot64.dll") and str(exe.parent) in cmd[1]


def test_segatools_wheel_from_hook_name(monkeypatch):
    monkeypatch.setattr(launcher, "user_settings", lambda: {"wheels": {"Logitech G29": {}}})
    assert launcher._segatools_wheel({"args": ["-d", "-k", "idzhook.dll", "amdaemon.exe"]}) == "Logitech G29"
    assert launcher._segatools_wheel({"args": ["-k", "C:\\idz\\IDZHOOK.DLL"]}) == "Logitech G29"
    assert launcher._segatools_wheel({"args": ["-k", "chunihook.dll"]}) is None
    assert launcher._segatools_wheel({"args": ["idzhook.dll"], "wheel": "Thrustmaster"}) == "Thrustmaster"


def test_first_run_keeps_the_file_bytes_so_the_checksum_holds(tmp_path):
    from teknoarcade import first_run
    settings = tmp_path / "RuntimeData" / "LocalSettings.txt"
    settings.parent.mkdir()
    settings.write_bytes("[x]\r\nName=Caf\u00e9\r\n; Calibration.JammaWheel.Min=10\r\nchecksum=0x0\r\n".encode("latin-1"))
    launcher.write_files(launcher.Launch(cmd=[], cwd=None, env={}, files=first_run.files(tmp_path, "batman")))
    disk = settings.read_bytes()
    head, _, tail = disk.rpartition(b"checksum=")
    assert b"Caf\xe9" in disk and tail == f"0x{sum(b for b in head if b > 0x20):08x}\r\n".encode()
    assert disk.count(b"\r\n") == 4 and b"Calibration.JammaWheel.Min=160\r\n" in disk  # line ends kept


def test_verify_finds_nested_games_and_scopes_mame_to_the_set(tmp_path):
    from teknoarcade import verify
    (tmp_path / "nes" / "a" / "b").mkdir(parents=True)
    (tmp_path / "nes" / "a" / "b" / "g.nes").write_text("x")
    systems = launcher.load_data("systems.yaml")
    assert [s for s, _ in verify.games_in(tmp_path, systems)] == ["nes"]
    out = "romset sf2 is good\nromset sf2ce [sf2] is bad\n"
    assert verify.parse_mame(out, 2, "sf2ce")[0] is False and verify.parse_mame(out, 0, "sf2")[0] is True


def test_review6_game_settings_edges(tmp_path):
    from teknoarcade import game_settings as gs
    opts = {o.path: o for o in gs.wal_options({"env": {"ut.guns_enabled": True},
                                               "options": [{"options": [{"label": "no key"}]}]})}
    assert opts["wal.input.guns_enabled"].default is False            # not read from env by a sliced name
    assert gs.Option("x.n", "N", "number", 0, min=0, max=100).next(0) == 10   # 0 is a value, not unset
    profile = {"wal": "oops"}
    gs.Option("wal.env.A", "A", default="1").set(profile, "0")
    assert profile == {"wal": {"env": {"A": "0"}}}
    cfg = tmp_path / "o'brien.cfg"
    cfg.write_text(gs.mame_cfg(cfg, "o'brien", {":DSWA@7@7": "0", ":DSWB@3@3": "1"}))
    out = gs.mame_cfg(cfg, "o'brien", {":DSWA@7@7": "0"})              # DSWB set back to default
    assert 'tag=":DSWA"' in out and ":DSWB" not in out
