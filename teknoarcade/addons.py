"""Addons: folders (or zips) in <data>/addons that change games, made by anyone. Data only, never programs.

addon.yaml in the folder:

    name: Red Armor
    author: Satish
    version: "1.0"
    category: Gameplay            # CATEGORIES
    description: A new color for the armor.
    system: nes                   # or a list; left out: every system
    game: Castlevania             # name, ROM file name or PC arcade id, or a list; left out: every game
    game_checksum: "1a2b3c4d"     # CRC-32 of the ROM (PC arcade: of the game's exe): only that copy

and one or more parts:

    patch: red-armor.ips          # .ips .bps .ups, applied in memory by RetroArch
    files: files                  # a folder laid out as the PC arcade game's, only the changed files
    cheat: lives.cht              # RetroArch's cheat format
    frame: frame.png              # around the picture (RetroArch)
    buttons: {b2: b4, b3: b5}     # panel button -> the game's button it acts as; the two swap
    aim: {up: b2, down: b4}       # player 2's stick presses these buttons of player 1
    guide:                        # for the How To Play screen: the game's own buttons, and what to know
      controls: {stick: Move, b1: Jump, b2: Attack}
      tips: [[Jump + Attack, "Special move, costs health"]]
    theme: {background: "#0b1a2c", surface: "#1d3a5c", accent: "#0f766e", accent_end: "#2563eb", picture: sky.png}
                                  # the menu's own colors (dark ones: its text is white) and a picture behind them
    dips: {Difficulty: Hard}      # MAME operator switches, as MAME names them
    settings: {retroarch: {crt: true}}  # a game profile's settings, SETTINGS only
    memory:                       # a PC arcade game's code or data while it runs (memory.py): the whole list or nothing
      - {at: 0x1a2b0, was: "0A", to: "14"}  # bytes from the start of the game's exe, or of `module: name.dll`

or several changes, each with its own switch in the menu and any of the parts above (the parts outside
`options` are then always used):

    options:
      lives: {name: Start With 30 Lives, description: More of them, cheat: lives.cht}
      night: {name: Night Colors, patch: night.ips, default: false}  # off until the user switches it on

A game's own addons are switched on in its profile (`addons: [id]`), the ones for a system or every game in
settings.yaml (`addons: {on: [id]}`); a game leaves one of those out with `addons_off: [id]`. The options the user
switched are beside it: `addon_options: {id: {option: true}}` in the profile, `addons: {options: ...}` in settings.yaml."""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import yaml

from .launcher import LaunchError, _deep_merge, data_home, host_os, load_data, user_settings

CATEGORIES = ["Gameplay", "Cheats", "Controls", "Look And Sound", "Cabinet"]
PATCHES = {".ips": "--ips", ".bps": "--bps", ".ups": "--ups"}
PARTS = {"patch": "Game Patch", "files": "Replaced Files", "cheat": "Cheat", "buttons": "Buttons", "aim": "Twin Stick",
         "frame": "Frame", "dips": "Operator Settings", "settings": "Settings", "memory": "Memory",
         "guide": "How To Play", "theme": "Menu Theme"}
# Windows and Linux run these, a program loads them as code, or (.config, .manifest...) they say what code to load
_PROGRAMS = set(".exe .dll .com .scr .pif .cpl .ocx .sys .drv .ax .msi .msp .bat .cmd .ps1 .psm1 .vbs .vbe .js .jse .wsf "
                ".wsh .hta .lnk .url .reg .inf .scf .jar .py .pyc .pyw .lua .sh .so .appimage .desktop .asi "
                ".gadget .application .chm .config .manifest .local".split())
MAX_SIZE, MAX_FILES, MAX_OPTIONS = 2 << 30, 20000, 50
_WAL_ENV = ("WAL_FREEPLAY", "WAL_VOLUME", "WAL_KEEP_ASPECT_RATIO", "WAL_D3D9_MAX_FPS", "WAL_WINDOW_SIZE", "WAL_HIDE_CURSOR",
            "WAL_CROSSHAIR", "WAL_SPLITSCREEN")
# What an addon may set: never a path, a program, an argument or a network option
SETTINGS = {"retroarch.crt", "settings.video_scale_integer", "settings.video_smooth", "wal.input.guns_enabled",
            *(f"wal.env.{k}" for k in _WAL_ENV),
            *(f"feedback.ffb.{k}" for k in ("enabled", "gain", "invert", "constant", "spring", "damper", "vibration")),
            *(f"feedback.guns.{k}" for k in ("enabled", "recoil", "recoil_ms"))}
