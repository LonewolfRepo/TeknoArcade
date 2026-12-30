"""The Addons and Addon Store pages of Settings (settings_api.py's rows; page ids start with addons/).

    addons                  every addon, and the switches of the ones for a system or every game
    addons/game/<game>      one game's addons
    addons/game/<game>/<addon>, addons/options/<addon>   the switches inside one addon
    addons/store            the stores' addons for the games the user has
    addons/store/game/<game>, /item/<key>, /list, /from/<n>"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from . import addon_store, addons, launcher, settings_api, themes
from .addons import Addon, PARTS
from .launcher import LaunchError

_ICONS = {"patch": "tune", "files": "photo_library", "cheat": "bolt", "buttons": "sports_esports", "aim": "sports_esports", "frame": "tv",
          "dips": "settings", "settings": "settings", "memory": "bolt", "guide": "help", "theme": "palette"}


def _games() -> list[tuple[str, Path, dict]]:
    from . import game_settings, library
    return game_settings.games(library.settings()["roms"])


def _game(stem: str) -> tuple[str, Path, dict]:
    return next((g for g in _games() if g[1].stem == stem), None) or _missing(stem)


def _missing(what: str):
    raise KeyError(what)


def _systems(a: Addon) -> str:
    known = launcher.load_data("systems.yaml")
    return ", ".join(known.get(s, {}).get("name", s) for s in a.systems)


def _about(a: Addon, *more: str) -> str:
    """The text beside an addon: who made it, what it does, and what to know."""
    d = a.data
    by = " ".join(filter(None, [f"By {d['author']}." if d.get("author") else "", f"Version {d['version']}." if d.get("version") else ""]))
    kinds = ", ".join(PARTS[p] for p in PARTS if any(p in x.parts for x in [a, *a.options]))
    return "\n".join(filter(None, [by, kinds, str(d.get("description") or ""), *more]))


def _icon(a: Addon) -> str:
    parts = a.parts or [p for o in a.options for p in o.parts]
    return _ICONS[parts[0]] if parts else "download"


def _options_row(pid: str, a: Addon, on: bool, profile: dict | None, settings: dict, *more: str) -> dict:
    """An addon with options: a page of switches instead of one switch."""
    names = [x.name for x in addons.chosen(a, profile, settings) if x.option]
    return settings_api.row(pid, "page", a.name, _about(a, *more, "On now: " + (", ".join(names) or "nothing") + "." if on else ""),
                            icon=_icon(a), value=f"{len(names)} Of {len(a.options)} On" if on else "Off")


def _options_page(a: Addon, on: bool, profile: dict | None, settings: dict) -> dict:
    row = settings_api.row
    now = {x.option for x in addons.chosen(a, profile, settings)}
    rows = [row("use", "switch", "Use This Addon", _about(a, "Off turns all of it off and remembers your choices."), value=on, icon="download"),
            row("h-options", "header", "Choose What It Changes")]
    for o in a.options:
        why = addons.blocked(o, profile) if profile else ""
        note = "Can't be on together with this addon's other game patches." if o.data.get("patch") and not \
            str(o.data["patch"]).lower().endswith(".ips") and sum(1 for x in a.options if x.data.get("patch")) > 1 else ""
        rows.append(row(f"x:{o.option}", "info", o.name, _about(o, why), icon="info", value="Off") if why else
                    row(f"o:{o.option}", "switch", o.name, _about(o, note, "Your game files are never changed. It applies the next "
                        "time the game starts."), icon=_icon(o), value=o.option in now))
    return {"title": a.name, "rows": rows}


def game_row(stem: str, profile: dict) -> dict:
    """The Addons row of a game's own settings page."""
    settings = launcher.user_settings()
    n = sum(1 for a in addons.find() if not a.problem and addons.matches(a, profile) and addons.is_on(a, profile, settings))
    return settings_api.row(f"addons/game/{stem}", "page", "Addons", "Patches, cheats, frames and button layouts for this game",
                            value=f"{n} On" if n else "")


def _offers(profile: dict | None = None) -> list[tuple[str, addon_store.Entry]]:
    """(the game or systems it is for, the store's addon) for the games the user has, or only this one."""
    games = [(str(profile["name"]), Path(), profile)] if profile else _games()
    out = []
    for e in (e for u in addon_store.urls() for e in addon_store.entries(u)):
        if e.addon.data.get("theme") and not profile:
            out.append(("Menu Themes", e))
        fits = [n for n, _, p in games if addons.matches(e.addon, p) and addons.same_copy(e.addon, p)]
        if fits:
            out.append((fits[0] if e.addon.games else _systems(e.addon) or "Every Game", e))
    return sorted(out, key=lambda o: (o[0].lower(), o[1].addon.name.lower()))


