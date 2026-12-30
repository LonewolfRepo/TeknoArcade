"""Per-game settings: what each game's emulator or loader can change, as a list the settings screen
shows, stored in the game's profile (<data>/profiles/<system>-<slug>.yaml).

windowsarcadeloader games: the common options (free play, volume, screen, crosshair, cabinet link,
split screen) plus the game's own options its profile declares (cards, force feedback modes...),
kept under the profile's `wal:` and laid over the loader's profile at launch.
"""
from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import scanner
from .launcher import LaunchError, data_home, find_exe, host_os, load_data, load_profile


@dataclass
class Option:
    path: str              # where in the game profile: "wal.env.WAL_FREEPLAY"
    label: str
    kind: str = "bool"     # bool | choice | number | text
    default: object = None
    choices: list = field(default_factory=list)
    min: float = 0
    max: float = 100
    description: str = ""
    labels: dict = field(default_factory=dict)  # value -> what the screen shows

    def get(self, profile: dict):
        node = profile
        for part in self.path.split("."):
            if not isinstance(node, dict) or part not in node:
                return self.default
            node = node[part]
        return node

    def set(self, profile: dict, value) -> None:
        *parents, last = self.path.split(".")
        node = profile
        for part in parents:
            if not isinstance(node.get(part), dict):
                node[part] = {}  # a hand-edited plain value where a section belongs
            node = node[part]
        if value == self.default:
            node.pop(last, None)  # back to the game's own default: nothing kept
        else:
            node[last] = value

    def show(self, value) -> str:
        if self.labels:
            return self.labels.get(str(value), str(value))
        if self.kind == "bool":
            return "On" if str(value) in ("1", "True", "true") else "Off"
        return str(value) if value not in (None, "") else "Auto"

    def next(self, value):
        """The value after this one (Enter / A cycles through them)."""
        if self.kind == "bool":
            on = str(value) in ("1", "True", "true")
            return ("0" if on else "1") if isinstance(self.default, str) else not on
        if self.kind == "choice":
            vals = [str(c) for c in self.choices]
            return vals[(vals.index(str(value)) + 1) % len(vals)] if str(value) in vals else vals[0]
        if self.kind == "number":
            step = max(1, round((self.max - self.min) / 10))
            n = float(value if value not in (None, "") else self.min) + step
            n = self.min if n > self.max else n
            return str(int(n)) if isinstance(self.default, str) else int(n)
        return value


# windowsarcadeloader's common options (its defaults.yaml `env`, the GUI's Common options).
WAL_COMMON = [
    Option("wal.env.WAL_FREEPLAY", "Free play", default="1", description="Start games without coins"),
    Option("wal.env.WAL_VOLUME", "Volume", "number", "100", min=0, max=100, description="The game's sound level, in percent"),
    Option("wal.env.WAL_KEEP_ASPECT_RATIO", "Keep the picture's shape", default="1",
           description="Off: stretch the picture to the whole screen"),
    Option("wal.env.WAL_D3D9_MAX_FPS", "Frame limit", "choice", "60", ["60", "0"],
           description="60: arcade speed on high refresh rate screens. 0: no limit"),
    Option("wal.env.WAL_WINDOW_SIZE", "Screen", "choice", "screen", ["screen", "1920x1080", "1280x720", "none"],
           labels={"screen": "Whole screen", "none": "The game's own window"},
           description="The game's window size. The game's own: if a game shows a black or cut-off picture"),
    Option("wal.env.WAL_HIDE_CURSOR", "Hide the mouse pointer", default="1", description="Off for games played with the mouse"),
    Option("wal.env.WAL_CROSSHAIR", "Crosshair", default="0", description="A dot where the gun or stick points"),
    Option("wal.input.guns_enabled", "Light guns", default=False, description="A light gun, or the mouse, aims"),
    Option("wal.env.WAL_CABINET", "Cabinet number", "choice", "auto", ["auto", *map(str, range(1, 9))],
           description="Linked cabinets (LAN): auto numbers them in start order"),
    Option("wal.env.WAL_LINK_MASTER", "Main cabinet's address", "text", "",
           description="LAN: empty finds it by itself, or type its IP address"),
    Option("wal.env.WAL_SERIAL_REAL", "Real COM ports", "text", "",
           description="A real card reader or I/O board, e.g. COM3 (needs the loader's serial patch)"),
]
_SPLIT = Option("wal.env.WAL_SPLITSCREEN", "Split screen", "choice", "off", ["off", "vertical", "horizontal", "monitors"],
                description="Two players, each with their own picture")


def wal_system_profile(gameid: str, wal_dir: Path) -> dict:
    """The loader's own profile of a game (systemprofiles/<system>/<gameid>.yaml), {} if none."""
    for path in sorted((wal_dir / "systemprofiles").glob(f"*/{gameid}.yaml")):
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {}