_VALUE = re.compile(r"[\w .%-]{0,40}")  # no quote or line break: it goes into config files
# RetroArch's softpatching guide (docs.libretro.com/guides/softpatching): cores that can't
_NO_PATCH = {("sameboy", None), ("genesis_plus_gx", "mastersystem"), ("picodrive", "mastersystem"), ("picodrive", "megadrive")}
# RetroArch keeps a game's cheats in a folder with the core's own name
_CORE_NAMES = {"mesen": "Mesen", "nestopia": "Nestopia", "fceumm": "FCEUmm", "snes9x": "Snes9x", "bsnes": "bsnes",
               "mupen64plus_next": "Mupen64Plus-Next", "mgba": "mGBA", "vba_next": "VBA Next", "picodrive": "PicoDrive",
               "genesis_plus_gx": "Genesis Plus GX", "swanstation": "SwanStation", "pcsx_rearmed": "PCSX-ReARMed",
               "mednafen_psx": "Beetle PSX", "fbneo": "FinalBurn Neo", "gambatte": "Gambatte", "sameboy": "SameBoy",
               "mednafen_pce_fast": "Beetle PCE Fast", "mednafen_pce": "Beetle PCE"}


@dataclass
class Addon:
    id: str
    folder: Path
    data: dict = field(default_factory=dict)
    problem: str = ""      # why it can't be used
    builtin: bool = False
    option: str = ""       # its key, when this is one of an addon's options

    @property
    def options(self) -> list[Addon]:
        """Its changes with a switch of their own, each as an addon with only that change."""
        options = self.data.get("options")
        if self.option or not isinstance(options, dict):
            return []
        reach = {k: self.data[k] for k in ("system", "game") if self.data.get(k)}
        return [Addon(self.id, self.folder, {**o, **reach}, option=str(key)) for key, o in options.items() if isinstance(o, dict)]

    @property
    def name(self) -> str:
        return str(self.data.get("name") or self.option or self.id)

    @property
    def systems(self) -> list[str]:
        return _list(self.data.get("system"))

    @property
    def games(self) -> list[str]:
        return _list(self.data.get("game"))

    @property
    def reach(self) -> int:
        """0: every game, 1: a system's games, 2: its own games. The higher one wins."""
        return 2 if self.games else 1 if self.systems else 0

    @property
    def parts(self) -> list[str]:
        return [p for p in PARTS if self.data.get(p)]

    def files(self) -> dict[str, Path]:
        """{path in the game's folder: the addon's file}"""
        root = self.folder / str(self.data["files"]) if self.data.get("files") else None
        return {f.relative_to(root).as_posix(): f for f in sorted(root.rglob("*")) if f.is_file()} if root else {}


def _list(value) -> list[str]:
    return [str(v) for v in (value if isinstance(value, list) else [value])] if value else []


def folder() -> Path:
    d = data_home() / "addons"
    d.mkdir(parents=True, exist_ok=True)
    return d


# --- reading and checking ------------------------------------------------------------------------
def _is_program(path: Path) -> bool:
    if path.suffix.lower() in _PROGRAMS or path.name.lower() == "doorstop_config.ini":
        return True
    with path.open("rb") as f:  # a program under another name
        head = f.read(64)
        if head[:4] == b"\x7fELF" or head[:2] == b"#!":
            return True
        if head[:2] != b"MZ" or len(head) < 64:
            return False
        f.seek(int.from_bytes(head[60:64], "little"))
        return f.read(4) == b"PE\0\0"


def _flat(node: dict, at: str = ""):
    for k, v in node.items():
        yield from _flat(v, f"{at}{k}.") if isinstance(v, dict) else [(f"{at}{k}", v)]


