"""Find games in a Batocera-style library: <root>/<system id>/... files."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml

from .launcher import LaunchError, load_data, load_profile


def scan(root: str | Path) -> list[dict]:
    root = Path(root)
    systems = load_data("systems.yaml")
    found = []
    for system_id, system in systems.items():
        folder = root / system_id
        exts = {e.lower() for e in system.get("extensions", [])}
        if not exts or not folder.is_dir():
            continue
        files = sorted(f for f in folder.rglob("*") if f.suffix.lower() in exts and f.is_file())
        discs = m3u_discs(files)
        for f in files:
            if f.resolve() in discs:
                continue  # one disc of a multi-disc game: its .m3u is the entry
            rom = f.resolve()
            gid = f"{system_id}-{_slug(f.stem)}"
            if any(g["id"] == gid for g in found):  # "Street Fighter II" and "Street-Fighter II"
                gid = _unique(gid, rom)
            found.append({"id": gid, "name": f.stem, "system": system_id, "rom": str(rom)})
    return found


def m3u_discs(files: list[Path]) -> set[Path]:
    """The disc files that the .m3u playlists among files list."""
    discs = set()
    for m in (f for f in files if f.suffix.lower() == ".m3u"):
        try:
            lines = m.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        discs |= {(m.parent / ln.strip()).resolve() for ln in lines if ln.strip() and not ln.startswith("#")}
    return discs


def _unique(gid: str, rom: Path) -> str:
    return f"{gid}-{hashlib.sha1(str(rom).lower().encode()).hexdigest()[:6]}"


def _system_of(path: Path, systems: dict) -> str | None:
    """The library folder a game file is in, however deep (roms/nes/sub/game.nes: nes)."""
    return next((p.name for p in path.parents if p.name in systems), None)


def profile_for_file(path: str | Path, system: str | None, profiles_dir: str | Path) -> dict:
    """A game file launched directly (from ES-DE): its saved profile if scanned, else a fresh one."""
    path = Path(path).resolve()
    systems = load_data("systems.yaml")
    system = system or _system_of(path, systems)
    if system not in systems:
        raise LaunchError(f"unknown system {system!r}: pass --system")
    gid = f"{system}-{_slug(path.stem)}"
    for candidate in (gid, _unique(gid, path)):
        saved = Path(profiles_dir) / f"{candidate}.yaml"
        if saved.exists():
            profile = load_profile(saved)
            rom = profile.get("rom")
            if not rom or Path(rom).resolve() == path:
                return profile
            gid = _unique(gid, path)  # another game's file with the same name: its own id and run folder
    name = path.parent.name if path.suffix.lower() == ".windowsloader" else path.stem  # a dump: its folder's name
    return {"id": gid, "name": name, "system": system, "rom": str(path)}


def write_profiles(games: list[dict], profiles_dir: str | Path) -> list[Path]:
    """Write one profile per new game; existing profiles are the user's and are left alone."""
    profiles_dir = Path(profiles_dir)
    profiles_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for game in games:
        path = profiles_dir / f"{game['id']}.yaml"
        if path.exists():
            continue
        body = {k: v for k, v in game.items() if k != "id"}
        path.write_text(yaml.safe_dump(body, sort_keys=False, allow_unicode=True), encoding="utf-8")
        written.append(path)
    return written


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "game"
