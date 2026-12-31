"""Turn a game profile into a ready-to-run emulator command."""
from __future__ import annotations

import configparser
import copy
import functools
import hashlib
import os
import shutil
import subprocess
import sys
from io import StringIO
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

import yaml

from . import controls, display, feedback, players, wheels

class LaunchError(Exception):
    pass


@dataclass
class Launch:
    cmd: list[str]
    cwd: str | None
    env: dict[str, str]
    files: dict[str, str | bytes] = field(default_factory=dict)  # path -> full new content (bytes: written as is)
    warnings: list[str] = field(default_factory=list)
    dirs: list[str] = field(default_factory=list)  # made before the start
    swap: tuple | None = None  # (a PC arcade game's folder, {path in it: an addon's file}): see addons.swap
    memory: tuple | None = None  # (a PC arcade game's folder, [(addon's name, its memory lines)]): see memory.py


def host_os() -> str:
    return "windows" if sys.platform.startswith("win") else "linux"


def ps_quote(value) -> str:
    """A PowerShell single-quoted string: an apostrophe in a path (C:\\Users\\O'Brien) can't end it."""
    return "'" + str(value).replace("'", "''") + "'"


def data_home() -> Path:
    if os.environ.get("TEKNOARCADE_HOME"):
        return Path(os.environ["TEKNOARCADE_HOME"])
    if host_os() == "windows":
        return Path(os.environ.get("APPDATA", Path.home())) / "TeknoArcade"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "teknoarcade"


def user_settings() -> dict:
    path = data_home() / "settings.yaml"
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


@functools.lru_cache(maxsize=None)
def _data(name: str) -> dict:
    return yaml.safe_load(resources.files("teknoarcade").joinpath("data", name).read_text(encoding="utf-8"))


def load_data(name: str) -> dict:
    """A data file (read once per run; a copy, so a caller's change stays its own)."""
    return copy.deepcopy(_data(name))


def load_profile(path: str | Path) -> dict:
    profile = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    for key in ("name", "system"):
        if key not in profile:
            raise LaunchError(f"{path}: profile is missing '{key}'")
    profile.setdefault("id", Path(path).stem)
    return profile


def find_exe(emu_id: str, emu: dict, os_name: str) -> Path:
    exe = emu.get("exe", {}).get("windows" if emu.get("windows_only") else os_name)
    if not exe:
        raise LaunchError(f"{emu_id} does not run on {os_name}")
    names = exe if isinstance(exe, list) else [exe]  # a list: the first name found wins
    local = data_home() / "emulators" / emu_id / names[0]
    # An emulator the user already has elsewhere, named in <data>/settings.yaml under emulator_dirs.
    own = user_settings().get("emulator_dirs", {}).get(emu_id)
    for name in names:
        for candidate in ([Path(own) / name] if own else []) + [local.parent / name]:
            if candidate.exists():
                return candidate
        found = shutil.which(name)
        if found:
            return Path(found)
    exe = names[0]
    if local.parent.is_dir() and any(local.parent.iterdir()):
        # the rest of the install is there: the program alone went missing
        raise LaunchError(f"{emu_id}: {exe} is missing from {local.parent}. Your antivirus may have "
                          f"quarantined it: check its quarantine and restore that one file.")
    where = emu.get("homepage") or "its official source"
    raise LaunchError(f"{emu_id} is not installed: put {exe} in {local.parent} (get it from {where})")


def _pe_32bit(path: Path) -> bool:
    """True for a 32-bit (x86) Windows exe: the machine field of its PE header."""
    try:
        with path.open("rb") as f:
            if f.read(2) != b"MZ":
                return False
            f.seek(0x3C)
            f.seek(int.from_bytes(f.read(4), "little"))
            return f.read(6) == b"PE\0\0\x4c\x01"
    except OSError:
        return False


def _segatools_wheel(profile: dict) -> str | None:
    """The wheel for a segatools game that reads one (Initial D Zero's idzhook): the profile's `wheel:`,
    else the only calibrated wheel (with two or more, the profile must name one)."""
    args = [*profile.get("args", []), *profile.get("extra_args", [])]
    if not any(Path(str(a).replace("\\", "/")).name.lower() == "idzhook.dll" for a in args):
        return None
    wheels_ = list(user_settings().get("wheels") or {})
    return profile.get("wheel") or (wheels_[0] if len(wheels_) == 1 else None)