def _problem(a: Addon) -> str:
    """Why this addon can't be used, "" when it can."""
    d = a.data
    options = d.get("options") or {}
    if not isinstance(options, dict) or len(options) > MAX_OPTIONS or not all(
            isinstance(k, str) and re.fullmatch(r"[a-z0-9_-]{1,40}", k) and isinstance(o, dict) for k, o in options.items()):
        return f"Its options must be a list of names in small letters, {MAX_OPTIONS} at most, each with what it changes."
    for key in ("name", "author", "version", "description"):
        if isinstance(d.get(key), (dict, list)):
            return f"Its {key} in addon.yaml isn't a text."
    if not d.get("name"):
        return "It has no name in addon.yaml."
    unknown = [s for s in a.systems if s not in load_data("systems.yaml")]
    if unknown:
        return f"TeknoArcade has no system called {unknown[0]}."
    if d.get("game_checksum") and not (isinstance(d["game_checksum"], str) and re.fullmatch(r"[0-9a-fA-F]{8}", d["game_checksum"])):
        return 'Its game_checksum must be 8 letters and digits in quotes, such as "1a2b3c4d".'
    root = a.folder.resolve()
    total = count = 0
    for base, dirs, names in os.walk(a.folder):
        for name in dirs + names:
            p = Path(base) / name
            if p.resolve() != root / p.relative_to(a.folder):
                return f"It contains a link ({name}), which could point outside its folder."
        for name in names:
            p = Path(base) / name
            if _is_program(p):
                return f"It contains a program ({name}). TeknoArcade doesn't run programs from patches."
            count, total = count + 1, total + p.stat().st_size
    if count > MAX_FILES or total > MAX_SIZE:
        return "It is too big."
    if not a.parts and not options:
        return f"It changes nothing yet: name its {', '.join([*PARTS][:-1])} or {[*PARTS][-1]} in addon.yaml."
    if a.parts and (why := _part_problem(a, root)):
        return why
    for o in a.options:
        if any(isinstance(o.data.get(k), (dict, list)) for k in ("name", "description")) or not isinstance(o.data.get("default", True), bool):
            return f"The name, description or default of its option {o.option} can't be used."
        if why := _part_problem(o, root) if o.parts else "It changes nothing.":
            return f"Option {o.name}: {why}"
    return ""


def _part_problem(a: Addon, root: Path) -> str:
    """Why the parts of an addon, or of one of its options, can't be used."""
    d = a.data
    if not a.games and {"patch", "files", "cheat", "dips", "memory"} & set(a.parts):
        return "It must say which game it is for in addon.yaml."
    for part in ("patch", "files", "cheat", "frame"):
        if not d.get(part):
            continue
        rel = str(d[part])
        p = (a.folder / rel).resolve()
        if '"' in rel or "\n" in rel or root not in p.parents or not (p.is_dir() if part == "files" else p.is_file()):
            return f"Its {part} ({rel}) isn't in its folder."
    if d.get("patch") and Path(str(d["patch"])).suffix.lower() not in PATCHES:
        return "Its patch must be an .ips, .bps or .ups file."
    if d.get("frame") and (a.folder / str(d["frame"])).read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        return "Its frame must be a PNG picture."
    buttons = d.get("buttons") or {}
    known = {f"b{n}" for n in range(1, 9)}
    if not isinstance(buttons, dict) or not {*buttons, *map(str, buttons.values())} <= known \
            or len({*buttons.values()}) != len(buttons):
        return "Its buttons must pair b1 to b8 with b1 to b8, each used once."
    aim = d.get("aim") or {}
    if not isinstance(aim, dict) or not {*aim} <= {"up", "down", "left", "right"} or not {*map(str, aim.values())} <= known \
            or len({*map(str, aim.values())}) != len(aim):
        return "Its aim must pair up, down, left and right with b1 to b8, each used once."
    if d.get("theme"):
        from .themes import problem as theme_problem
        if why := theme_problem(a):
            return why
    guide = d.get("guide") or {}
    short = lambda t, n: isinstance(t, (str, int)) and 0 < len(str(t)) <= n
    if not isinstance(guide, dict) or not isinstance(guide.get("controls") or {}, dict) or not {*(guide.get("controls") or {})} <= known | {"stick"} \
            or not all(short(t, 20) for t in (guide.get("controls") or {}).values()):
        return "Its guide must name stick and b1 to b8 in 20 letters or less."
    if not isinstance(guide.get("tips") or [], list) or len(guide.get("tips") or []) > 6 or not all(
            isinstance(t, list) and len(t) == 2 and short(t[0], 40) and short(t[1], 160) for t in guide.get("tips") or []):
        return "Its guide's tips must be up to 6 pairs: what to press, and what it does."
    for part in ("dips", "settings"):
        if not isinstance(d.get(part) or {}, dict):
            return f"Its {part} must be a list of names and values."
    for path, value in _flat(d.get("settings") or {}):
        if path not in SETTINGS:
            return f"It sets {path}, which patches can't change."
        if not isinstance(value, (bool, int, float)) and not (isinstance(value, str) and _VALUE.fullmatch(value)):
            return f"Its value for {path} can't be used."
        if path.startswith("feedback.") and not isinstance(value, (bool, int)):
            return f"Its value for {path} must be a number, true or false."
    if d.get("memory"):
        from .memory import problem
        return problem(d["memory"])
    return ""


