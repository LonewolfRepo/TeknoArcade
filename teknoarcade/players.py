"""Players: who plays, with their own favorites, play time and (if they like) saves.

The menu keeps them in its own data folder: players/players.json {"current", "ask", "players": [{"id", "name",
"picture", "own_saves"}]}, and players/<id>.json with each game's favorite and play time (Players.cpp there writes
those). These pages change names, pictures and switches. The menu names the player to `launch` in
TEKNOARCADE_PLAYER only while that player has their own saves."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

PICTURES = ["alien", "robot", "ninja", "cat", "dog", "ghost", "rocket", "crown", "penguin", "owl", "turtle", "wizard"]
MAX_NAME = 16
MAX_ABOUT = 60


def saves(data_home: Path) -> Path | None:
    """The folder of the player who keeps their own saves, for this launch."""
    pid = os.environ.get("TEKNOARCADE_PLAYER", "")
    return data_home / "players" / pid if re.fullmatch(r"p\d+", pid) else None


def load(menu: Path) -> dict:
    try:
        data = json.loads((menu / "players" / "players.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"players": []}
    except ValueError as e:
        raise OSError(f"players.json can't be read: {e}") from None
    return data


def _save(menu: Path, data: dict) -> None:
    path = menu / "players" / "players.json"
    new = path.with_suffix(".new")
    new.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    new.replace(path)


def _find(data: dict, pid: str) -> dict:
    return {p["id"]: p for p in data["players"]}[pid]


def page(menu: Path, rest: str) -> dict:
    from . import discord, launcher, themes  # here: launcher imports this file
    from .settings_api import row
    data = load(menu)
    pid, _, sub = rest.partition("/")
    settings = launcher.user_settings()
    everyone = [row("h-all", "header", "Everyone"),
                row("backup", "page", "Save Backup", "Copies your game saves to a folder after each game", icon="save"),
                *([row("discord", "switch", "Show My Game In Discord", "Friends see which game is being played, on the account Discord is "
                       "signed in to on this PC. Discord has to be open", value=bool((settings.get("discord") or {}).get("show")), icon="groups")]
                  if discord.client_id(settings) else [])]
    if not pid:
        rows = [row(f"players/{p['id']}", "page", p["name"], "Name, picture and saves", icon=f"avatar_{p['picture']}")
                for p in data["players"]]
        return {"title": "Players", "rows": (rows or [
            row("none", "info", "No Players Yet", "Choose your name at the top right of Home, then Add Player", icon="person_add")]) + ([] if data["players"] else [
            row("cheevos/", "page", "Achievements", "Goals to win in games, from RetroAchievements.org", icon="star")]) + everyone}
    p = _find(data, pid)
    if sub == "theme":
        return themes.page(menu, pid)
    if sub == "picture":
        return {"title": "Picture", "rows": [
            row(f"use:{x}", "action", x.capitalize(), f"{p['name']}'s picture on Home and in Who's Playing?",
                icon=f"avatar_{x}", value="Now" if x == p["picture"] else "") for x in PICTURES]}
    return {"title": p["name"], "rows": [
        row("name", "text", "Name", f"Up to {MAX_NAME} letters", value=p["name"], icon="badge"),
        row("about", "text", "A Line About You", f"Shown on your profile, up to {MAX_ABOUT} letters", value=p.get("about") or "", icon="edit"),
        row(f"players/{pid}/picture", "page", "Picture", "The picture on Home and in Who's Playing?",
            value=p["picture"].capitalize(), icon=f"avatar_{p['picture']}"),
        row(f"players/{pid}/theme", "page", "Theme", "The menu's colors while this player plays",
            value=themes.name(menu, pid) or "The Menu's", icon="palette"),
        row("h-start", "header", "When TeknoArcade Starts"),
        row("ask", "switch", "Ask Who's Playing", "Off: TeknoArcade starts with whoever played last. For every player.",
            value=data.get("ask", True), icon="help"),
        row("h-player", "header", "This Player"),
        row("own_saves", "switch", "Own Saves For This Player",
            "RetroArch games keep this player's saves apart, starting with none. Off: everyone shares a game's saves, "
            "as other emulators and PC Arcade games always do.", value=bool(p.get("own_saves")), icon="save"),
        row(f"cheevos/{pid}", "page", "Achievements", "Goals to win in games, from RetroAchievements.org", icon="star"),
        row("remove", "action", "Remove Player", "They leave the menu. Their saves stay on your disk.",
            confirm=f"Remove {p['name']}?", icon="delete")]}


def apply(menu: Path, rest: str, changes: dict) -> None:
    if "discord" in changes:
        from . import controls, launcher
        settings = launcher.user_settings()
        settings.setdefault("discord", {})["show"] = bool(changes.pop("discord"))
        controls.save_yaml(controls.settings_path(), settings)
    if not changes:
        return
    data = load(menu)
    p = _find(data, rest.partition("/")[0])
    for rid, value in changes.items():
        if rid == "ask":
            data["ask"] = bool(value)
        elif rid == "own_saves":
            p["own_saves"] = bool(value)
        elif rid == "name" and str(value).strip():
            p["name"] = str(value).strip()[:MAX_NAME]
        elif rid == "about":
            p["about"] = str(value).strip()[:MAX_ABOUT]
    _save(menu, data)


def do(menu: Path, rest: str, rid: str) -> dict:
    from . import themes
    data = load(menu)
    pid = rest.partition("/")[0]
    p = _find(data, pid)
    if rest.endswith("/theme"):
        return themes.do(menu, pid, rid)
    if rid == "remove":
        themes.choose(menu, pid, None)
        data["players"].remove(p)
        back = f"players/{pid}"
    elif rid.startswith("use:") and rid[4:] in PICTURES:
        p["picture"] = rid[4:]
        back = f"players/{pid}/picture"
    else:
        raise KeyError(rid)
    _save(menu, data)
    return {"message": [], "back": back}