def _render(value: str, ctx: dict) -> str:
    try:
        return value.format(**ctx)
    except KeyError as e:
        raise LaunchError(f"profile is missing {e} needed by '{value}'") from None


def _merge_ini(path: Path, settings: dict, section: str | None, stale: set[str] = frozenset()) -> str:
    """The ini with settings over it; stale: `section/key`s we wrote before and no longer set, removed."""
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str  # keep key case: emulators read these case-sensitively
    if path.exists():
        cp.read(path, encoding="utf-8")
    for sk in stale:
        sec, _, key = sk.partition("/")
        if cp.has_section(sec):
            cp.remove_option(sec, key)
    for key, value in settings.items():
        if isinstance(value, dict):  # nested = its own section
            cp.setdefault(key, {})
            for k, v in value.items():
                cp[key][k] = str(v)
        else:
            sec = section or "General"
            if not cp.has_section(sec):
                cp.add_section(sec)
            cp[sec][key] = str(value)
    out = StringIO()
    cp.write(out)
    return out.getvalue()


def _merge_kv(path: Path | None, settings: dict, quote: bool, stale: set[str] = frozenset()) -> str:
    lines, seen = [], set()
    if path and path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key = line.split("=", 1)[0].strip()
            if "=" in line and key in stale:
                continue
            if "=" in line and key in settings:
                lines.append(_kv(key, settings[key], quote))
                seen.add(key)
            else:
                lines.append(line)
    lines += [_kv(k, v, quote) for k, v in settings.items() if k not in seen]
    return "\n".join(lines) + "\n"


def _written_keys(sec: str | None, settings: dict) -> set[str]:
    """The keys a merge writes: `section/key` for an ini (sec given), else `key`."""
    if sec is None:
        return set(settings)
    return {f"{k}/{kk}" for k, v in settings.items() if isinstance(v, dict) for kk in v} | \
        {f"{sec}/{k}" for k, v in settings.items() if not isinstance(v, dict)}


def _kv(key, value, quote: bool) -> str:
    return f'{key} = "{value}"' if quote else f"{key} = {value}"