class _Loader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):  # a few lines of them can grow without end
            raise yaml.YAMLError("aliases aren't allowed")
        return super().compose_node(parent, index)


def read(path: Path, builtin: bool = False) -> Addon:
    a = Addon(path.name, path, builtin=builtin)
    try:
        data = yaml.load((path / "addon.yaml").read_text(encoding="utf-8"), _Loader)
        if not isinstance(data, dict):
            raise ValueError
        a.data = data
        a.problem = _problem(a)
    except FileNotFoundError:
        a.problem = "It has no addon.yaml, the file that describes it."
    except (yaml.YAMLError, ValueError, RecursionError):
        a.problem = "Its addon.yaml can't be read."
    except OSError as e:
        a.problem = f"It can't be read: {e.strerror or e}"
    return a


_BUILTIN = Path(__file__).parent / "data" / "addons"


def builtin(aid: str) -> bool:
    return (_BUILTIN / aid).is_dir()


def load(aid: str) -> Addon | None:
    if not aid or Path(aid).name != aid or aid.startswith("."):
        return None
    for root, builtin in ((data_home() / "addons", False), (_BUILTIN, True)):
        if (root / aid).is_dir():
            return read(root / aid, builtin)
    return None


def unpack(archive: Path, dest: Path) -> None:
    """The addon in a zip, put at dest (which must not exist); nothing is left there when it is refused."""
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_SIZE:
            raise LaunchError("It is too big.")
        for i in infos:
            p = PurePosixPath(i.filename.replace("\\", "/"))
            if p.is_absolute() or ".." in p.parts or ":" in i.filename:
                raise LaunchError(f"It has a file that points outside its folder ({i.filename}).")
        tmp = Path(tempfile.mkdtemp(dir=dest.parent, prefix=".unpack-"))
        try:
            z.extractall(tmp)
            root = tmp
            top = list(tmp.iterdir())
            if not (tmp / "addon.yaml").exists() and len(top) == 1 and top[0].is_dir():
                root = top[0]  # the addon's folder was zipped, not what is in it
            os.replace(root, dest)
        except (RuntimeError, NotImplementedError) as e:  # a password, an unknown compression
            raise LaunchError(f"It can't be unpacked: {e}") from None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def find() -> list[Addon]:
    """Every addon, the user's first; a zip in the folder is unpacked beside itself once."""
    # shortcut: a newer zip of an unpacked addon isn't read (it could overwrite edits); delete the folder to renew it
    root, out = folder(), []
    for z in sorted(root.glob("*.zip")):
        dest = root / z.stem
        if not dest.exists():
            try:
                unpack(z, dest)
            except (LaunchError, OSError, zipfile.BadZipFile, zlib.error, EOFError) as e:
                out.append(Addon(z.stem, z, problem=str(e) if isinstance(e, LaunchError) else "This zip file can't be opened."))
    out += [read(d) for d in sorted(root.iterdir()) if d.is_dir() and not d.name.startswith(".")]
    mine = {a.id for a in out}
    out += [read(d, True) for d in (sorted(_BUILTIN.iterdir()) if _BUILTIN.is_dir() else []) if d.is_dir() and d.name not in mine]
    return out


# --- which addons a game gets ----------------------------------------------------------------------
def _emulator(profile: dict) -> str | None:
    return profile.get("emulator", load_data("systems.yaml").get(profile["system"], {}).get("emulator"))


def matches(a: Addon, profile: dict) -> bool:
    if a.data.get("theme"):  # the menu's, not a game's
        return False
    if a.systems and profile["system"] not in a.systems:
        return False
    if not a.games:
        return True
    from .library import _key
    mine = {_key(str(profile.get("name") or "")), _key(Path(profile.get("rom") or "").stem)} - {""}
    return bool(mine & {_key(g) for g in a.games})