def _offer_rows(offers) -> list[dict]:
    rows, last = [], None
    for group, e in offers:
        if group != last:
            rows.append(settings_api.row(f"h-{group}", "header", group))
            last = group
        rows.append(settings_api.row(f"addons/store/item/{e.key}", "page", e.addon.name, _about(e.addon, f"From {e.shop}"),
                                     value=addon_store.state(e) or str(e.addon.data.get("category") or "")))
    return rows


def page(rest: str) -> dict:
    row = settings_api.row
    if rest == "store/themes":  # the menu's own store screen starts at its themes
        rest = "store"
    settings = launcher.user_settings()
    if rest == "":
        found = addons.find()
        games = _games()
        good = [a for a in found if not a.problem and not a.data.get("theme")]
        rows = []
        wide = sorted((a for a in good if a.reach < 2), key=lambda a: (a.reach, a.name.lower()))
        if wide:
            rows.append(row("h-wide", "header", "For Many Games"))
            for a in wide:
                on = a.id in ((settings.get("addons") or {}).get("on") or [])
                about = f"For {_systems(a) or 'every game'}.", "A game can leave it out on its own Addons page."
                rows.append(_options_row(f"addons/options/{a.id}", a, on, None, settings, *about) if a.options else
                            row(f"a:{a.id}", "switch", a.name, _about(a, *about), icon=_icon(a), value=on))
        own = [(a, next((g for g in games if addons.matches(a, g[2])), None)) for a in good if a.reach == 2]
        if own:
            rows.append(row("h-own", "header", "For One Game"))
            rows += [row(f"addons/game/{g[1].stem}", "page", a.name, _about(a), icon=_icon(a), heading=a.name,
                         value=g[0]) if g else
                     row(f"x:{a.id}", "info", a.name, _about(a, "You don't have this game: " + ", ".join(a.games)), icon=_icon(a),
                         value="No Game") for a, g in sorted(own, key=lambda x: x[0].name.lower())]
        looks = [a for a in themes.find() if not a.builtin]
        if looks:
            rows.append(row("h-themes", "header", "Menu Themes"))
            rows += [row("display/theme", "page", a.name, _about(a), icon="palette") for a in looks]
        bad = [a for a in found if a.problem]
        if bad:
            rows.append(row("h-bad", "header", "Needs Attention"))
            rows += [row(f"x:{a.id}", "info", a.name, f"{a.problem}\nFolder: {a.id}", icon="info", value="Off") for a in bad]
        return {"title": "Addons", "rows": rows + [
            row("h-more", "header", "Add More"),
            row("addons/store", "page", "Addon Store", "Addons other people made, from the stores you added"),
            row("open", "action", "Open The Addons Folder", "Put an addon's folder or zip file in it, and it appears here.\n"
                f"{addons.folder()}", icon="folder")]}
    kind, _, name = rest.partition("/")
    if kind == "options" or kind == "game" and "/" in name:
        stem, _, aid = name.rpartition("/")
        a = addons.load(aid)
        if not a or a.problem or not a.options:
            _missing(rest)
        profile = _game(stem)[2] if stem else None
        return _options_page(a, addons.is_on(a, profile or {}, settings), profile, settings)
    if kind == "game":
        title, _, profile = _game(name)
        rows = []
        mine = [a for a in addons.find() if addons.matches(a, profile) and (not a.problem or a.games)]
        for head, wide in (("For This Game", False), ("For Many Games", True)):
            group = [a for a in mine if (a.reach < 2) == wide]
            if wide:  # only the ones switched on for all: here a game leaves one out
                group = [a for a in group if a.id in ((settings.get("addons") or {}).get("on") or [])]
            if group:
                rows.append(row(f"h-{head}", "header", head))
            for a in sorted(group, key=lambda a: a.name.lower()):
                why = addons.blocked(a, profile)
                if why:
                    rows.append(row(f"x:{a.id}", "info", a.name, _about(a, why), icon="info", value="Off"))
                    continue
                note = {"patch": "One game patch can be on at a time. It keeps its own saves.",
                        "files": "The originals come back when it is off."}.get((a.parts or [""])[0], "")
                if a.options and not wide:
                    rows.append(_options_row(f"addons/game/{name}/{a.id}", a, addons.is_on(a, profile, settings), profile, settings))
                    continue
                rows.append(row(f"a:{a.id}", "switch", a.name, _about(a, note, "Your game files are never changed."),
                                icon=_icon(a), value=addons.is_on(a, profile, settings)))
        n = len(_offers(profile))
        return {"title": f"{title}: Addons", "rows": rows + [
            row("h-more", "header", "Add More"),
            row("make", "action", "Make An Addon For This Game", "Creates a folder for it, with a file that says what to "
                "fill in, and opens it", icon="create_new_folder"),
            row(f"addons/store/game/{name}", "page", "Get More Addons", "Addons for this game, from the stores you added",
                value=f"{n} For This Game" if n else ""),
            row("play", "action", "Play Without Addons", "Starts the original game once. Your switches stay as they are.",
                busy="The original game is running...", icon="videogame_asset")]}
    if rest == "store" or rest.startswith("store/game/"):
        profile = _game(rest[len("store/game/"):])[2] if rest != "store" else None
        urls = addon_store.urls()
        offers = _offers(profile)
        rows = _offer_rows(offers)
        if not rows:
            rows = [row("none", "info", "No Addons For Your Games Yet" if urls else "No Stores Yet",
                        "Check for new addons, or add another store." if urls else
                        "Add a store's address under Your Stores. Anyone can make a store and share its address.")]
        # the same addons for the menu's own store screen
        items = [{"key": e.key, "name": e.addon.name, "tab": "Themes" if group == "Menu Themes" else str(e.addon.data.get("category") or ""),
                  "group": group, "state": addon_store.state(e), "about": _about(e.addon, "", f"From {e.shop}"),
                  "theme": e.addon.data.get("theme") or {}} for group, e in offers]
        return {"title": "Addon Store", "items": items, "stores": len(urls), "rows": rows + [
            row("h-stores", "header", "Stores"),
            row("addons/store/list", "page", "Your Stores", "The addresses addons come from", icon="lan", value=f"{len(urls)} Added"),
            *([row("refresh", "action", "Check For New Addons", "Read every store's list again", busy="Reading the stores...")] if urls else [])]}
    if rest == "store/list":
        urls = addon_store.urls()
        return {"title": "Your Stores", "rows": [
            *([row("h-urls", "header", "Stores")] if urls else []),
            *[row(f"addons/store/from/{i}", "page", addon_store.shop_name(u), u, icon="lan",
                  value=f"{len(addon_store.entries(u))} Addons" if addon_store.cached(u) else "Not Read Yet") for i, u in enumerate(urls)],
            *([row("refresh", "action", "Check For New Addons", "Read every store's list again", busy="Reading the stores...")] if urls else []),
            row("h-add", "header", "Add More"),
            row("url", "text", "Store Address", "Type or paste the address of a store's list: https://.../store.json\n"
                "Nobody from TeknoArcade checks what is in it, so add only stores you trust.", icon="label",
                value=str((settings.get("addons") or {}).get("new_store") or "")),
            row("add", "action", "Add This Store", "Reads its list and adds it to your stores", icon="download",
                busy="Reading the store...")]}
    if rest.startswith("store/from/"):
        url = _store(rest)
        return {"title": addon_store.shop_name(url), "rows": [
            row("info", "info", "Address", url, icon="lan"),
            row("remove", "action", "Remove This Store", "The addons you installed from it stay.", icon="delete",
                confirm="Remove this store?")]}
    if rest.startswith("store/item/"):
        e = addon_store.find(rest.rpartition("/")[2]) or _missing(rest)
        state = addon_store.state(e)
        rows = [row("about", "info", e.addon.name, _about(e.addon, f"From {e.shop}", e.store), value=state or "Not Installed")]
        if state != "Installed":
            rows.append(row("install", "action", "Update" if state else "Install", "Downloads and checks it. Changes you made "
                            "in its folder are lost." if state else "Downloads and checks it. It stays off until you switch it on.",
                            busy="Downloading the addon...", icon="download"))
        if state and e.addon.data.get("theme"):
            rows.insert(1, row("display/theme", "page", "Use It", "In Settings, Display, Menu Theme"))
        elif state:
            game = next((g for g in _games() if e.addon.games and addons.matches(e.addon, g[2])), None)
            rows.insert(1, row(f"addons/game/{game[1].stem}", "page", "Switch It On Or Off", f"On {game[0]}'s Addons page") if game else
                        row("addons", "page", "Switch It On Or Off", "On the Addons page"))
        if state:
            rows.append(row("uninstall", "action", "Remove This Addon", "Deletes its folder. The game goes back to the original.",
                            icon="delete", confirm=f"Delete {e.addon.name}?"))
        return {"title": e.addon.name, "rows": rows}
    raise KeyError(rest)


