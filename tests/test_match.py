import json

import pytest

from teknoarcade import checkup, igdb, launcher, library, match


def test_which_game_is_it(tmp_path, monkeypatch):
    monkeypatch.setenv("TEKNOARCADE_HOME", str(tmp_path / "home"))
    menu, roms, folder = tmp_path / "menu", tmp_path / "roms", tmp_path / "games"
    for d in (menu, roms / "psx", folder, tmp_path / "home"):
        d.mkdir(parents=True)
    monkeypatch.setattr(library, "settings", lambda: {"roms": str(roms), "folders": [str(folder)], "systems": {}})
    (roms / "psx" / "ff_vii_d1.chd").write_bytes(b"x")
    (roms / "psx" / "Known.chd").write_bytes(b"y")
    (folder / "game01.iso").write_bytes(b"z")
    (tmp_path / "home" / "igdb-games.json").write_text(json.dumps(
        {"psx/ff_vii_d1.chd": {"for": "ff_vii_d1", "tags": {}}, "psx/Known.chd": {"for": "Known", "tags": {"desc": "d"}}, "psx/gone.chd": {"for": "g", "tags": {}}}))
    checkup.scan(menu)
    games = {g["file"]: g for g in match.page(menu)["games"]}
    assert set(games) == {"ff_vii_d1.chd", "game01.iso"} and games["ff_vii_d1.chd"]["search"] == "ff vii"
    assert games["game01.iso"]["system"] == "" and "ps2" in [s["id"] for s in games["game01.iso"]["systems"]]

    asked = []

    def ask(body, days=30):
        asked.append(body)
        return [{"id": 7, "name": "Final Fantasy VII", "platforms": [7], "summary": "Cloud."}] if 'search "ff"' in body else []
    monkeypatch.setattr(igdb, "_ask", ask)
    gid = "psx/ff_vii_d1.chd"
    got = match.do(menu, gid, "search", "ff vii")
    assert got["searched"] == "ff" and got["found"][0]["id"] == 7  # the whole name found nothing
    assert match.do(menu, gid, "choose", "7\nff")["tags"]["name"] == "Final Fantasy VII"
    assert igdb.facts()[gid]["tags"]["desc"] == "Cloud." and len(match.page(menu)["games"]) == 1

    iso = games["game01.iso"]["id"]
    with pytest.raises(launcher.LaunchError):
        match.do(menu, iso, "system", "nes")
    match.do(menu, iso, "system", "ps2")
    assert (roms / "ps2" / "game01.iso").read_bytes() == b"z" and (folder / "game01.iso").exists()
    checkup.scan(menu)
    assert match.page(menu)["games"] == []

    match.do(menu, gid, "hide", "")
    assert checkup.hidden(menu) == {gid} and checkup._apart(checkup.load(), menu) == [gid]
    checkup.do(menu, "checkup/hidden", f"unhide:{gid}")
    assert checkup.hidden(menu) == set()