def prepare(profile: dict, os_name: str | None = None, test_menu: bool = False) -> Launch:
    os_name = os_name or host_os()
    systems, emulators = load_data("systems.yaml"), load_data("emulators.yaml")
    system = systems.get(profile["system"])
    if system is None:
        raise LaunchError(f"unknown system '{profile['system']}'")
    emu_id = profile.get("emulator", system["emulator"])
    emu = emulators.get(emu_id)
    if emu is None:
        raise LaunchError(f"unknown emulator '{emu_id}'")
    if os_name not in emu.get("platforms", ["linux", "windows"]):
        raise LaunchError(f"{emu_id} only runs on {', '.join(emu['platforms'])}")

    from . import achievements, addons
    profile, notes = addons.apply(profile)
    addon = profile["addon"]
    exe = find_exe(emu_id, emu, os_name)
    work_dir = data_home() / "run" / profile["id"]
    rom = profile.get("rom", "")
    game_dir = profile.get("game_dir") or (str(Path(rom).parent) if rom else "")
    ctx = {
        "rom": rom, "rom_name": Path(rom).stem, "rom_dir": str(Path(rom).parent) if rom else "",
        "game_dir": game_dir,
        "exe_path": str(Path(game_dir) / profile["exe"]) if profile.get("exe") else "",
        "emu_dir": str(exe.parent), "work_dir": str(work_dir), "data_home": str(data_home()), "config": "",
        "core_path": "",
        **{k: str(v) for k, v in profile.get("vars", {}).items()},
    }
    if emu_id == "retroarch":
        cores = profile.get("core", system.get("core"))
        if not cores:
            raise LaunchError(f"system '{profile['system']}' has no libretro core set")
        cores = [cores] if isinstance(cores, str) else cores
        ext = "dll" if os_name == "windows" else "so"
        paths = [exe.parent / "cores" / f"{c}_libretro.{ext}" for c in cores]
        # the first core that is installed: RetroArch exits silently when -L names a missing one
        found = next((p for p in paths if p.exists()), None)
        if found is None and profile.get("core") and system.get("core"):
            # the game's own core isn't installed (e.g. chosen with another RetroArch): the system's cores
            own = system["core"] if isinstance(system["core"], list) else [system["core"]]
            found = next((exe.parent / "cores" / f"{c}_libretro.{ext}" for c in own
                          if (exe.parent / "cores" / f"{c}_libretro.{ext}").exists()), None)
            if found is not None:
                ctx["core_note"] = f"no {' or '.join(cores)} core: using {found.name}"
        if found is None:
            raise LaunchError(f"no {' or '.join(cores)} core in {exe.parent / 'cores'}: "
                              "add one in RetroArch's Online Updater > Core Downloader")
        ctx["core_path"] = str(found)

    launch = Launch(cmd=[], cwd=None, env={}, warnings=notes)
    if addon["patches"] and addons.no_patch(ctx["core_path"], profile["system"]):
        launch.warnings.append(f"{Path(ctx['core_path']).name} can't use game patches: starting the original game")
        addon["patches"] = []
    if ctx.get("core_note"):
        launch.warnings.append(ctx.pop("core_note"))
    if not emu.get("verified", False):
        launch.warnings.append(f"{emu_id}: launch arguments are not verified yet; check them if the game fails to start")

    conf = emu.get("config")
    if conf:  # before the defaults: one may name {config}
        ctx["config"] = str(Path(_render(conf["file"], ctx)))  # native separators, as before
    panel = controls.resolve(emu_id, profile, user_settings())
    # later wins: emulator defaults, pad mapping, the user's per-emulator settings, the game's own
    shown = display.resolve(user_settings())  # Settings > Display and Sound, for every game
    settings = {**{k: _render(str(v), ctx) for k, v in emu.get("defaults", {}).items()},
                **(controls.retroarch(panel) if panel and emu_id == "retroarch" else {}),
                **(controls.supermodel(panel) if panel and emu_id == "supermodel" else {}),
                **(_crt(exe.parent) if emu_id == "retroarch" and (profile.get("retroarch") or {}).get("crt") else {}),
                **(_bezel(launch, profile, work_dir) if emu_id == "retroarch" and ((profile.get("retroarch") or {}).get("bezel") or addon.get("frame")) else {}),
                **({"apply_cheats_after_load": "true", "cheat_database_path": str(data_home() / "cheats")}
                   if emu_id == "retroarch" and (profile.get("retroarch") or {}).get("cheats") else {}),
                **({**display.retroarch(shown, _crt(exe.parent)), **achievements.retroarch()} if emu_id == "retroarch" else {}),
                **(display.supermodel(shown) if emu_id == "supermodel" else {}),
                **((wheels.supermodel(user_settings().get("wheels"))
                    or (controls.supermodel_driving(panel, b"sdlgamepad" in exe.read_bytes()) if panel else {}))
                   if emu_id == "supermodel" else {}),
                **(controls.segatools(panel, _segatools_wheel(profile)) if panel and emu_id == "segatools" else {}),
                **user_settings().get("emulator_settings", {}).get(emu_id, {}),
                **profile.get("settings", {})}
    if emu_id == "retroarch":
        own = players.saves(data_home())
        if own or addon["patches"]:  # a changed game can't damage the original's saves
            settings.update({k: str(Path(own or data_home(), d, *(("addons", addon["saves"]) if addon["patches"] else ())))
                             for k, d in (("savefile_directory", "saves"), ("savestate_directory", "states"))})
        # RetroArch ignores a save folder that doesn't exist and saves elsewhere
        launch.dirs += [settings[k] for k in ("savefile_directory", "savestate_directory") if settings.get(k)]
        if addon["cheats"] and (made := addons.cheat_file(addon["cheats"], bool((profile.get("retroarch") or {}).get("cheats")),
                                                          ctx["core_path"], rom)):
            launch.files[str(work_dir / "cheats" / made[0])] = made[1]
            settings.update({"apply_cheats_after_load": "true", "cheat_database_path": str(work_dir / "cheats")})
    if conf:
        path = Path(ctx["config"])
        fmt = conf["format"]
        # the keys we wrote last time: one no longer set (another game's, or removed) goes, the
        # user's own keys stay
        sec = (conf.get("section") or "General") if fmt == "ini" else None
        record = data_home() / "written" / (hashlib.sha1(str(path).lower().encode()).hexdigest()[:16] + ".yaml")
        before = set(yaml.safe_load(record.read_text(encoding="utf-8")) or []) if record.exists() else set()
        now = _written_keys(sec, settings)
        if fmt == "ini":
            launch.files[str(path)] = _merge_ini(path, settings, sec, before - now)
        elif fmt in ("kv", "retroarch"):
            # retroarch's append file is ours alone, so it is rebuilt, never merged
            launch.files[str(path)] = _merge_kv(path if fmt == "kv" else None, settings, fmt == "retroarch", before - now)
        else:
            raise LaunchError(f"{emu_id}: unknown config format '{fmt}'")
        launch.files[str(record)] = yaml.safe_dump(sorted(now))
    elif profile.get("settings"):
        launch.warnings.append(f"{emu_id}: has no config file, so profile settings are ignored")

    args = profile.get("args", emu.get("args", []))
    if emu_id == "segatools" and not args:
        raise LaunchError("segatools: this game's profile needs its args (the hook DLL and the game exe, "
                          "e.g. -d -k idzhook.dll amdaemon.exe)")
    cmd = [str(exe)] + [_render(a, ctx) for a in args] + [_render(a, ctx) for a in profile.get("extra_args", [])]
    if patches := addon["patches"]:
        first = patches[0]
        if len(patches) > 1:  # RetroArch goes on with x.ips1 to x.ips9 beside x.ips
            if len(patches) > 10:
                raise LaunchError("RetroArch can use 10 patches at a time: switch some of this addon's off")
            texts = [p.read_bytes() for p in patches]
            # a folder of their own for each set, so none is left there from another choice
            first = work_dir / "patches" / hashlib.sha1(b"".join(hashlib.sha1(t).digest() for t in texts)).hexdigest()[:16] / "addon.ips"
            launch.files.update({f"{first}{n or ''}": t for n, t in enumerate(texts)})
        cmd[1:1] = [addons.PATCHES[first.suffix.lower()], str(first)]
    if emu_id == "openparrot" and _pe_32bit(Path(ctx["exe_path"])):  # 32-bit game: OpenParrot's x86 loader and DLL
        x86 = [exe.parent / "OpenParrotLoader.exe", exe.parent / "OpenParrot.dll"]
        missing = [p.name for p in x86 if not p.exists()]
        if missing:
            raise LaunchError(f"openparrot: this is a 32-bit game and {' and '.join(missing)} is missing from "
                              f"{exe.parent}: put the x86 files beside the 64-bit ones, or check your antivirus' "
                              "quarantine and restore them")
        cmd = [str(x86[0])] + [str(x86[1]) if Path(a).name.lower() == "openparrot64.dll" else a for a in cmd[1:]]
    if panel and panel["pads"]:
        launch.env["SDL_GAMECONTROLLERCONFIG"] = controls.sdl_mappings(panel["pads"])
    fb = feedback.resolve(profile, user_settings())
    if emu_id == "windowsarcadeloader":
        wal_layer = feedback.wal(fb)
        wal_layer.setdefault("env", {}).update(display.wal_env(shown))
        rom = Path(profile.get("rom", ""))
        marker = next(rom.parent.glob("*.windowsloader"), None) if rom.name else None
        if marker:
            launch.swap = (marker.parent, addon["files"])
            if addon["memory"]:
                launch.memory = (marker.parent, addon["memory"])
            from . import first_run
            launch.files.update(first_run.files(marker.parent, marker.stem))  # e.g. a cabinet's wheel calibration
        if panel:
            from .game_settings import wal_system_profile
            game_input = (wal_system_profile(marker.stem, exe.parent).get("input") or {}) if marker else {}
            wal_layer["input"].update(controls.wal(panel, game_input.get("keyboard"), game_input.get("gamepad"))["input"])
        if panel:
            wal_layer["input"]["pad_layout"] = False  # our table is by panel position already: WAL must not move it
        _deep_merge(wal_layer, user_settings().get("wal") or {})  # every game's (devices per player...)
        _deep_merge(wal_layer, profile.get("wal") or {})  # the game's own settings (game_settings.py)
        wheel_file = wheels.file(exe.parent, user_settings().get("wheels"))  # Settings > Controllers > Wheel
        if wheel_file:
            launch.files[str(wheel_file[0])] = wheel_file[1]
        layer = work_dir / "teknoarcade.yaml"
        launch.files[str(layer)] = yaml.safe_dump(wal_layer, sort_keys=False)
        cmd += ["--profile", str(layer)]
        if test_menu:  # the cabinet's test switch held while the game boots
            script = work_dir / "test-menu.txt"
            launch.files[str(script)] = "1.0 p1 test\n5.0 p1 -\n"
            cmd += ["--input-script", str(script)]
    elif emu_id == "mame":
        cmd += feedback.mame_args(fb) + display.mame_args(shown)
        if fb["outputs"]["enabled"] and int(fb["outputs"]["port"]) != 8000:
            launch.warnings.append("MAME always sends outputs on port 8000; your outputs port setting is only used by "
                                   "windowsarcadeloader")
    elif emu_id == "supermodel":
        cmd += feedback.supermodel_args(fb)
    if emu_id == "mame":
        # our own per-game cfg folder: another frontend's remaps stay out; DIP switches go in it
        cfg = work_dir / "cfg"
        cmd += ["-cfg_directory", str(cfg)]
        if (profile.get("mame") or {}).get("cheats"):
            cmd += ["-cheat"]
        dips = (profile.get("mame") or {}).get("dips") or {}
        path = cfg / f"{ctx['rom_name']}.cfg"
        if dips or path.exists():  # all set back to default: the old entries still come out
            from .game_settings import mame_cfg
            launch.files[str(path)] = mame_cfg(path, ctx["rom_name"], dips)
    if panel and emu_id == "flycast" and profile["system"] in ("naomi", "naomi2", "atomiswave"):
        if os_name == "windows":
            conf_dir = exe.parent  # portable: an emu.cfg beside it makes Flycast keep its config there
            if not (conf_dir / "emu.cfg").exists():
                launch.files[str(conf_dir / "emu.cfg")] = ""
        else:  # Linux: $XDG_CONFIG_HOME/flycast; ours, so the user's own Flycast setup stays apart
            launch.env["XDG_CONFIG_HOME"] = str(data_home() / "config")
            conf_dir = data_home() / "config" / "flycast"
        for name, text in controls.flycast(panel).items():
            launch.files[str(conf_dir / "mappings" / name)] = text
    if panel and emu_id == "spice2x":  # our own config file: the user's %APPDATA%\spicetools.xml stays theirs
        cfg = work_dir / "spicetools.xml"
        launch.files[str(cfg)] = controls.spice2x(panel, cfg.read_text(encoding="utf-8") if cfg.exists() else None,
                                                  (profile.get("spice2x") or {}).get("game"))
        cmd += ["-cfgpath", str(cfg)]
    if panel and emu_id == "mame":
        ctrlr = work_dir / "ctrlr"
        launch.files[str(ctrlr / "teknoarcade.cfg")] = controls.mame_ctrlr(panel, os_name == "windows")
        cmd += ["-ctrlrpath", str(ctrlr), "-ctrlr", "teknoarcade"]
    if emu.get("cwd"):
        launch.cwd = _render(emu["cwd"], ctx)
    if emu_id == "windowsarcadeloader" and os_name == "windows":
        launch.env.update(curl_env())

    if emu.get("windows_only") and os_name != "windows":
        wine = os.environ.get("TEKNOARCADE_WINE") or shutil.which("wine") or "wine"
        cmd = [wine] + cmd
        launch.env["WINEPREFIX"] = str(data_home() / "wine" / profile["id"])
    launch.cmd = cmd
    return launch