def _store(rest: str) -> str:
    n, urls = rest.rpartition("/")[2], addon_store.urls()
    return urls[int(n)] if n.isdigit() and int(n) < len(urls) else _missing(rest)


def _set(key: str, value) -> None:
    settings = launcher.user_settings()
    settings.setdefault("addons", {})[key] = value
    settings_api._save(settings)


def apply(rest: str, changes: dict) -> None:
    if rest == "store/list":
        _set("new_store", str(changes.get("url") or ""))
        return
    profile = None
    kind, _, name = rest.partition("/")
    stem, _, aid = name.rpartition("/") if kind == "options" or "/" in name else (name, "", "")
    if kind == "game":
        from . import game_settings
        _, path, profile = _game(stem)
    if aid and (inner := addons.load(aid)) and not inner.problem:  # one addon's own page
        settings = launcher.user_settings()
        for rid, value in changes.items():
            if rid.startswith("o:"):
                addons.choose(inner, rid[2:], bool(value), profile, settings)
        if inner.reach < 2:
            settings_api._save(settings)
        changes = {f"a:{aid}": changes["use"]} if "use" in changes else {}
    for rid, value in changes.items():
        a = addons.load(rid[2:]) if rid.startswith("a:") else None
        if not a or a.problem:
            continue
        if profile is None:
            on = (launcher.user_settings().get("addons") or {}).get("on") or []
            _set("on", addons.switch(on, a, bool(value)))
        elif a.reach == 2:
            profile["addons"] = addons.switch(profile.get("addons") or [], a, bool(value))
        else:
            off = [i for i in profile.get("addons_off") or [] if i != a.id]
            profile["addons_off"] = off if value else [*off, a.id]
    if profile is not None:
        for key in ("addons", "addons_off", "addon_options"):
            if not profile.get(key):
                profile.pop(key, None)
        game_settings.save(path, profile)