def wal_options(sysprofile: dict) -> list[Option]:
    env = sysprofile.get("env") or {}
    env_key = lambda path: path[len("wal.env."):] if path.startswith("wal.env.") else None
    opts = [Option(c.path, c.label, c.kind, str(env[env_key(c.path)]) if env_key(c.path) in env else c.default,
                   c.choices, c.min, c.max, c.description, c.labels)
            for c in WAL_COMMON + ([_SPLIT] if sysprofile.get("splitscreen") else [])]
    seen = {o.path for o in opts}
    for group in sysprofile.get("options") or []:
        for o in group.get("options") or []:
            if not isinstance(o, dict) or not o.get("key"):
                continue  # a malformed entry in the loader's profile: nothing to set
            path = f"wal.env.{o['key']}"
            default = str(env.get(o["key"], ""))
            if path in seen:  # the game's own label and default for a common one
                opts = [Option(path, o.get("label", c.label), c.kind, default or c.default, c.choices, c.min, c.max,
                               (o.get("description") or c.description).strip(), c.labels) if c.path == path else c for c in opts]
                continue
            seen.add(path)
            kind = o.get("kind", "text")
            if kind == "number" and ("min" not in o or "max" not in o):
                kind = "text"
            opts.append(Option(path, o.get("label", o["key"]), kind, default, [str(c) for c in o.get("choices") or []],
                               o.get("min", 0), o.get("max", 100), (o.get("description") or "").strip()))
    return opts


def _mame_cached(kind: str, rom_name: str, read, none):
    """What read(machine) finds in a MAME set's -listxml, kept until MAME changes; none for a set MAME doesn't know."""
    import json
    exe = find_exe("mame", load_data("emulators.yaml")["mame"], host_os())
    st = exe.stat()  # a MAME update (new exe) reads the list again
    cache = data_home() / "cache" / kind / f"{rom_name}-{st.st_size}-{int(st.st_mtime)}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    out = subprocess.run([str(exe), "-listxml", rom_name], capture_output=True, text=True, timeout=120, cwd=exe.parent).stdout
    machine = next((m for m in ET.fromstring(out).iter("machine") if m.get("name") == rom_name), None) if out else None
    if machine is None:
        return none  # MAME didn't know the set (or failed): ask again next time, nothing cached
    found = read(machine)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(found), encoding="utf-8")
    return found


def mame_dips(rom_name: str) -> list[dict]:
    """A MAME set's DIP switches: [{tag, mask, name, default, values: {value: name}}]."""
    def read(machine):
        dips = []
        for d in machine.iter("dipswitch"):
            values = {v.get("value"): v.get("name") for v in d.iter("dipvalue")}
            default = next((v.get("value") for v in d.iter("dipvalue") if v.get("default") == "yes"), next(iter(values), "0"))
            dips.append({"tag": d.get("tag"), "mask": d.get("mask"), "name": d.get("name"), "default": default, "values": values})
        return dips
    return _mame_cached("mame-dips", rom_name, read, [])


def mame_inputs(rom_name: str) -> dict:
    """What player 1 of a MAME set has: {"types": ["joy"...], "buttons": how many}."""
    def read(machine):
        own = [c for c in machine.iter("control") if c.get("player", "1") == "1"]
        return {"types": [c.get("type") for c in own], "buttons": max((int(c.get("buttons") or 0) for c in own), default=0)}
    return _mame_cached("mame-inputs", rom_name, read, {"types": [], "buttons": 0})


def mame_options(rom_name: str) -> list[Option]:
    # the path is split on dots, so a tag's own dots are spelled out
    return [Option(f"mame.dips.{d['tag'].replace('.', '_dot_')}@{d['mask']}@{d['default']}",
                   d["name"], "choice", d["default"], list(d["values"]), description="DIP switch",
                   labels=d["values"]) for d in mame_dips(rom_name)]


def mame_cfg(path: Path, rom_name: str, dips: dict) -> str:
    """MAME's per-game cfg with these DIP switches set; whatever else MAME keeps there stays.
    A DIP switch not in `dips` (set back to its default) loses its entry, so MAME uses its default."""
    root = ET.fromstring(path.read_text(encoding="utf-8")) if path.exists() else ET.Element("mameconfig", version="10")
    system = next((s for s in root.findall("system") if s.get("name") == rom_name), None)  # no XPath: names hold '
    if system is None:
        system = ET.SubElement(root, "system", name=rom_name)
    inp = system.find("input")
    if inp is None:
        inp = ET.SubElement(system, "input")
    wanted = {tuple(k.replace("_dot_", ".").split("@")[:2]) for k in dips}
    for port in [p for p in inp.findall("port") if p.get("type") == "DIPSWITCH"]:
        if (port.get("tag"), port.get("mask")) not in wanted:
            inp.remove(port)
    for key, value in dips.items():
        tag, mask, default = key.replace("_dot_", ".").split("@")
        port = next((p for p in inp.iter("port") if p.get("tag") == tag and p.get("mask") == mask), None)
        if port is None:
            port = ET.SubElement(inp, "port", tag=tag, type="DIPSWITCH", mask=mask)
        port.set("defvalue", default)
        port.set("value", str(value))
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


