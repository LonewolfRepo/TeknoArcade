from teknoarcade import controls



def test_segatools_keys_and_idz_wheel():
    panel = controls.resolve("segatools", {}, {})
    ini = controls.segatools(panel)
    assert ini == {"io3": {"test": "0x71", "service": "0x70", "coin": "0x35"}, "aime": {"scan": "0x73"}}
    wheel = controls.segatools(panel, "Logitech G29")
    assert wheel["io3"]["mode"] == "dinput" and wheel["dinput"] == {"deviceName": "Logitech G29"}


def test_spice2x_xml_keeps_other_bindings():
    import xml.etree.ElementTree as ET
    panel = controls.resolve("spice2x", {}, {})
    old = ('<games><game name="Pop\'n Music"><buttons><button name="Button 9" vkey="81" devid=""/>'
           '</buttons></game><game name="Other"/></games>')
    root = ET.fromstring(controls.spice2x(panel, old).split("\n", 1)[1])
    pop = root.find("game[@name=\"Pop'n Music\"]/buttons")
    vk = {b.get("name"): b.get("vkey") for b in pop}
    assert vk["Button 9"] == "81"           # the user's own binding stays
    assert vk["Button 1"] == str(0xA2)      # b1 = left ctrl
    assert vk["Service"] == "112" and vk["Coin Mech"] == "53"
    assert root.find("game[@name='Other']") is not None
    assert root.find("game[@name='Sound Voltex']/buttons/button[@name='Test']").get("vkey") == "113"


def test_spice2x_one_game_and_pad_bindings_stay():
    import xml.etree.ElementTree as ET
    panel = controls.resolve("spice2x", {}, {})
    old = ('<games><game name="Sound Voltex"><buttons><button name="Test" vkey="0" devid="\\\\?\\HID#pad" '
           'analogtype="0"/></buttons></game></games>')
    root = ET.fromstring(controls.spice2x(panel, old, "Sound Voltex").split("\n", 1)[1])
    assert [g.get("name") for g in root] == ["Sound Voltex"]
    vk = {b.get("name"): b for b in root.find("game/buttons")}
    assert vk["Test"].get("devid").startswith("\\\\?\\HID")   # the pad binding is kept
    assert vk["Service"].get("vkey") == "112"


def test_set_key_reserves_cabinet_switches():
    layer = {}
    assert not controls.set_key(layer, "p1", "b1", "f2") and not controls.set_key(layer, "p1", "b1", "esc")


def test_flycast_with_pads():
    settings = {"controls": {"pads": {"g1": {"name": "Pad A"}, "g2": {"name": "Pad A"}}}}
    files = controls.flycast(controls.resolve("flycast", {}, settings))
    assert "bind0 = 2:btn_a" in files["SDL_Pad A_arcade.cfg"] or "2:btn_a" in files["SDL_Pad A_arcade.cfg"]