def _open(folder: Path) -> None:
    if launcher.host_os() == "windows":
        os.startfile(folder)
    else:
        subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def do(rest: str, rid: str) -> dict:
    try:
        if rid == "open":
            _open(addons.folder())
            return {"message": ["The folder is open on the desktop, behind the menu."]}
        if rid == "make":
            made = addons.create(_game(rest[len("game/"):])[2])
            try:
                _open(made)
            except OSError:
                pass  # made all the same: the message says where
            return {"message": [f"Made {made}.", "Put your files in it and fill in addon.yaml."]}
        if rid == "play":
            profile = _game(rest[len("game/"):])[2]
            launcher.run(launcher.prepare({**profile, "addons": False}))
            return {}
        if rid == "refresh":
            failed = []
            for url in addon_store.urls():
                try:
                    addon_store.refresh(url)
                except LaunchError as e:
                    failed.append(f"{addon_store.shop_name(url)}: {e}")
            return {"message": failed or ["Every store's list is up to date."]}
        if rid == "add":
            url = addon_store.valid(str((launcher.user_settings().get("addons") or {}).get("new_store") or ""))
            if url in addon_store.urls():
                return {"message": ["You already have this store."]}
            addon_store.refresh(url)
            _set("stores", [*addon_store.urls(), url])
            _set("new_store", "")
            return {"message": [f"Added {addon_store.shop_name(url)}: {len(addon_store.entries(url))} addons."]}
        if rid == "remove":
            url = _store(rest)
            _set("stores", [u for u in addon_store.urls() if u != url])
            return {"message": ["Removed. The addons you installed from it stay."], "back": "addons/store/from"}
        entry = addon_store.find(rest.rpartition("/")[2]) or _missing(rest)
        if rid == "install":
            got = addon_store.install(entry)
            return {"message": [f"{got.name} is installed. " + ("Choose it in Settings, Display, Menu Theme." if got.data.get("theme")
                                                                 else "Switch it on to use it.")]}
        if rid == "uninstall" and addon_store.state(entry):
            shutil.rmtree(addons.folder() / entry.addon.id)
            return {"message": ["Removed."]}
    except LaunchError as e:
        return {"message": [str(e)]}
    except OSError as e:
        return {"message": [f"That didn't work: {e.strerror or e}"]}
    raise KeyError(rid)

