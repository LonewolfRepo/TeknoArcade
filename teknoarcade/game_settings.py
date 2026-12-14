"""Per-game settings: what each game's emulator or loader can change, as a list the settings screen
shows, stored in the game's profile (<data>/profiles/<system>-<slug>.yaml).

windowsarcadeloader games: the common options (free play, volume, screen, crosshair, cabinet link,
split screen) plus the game's own options its profile declares (cards, force feedback modes...),
kept under the profile's `wal:` and laid over the loader's profile at launch.
"""
from __future__ import annotations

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
            node = node.setdefault(part, {})
        if value == self.default:
            node.pop(last, None)  # back to the game's own default: nothing kept
        else:
            node[last] = value

    def show(self, value) -> str:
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
            n = float(value or self.min) + step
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
    Option("wal.env.WAL_CROSSHAIR", "Crosshair", default="0", description="A dot where the gun or stick points"),
    Option("wal.input.guns_enabled", "Light guns", default=False, description="A light gun, or the mouse, aims"),
    Option("wal.env.WAL_CABINET", "Cabinet number", "choice", "auto", ["auto", *map(str, range(1, 9))],
           description="Linked cabinets (LAN): auto numbers them in start order"),
    Option("wal.env.WAL_LINK_MASTER", "Main cabinet's address", "text", "",
           description="LAN: empty finds it by itself, or type its IP address"),
]
_SPLIT = Option("wal.env.WAL_SPLITSCREEN", "Split screen", "choice", "off", ["off", "vertical", "horizontal", "monitors"],
                description="Two players, each with their own picture")


def wal_profile(gameid: str, wal_dir: Path) -> dict:
    """The loader's own profile of a game (systemprofiles/<system>/<gameid>.yaml), {} if none."""
    for path in sorted((wal_dir / "systemprofiles").glob(f"*/{gameid}.yaml")):
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {}


def wal_options(sysprofile: dict) -> list[Option]:
    env = sysprofile.get("env") or {}
    opts = [Option(c.path, c.label, c.kind, str(env[c.path[8:]]) if c.path[8:] in env else c.default, c.choices,
                   c.min, c.max, c.description)
            for c in WAL_COMMON + ([_SPLIT] if sysprofile.get("splitscreen") else [])]
    seen = {o.path for o in opts}
    for group in sysprofile.get("options") or []:
        for o in group.get("options") or []:
            path = f"wal.env.{o['key']}"
            default = str(env.get(o["key"], ""))
            if path in seen:  # the game's own label and default for a common one
                opts = [Option(path, o.get("label", c.label), c.kind, default or c.default, c.choices, c.min, c.max,
                               (o.get("description") or c.description).strip()) if c.path == path else c for c in opts]
                continue
            seen.add(path)
            kind = o.get("kind", "text")
            if kind == "number" and ("min" not in o or "max" not in o):
                kind = "text"
            opts.append(Option(path, o.get("label", o["key"]), kind, default, [str(c) for c in o.get("choices") or []],
                               o.get("min", 0), o.get("max", 100), (o.get("description") or "").strip()))
    return opts


def options_for(profile: dict) -> list[Option]:
    system = load_data("systems.yaml").get(profile["system"], {})
    emu_id = profile.get("emulator", system.get("emulator"))
    if emu_id == "windowsarcadeloader":
        try:
            wal_dir = find_exe(emu_id, load_data("emulators.yaml")[emu_id], host_os()).parent
        except LaunchError:
            wal_dir = Path()
        return wal_options(wal_profile(Path(profile.get("rom", "")).stem, wal_dir))
    return []


def games(roms: Path, profiles_dir: Path | None = None) -> list[tuple[str, Path, dict]]:
    """(name, profile file, profile) for every game in the ROM folder and every saved profile."""
    profiles_dir = profiles_dir or data_home() / "profiles"
    out, seen = [], set()
    for path in sorted(profiles_dir.glob("*.yaml")):
        try:
            out.append((load_profile(path)["name"], path, load_profile(path)))
            seen.add(path)
        except (LaunchError, OSError, ValueError):
            continue
    systems = load_data("systems.yaml")
    for sid, system in systems.items():
        exts = {e.lower() for e in system.get("extensions") or []}
        folder = roms / sid
        if not exts or not folder.is_dir():
            continue
        for f in sorted(folder.rglob("*")):
            if f.suffix.lower() in exts:
                path = profiles_dir / f"{sid}-{scanner._slug(f.stem)}.yaml"
                if path not in seen:
                    seen.add(path)
                    name = f.parent.name if f.suffix.lower() == ".windowsloader" else f.stem
                    out.append((name, path, {"id": path.stem, "name": name, "system": sid, "rom": str(f)}))
    return sorted(out, key=lambda g: g[0].lower())


def save(path: Path, profile: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(profile, sort_keys=False, allow_unicode=True), encoding="utf-8")