def checksum(profile: dict) -> str | None:
    """CRC-32 of the ROM (zipped or not), or of a PC arcade game's exe; None when it can't be told."""
    rom = Path(profile.get("rom") or "")
    try:
        if rom.suffix.lower() == ".zip":
            with zipfile.ZipFile(rom) as z:
                files = [i for i in z.infolist() if not i.is_dir()]
                return f"{files[0].CRC:08x}" if len(files) == 1 else None  # an arcade set: many ROMs
        if rom.suffix.lower() == ".7z":
            return None
        if rom.suffix.lower() == ".windowsloader":
            from .verify import loader_exe
            exe = rom.parent / str(loader_exe(rom)).replace("\\", "/")
            rel = exe.relative_to(rom.parent)
            kept = rom.parent / STATE / "originals" / rel  # never the addon's own
            rom = kept if kept.is_file() else exe
        crc = 0
        with rom.open("rb") as f:
            while block := f.read(1 << 20):
                crc = zlib.crc32(block, crc)
        return f"{crc:08x}"
    except (OSError, zipfile.BadZipFile, ValueError):
        return None


def same_copy(a: Addon, profile: dict) -> bool:
    """False when the addon names a checksum and this game has another one."""
    want = str(a.data.get("game_checksum") or "").lower()
    return not want or checksum(profile) in (None, want)


def blocked(a: Addon, profile: dict) -> str:
    """Why this game can't have an addon (or an option of one) that is for it, "" when it can."""
    if a.problem:
        return a.problem
    if a.options and not a.parts and all(whys := [blocked(o, profile) for o in a.options]):
        return whys[0]
    emu = _emulator(profile)
    needs = {"patch": "retroarch", "cheat": "retroarch", "files": "windowsarcadeloader", "dips": "mame",
             "memory": "windowsarcadeloader"}
    if (a.reach == 2 or a.parts == ["frame"]) and (part := next(
            (p for p in a.parts if {**needs, "frame": "retroarch"}.get(p, emu) != emu), None)):
        return f"Its {PARTS[part].lower()} can't be used with this game's emulator."
    if a.data.get("patch"):
        cores = profile.get("core") or load_data("systems.yaml")[profile["system"]].get("core")
        if all(no_patch(c, profile["system"]) for c in _list(cores)):
            return "This system's RetroArch core can't use game patches."
    if a.data.get("memory") and host_os() != "windows":
        return "Memory patches work only on Windows for now."
    if not same_copy(a, profile):
        return "It was made for another version of this game."
    if a.data.get("files"):
        from .library import _is_link
        dump = Path(profile.get("rom") or "").parent
        if _is_link(dump) or any(_is_link(p) for rel in a.files() for p in (dump / rel).parents if dump in p.parents and p.exists()):
            return "This game is played straight from your own folder, which TeknoArcade never changes."
    return ""


def is_on(a: Addon, profile: dict, settings: dict) -> bool:
    if a.reach == 2:
        return a.id in (profile.get("addons") or [])
    return a.id in ((settings.get("addons") or {}).get("on") or []) and a.id not in (profile.get("addons_off") or [])


def conflict(a: Addon, b: Addon) -> bool:
    """Two that can't both be on: one patch, one frame and one button layout at a time, and never the same file or
    memory. Two options of one addon can both be .ips patches, which RetroArch applies one after the other."""
    # shortcut: an addon counts with all its options, also those switched off; ask for the choices when that annoys
    if a.id == b.id and not (a.option and b.option and a.option != b.option):
        return False
    if a.reach != b.reach or (a.systems and b.systems and not set(a.systems) & set(b.systems)):
        return False
    if a.id != b.id and (a.options or b.options):
        return any(conflict(x, y) for x in _all(a) for y in _all(b))
    from .memory import overlap
    ips = a.id == b.id and all(str(x.data.get("patch")).lower().endswith(".ips") for x in (a, b))
    return any(a.data.get(p) and b.data.get(p) for p in ("frame", "buttons", "aim", *(() if ips else ("patch",)))) or \
        bool({f.lower() for f in a.files()} & {f.lower() for f in b.files()}) or \
        overlap(a.data.get("memory") or [], b.data.get("memory") or [])


def _all(a: Addon) -> list[Addon]:
    """Its always used parts and each of its options, one by one."""
    own = Addon(a.id, a.folder, {k: v for k, v in a.data.items() if k != "options"}, option=a.option)
    return ([own] if own.parts else []) + a.options


