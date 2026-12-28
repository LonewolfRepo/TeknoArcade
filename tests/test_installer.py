import io
import zipfile

import pytest

from teknoarcade import installer, launcher


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", "")
    return tmp_path / "home"


def zipped(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_set_theme_keeps_the_users_choice(tmp_path):
    f = tmp_path / "es_settings.xml"
    assert installer.set_theme(f, "elementerial-es-de", "gamelist-grid-large")
    assert '<string name="ThemeVariant" value="gamelist-grid-large" />' in f.read_text()
    f.write_text('<string name="Theme" value="linear-es-de" />\n<bool name="x" value="true" />\n')
    assert installer.set_theme(f, "elementerial-es-de", "gamelist-grid-large")
    assert f.read_text().count('name="Theme"') == 1 and 'name="x"' in f.read_text()
    f.write_text('<string name="Theme" value="art-book-next-es-de" />\n')
    assert not installer.set_theme(f, "elementerial-es-de", "gamelist-grid-large")


def test_our_own_theme_replaces_only_our_earlier_choice(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    exe = tmp_path / "menu" / "TeknoArcadeUI.exe"
    (exe.parent / "ES-DE").mkdir(parents=True)
    (exe.parent / "ES-DE" / "themes" / "elementerial-es-de").mkdir(parents=True)
    f = installer.esde_settings_file(exe)
    tiles = '<string name="Theme" value="elementerial-es-de" />\n<string name="ThemeVariant" value="gamelist-grid-large" />\n'
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(tiles)
    installer.install_theme(exe, log=lambda m: None)
    assert f.read_text() == tiles  # a menu without our theme
    (exe.parent / "themes" / installer.OWN_THEME).mkdir(parents=True)
    installer.install_theme(exe, log=lambda m: None)
    assert 'name="Theme" value="teknoarcade-es-de"' in f.read_text()
    f.write_text(tiles)  # picked in the menu afterwards: stays
    installer.install_theme(exe, log=lambda m: None)
    assert f.read_text() == tiles


def test_source_picks_the_release_asset(monkeypatch):
    release = {"tag_name": "v1.21.0", "assets": [
        {"name": "flycast-linux.zip", "browser_download_url": "L"},
        {"name": "flycast-win64-2.5.zip", "browser_download_url": "W"}]}
    monkeypatch.setattr(installer, "latest", lambda repo: release)
    assert installer.source({"github": "x/y", "asset": r"win64.*\.zip$"}) == "W"
    assert installer.source({"url": "https://b/stable/{version}/RA.7z", "version_from": "x/y"}) == "https://b/stable/1.21.0/RA.7z"


def test_install_flattens_the_top_folder_and_cores(home, monkeypatch):
    monkeypatch.setattr(installer, "host_os", lambda: "linux")
    monkeypatch.setattr(installer, "latest", lambda repo: {"assets": [{"name": "fly-win64.zip", "browser_download_url": "u/fly.zip"}]})
    files = {"u/fly.zip": zipped({"flycast/flycast": "exe", "flycast/data/a.txt": "a"})}
    monkeypatch.setattr(installer, "_get", lambda url: files.get(url) or zipped({url.rsplit("/", 1)[1][:-4]: "core"}))
    monkeypatch.setattr(installer, "load_data", lambda name: {
        "emulators.yaml": {"flycast": {"ship": "bundle", "download": {"linux": {"github": "f/f", "asset": "win64", "portable": ["portable.ini"]}}}},
        "systems.yaml": {"nes": {"core": ["mesen", "nestopia"]}, "snes": {"core": "snes9x"}}}[name])
    dest = installer.install("flycast", log=lambda m: None)
    assert (dest / "flycast").read_text() == "exe" and (dest / "data" / "a.txt").exists()
    assert (dest / "portable.ini").exists()
    ra = home / "emulators" / "retroarch"
    (ra / "cores").mkdir(parents=True)
    (ra / "cores" / "nestopia_libretro.so").touch()
    assert installer.install_cores(ra, log=lambda m: None) == ["snes9x"]
    assert (ra / "cores" / "snes9x_libretro.so").read_text() == "core"


def test_download_sources_are_well_formed():
    import re
    emus = installer.load_data("emulators.yaml")
    for emu_id, emu in emus.items():
        for os_name, spec in (emu.get("download") or {}).items():
            assert os_name in ("windows", "linux"), emu_id
            assert ("github" in spec and re.compile(spec["asset"])) or "url" in spec or "artifact" in spec, emu_id
            assert not spec.get("appimage") or os_name == "linux", emu_id  # AppImages are Linux builds
    for emu_id in ("supermodel", "pcsx2x6", "windowsarcadeloader", "xbased", "spice2x"):
        assert emus[emu_id]["download"]["windows"], emu_id


def test_appimage_is_named_and_runnable(home, monkeypatch):
    import os
    monkeypatch.setattr(installer, "host_os", lambda: "linux")
    monkeypatch.setattr(installer, "latest", lambda repo: {"assets": [{"name": "x-2.7.AppImage", "browser_download_url": "u/x-2.7.AppImage"}]})
    monkeypatch.setattr(installer, "_get", lambda url: b"ELF")
    monkeypatch.setattr(installer, "load_data", lambda name: {"flycast": {"ship": "bundle", "exe": {"linux": "flycast"},
        "download": {"linux": {"github": "f/f", "asset": "AppImage$", "appimage": True}}}})
    exe = installer.install("flycast", log=lambda m: None) / "flycast"
    assert exe.read_bytes() == b"ELF" and os.access(exe, os.X_OK)


def test_version_from_gitlab_tags(monkeypatch):
    import json
    monkeypatch.setattr(installer, "_get", lambda url: json.dumps([{"name": "v3.5.0"}]).encode()
                        if "gitlab.com/api/v4/projects/es-de%2Femulationstation-de/repository/tags" in url else None)
    assert installer.source({"url": "https://p/{version}/ES-DE_{version}.zip", "version_gitlab": "es-de/emulationstation-de"}) \
        == "https://p/3.5.0/ES-DE_3.5.0.zip"


def test_source_from_an_update_feed(monkeypatch):
    import json
    feed = {"artifacts": [{"system": "Windows x64", "url": "https://dl/d-x64.7z"}, {"system": "macOS", "url": "m"}]}
    monkeypatch.setattr(installer, "_get", lambda url: json.dumps(feed).encode())
    assert installer.source({"json": "https://f", "artifact": "Windows x64"}) == "https://dl/d-x64.7z"


def test_linux_shortcut_made_once(tmp_path, monkeypatch):
    from teknoarcade import installer
    monkeypatch.setattr(installer, "host_os", lambda: "linux")
    monkeypatch.setattr(installer.Path, "home", lambda: tmp_path)
    link = installer.shortcut(None, log=lambda *_: None)
    assert "-m teknoarcade menu" in link.read_text()
    assert installer.shortcut(None, log=lambda *_: None) is None  # the user's own stays


def test_download_name_stays_in_its_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(installer, "_get", lambda url: b"x")
    assert installer._download("https://example.org/a/..", tmp_path).parent == tmp_path
    assert installer._download("https://example.org/f/core.zip?x=1", tmp_path).name == "core.zip"


def test_physx_word_found_across_blocks(tmp_path):
    from teknoarcade import runtimes
    f = tmp_path / "game.dll"
    f.write_bytes(b"\0" * ((1 << 20) - 4) + b"PhysXLoader.dll")
    assert runtimes._contains(f, b"physxloader") and not runtimes._contains(f, b"nvidia")
