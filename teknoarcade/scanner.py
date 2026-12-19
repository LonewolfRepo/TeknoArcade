"""Find games in a Batocera-style library: <root>/<system id>/... files."""
from __future__ import annotations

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
        for f in sorted(folder.rglob("*")):
            if f.is_file() and f.suffix.lower() in exts:
                found.append({"id": f"{system_id}-{_slug(f.stem)}", "name": f.stem,
                              "system": system_id, "rom": str(f.resolve())})
    return found


def profile_for_file(path: str | Path, system: str | None, profiles_dir: str | Path) -> dict:
    """A game file launched directly (from ES-DE): its saved profile if scanned, else a fresh one."""
    path = Path(path).resolve()
    system = system or path.parent.name
    if system not in load_data("systems.yaml"):
        raise LaunchError(f"unknown system {system!r}: pass --system")
    saved = Path(profiles_dir) / f"{system}-{_slug(path.stem)}.yaml"
    if saved.exists():
        return load_profile(saved)
    name = path.parent.name if path.suffix.lower() == ".windowsloader" else path.stem  # a dump: its folder's name
    return {"id": f"{system}-{_slug(path.stem)}", "name": name, "system": system, "rom": str(path)}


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