def _choices(a: Addon, profile: dict | None, settings: dict) -> dict:
    """{option: on} as the user set them: a game's own addon in its profile, the others in settings.yaml."""
    node = profile if a.reach == 2 else settings.get("addons")
    got = ((node or {}).get("addon_options" if a.reach == 2 else "options") or {}).get(a.id)
    return got if isinstance(got, dict) else {}


def chosen(a: Addon, profile: dict | None, settings: dict) -> list[Addon]:
    """What an addon that is on changes: its own parts, and the options that are on and can be together."""
    was, out = _choices(a, profile, settings), []
    for x in _all(a):
        if (not x.option or was.get(x.option, x.data.get("default", True))) and not any(_clash(x, y) for y in out):
            out.append(x)
    return out


def _clash(a: Addon, b: Addon) -> bool:
    """Two changes of one addon that can't be together; its own parts count as an option here."""
    named = [Addon(x.id, x.folder, x.data, option=x.option or "*") for x in (a, b)]
    return conflict(*named)


def choose(a: Addon, key: str, value: bool, profile: dict | None, settings: dict) -> None:
    """Switch one option in the profile or the settings; the ones it can't be on with go off."""
    now = {x.option for x in chosen(a, profile, settings) if x.option}
    new = next((o for o in a.options if o.option == key), None)
    if new is None or (value and any(_clash(new, x) for x in _all(a) if not x.option)):
        return  # it can't be used with what the addon always changes
    now = {o.option for o in a.options if o.option in now and not (value and _clash(o, new))} - {key} | ({key} if value else set())
    node = profile if a.reach == 2 else settings.setdefault("addons", {})
    node.setdefault("addon_options" if a.reach == 2 else "options", {})[a.id] = {o.option: o.option in now for o in a.options}


def switch(on: list, a: Addon, value: bool) -> list[str]:
    """The list of addons that are on after switching one; the ones it can't be on with go off."""
    ids = [i for i in on or [] if i != a.id]
    if not value:
        return ids
    return [i for i in ids if not ((b := load(i)) and not b.problem and conflict(a, b))] + [a.id]


def apply(profile: dict) -> tuple[dict, list[str]]:
    """The profile a game starts with: its addons' settings under its own, and what the launcher does itself
    under `addon`. `addons: false` starts the original game."""
    settings, warnings = user_settings(), []
    out = copy.deepcopy(profile)
    add = {"patches": [], "cheats": [], "files": {}, "memory": []}
    if profile.get("addons") is False:
        return {**out, "addon": add}, []
    ids = [*((settings.get("addons") or {}).get("on") or []), *(profile.get("addons") or [])]
    active = []
    for a in filter(None, map(load, dict.fromkeys(map(str, ids)))):  # a deleted one: the game as it is
        if a.problem or (matches(a, profile) and is_on(a, profile, settings)):
            why = blocked(a, profile)
            if why:
                warnings.append(f"addon {a.name} is not used: {why}")
                continue
            for x in chosen(a, profile, settings):
                if x.option and (why := blocked(x, profile)):
                    warnings.append(f"addon {a.name}: {x.name} is not used: {why}")
                else:
                    active.append(x)
    base: dict = {}
    for a in sorted(active, key=lambda a: a.reach):
        _deep_merge(base, _settings(a))
        if a.data.get("patch"):
            if add.get("saves") != a.id:  # the closest addon's, with its other .ips options
                add["patches"], add["saves"] = [], a.id
            add["patches"].append(a.folder / str(a.data["patch"]))
        if a.data.get("cheat"):
            add["cheats"].append(a.folder / str(a.data["cheat"]))
        if a.data.get("frame"):
            add["frame"] = a.folder / str(a.data["frame"])
        if a.data.get("buttons"):
            add["buttons"] = {k: str(v) for k, v in a.data["buttons"].items()}
            add["layout"] = a.name
        if a.data.get("guide"):
            guide = add.setdefault("guide", {"controls": {}, "tips": []})
            guide["controls"].update({k: str(v) for k, v in (a.data["guide"].get("controls") or {}).items()})
            guide["tips"] = [[str(x) for x in t] for t in a.data["guide"].get("tips") or []] or guide["tips"]
        if a.data.get("aim"):
            add["aim"] = {k: str(v) for k, v in a.data["aim"].items()}
        add["files"].update(a.files())
        if a.data.get("memory"):
            add["memory"].append((a.name, a.data["memory"]))
        if a.data.get("dips"):
            _deep_merge(base, {"mame": {"dips": _dips(a, profile, warnings)}})
    return {**_deep_merge(base, out), "addon": add}, warnings


