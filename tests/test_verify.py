import hashlib
import zipfile

import pytest

from teknoarcade import verify

# Captured from MAME 0.289 `-verifyroms` on a Windows PC.
BAD = """puckman     : pm1_prg1.6e (2048 bytes) - INCORRECT LENGTH: 4096 bytes
puckman     : pm1_prg2.6k (2048 bytes) - NOT FOUND
puckman     : pm1-2.3m (256 bytes) - NOT FOUND
romset puckman is bad
1 romsets found, 0 were OK."""


@pytest.mark.parametrize("out,code,ok,why", [
    ("romset sf2 is good\n1 romsets found, 1 were OK.", 0, True, "good"),
    ("romset sf2ce [sf2] is best available\n1 romsets found, 1 were OK.", 0, True, "best available"),
    (BAD, 2, False, "2 files missing, 1 files wrong"),
    ('romset "1942" not found!', 2, False, "set not found"),
    ("No matching systems found for 'nosuchset'", 5, False, "does not know this set"),
])
def test_mame_output(out, code, ok, why):
    got_ok, got_why = verify.parse_mame(out, code)
    assert got_ok is ok and why in got_why


def test_files(tmp_path):
    good = tmp_path / "game.zip"
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("game.nes", b"NES\x1a" + b"\0" * 100)
    (tmp_path / "empty.nes").write_bytes(b"")
    (tmp_path / "broken.zip").write_bytes(b"not a zip at all")
    assert verify.check_file(good) == (True, "zip readable")
    assert verify.check_file(tmp_path / "empty.nes") == (False, "empty file")
    assert verify.check_file(tmp_path / "broken.zip") == (False, "not a readable zip")


def test_windowsarcadeloader_dump_by_exe_md5(tmp_path):
    dump = tmp_path / "windows-arcade" / "TMNT"
    dump.mkdir(parents=True)
    (dump / "TMNT.exe").write_bytes(b"MZ game")
    loader = dump / "teenage-mutant-ninja-turtles.windowsloader"
    loader.write_text("TMNT.exe\n")
    known = {"game": "teenage-mutant-ninja-turtles", "exe": "TMNT.exe", "size": 7,
             "md5": hashlib.md5(b"MZ game").hexdigest()}
    assert verify.check_wal([known], loader) == (True, "known version of teenage-mutant-ninja-turtles")
    ok, why = verify.check_wal([{**known, "md5": "0" * 32}], loader)
    assert not ok and "differs from every known version" in why
    (dump / "TMNT.exe").unlink()
    assert not verify.check_wal([known], loader)[0]
    assert verify.games_in(tmp_path, {"windows-arcade": {"extensions": [".windowsloader"]},
                                      "nes": {"extensions": [".nes"]}}) == [("windows-arcade", loader)]


def test_unknown_version_of_a_known_game_found_before_launch(tmp_path, monkeypatch):
    from teknoarcade import __main__ as main, library
    dump = tmp_path / "MKDX"
    dump.mkdir()
    (dump / "MK_AGP3_FINAL.exe").write_bytes(b"MZ other build")
    loader = dump / "mario-kart-arcade-gp-dx.windowsloader"
    loader.write_text("# TeknoArcade: links to D:\\games\\MKDX\nMK_AGP3_FINAL.exe\n")  # our linked copies start with a comment
    profiles = tmp_path / "systemprofiles"
    profiles.mkdir()
    entry = "- {game: mario-kart-arcade-gp-dx, exe: MK_AGP3_FINAL.exe, size: 7432704, md5: %s}\n"
    (profiles / "exe-index.yaml").write_text(entry % ("0" * 32))
    monkeypatch.setattr(library, "_wal_profiles", lambda: profiles)
    assert main.unknown_version({"rom": str(loader)}) == "MK_AGP3_FINAL.exe"
    (profiles / "exe-index.yaml").write_text(entry.replace("7432704", "14") % hashlib.md5(b"MZ other build").hexdigest())
    assert main.unknown_version({"rom": str(loader)}) is None
