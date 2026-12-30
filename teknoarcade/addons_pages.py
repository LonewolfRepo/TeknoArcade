"""The Patches pages of Settings and the menu's Addons page (settings_api.py's rows; page ids start with addons/).

What changes a game is a patch to the user and an addon here; an addon to the user is a store here (addon_store.py).

    addons                  every addon, and the switches of the ones for a system or every game
    addons/game/<game>      one game's addons
    addons/game/<game>/<addon>, addons/options/<addon>   the switches inside one addon
    addons/sources          the Addons page: official, community and installed ones
    addons/source/<key>     one of them, to install, read again or remove
    addons/store            what the installed ones hold for the games the user has
    addons/store/game/<game>, /item/<key>
    addons/rows/<system>              the menu's Discover page (titles.py), and one list of it; no rows of ours
    addons/discover/<list>/<system>
    addons/more/<system>/<name>       a game's More page, the same
    addons/author/<name>    what one author made, and whether the user follows them; no rows either"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from . import addon_store, addons, igdb, launcher, settings_api, themes, titles
from .addons import Addon, PARTS
from .launcher import LaunchError

_ICONS = {"patch": "tune", "files": "photo_library", "cheat": "bolt", "buttons": "sports_esports", "aim": "sports_esports", "frame": "tv",
          "dips": "settings", "settings": "settings", "memory": "bolt", "guide": "help", "theme": "palette"}


# for the ones that aren't installed: a list doesn't say which parts they have
_KINDS = {"Gameplay": "tune", "Cheats": "bolt", "Controls": "sports_esports", "Look And Sound": "photo_library", "Cabinet": "lightbulb"}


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
    return _ICONS[parts[0]] if parts else _KINDS.get(str(a.data.get("category") or ""), "extension")


def _options_row(pid: str, a: Addon, on: bool, profile: dict | None, settings: dict, *more: str) -> dict:
    """An addon with options: a page of switches instead of one switch."""
    names = [x.name for x in addons.chosen(a, profile, settings) if x.option]
    return settings_api.row(pid, "page", a.name, _about(a, *more, "On now: " + (", ".join(names) or "nothing") + "." if on else ""),
                            icon=_icon(a), value=f"{len(names)} Of {len(a.options)} On" if on else "Off")


def _options_page(a: Addon, on: bool, profile: dict | None, settings: dict) -> dict:
    row = settings_api.row
    now = {x.option for x in addons.chosen(a, profile, settings)}
    rows = [row("use", "switch", "Use This Patch", _about(a, "Off turns all of it off and remembers your choices."), value=on, icon="download"),
            row("h-options", "header", "Choose What It Changes")]
    for o in a.options:
        why = addons.blocked(o, profile) if profile else ""
        note = "Can't be on together with its other game patches." if o.data.get("patch") and not \
            str(o.data["patch"]).lower().endswith(".ips") and sum(1 for x in a.options if x.data.get("patch")) > 1 else ""
        rows.append(row(f"x:{o.option}", "info", o.name, _about(o, why), icon="info", value="Off") if why else
                    row(f"o:{o.option}", "switch", o.name, _about(o, note, "Your game files are never changed. It applies the next "
                        "time the game starts."), icon=_icon(o), value=o.option in now))
    return {"title": a.name, "rows": rows}


def game_row(stem: str, profile: dict) -> dict:
    """The Addons row of a game's own settings page."""
    settings = launcher.user_settings()
    n = sum(1 for a in addons.find() if not a.problem and addons.matches(a, profile) and addons.is_on(a, profile, settings))
    return settings_api.row(f"addons/game/{stem}", "page", "Patches", "Cheats, new looks, frames and button layouts for this game",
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


def _item(group: str, e: addon_store.Entry) -> dict:
    """A store's patch or theme for the menu's own Discover and author pages."""
    d = e.addon.data
    return {"key": e.key, "name": e.addon.name, "tab": "Themes" if group == "Menu Themes" else str(d.get("category") or ""), "group": group,
            "author": str(d.get("author") or "").strip(), "state": addon_store.state(e), "about": _about(e.addon, "", f"From {e.shop}"),
            "source": addon_store.source_key(e.store), "shop": e.shop, "theme": d.get("theme") or {}}


def _following(settings: dict) -> list[str]:
    return [str(n) for n in (settings.get("addons") or {}).get("following") or []]


def _author(name: str) -> dict:
    """What the installed addons have by one author.
    shortcut: an author is a name, so two people with the same name share a page; give them ids if that happens."""
    def same(who) -> bool:
        return str(who or "").strip().lower() == name.lower()
    items = [_item(group, e) for group, e in _offers()]
    mine = [i for i in items if same(i["author"])]
    lists = [{"key": k, "name": n, "count": len(games), "shop": shop} for k, n, shop, games, who, _ in titles.lists() if same(who)]
    shops = {i["shop"]: 0 for i in mine} | {l["shop"]: 0 for l in lists}
    about = ""
    for own in (addon_store.cached(u) or {} for u in addon_store.urls()):
        if same(own.get("author")):
            shops[str(own.get("name") or "")[:60]] = 0
            about = about or str(own.get("description") or "")[:400]
    games = {i["group"] for i in mine if not i["theme"]}
    others = [i for i in items if i["author"] and not same(i["author"])]
    alike = [i["author"] for i in sorted(others, key=lambda i: i["group"] not in games) if i["group"] in games or i["shop"] in shops]
    return {"name": next((i["author"] for i in mine), name), "about": about, "shops": [s for s in shops if s], "items": mine, "lists": lists,
            "similar": list(dict.fromkeys(alike))[:3], "followed": any(same(n) for n in _following(launcher.user_settings()))}


def page(rest: str) -> dict:
    row = settings_api.row
    if rest == "store/themes":  # the menu's own store screen starts at its themes
        rest = "store"
    head, _, inside = rest.partition("/")
    if head in ("rows", "discover", "more"):
        return {"title": head.title(), "rows": [], {"rows": "lists"}.get(head, head): getattr(titles, head)(inside)}
    if head == "author" and inside:
        return {"title": inside, "rows": [], "author": _author(inside)}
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
                about = f"For {_systems(a) or 'every game'}.", "A game can leave it out on its own Patches page."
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
        return {"title": "Patches", "rows": rows + [
            row("h-more", "header", "Add More"),
            row("addons/store", "page", "Addons", "Lists of patches and themes other people made. Install one to see what it has.", icon="extension"),
            row("open", "action", "Open The Patches Folder", "Put a patch's folder or zip file in it, and it appears here.\n"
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
        return {"title": f"{title}: Patches", "patches": _patches(title, name, mine, profile, settings), "rows": rows + [
            row("h-more", "header", "Add More"),
            row("make", "action", "Make A Patch For This Game", "Creates a folder for it, with a file that says what to "
                "fill in, and opens it", icon="create_new_folder"),
            row(f"addons/store/game/{name}", "page", "Get More Patches", "Patches for this game, from the addons you installed",
                value=f"{n} For This Game" if n else ""),
            row("play", "action", "Play Without Patches", "Starts the original game once. Your switches stay as they are.",
                busy="The original game is running...", icon="videogame_asset")]}
    if rest == "store" or rest.startswith("store/game/"):
        profile = _game(rest[len("store/game/"):])[2] if rest != "store" else None
        urls = addon_store.urls()
        offers = _offers(profile)
        rows = _offer_rows(offers)
        if not rows:
            rows = [row("none", "info", "No Patches For Your Games Yet" if urls else "No Addons Yet",
                        "Look for new ones, or install another addon." if urls else
                        "Install an addon to see its patches and themes here.")]
        # the same addons for the menu's own store screen
        items = [_item(group, e) for group, e in offers]
        return {"title": "Patches And Themes", "items": items, "stores": len(urls), "following": _following(settings), "rows": rows + [
            row("h-stores", "header", "Addons"),
            row("addons/sources", "page", "Your Addons", "Where patches and themes come from", icon="extension", value=f"{len(urls)} Installed"),
            *([row("refresh", "action", "Look For New Ones", "Read every addon's list again", busy="Reading the lists...")] if urls else [])]}
    if rest == "sources":
        found = addon_store.sources()
        return {"title": "Addons", "sources": found, "old": addon_store.official_old(), "rows": [
            row(f"addons/source/{s['key']}", "page", s["name"], _source_about(s), icon="extension",
                value="Installed" if s["installed"] else s["tab"]) for s in found] + [
            row("add", "text", "Add By Address", "The address of an addon's list: https://.../store.json", icon="add")]}
    if rest.startswith("source/"):
        s = _source(rest)
        return {"title": s["name"], "rows": [
            row("about", "info", s["name"], _source_about(s), icon="extension", value="Installed" if s["installed"] else "Not Installed"),
            *([row("refresh", "action", "Look For New Ones", "Read its list again", busy="Reading the list..."),
               row("remove", "action", "Remove This Addon", "The patches and themes you got from it stay.", icon="delete",
                   confirm="Remove this addon?")] if s["installed"] else
              [row("install", "action", "Install", "Reads its list. Nothing on it is downloaded until you choose it.",
                   busy="Reading the list...", icon="download")])]}
    if rest.startswith("store/item/"):
        e = addon_store.find(rest.rpartition("/")[2]) or _missing(rest)
        state = addon_store.state(e)
        rows = [row("about", "info", e.addon.name, _about(e.addon, f"From {e.shop}", e.store), value=state or "Not Installed")]
        if state != "Installed":
            rows.append(row("install", "action", "Update" if state else "Install", "Downloads and checks it. Changes you made "
                            "in its folder are lost." if state else "Downloads and checks it. It stays off until you switch it on.",
                            busy="Downloading the patch...", icon="download"))
        if state and e.addon.data.get("theme"):
            rows.insert(1, row("display/theme", "page", "Use It", "In Settings, Menu & Theme"))
        elif state:
            game = next((g for g in _games() if e.addon.games and addons.matches(e.addon, g[2])), None)
            rows.insert(1, row(f"addons/game/{game[1].stem}", "page", "Switch It On Or Off", f"On {game[0]}'s Patches page") if game else
                        row("addons", "page", "Switch It On Or Off", "On the Patches page"))
        if state:
            rows.append(row("uninstall", "action", "Remove This Patch", "Deletes its folder. The game goes back to the original.",
                            icon="delete", confirm=f"Delete {e.addon.name}?"))
        return {"title": e.addon.name, "rows": rows}
    raise KeyError(rest)


def _source(rest: str) -> dict:
    return next((s for s in addon_store.sources() if s["key"] == rest.rpartition("/")[2]), None) or _missing(rest)


def _source_about(s: dict) -> str:
    return "\n".join(filter(None, [f"By {s['author']}" if s["author"] else "", s["description"], s["url"]]))


def _patches(title: str, stem: str, mine: list[Addon], profile: dict, settings: dict) -> dict:
    """A game's patches for the menu's own Patches page: the ones it has, then what the installed addons offer for it."""
    offers = [e for _, e in _offers(profile)]
    stores = {e.addon.id: e for e in offers if addon_store.state(e)}
    wide_on = (settings.get("addons") or {}).get("on") or []

    def say(a: Addon, state: str, e: addon_store.Entry | None, note: str = "") -> dict:
        d = a.data
        return {"id": a.id, "name": a.name, "icon": _icon(a), "state": state, "key": e.key if e else "",
                "category": str(d.get("category") or "Patch"), "author": str(d.get("author") or ""), "source": e.shop if e else "",
                "update": bool(e) and addon_store.state(e) == "Update Available",
                "about": "\n".join(filter(None, [str(d.get("description") or ""), note])), "options": []}
    items = []
    for a in sorted((a for a in mine if a.reach == 2 or a.id in wide_on), key=lambda a: (a.reach < 2, a.name.lower())):
        why = addons.blocked(a, profile)
        on = not why and addons.is_on(a, profile, settings)
        item = say(a, "blocked" if why else "on" if on else "off", stores.get(a.id), why or (
            "It is for many games. Off leaves it out for this one." if a.reach < 2 else ""))
        if a.options and a.reach == 2 and not why:
            now = {x.option for x in addons.chosen(a, profile, settings)}
            item["options"] = [{"id": o.option, "name": o.name, "on": o.option in now, "why": (w := addons.blocked(o, profile)),
                                "about": w or str(o.data.get("description") or "")} for o in a.options]
        items.append(item)
    have = {i["id"] for i in items}
    items += [say(e.addon, "elsewhere" if addon_store.state(e) else "get", e, "It is for many games: switch it on in Settings, Patches."
                  if addon_store.state(e) else "") for e in offers if e.addon.id not in have]
    return {"game": title, "page": f"addons/game/{stem}", "items": items, "addons": len(addon_store.urls())}


def _set(key: str, value) -> None:
    settings = launcher.user_settings()
    settings.setdefault("addons", {})[key] = value
    settings_api._save(settings)


def apply(rest: str, changes: dict) -> None:
    if rest == "sources":
        if str(changes.get("add") or "").strip():
            do(rest, "add", changes["add"])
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


def do(rest: str, rid: str, value=None) -> dict:
    try:
        if rest == "pictures":
            titles.fetch(value)
            return {}
        if rest.startswith("more/"):
            system, _, name = rest[len("more/"):].partition("/")
            if rid == "folder":
                folder = titles._folder(system)
                try:
                    _open(folder)
                except OSError:
                    return {"message": [f"Put the game in {folder}, then choose Look For It."]}
                return {"message": ["Put the game in the folder that opened on the desktop, then choose Look For It."]}
            if rid in ("look", "get"):
                return titles.look(system, name) if rid == "look" else titles.get(system, name, str(value or ""))
        if rest == "source/igdb":
            {"install": lambda: igdb.install(str(value or "")), "refresh": igdb.forget, "remove": igdb.remove}[rid]()
            return {"message": ["Removed, with your key." if rid == "remove" else "IGDB is installed. Open Discover to see its games."
                                if rid == "install" else "Up to date."], **({"back": "addons/source"} if rid == "remove" else {})}
        if rest.startswith("author/") and rid == "follow":
            name = rest[len("author/"):]
            others = [n for n in _following(launcher.user_settings()) if n.lower() != name.lower()]
            _set("following", [*others, name] if value else others)
            return {}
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
        if rid in ("refresh", "official"):  # every installed one's list, one's, or the official ones' for the Addons page
            failed = []
            for url in ([o["url"] for o in launcher.load_data("official.yaml")] if rid == "official" else
                        [_source(rest)["url"]] if rest.startswith("source/") else addon_store.urls()):
                try:
                    addon_store.refresh(url)
                except LaunchError as e:
                    failed.append(f"{addon_store.shop_name(url)}: {e}")
            return {"message": failed or ["Up to date."]}
        if rid == "add" or rid == "install" and rest.startswith("source/"):
            url = addon_store.valid(str(value or "")) if rid == "add" else _source(rest)["url"]
            if url in addon_store.urls():
                return {"message": ["You already have this addon."]}
            addon_store.refresh(url)
            _set("stores", [*addon_store.urls(), url])
            return {"message": [f"{addon_store.shop_name(url)} is installed."]}
        if rid == "remove":
            url = _source(rest)["url"]
            _set("stores", [u for u in addon_store.urls() if u != url])
            return {"message": ["Removed. The patches and themes you got from it stay."], "back": "addons/source"}
        entry = addon_store.find(rest.rpartition("/")[2]) or _missing(rest)
        if rid == "install":
            got = addon_store.install(entry)
            return {"message": [f"{got.name} is installed. " + ("Choose it in Settings, Menu & Theme." if got.data.get("theme")
                                                                 else "Switch it on to use it." if got.reach == 2 else
                                                                 "It is for many games: switch it on in Settings, Patches.")]}
        if rid == "uninstall" and addon_store.state(entry):
            shutil.rmtree(addons.folder() / entry.addon.id)
            return {"message": ["Removed."]}
    except LaunchError as e:
        return {"message": [str(e)]}
    except OSError as e:
        return {"message": [f"That didn't work: {e.strerror or e}"]}
    raise KeyError(rid)