RETROARCH = [
    Option("retroarch.crt", "CRT look", default=False, description="Scanlines like an arcade or TV screen"),
    Option("retroarch.bezel", "Bezel", default=False,
           description="A frame around the picture. Your own: bezels/<system>/<game>.png in TeknoArcade's folder"),
    Option("settings.video_scale_integer", "Sharp pixels", default="false", kind="choice", choices=["false", "true"],
           labels={"false": "Off", "true": "On"}, description="Whole-number scaling: even pixels, a small border"),
    Option("retroarch.cheats", "Cheats", default=False,
           description="Your cheat file: cheats/<core>/<game>.cht in TeknoArcade's folder (RetroArch's .cht format)"),
    Option("settings.video_smooth", "Smooth picture", default="false", kind="choice", choices=["false", "true"],
           labels={"false": "Off", "true": "On"}, description="Soften the pixels"),
]


def options_for(profile: dict) -> list[Option]:
    system = load_data("systems.yaml").get(profile["system"], {})
    emu_id = profile.get("emulator", system.get("emulator"))
    if emu_id == "retroarch":
        return list(RETROARCH)
    if emu_id == "mame":
        cheats = Option("mame.cheats", "Cheats", default=False,
                        description="Needs cheat.7z (MAME's cheat collection) in MAME's folder")
        try:
            return [cheats] + mame_options(Path(profile.get("rom", "")).stem)
        except (LaunchError, OSError, subprocess.SubprocessError, ET.ParseError):
            return [cheats]  # no MAME, or it failed: no DIP switches to show
    if emu_id == "windowsarcadeloader":
        try:
            wal_dir = find_exe(emu_id, load_data("emulators.yaml")[emu_id], host_os()).parent
        except LaunchError:
            return wal_options({})  # not installed: the common options only
        return wal_options(wal_system_profile(Path(profile.get("rom", "")).stem, wal_dir))
    return []


def _game_files(folder: Path, exts: set, depth: int = 3) -> list[Path]:
    """Game files under a system's folder. A folder that holds one is a game: not searched further
    (a PC game's thousands of files), and nothing deeper than `depth` (Settings opens at once)."""
    import os
    out = []
    for root, dirs, files in os.walk(folder):
        hits = [Path(root) / f for f in files if Path(f).suffix.lower() in exts]
        out += hits
        if hits or len(Path(root).relative_to(folder).parts) >= depth:
            dirs.clear()
    return sorted(out)


def games(roms: Path, profiles_dir: Path | None = None) -> list[tuple[str, Path, dict]]:
    """(name, profile file, profile) for every game in the ROM folder and every saved profile."""
    profiles_dir = profiles_dir or data_home() / "profiles"
    out, seen, roms_seen = [], set(), set()
    key = lambda rom: str(Path(rom).resolve()).lower() if rom else None
    for path in sorted(profiles_dir.glob("*.yaml")):
        try:
            prof = load_profile(path)
        except (LaunchError, OSError, ValueError):
            continue
        if prof.get("rom") and key(prof["rom"]) in roms_seen:
            continue  # two profiles for one game file: the first one's settings are used
        out.append((prof["name"], path, prof))
        seen.add(path)
        roms_seen.add(key(prof.get("rom")))
    systems = load_data("systems.yaml")
    for sid, system in systems.items():
        exts = {e.lower() for e in system.get("extensions") or []}
        folder = roms / sid
        if not exts or not folder.is_dir() or sid == "pc":  # store games: no emulator settings
            continue
        for f in _game_files(folder, exts):
            if key(f) not in roms_seen:
                path = profiles_dir / f"{sid}-{scanner._slug(f.stem)}.yaml"
                if path in seen:  # another game's file with the same name: its own id, as the scanner gives it
                    path = profiles_dir / f"{scanner._unique(path.stem, f.resolve())}.yaml"
                if path not in seen:
                    seen.add(path)
                    name = f.parent.name if f.suffix.lower() == ".windowsloader" else f.stem
                    out.append((name, path, {"id": path.stem, "name": name, "system": sid, "rom": str(f)}))
    return sorted(out, key=lambda g: g[0].lower())


def save(path: Path, profile: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(profile, sort_keys=False, allow_unicode=True), encoding="utf-8")
