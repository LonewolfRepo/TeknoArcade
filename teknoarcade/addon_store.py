"""Addon stores: lists of addons at web addresses the user adds (settings.yaml `addons: {stores: [url]}`).

A store is one JSON file, on https:

    {"format": 1, "name": "Arcade Friends", "entries": [
        {"kind": "addon", "id": "red-armor", "name": "Red Armor", "author": "...", "version": "1.0",
         "category": "Gameplay", "description": "...", "system": "nes", "game": "Castlevania",
         "game_checksum": "1a2b3c4d", "url": "red-armor.zip", "sha256": "..."}]}

A menu theme is an addon too: its entry has the colors of its addon.yaml under "theme", for the preview.
`url` may be relative to the list. Kinds this version doesn't know are skipped, so a list can hold more
than addons later. Lists are read when the user asks and kept in <data>/cache/addon-stores; an addon is only
installed after its SHA-256 matches and addons.py has checked it."""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import shutil
import tempfile
import urllib.parse
import urllib.request
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

from . import addons, themes
from .launcher import LaunchError, data_home, user_settings

FORMAT = 1
MAX_LIST, MAX_ADDON = 5 << 20, 512 << 20
FROM = ".store.json"  # in an installed addon's folder: its store and version


@dataclass
class Entry:
    store: str   # the store's address
    shop: str    # and name
    addon: addons.Addon  # as its list describes it: nothing is downloaded
    url: str
    sha256: str

    @property
    def key(self) -> str:
        return hashlib.sha1(f"{self.store}\n{self.addon.id}".encode()).hexdigest()[:12]

    @property
    def version(self) -> str:
        return str(self.addon.data.get("version") or "")


def urls() -> list[str]:
    return list((user_settings().get("addons") or {}).get("stores") or [])


def valid(url: str) -> str:
    """The store address the user typed, or a LaunchError that says what is wrong with it."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urllib.parse.urlsplit(url)
        ok = parts.scheme == "https" and parts.hostname and not re.search(r"\s", url)
    except ValueError:
        ok = False
    if not ok:
        raise LaunchError("A store's address starts with https:// and ends in its list, such as store.json.")
    return url


def _fetch(url: str, out, limit: int) -> str:
    """Download url into the open file out; its SHA-256."""
    req = urllib.request.Request(url, headers={"User-Agent": "TeknoArcade"})
    digest, size = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            if not r.geturl().startswith("https://"):  # sent on to an address that isn't safe
                raise LaunchError("The store sent TeknoArcade to an address that isn't https.")
            while block := r.read(1 << 16):
                size += len(block)
                if size > limit:
                    raise LaunchError("The download is too big.")
                digest.update(block)
                out.write(block)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise LaunchError(f"The store didn't answer: {getattr(e, 'reason', None) or e}") from None
    return digest.hexdigest()


def _cache(url: str) -> Path:
    return data_home() / "cache" / "addon-stores" / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")


def _parse(text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list) or not isinstance(data.get("format"), int):
        raise LaunchError("There is no addon store at this address.")
    if data["format"] > FORMAT:
        raise LaunchError("This store needs a newer TeknoArcade.")
    return data


def refresh(url: str) -> dict:
    """Read a store's list again; the last good copy stays when it can't be read."""
    cache = _cache(url)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=cache.parent) as f:
        _fetch(url, f, MAX_LIST)
        f.seek(0)
        text = f.read().decode("utf-8", errors="replace")
    data = _parse(text)
    cache.write_text(text, encoding="utf-8")
    return data


def cached(url: str) -> dict | None:
    try:
        return _parse(_cache(url).read_text(encoding="utf-8"))
    except (OSError, LaunchError):
        return None


def shop_name(url: str) -> str:
    return str((cached(url) or {}).get("name") or urllib.parse.urlsplit(url).hostname or url)[:60]


def entries(url: str) -> list[Entry]:
    out, shop = [], shop_name(url)
    for e in (cached(url) or {}).get("entries", []):
        if not isinstance(e, dict) or e.get("kind") != "addon":
            continue
        aid, link, sha = e.get("id"), e.get("url"), str(e.get("sha256") or "").lower()
        if not (isinstance(aid, str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", aid) and isinstance(link, str)
                and re.fullmatch(r"[0-9a-f]{64}", sha)):
            continue  # not one that can be installed
        try:
            link = urllib.parse.urljoin(url, link)
        except ValueError:
            continue
        if link.startswith("https://"):
            data = {k: v for k, v in e.items() if isinstance(v, (str, list))}
            if isinstance(e.get("theme"), dict) and not themes.color_problem(e["theme"]):
                data["theme"] = {k: e["theme"][k] for k in themes.COLORS}
            out.append(Entry(url, shop, addons.Addon(aid, Path(), data), link, sha))
    return out


def find(key: str) -> Entry | None:
    return next((e for u in urls() for e in entries(u) if e.key == key), None)


def _origin(aid: str) -> dict:
    try:
        return json.loads((addons.folder() / aid / FROM).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def state(e: Entry) -> str:
    """"" (not installed), "Installed" or "Update Available"."""
    was = _origin(e.addon.id)
    if was.get("store") != e.store:
        return ""
    return "Installed" if was.get("sha256") == e.sha256 else "Update Available"


def install(e: Entry) -> addons.Addon:
    """Download, check and put in place; an update takes the old version's place only once it is checked."""
    root = addons.folder()
    dest = root / e.addon.id
    if addons.builtin(e.addon.id) or (dest.exists() or (root / f"{e.addon.id}.zip").exists()) and _origin(e.addon.id).get("store") != e.store:
        raise LaunchError(f"You already have another addon in the folder {e.addon.id}. Rename or delete it first.")
    tmp = Path(tempfile.mkdtemp(dir=root, prefix=".install-"))  # same drive, so the last step is a rename
    try:
        archive, new, old = tmp / "addon.zip", tmp / "new", tmp / "old"
        with archive.open("wb") as f:
            if _fetch(e.url, f, MAX_ADDON) != e.sha256:
                raise LaunchError("The download isn't the file the store lists, so it wasn't installed.")
        try:
            addons.unpack(archive, new)
        except (zipfile.BadZipFile, zlib.error, EOFError):
            raise LaunchError("The download isn't a zip file that can be opened.") from None
        got = addons.read(new)
        if got.problem:
            raise LaunchError(got.problem)
        (new / FROM).write_text(json.dumps({"store": e.store, "version": e.version, "sha256": e.sha256}), encoding="utf-8")
        if dest.exists():
            dest.rename(old)
        try:
            new.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            raise
        return addons.read(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
