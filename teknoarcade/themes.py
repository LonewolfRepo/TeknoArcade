"""Menu themes: addons with a `theme` part (addons.py), the colors of the menu's own screens and a picture behind them.

Which one each player uses is in the menu's data folder, players/themes.json: {player id, or "" for everyone without
one: {"id", "name", the colors, "picture": its file}}. The menu reads its colors there (GamePages::applyTheme)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import addons

COLORS = ("background", "surface", "accent", "accent_end")
MAX_PICTURE = 20 << 20


def _light(color: str) -> float:
    """WCAG's relative luminance, 0 black to 1 white."""
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in parts)
    return .2126 * r + .7152 * g + .0722 * b


def color_problem(theme: dict) -> str:
    for k in COLORS:
        c = theme.get(k)
        if not isinstance(c, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            return f'Its theme needs {", ".join(COLORS)}, each a color such as "#1d3a5c".'
        if 1.05 / (_light(c) + .05) < (3 if k.startswith("accent") else 4.5):  # WCAG AA: small text, and the buttons' large bold one
            return f"Its {k} is too light: the menu's white text can't be read on it."
    return ""


def problem(a: addons.Addon) -> str:
    theme = a.data["theme"]
    if not isinstance(theme, dict):
        return "Its theme must be a list of colors."
    if a.games or a.systems or a.option or a.parts != ["theme"]:
        return "A theme is for the menu, so its addon can't be for a game or change anything else."
    if why := color_problem(theme):
        return why
    if theme.get("picture"):
        p = (a.folder / str(theme["picture"])).resolve()
        if a.folder.resolve() not in p.parents or not p.is_file():
            return "Its picture isn't in its folder."
        with p.open("rb") as f:
            if not f.read(8).startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) or p.stat().st_size > MAX_PICTURE:
                return "Its picture must be a PNG or JPEG of 20 MB or less."
    return ""


def find() -> list[addons.Addon]:
    return sorted((a for a in addons.find() if a.data.get("theme") and not a.problem), key=lambda a: a.name.lower())


def _chosen(menu: Path) -> dict:
    try:
        data = json.loads((menu / "players" / "themes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def name(menu: Path, player: str) -> str:
    return str((_chosen(menu).get(player) or {}).get("name") or "")


def choose(menu: Path, player: str, a: addons.Addon | None) -> None:
    data = _chosen(menu)
    if a is None:
        if data.pop(player, None) is None:
            return
    else:
        theme = a.data["theme"]
        data[player] = {"id": a.id, "name": a.name, **{k: theme[k] for k in COLORS},
                        **({"picture": (a.folder / str(theme["picture"])).resolve().as_posix()} if theme.get("picture") else {})}
    path = menu / "players" / "themes.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def page(menu: Path, player: str) -> dict:
    from .addons_pages import _about
    from .settings_api import row
    now = (_chosen(menu).get(player) or {}).get("id")
    first = ("The Menu's", "The theme in Settings, Display, Menu Theme") if player else ("TeknoArcade", "The colors the menu comes with")
    return {"title": "Theme" if player else "Menu Theme", "rows": [
        row("use:", "action", *first, icon="palette", value="" if now else "Now"),
        *[row(f"use:{a.id}", "action", a.name, _about(a), icon="palette", value="Now" if a.id == now else "", theme=a.data["theme"]) for a in find()],
        row("h-more", "header", "Add More"),
        row("addons/store/themes", "page", "Addon Store", "Themes other people made, from the stores you added")]}


def do(menu: Path, player: str, rid: str) -> dict:
    choose(menu, player, next(a for a in find() if a.id == rid[4:]) if rid != "use:" else None)
    return {}
