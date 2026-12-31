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
    xbox = {"b1": "b2", "up": "h0.1", "left": "h0.8", "b6": "+a5", "b8": "+a2"}
    switch = {"b1": "b2", "b6": "b8", "b8": "b7", "left": "-a0"}  # its triggers are buttons; the stick as lever
    pads = {"g1": {"name": "Xbox", "map": xbox}, "g2": {"name": "Switch", "map": switch}, "g3": {"name": "New"}}
    files = controls.flycast(controls.resolve("flycast", {}, {"controls": {"pads": pads}}))
    cfg = files["SDL_Xbox_arcade.cfg"]
    assert "= 2:btn_a\n" in cfg and "= 256:btn_dpad1_up\n" in cfg and "= 258:btn_dpad1_left\n" in cfg
    assert "= 0-:axis_left\n" in cfg and "= 5+:axis_trigger_right\n" in cfg and "= 2+:axis_trigger_left\n" in cfg
    assert "triggers = 5,2\n" in cfg and "version = 3\n" in cfg
    cfg = files["SDL_Switch_arcade.cfg"]
    assert "= 8:btn_trigger_right\n" in cfg and "= 0-:axis_left\n" in cfg
    assert "version = 4\n" in cfg and "[combo]\nbind0 = 0-:btn_dpad1_left\n" in cfg
    assert "SDL_New_arcade.cfg" not in files  # not set up: Flycast's own layout


def test_spice2x_racer_on_an_xinput_pad():
    import xml.etree.ElementTree as ET
    panel = controls.resolve("spice2x", {}, {})
    ran = ('<games><game name="Road Fighters 3D"><analogs><analog name="Wheel" index="255" devid=""/></analogs>'
           '</game></games>')  # as spice2x writes it on its first run
    first = controls.spice2x(panel, ran, "Road Fighters 3D")
    assert controls.spice2x(panel, first, "Road Fighters 3D") == first  # added once
    root = ET.fromstring(first.split("\n", 1)[1])
    assert {a.get("name"): (a.get("index"), a.get("devid")) for a in root.iter("analog")} == {
        "Wheel": ("2", ";XINPUT;0"), "Accelerate": ("1", ";XINPUT;0"), "Brake": ("0", ";XINPUT;0")}
    assert [b.get("vkey") for b in root.iter("button") if b.get("name") == "Auto Lever Up"] == ["164", "9"]
