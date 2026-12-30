import hashlib
import io
import json
import os
import zipfile

import pytest
import yaml

from teknoarcade import addon_store, addons, controls, launcher, library, memory, settings_api
from test_launcher import home, install  # noqa: F401  (home: the fixture)


def make(home, aid, files=None, /, **data):
    d = home / "addons" / aid
    d.mkdir(parents=True)
    (d / "addon.yaml").write_text(yaml.safe_dump({"name": aid, **data}, sort_keys=False))
    for name, content in (files or {}).items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(content)
    return addons.load(aid)


def nes(home, **more):
    rom = home / "roms" / "nes" / "Castlevania (USA).nes"
    rom.parent.mkdir(parents=True, exist_ok=True)
    rom.write_bytes(b"rom")
    return {"id": "nes-castlevania-usa", "name": "Castlevania (USA)", "system": "nes", "rom": str(rom), **more}


def zipped(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return out.getvalue()


@pytest.mark.parametrize("files, data, why", [
    ({"p.ips": b"PATCH", "run.dll": b""}, {"patch": "p.ips"}, "program"),
    ({"p.ips": b"PATCH", "x.dat": b"MZ" + bytes(58) + b"\x40\0\0\0" + b"PE\0\0"}, {"patch": "p.ips"}, "program"),
    ({}, {"patch": "../../secret.ips"}, "isn't in its folder"),
    ({}, {"settings": {"savefile_directory": "/x"}}, "can't change"),
    ({}, {"settings": {"wal": {"env": {"WAL_WINDOW_SIZE": 'a"\nx = "b'}}}}, "can't be used"),
    ({}, {"buttons": {"b1": "b4", "b2": "b4"}}, "used once"),
    ({}, {"buttons": {"b1": "b4"}, "game_checksum": 12345678}, "quotes"),
    ({}, {}, "changes nothing"),
])
def test_what_is_refused(home, files, data, why):
    assert why in make(home, "bad", files, system="nes", game="Castlevania", **data).problem


def test_a_patch_leaves_the_rom_and_its_saves_alone(home):
    install(home, "retroarch", "retroarch")
    profile = nes(home, addons=["red"])
    a = make(home, "red", {"r.ips": b"PATCH"}, system="nes", game="Castlevania", patch="r.ips")
    launch = launcher.prepare(profile, "linux")
    assert launch.cmd[1:3] == ["--ips", str(a.folder / "r.ips")]
    saves = str(home / "saves" / "addons" / "red")
    assert saves in launch.dirs and f'savefile_directory = "{saves}"' in launch.files[str(home / "run" / profile["id"] / "retroarch.cfg")]
    assert "--ips" not in launcher.prepare({**profile, "addons": False}, "linux").cmd
    make(home, "other", {"r.ips": b"PATCH"}, system="nes", game="Castlevania", patch="r.ips", game_checksum="00000000")
    launch = launcher.prepare({**profile, "addons": ["other", "deleted"]}, "linux")
    assert "--ips" not in launch.cmd and any("another version" in w for w in launch.warnings)


def test_cheats_and_the_closest_settings_win(home):
    install(home, "retroarch", "retroarch")
    cht = b'cheats = 1\ncheat0_desc = "Lives"\ncheat0_code = "SXIOPO"\ncheat0_enable = false\n'
    make(home, "lives", {"a.cht": cht}, game="Castlevania", system="nes", cheat="a.cht")
    make(home, "time", {"a.cht": cht}, game="Castlevania", system="nes", cheat="a.cht", settings={"settings": {"video_smooth": True}})
    make(home, "all", settings={"settings": {"video_smooth": False, "video_scale_integer": True}})
    (home / "settings.yaml").write_text(yaml.safe_dump({"addons": {"on": ["all"]}}))
    profile = nes(home, addons=["lives", "time"])
    launch = launcher.prepare(profile, "linux")
    cfg = launch.files[str(home / "run" / profile["id"] / "retroarch.cfg")]
    assert 'video_smooth = "true"' in cfg and 'video_scale_integer = "true"' in cfg
    text = next(v for k, v in launch.files.items() if k.endswith("Mesen/Castlevania (USA).cht"))
    assert text.startswith("cheats = 2\n") and text.count("_enable = true") == 2 and 'cheat1_code = "SXIOPO"' in text
    own = launcher.prepare({**profile, "settings": {"video_smooth": "false"}}, "linux")
    assert 'video_smooth = "false"' in own.files[str(home / "run" / profile["id"] / "retroarch.cfg")]


def test_button_layouts_follow_the_users_keys(home):
    keys = lambda p, s: controls.resolve("retroarch", p, s)["keyboard"]["p1"]
    layout = {"addon": {"buttons": {"b2": "b4", "b3": "b5"}}}
    mine = {"controls": {"keyboard": {"p1": {"b2": "m"}}, "pads": {"g": {"map": {"b2": "b7", "b4": "b8"}}}}}
    got = keys(layout, mine)
    assert (got["b1"], got["b4"], got["b5"]) == ("lctrl", "m", "space")
    assert sorted(got.values()) == sorted(keys({}, mine).values())  # no button lost its key
    assert controls.resolve("retroarch", layout, mine)["pads"]["g"]["map"] == {"b4": "b7", "b2": "b8"}
    own = {**layout, "controls": {"keyboard": {"p1": {"b1": "q"}}}}
    assert keys(own, {})["b1"] == "q" and keys(own, {})["b4"] == "lshift"  # the game's own keys: no layout
    six = controls._swapped(addons.load("mega-drive-six-button").data["buttons"])
    assert [six[f"b{n}"] for n in range(1, 7)] == ["b7", "b2", "b3", "b1", "b4", "b5"]
    assert not [a.problem for a in addons.find() if a.problem]  # the ones TeknoArcade brings


@pytest.fixture
def game(home):
    """A PC arcade game in the menu: links to the user's own folder."""
    src = home / "dump"
    (src / "data").mkdir(parents=True)
    for name in ("game.exe", "data/art.png", "data/score.txt"):
        (src / name).write_bytes(b"original " + name.encode())
    dst = home / "roms" / "windows-arcade" / "Game"
    library._fill(src, dst)
    (dst / "game.windowsloader").write_text(f"{library._MIRROR}{src}\n{library._LAYOUT}\ngame.exe\n")
    return src, dst


def test_replaced_files_come_back_and_the_users_dump_is_never_written(home, game):
    src, dst = game
    before = {f: f.read_bytes() for f in src.rglob("*") if f.is_file()}
    a = make(home, "art", {"files/data/art.png": b"new", "files/data/extra.png": b"added", "files/data/score.txt": b"zero"},
             game="Game", files="files")
    assert addons.swap(dst, a.files()) == []
    assert (dst / "data/art.png").read_bytes() == b"new" and (dst / "data/extra.png").exists()
    (dst / "data/score.txt").write_bytes(b"a new high score")  # the game writes to a replaced file
    assert addons.swap(dst, a.files()) == [] and (dst / "data/score.txt").read_bytes() == b"a new high score"
    assert addons.swap(dst, {}) == []
    assert (dst / "data/art.png").read_bytes() == before[src / "data/art.png"]
    assert os.path.samefile(dst / "data/art.png", src / "data/art.png")  # its link again
    assert not (dst / "data/extra.png").exists()
    assert (dst / addons.STATE / "written-by-game/data/score.txt").read_bytes() == b"a new high score"
    assert {f: f.read_bytes() for f in src.rglob("*") if f.is_file()} == before
    (dst / "data/score.txt").write_bytes(b"played without the addon")
    assert "keeps its own data" in addons.swap(dst, a.files())[0]
    assert (dst / "data/score.txt").read_bytes() == b"played without the addon"


@pytest.mark.parametrize("step", range(1, 9))
def test_a_swap_cut_short_is_put_right(home, game, monkeypatch, step):
    src, dst = game
    a = make(home, "art", {"files/data/art.png": b"new"}, game="Game", files="files")
    real, calls = os.replace, []

    def cut(x, y):
        calls.append(x)
        if len(calls) == step:
            raise KeyboardInterrupt
        real(x, y)
    monkeypatch.setattr(addons.os, "replace", cut)
    try:
        addons.swap(dst, a.files())
        addons.swap(dst, {})
    except KeyboardInterrupt:
        pass
    monkeypatch.setattr(addons.os, "replace", real)
    addons.swap(dst, a.files())
    assert (dst / "data/art.png").read_bytes() == b"new"
    addons.swap(dst, {})
    assert os.path.samefile(dst / "data/art.png", src / "data/art.png")


def test_a_zip_is_unpacked_unless_it_points_outside(home):
    folder = addons.folder()
    (folder / "good.zip").write_bytes(zipped(**{"top/addon.yaml": "name: Good\nbuttons: {b1: b2}\n"}))
    (folder / "bad.zip").write_bytes(zipped(**{"addon.yaml": "name: Bad", "../../evil.txt": "x"}))
    found = {a.id: a for a in addons.find()}
    assert found["good"].name == "Good" and not found["good"].problem
    assert "outside" in found["bad"].problem and not (home / "evil.txt").exists()
    assert not [p for p in folder.iterdir() if p.name.startswith(".")]


def test_the_pages_switch_one_patch_at_a_time(home):
    profile = nes(home)
    for aid in ("red", "blue"):
        make(home, aid, {"r.ips": b"PATCH"}, system="nes", game="Castlevania", patch="r.ips")
    make(home, "broken", {"x.exe": b""}, system="nes", game="Castlevania", patch="r.ips")
    pid = f"addons/game/{profile['id']}"
    rows = {r["id"]: r for r in settings_api.handle({"page": pid})["rows"]}
    assert rows["a:red"]["value"] is False and "program" in rows["x:broken"]["help"]
    settings_api.handle({"page": pid, "set": {"a:red": True}})
    settings_api.handle({"page": pid, "set": {"a:blue": True}})
    saved = yaml.safe_load((home / "profiles" / f"{profile['id']}.yaml").read_text())
    assert saved["addons"] == ["blue"]
    assert next(r for r in settings_api.handle({"page": f"games/{profile['id']}"})["rows"] if r["id"] == pid)["value"] == "1 On"
    settings_api.handle({"page": "addons", "set": {"a:two-button-top-row": True}})
    settings_api.handle({"page": pid, "set": {"a:two-button-top-row": False}})
    saved = yaml.safe_load((home / "profiles" / f"{profile['id']}.yaml").read_text())
    assert saved["addons_off"] == ["two-button-top-row"]
    made = addons.create(saved | {"id": profile["id"]})
    assert "changes nothing yet" in addons.read(made).problem and addons.read(made).data["game_checksum"]


def test_options_have_their_own_switches(home):
    install(home, "retroarch", "retroarch")
    profile = nes(home)
    cht = b'cheats = 1\ncheat0_code = "SXIOPO"\n'
    a = make(home, "remix", {"red.ips": b"PATCHred", "calm.ips": b"PATCHcalm", "hard.bps": b"BPS1", "l.cht": cht},
             system="nes", game="Castlevania", options={
                 "red": {"name": "Red Armor", "patch": "red.ips"}, "calm": {"patch": "calm.ips"},
                 "hard": {"name": "Harder", "patch": "hard.bps", "default": False}, "lives": {"name": "Lives", "cheat": "l.cht"}})
    assert not a.problem
    pid, inner = f"addons/game/{profile['id']}", f"addons/game/{profile['id']}/remix"
    rows = lambda p: {r["id"]: r for r in settings_api.handle({"page": p})["rows"]}
    saved = lambda: yaml.safe_load((home / "profiles" / f"{profile['id']}.yaml").read_text()) | {"id": profile["id"]}
    assert rows(pid)[inner]["value"] == "Off"
    settings_api.handle({"page": inner, "set": {"use": True, "o:lives": False}})
    assert rows(pid)[inner]["value"] == "2 Of 4 On"
    launch = launcher.prepare(saved(), "linux")
    first = launch.cmd[2]  # both .ips patches, side by side as RetroArch looks for them
    assert launch.cmd[1] == "--ips" and launch.files[first] == b"PATCHred" and launch.files[first + "1"] == b"PATCHcalm"
    assert not any(k.endswith(".cht") for k in launch.files)
    settings_api.handle({"page": inner, "set": {"o:hard": True, "o:lives": True}})  # .bps needs the original game
    now = rows(inner)
    assert [now[f"o:{k}"]["value"] for k in ("red", "calm", "hard", "lives")] == [False, False, True, True]
    assert launcher.prepare(saved(), "linux").cmd[1:3] == ["--bps", str(a.folder / "hard.bps")]
    settings_api.handle({"page": inner, "set": {"use": False}})
    assert rows(pid)[inner]["value"] == "Off" and rows(inner)["o:hard"]["value"] is True  # remembered


def test_options_of_an_addon_for_every_game(home):
    make(home, "look", options={"sharp": {"settings": {"settings": {"video_smooth": False}}},
                                "whole": {"settings": {"settings": {"video_scale_integer": True}}, "default": False}})
    settings_api.handle({"page": "addons/options/look", "set": {"use": True, "o:whole": True, "o:sharp": False}})
    got, _ = addons.apply(nes(home))
    assert got["settings"] == {"video_scale_integer": "true"}
    for bad in ({"A b": {"buttons": {"b1": "b2"}}}, {"x": {"buttons": {"b1": "b9"}}}, {"x": {}}, ["x"]):
        shown = make(home, f"bad{len(str(bad))}", options=bad)
        assert shown.problem and shown.options is not None


class Memory:
    """A game's memory: one module of 64 bytes at 0x1000."""
    def __init__(self, stuck=None):
        self.data, self.stuck = bytearray(range(64)), stuck

    def base(self, module):
        return (0x1000, 64) if module in (None, "game.dll") else None

    def read(self, at, n):
        return bytes(self.data[at - 0x1000:at - 0x1000 + n])

    def write(self, at, data):
        if at - 0x1000 == self.stuck:
            return False
        self.data[at - 0x1000:at - 0x1000 + len(data)] = data
        return True


def test_memory_lines_apply_together_or_not_at_all():
    good, other = {"at": 4, "was": "04 05", "to": "90 90"}, {"module": "game.dll", "at": 9, "was": "09", "to": "00"}
    m = Memory()
    assert memory.put([good, other], m.base, m.read, m.write) and m.data[4:6] == b"\x90\x90" and m.data[9] == 0
    for wrong in ({**other, "was": "08"}, {**other, "module": "no.dll"}, {**other, "at": 64}):
        m = Memory()
        assert not memory.put([good, wrong], m.base, m.read, m.write) and m.data == bytearray(range(64))
    m = Memory(stuck=9)
    with pytest.raises(OSError):
        memory.put([good, other], m.base, m.read, m.write)
    assert m.data == bytearray(range(64))


@pytest.mark.parametrize("lines, why", [
    ({"at": 1}, "list"), ([{"at": 1, "was": "00"}], "needs"), ([{"at": "x", "was": "00", "to": "01"}], "number"),
    ([{"at": 1, "was": "0", "to": "1"}], "bytes in quotes"), ([{"at": 1, "was": "00", "to": "01 02"}], "equally long"),
    ([{"at": 1, "was": "00", "to": "01", "module": "../x.dll"}], "name of a file"),
    ([{"at": 1, "was": "00 01", "to": "01 02"}, {"at": 2, "was": "01", "to": "05"}], "twice"),
    ([{"at": 1, "was": "00", "to": "01"}], ""),
])
def test_what_memory_lines_are_refused(lines, why):
    got = memory.problem(lines)
    assert why in got if why else got == ""


def test_a_store_installs_only_what_its_list_names(home, monkeypatch):
    nes(home)
    good = zipped(**{"addon.yaml": "name: Red\nsystem: nes\ngame: Castlevania\npatch: r.ips\n", "r.ips": "PATCH"})
    sha = hashlib.sha256(good).hexdigest()
    entry = {"kind": "addon", "id": "red", "name": "Red", "version": "1", "system": "nes", "game": "Castlevania",
             "url": "red.zip", "sha256": sha}
    lists = [entry, {**entry, "id": "wrong", "name": "Wrong", "sha256": "0" * 64}, {**entry, "kind": "game", "id": "later"},
             {**entry, "id": "../up"}, {**entry, "id": "http", "url": "http://x.test/red.zip"}, {**entry, "id": "other", "name": "Spread Gun", "game": "Contra"}]
    web = {"https://a.test/store.json": json.dumps({"format": 1, "name": "Friends", "entries": lists}).encode(),
           "https://a.test/red.zip": good}

    def fetch(url, out, limit):
        if url not in web:
            raise launcher.LaunchError("The store didn't answer")
        out.write(web[url])
        return hashlib.sha256(web[url]).hexdigest()
    monkeypatch.setattr(addon_store, "_fetch", fetch)
    ask = lambda page, **kw: settings_api.handle({"page": page, **kw})
    official = "https://off.test/store.json"
    monkeypatch.setattr(addon_store, "load_data", lambda name: [{"url": official, "name": "Ours", "gives": ["Themes"]}])
    web[official] = json.dumps({"format": 1, "name": "Ours", "entries": [
        {"kind": "source", "url": "https://a.test/store.json", "name": "Pals"}, {"kind": "source", "url": "http://bad.test/s.json"}]}).encode()
    seen = lambda: [(s["tab"], s["name"], s["installed"], s["gives"]) for s in ask("addons/sources")["sources"] if s["key"] != "igdb"]
    assert seen() == [("Official", "Ours", False, [["Themes", None]])]
    addon_store.refresh(official)  # it lists a community addon, and one whose address isn't safe
    assert seen()[1:] == [("Community", "Pals", False, [])]
    key = addon_store.source_key("https://a.test/store.json")
    assert "is installed" in ask(f"addons/source/{key}", do="install")["message"][0]
    assert seen()[1:] == [("Community", "Friends", True, [["Games", 1], ["Patches", 3]])]
    assert "already" in ask("addons/sources", do="add", value="a.test/store.json")["message"][0]
    patches = ask("addons/game/nes-castlevania-usa")["patches"]
    assert [(p["name"], p["state"]) for p in patches["items"]] == [("Red", "get"), ("Wrong", "get")]
    items = {r["label"]: r["id"] for r in ask("addons/store")["rows"] if r["id"].startswith("addons/store/item/")}
    entries = {e.addon.id: e for e in addon_store.entries(addon_store.urls()[0])}
    assert set(entries) == {"red", "wrong", "other"} and set(items) == {"Red", "Wrong"}  # no Contra here
    assert "isn't the file" in ask(f"addons/store/item/{entries['wrong'].key}", do="install")["message"][0]
    assert not (home / "addons" / "wrong").exists()
    ask(f"addons/store/item/{entries['red'].key}", do="install")
    assert addon_store.state(entries["red"]) == "Installed" and not addons.load("red").problem
    page = ask("addons/game/nes-castlevania-usa", set={"a:red": True})["patches"]
    assert [(p["name"], p["state"]) for p in page["items"]] == [("Red", "on"), ("Wrong", "get")] and page["items"][0]["key"]
    web.pop("https://a.test/store.json")  # offline: the last list stays
    assert "didn't answer" in ask("addons/store", do="refresh")["message"][0]
    assert addon_store.entries(addon_store.urls()[0])
    ask(f"addons/source/{key}", do="remove")
    assert addon_store.urls() == [] and (home / "addons" / "red").exists()
    for bad in ("http://a.test/s.json", "file:///etc/passwd", "https://"):
        with pytest.raises(launcher.LaunchError):
            addon_store.valid(bad)


def test_twin_stick(home):
    from teknoarcade import controls
    keys = controls.resolve("retroarch", {"addon": {"aim": {"up": "b2", "left": "b1"}}}, {})["keyboard"]
    assert (keys["p1"]["b2"], keys["p1"]["b1"], keys["p1"]["up"]) == ("r", "d", "up")
    assert keys["p2"]["up"] == "" and keys["p2"]["down"] == "f"
    assert "aim" in make(home, "bad", system="snes", aim={"up": "b2", "down": "b2"}).problem
    assert not addons.load("snes-twin-stick").problem
    cfg = controls.mame_ctrlr(controls.resolve("mame", {}, {}))  # Robotron: no addon needed
    assert '"P1_JOYSTICKRIGHT_UP"><newseq type="standard">KEYCODE_R OR' in cfg
    assert '"P1_JOYSTICKLEFT_UP"><newseq type="standard">KEYCODE_UP OR' in cfg