def default_bezel(path: Path, w: int = 1920, h: int = 1080) -> Path:
    """Our own plain bezel (a dark frame around a 4:3 window), drawn once; no artwork to license."""
    import struct
    import zlib
    if path.exists():
        return path
    side = (w - h * 4 // 3) // 2
    rows = bytearray()
    for y in range(h):
        shade = 18 + 22 * y // h
        dark, edge = bytes((shade, shade, shade + 6, 255)), bytes((70, 70, 80, 255))
        rows += b"\0" + dark * (side - 3) + edge * 3 + bytes(4) * (w - 2 * side) + edge * 3 + dark * (side - 3)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return path


def _bezel(launch: "Launch", profile: dict, work_dir: Path) -> dict:
    """A RetroArch overlay: the user's bezels/<system>/<game>.png or <system>.png, else ours."""
    folder = data_home() / "bezels"
    stem = Path(profile.get("rom", "")).stem
    image = profile["addon"].get("frame") or next((p for p in (folder / profile["system"] / f"{stem}.png", folder / f"{profile['system']}.png")
                  if p.exists()), None) or default_bezel(folder / "_default.png")
    cfg = work_dir / "bezel.cfg"
    launch.files[str(cfg)] = (f'overlays = 1\noverlay0_overlay = "{image.as_posix()}"\n'
                              'overlay0_full_screen = true\noverlay0_descs = 0\n')
    return {"input_overlay_enable": "true", "input_overlay": str(cfg), "input_overlay_opacity": "1.000000",
            "input_overlay_hide_in_menu": "true"}


def _crt(ra_dir: Path) -> dict:
    """A CRT shader from the RetroArch install's own shaders (slang for Vulkan/D3D, else GLSL)."""
    for preset in ("shaders_slang/crt/crt-easymode.slangp", "shaders_glsl/crt/crt-easymode.glslp"):
        if (ra_dir / "shaders" / preset).exists():
            return {"video_shader_enable": "true", "video_shader": str(ra_dir / "shaders" / preset)}
    return {}


def _deep_merge(base: dict, over: dict) -> dict:
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def write_files(launch: Launch) -> None:
    for path, content in launch.files.items():
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        backup = p.with_name(p.name + ".orig")
        if p.exists() and not backup.exists():
            shutil.copy2(p, backup)  # keep the user's original config once, before we first change it
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")


def curl_env() -> dict[str, str]:
    """windowsarcadeloader downloads its runtimes with Windows' curl, which refuses every download when the
    certificate revocation servers can't be reached (some networks block them). For its runs only, check
    revocation when it can and go on when it can't."""
    home = data_home() / "curl"
    home.mkdir(parents=True, exist_ok=True)
    (home / "_curlrc").write_text("ssl-revoke-best-effort\n")
    return {"CURL_HOME": str(home)}


def log_path() -> Path:
    return data_home() / "logs" / "last-launch.log"


def run(launch: Launch, log: Path | None = None) -> int:
    """Start it; its output goes to <data>/logs/last-launch.log (the troubleshooting screen's), or to `log`."""
    for d in launch.dirs:
        Path(d).mkdir(parents=True, exist_ok=True)
    if launch.swap:
        from . import addons
        launch.warnings += [f"addon file {p}" for p in addons.swap(*launch.swap)]
    write_files(launch)
    if "WINEPREFIX" in launch.env:
        Path(launch.env["WINEPREFIX"]).mkdir(parents=True, exist_ok=True)
    log = log or log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w", encoding="utf-8", errors="replace") as out:
        out.write(f"cmd: {subprocess.list2cmdline(launch.cmd)}\ncwd: {launch.cwd or '.'}\n")
        out.writelines(f"warning: {w}\n" for w in launch.warnings)
        out.flush()
        how = {"cwd": launch.cwd or None, "env": {**os.environ, **launch.env}, "stdout": out, "stderr": subprocess.STDOUT}
        if launch.memory:
            from . import memory
            with subprocess.Popen(launch.cmd, **how) as game:
                for note in memory.watch(game, *launch.memory):
                    out.write(note + "\n")
                    out.flush()
                code = game.wait()
        else:
            code = subprocess.call(launch.cmd, **how)
        out.write(f"exit code: {code}\n")
    return code