def _settings(a: Addon) -> dict:
    """Its settings, their values written as the emulators' files have them."""
    out: dict = {}
    for path, value in _flat(a.data.get("settings") or {}):
        if path.startswith("settings."):  # retroarch.cfg
            value = str(value).lower()
        elif path.startswith("wal.env."):
            value = str(int(value)) if isinstance(value, bool) else str(value)
        *parents, last = path.split(".")
        node = out
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = value
    return out


def _dips(a: Addon, profile: dict, warnings: list[str]) -> dict:
    """{switch key: value} as game_settings.mame_options names them, from MAME's own names."""
    from .game_settings import mame_dips
    import subprocess
    import xml.etree.ElementTree as ET
    try:
        known = mame_dips(Path(profile.get("rom") or "").stem)
    except (LaunchError, OSError, subprocess.SubprocessError, ET.ParseError):
        known = []
    out = {}
    for name, label in a.data["dips"].items():
        label = ("On" if label else "Off") if isinstance(label, bool) else str(label)  # YAML reads On and Off as true and false
        hit = next(((d, v) for d in known if str(d["name"]).lower() == str(name).lower()
                    for v, n in d["values"].items() if str(n).lower() == label.lower()), None)
        if hit:
            d, v = hit
            out[f"{d['tag'].replace('.', '_dot_')}@{d['mask']}@{d['default']}"] = v
        else:
            warnings.append(f"addon {a.name}: this game has no {name} = {label}")
    return out


def no_patch(core_path: str, system: str) -> bool:
    core = Path(core_path).stem.removesuffix("_libretro")
    return (core, None) in _NO_PATCH or (core, system) in _NO_PATCH


def cheat_file(cheats: list[Path], own: bool, core_path: str, rom: str) -> tuple[str, str] | None:
    """(its path in RetroArch's cheat folder, its text): every addon's cheats switched on, after the user's
    own file (`own`: their Cheats switch is on), which RetroArch would no longer read by itself."""
    core = Path(core_path).stem.removesuffix("_libretro")
    rel = f"{_CORE_NAMES.get(core, core)}/{Path(rom).stem}.cht"
    lines, n = [], 0
    mine = data_home() / "cheats" / rel
    for path in ([mine] if own and mine.exists() else []) + cheats:
        rows = [m for m in map(re.compile(r"\s*cheat(\d+)_(\w+)\s*=\s*(.*?)\s*$").match,
                               path.read_text(encoding="utf-8", errors="replace").splitlines()) if m]
        numbers = {old: n + i for i, old in enumerate(dict.fromkeys(m[1] for m in rows))}
        for m in rows:
            value = "true" if m[2] == "enable" and path != mine else m[3]
            lines.append(f"cheat{numbers[m[1]]}_{m[2]} = {value}")
        if path != mine:
            has = {m[1] for m in rows if m[2] == "enable"}
            lines += [f"cheat{new}_enable = true" for old, new in numbers.items() if old not in has]
        n += len(numbers)
    return (rel, "\n".join([f"cheats = {n}", *lines]) + "\n") if n else None


# --- replaced files ----------------------------------------------------------------------------------
STATE = ".teknoarcade-addons"  # in the game's folder: the originals moved aside, and state.json


def _stamp(p: Path) -> list[int]:
    st = p.stat()
    return [st.st_size, st.st_mtime_ns // 10**9]


def swap(dump: Path, wanted: dict[str, Path]) -> list[str]:
    """Put these files in the game's folder and the originals of any others back; what couldn't be is returned.

    An original is moved aside, never written: in the menu's copy of a game it is a hard link to the user's own
    file. state.json is written before each file is touched, so a swap cut short is finished on the next start."""
    from .library import _MIRROR, _copied, _is_link
    home = dump / STATE
    path = home / "state.json"
    if not wanted and not path.exists():
        return []
    try:
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:  # cut off while it was written (save() can't): the originals folder still tells
        state = {f.relative_to(home / "originals").as_posix(): {"had": True, "put": None}
                 for f in (home / "originals").rglob("*") if f.is_file()}

    def save():
        home.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, path)

    def back(rel: str):
        target, original, was = dump / rel, home / "originals" / rel, state[rel]
        target.with_name(target.name + ".teknoarcade-addon").unlink(missing_ok=True)  # from a copy cut short
        if target.exists() and (original.exists() or not was["had"]):  # else: never swapped, target is the original
            if was["put"] and _stamp(target) != was["put"]:  # the game wrote to it since: kept, not lost
                kept = home / "written-by-game" / rel
                kept.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, kept)
            else:
                target.unlink()
        if original.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(original, target)
        del state[rel]
        save()

    if _is_link(dump):
        return [f"{rel}: this is your own folder, which TeknoArcade never changes" for rel in wanted]
    problems = []
    source = next(((Path(head[len(_MIRROR):])) for m in dump.glob("*.windowsloader")
                   if (head := m.read_text(encoding="utf-8", errors="replace").partition("\n")[0]).startswith(_MIRROR)), None)
    for rel, was in list(state.items()):
        new = wanted.get(rel)
        done = (home / "originals" / rel).exists() or not was["had"]
        if new is None or not done or not (dump / rel).exists() or was.get("from") != [str(new), *_stamp(new)]:
            back(rel)
    for rel, new in wanted.items():
        if rel in state:
            continue
        target = dump / rel
        if any(_is_link(p) for p in target.parents if dump in p.parents and p.exists()) or target.is_dir() \
                or rel.split("/")[0].lower() == STATE or target.suffix.lower() == ".windowsloader":
            problems.append(f"{rel}: can't be replaced")
            continue
        theirs = source / rel if source else None
        if theirs and theirs.is_file() and target.is_file() and _copied(theirs) and target.read_bytes() != theirs.read_bytes():
            problems.append(f"{rel}: the game keeps its own data in it, so it stays")
            continue
        state[rel] = {"had": target.exists(), "put": _stamp(new), "from": [str(new), *_stamp(new)]}
        save()
        if target.exists():
            original = home / "originals" / rel
            original.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, original)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".teknoarcade-addon")
        shutil.copy2(new, tmp)  # a copy: the game may write to it
        os.replace(tmp, target)
    if not state:
        path.unlink(missing_ok=True)
    return problems


# --- making one ----------------------------------------------------------------------------------------
def create(profile: dict) -> Path:
    """A new addon's folder for this game, its addon.yaml filled in."""
    from .scanner import _slug
    base, n = f"my-{_slug(profile['name'])}-addon", 1
    while (dest := folder() / (base if n == 1 else f"{base}-{n}")).exists():
        n += 1
    dest.mkdir()
    head = {"name": f"My {profile['name']} Patch", "author": "", "version": "1.0", "category": "Gameplay",
            "description": "What it changes", "system": profile["system"],
            "game": Path(profile["rom"]).stem if profile.get("rom") else profile["name"]}
    if crc := checksum(profile):
        head["game_checksum"] = crc
    emu = _emulator(profile)
    hints = {"retroarch": ["patch: my-patch.ips      # .ips, .bps or .ups", "cheat: my-cheats.cht", "frame: my-frame.png"],
             "windowsarcadeloader": ["files: files             # a folder laid out as the game's, with only the files you changed",
                                     'memory: [{at: 0x1a2b0, was: "0A", to: "14"}]  # in the game\'s exe while it runs'],
             "mame": ["dips: {Difficulty: Hard}  # the game's operator settings"]}.get(emu, [])
    if emu == "windowsarcadeloader":
        (dest / "files").mkdir()
    (dest / "addon.yaml").write_text(
        yaml.safe_dump(head, sort_keys=False, allow_unicode=True) +
        "\n# What it changes: put your file in this folder, then take the # away from its line.\n" +
        "".join(f"# {h}\n" for h in [*hints, "buttons: {b1: b4, b2: b5}  # button 1 acts as the game's button 4...",
                                       "guide: {controls: {stick: Move, b1: Jump}, tips: [[Jump twice, Fly]]}  # for How To Play"]) +
        "\n# Several changes, each with its own switch: put them under options instead.\n"
        "# options:\n#   first: {name: First Change, cheat: first.cht}\n#   second: {name: Second Change, cheat: second.cht}\n",
        encoding="utf-8")
    return dest
