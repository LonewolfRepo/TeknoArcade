"""Download emulators, RetroArch cores and the tile theme from their official sources.

Everything goes into <data>/emulators/<id>/ (found there by launcher.find_exe). Sources are in
emulators.yaml under `download: {windows: ...}`:
    github: owner/repo   + asset: regex of the release file   (latest GitHub release)
    url:    direct link; {version} is the latest GitHub release tag of `version_from`
    sfx:    true for a self-extracting 7-Zip .exe (MAME): unpacked like a .7z, never run
    portable: empty files that make the emulator keep its data in its own folder
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from .launcher import LaunchError, data_home, find_exe, host_os, load_data, ps_quote

CORES = "https://buildbot.libretro.com/nightly/{os}/x86_64/latest/{core}_libretro.{ext}.zip"
THEME = {"name": "elementerial-es-de", "variant": "gamelist-grid-large",
         "zip": "https://github.com/RobZombie9043/elementerial-es-de/archive/refs/heads/main.zip"}


OWN_THEME = "teknoarcade-es-de"  # comes with our menu build; an older menu or a stock ES-DE hasn't it


def own_theme(esde_exe: Path) -> bool:
    return any((d / "themes" / OWN_THEME).is_dir() for d in (esde_exe.parent, esde_exe.parent.parent / "share" / "es-de"))


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "TeknoArcade"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def latest(repo: str) -> dict:
    return json.loads(_get(f"https://api.github.com/repos/{repo}/releases/latest"))


def source(spec: dict) -> str:
    """The download URL for one `download` entry."""
    if "url" in spec:
        if "version_from" in spec:
            version = latest(spec["version_from"])["tag_name"]
        elif "version_gitlab" in spec:  # newest tag of a GitLab project (ES-DE publishes no GitHub releases)
            project = urllib.parse.quote(spec["version_gitlab"], safe="")
            version = json.loads(_get(f"https://gitlab.com/api/v4/projects/{project}/repository/tags?per_page=1"))[0]["name"]
        else:
            version = ""
        return spec["url"].format(version=version.lstrip("v"))
    if "json" in spec:  # an update feed listing builds per system (Dolphin's)
        for a in json.loads(_get(spec["json"]))["artifacts"]:
            if a["system"] == spec["artifact"]:
                return a["url"]
        raise LaunchError(f"no {spec['artifact']} build in {spec['json']}")
    assets = latest(spec["github"])["assets"]
    for a in assets:
        if re.search(spec["asset"], a["name"]):
            return a["browser_download_url"]
    raise LaunchError(f"no release file matching {spec['asset']} in {spec['github']}")


def extract(archive: Path, dest: Path) -> None:
    """Unpack into dest; one top folder in the archive is flattened away."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=dest.parent))  # same drive as dest, so moves are renames
    try:
        if archive.suffix.lower() == ".zip":
            with zipfile.ZipFile(archive) as z:
                z.extractall(tmp)
        else:  # .7z or a 7-Zip self-extractor: Windows 10+ ships bsdtar (libarchive), which reads both
            subprocess.run(["tar", "-xf", str(archive), "-C", str(tmp)], check=True)
        top = list(tmp.iterdir())
        root = top[0] if len(top) == 1 and top[0].is_dir() else tmp
        dest.mkdir(parents=True, exist_ok=True)
        for item in root.iterdir():
            target = dest / item.name
            if target.is_dir() and item.is_dir():  # merged: files we added (cores, mappings) stay
                shutil.copytree(item, target, dirs_exist_ok=True)
                continue
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            shutil.move(str(item), target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _download(url: str, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(url.rsplit("/", 1)[-1].split("?")[0]).name
    path = folder / (name if name not in ("", ".", "..") else "download")  # never outside folder
    path.write_bytes(_get(url))
    return path


def install(emu_id: str, log=print) -> Path:
    emu = load_data("emulators.yaml")[emu_id]
    if emu.get("ship") != "bundle":  # closed or non-commercial: never downloaded for the user
        raise LaunchError(f"{emu_id}: install it yourself from {emu.get('homepage') or 'its official source'}")
    spec = (emu.get("download") or {}).get(host_os())
    if not spec:
        raise LaunchError(f"{emu_id}: install it yourself from {emu.get('homepage') or 'its official source'}")
    dest = data_home() / "emulators" / emu_id
    url = source(spec)
    log(f"{emu_id}: downloading {url}")
    with tempfile.TemporaryDirectory() as tmp:
        archive = _download(url, Path(tmp))
        if spec.get("appimage"):  # one file: name it as emulators.yaml expects and make it runnable
            exe = emu["exe"].get(host_os()) if isinstance(emu["exe"], dict) else emu["exe"]
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(archive, dest / exe)
            (dest / exe).chmod(0o755)
        else:
            extract(archive, dest)
    for marker in spec.get("portable", []):  # keep its settings beside it, not in Documents
        (dest / marker).touch()
    return dest


def install_cores(retroarch_dir: Path, log=print) -> list[str]:
    """The first core of each system's list, where none of the list is installed yet."""
    os_name, ext = ("windows", "dll") if host_os() == "windows" else ("linux", "so")
    cores_dir, added = retroarch_dir / "cores", []
    for system in load_data("systems.yaml").values():
        cores = system.get("core") or []
        cores = [cores] if isinstance(cores, str) else cores
        if not cores or any((cores_dir / f"{c}_libretro.{ext}").exists() for c in cores):
            continue
        url = CORES.format(os=os_name, core=cores[0], ext=ext)
        log(f"core: {cores[0]}")
        with tempfile.TemporaryDirectory() as tmp:
            archive = _download(url, Path(tmp))
            with zipfile.ZipFile(archive) as z:
                z.extractall(cores_dir)
        added.append(cores[0])
    return added


def esde_settings_file(esde_exe: Path) -> Path:
    from .esde import default_path
    return default_path(esde_exe).parent.parent / "settings" / "es_settings.xml"


def set_theme(settings_file: Path, name: str, variant: str, replaces=("", "linear-es-de")) -> bool:
    """Choose the theme unless the user picked one; True if changed."""
    text = settings_file.read_text(encoding="utf-8") if settings_file.exists() else ""
    m = re.search(r'<string name="Theme" value="([^"]*)"', text)
    if m and m.group(1) not in replaces:
        return False  # the user's own choice
    for key, value in (("Theme", name), ("ThemeVariant", variant)):
        line = f'<string name="{key}" value="{value}" />'
        text, n = re.subn(rf'<string name="{key}" value="[^"]*"\s*/>', line, text)
        if not n:
            text += line + "\n"
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings_file.write_text(text, encoding="utf-8")
    return True


def install_theme(esde_exe: Path, log=print) -> None:
    from .esde import default_path
    themes = default_path(esde_exe).parent.parent / "themes"
    if not (themes / THEME["name"]).is_dir():
        log(f"theme: downloading {THEME['name']}")
        with tempfile.TemporaryDirectory() as tmp:
            extract(_download(THEME["zip"], Path(tmp)), themes / THEME["name"])
    settings_file = esde_settings_file(esde_exe)
    if own_theme(esde_exe):
        # elementerial with game tiles was our choice, not the user's: move it over, once
        moved = data_home() / OWN_THEME
        text = settings_file.read_text(encoding="utf-8") if settings_file.exists() else ""
        ours = not moved.exists() and 'name="ThemeVariant" value="%s"' % THEME["variant"] in text
        if set_theme(settings_file, OWN_THEME, "", ("", "linear-es-de", *([THEME["name"]] if ours else []))):
            log("theme: TeknoArcade's game screens turned on")
        moved.parent.mkdir(parents=True, exist_ok=True)
        moved.touch()
    elif set_theme(settings_file, THEME["name"], THEME["variant"], ("", "linear-es-de", OWN_THEME)):
        log("theme: game tiles turned on")


def setup(ids: list[str] | None = None, log=print) -> list[str]:
    """Install what is missing (or exactly ids), then cores and the tile theme. Problems, for the report."""
    emus, os_name, problems = load_data("emulators.yaml"), host_os(), []
    wanted = ids or [e for e, emu in emus.items() if (emu.get("download") or {}).get(os_name)]
    for emu_id in wanted:
        try:
            if not ids:
                find_exe(emu_id, emus[emu_id], os_name)
                continue  # already there
        except LaunchError:
            pass
        try:
            install(emu_id, log)
        except (LaunchError, OSError, subprocess.CalledProcessError) as e:
            problems.append(f"{emu_id}: {e}")
    for step, emu_id, fn in (("cores", "retroarch", install_cores), ("theme", "es-de", install_theme)):
        try:
            exe = find_exe(emu_id, emus[emu_id], os_name)
            if step == "cores" and data_home() not in exe.parents:
                continue  # another app's RetroArch (emulator_dirs): leave its folder alone
            fn(exe.parent if step == "cores" else exe, log)
        except (LaunchError, OSError, zipfile.BadZipFile) as e:
            problems.append(f"{step}: {e}")
    try:
        # its own icon file: Windows' icon cache keeps an exe's old icon after the exe changes
        icon = Path(__file__).parent / "data" / "brand" / ("teknoarcade.ico" if os_name == "windows" else "window_icon_256.png")
        shortcut(icon, log)
    except (OSError, subprocess.SubprocessError) as e:
        problems.append(f"shortcut: {e}")
    return problems


def shortcut(icon: Path | None = None, log=print) -> Path | None:
    """The desktop entry that opens the menu (Windows: Desktop\\TeknoArcade.lnk; Linux: an applications
    entry), made once: one already there is the user's and stays."""
    py = Path(sys.executable)
    if host_os() == "windows":
        # shortcut: a Desktop moved by OneDrive isn't found here (reported as a problem), use the shell folder then
        link = Path.home() / "Desktop" / "TeknoArcade.lnk"
        if link.exists():
            return None
        pyw = py.with_name("pythonw.exe") if py.with_name("pythonw.exe").exists() else py
        q = ps_quote
        script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(link)});"
                  f"$s.TargetPath={q(pyw)};$s.Arguments='-m teknoarcade menu';"
                  f"$s.WorkingDirectory={q(Path(__file__).resolve().parents[1])};"
                  + (f"$s.IconLocation={q(icon)};" if icon else "") + "$s.Save()")
        subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True, timeout=30)
    else:
        link = Path.home() / ".local/share/applications/teknoarcade.desktop"
        if link.exists():
            return None
        link.parent.mkdir(parents=True, exist_ok=True)
        link.write_text("[Desktop Entry]\nType=Application\nName=TeknoArcade\n"
                        f"Exec={py} -m teknoarcade menu\n" + (f"Icon={icon}\n" if icon else "") + "Categories=Game;\n", encoding="utf-8")
    log(f"shortcut: {link}")
    return link


def update_self(repo: Path) -> bool:
    """Bring the TeknoArcade checkout up to date; True when that changed it. Its own branch only: the
    repository's other branches hold menu builds, a long download."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
                              timeout=60).stdout.strip()
    before = git("rev-parse", "HEAD")
    git("pull", "--ff-only", "--no-tags", "origin", git("rev-parse", "--abbrev-ref", "HEAD"))
    return git("rev-parse", "HEAD") != before


def lan_rules(exes: list[Path]) -> list[str]:
    """Windows Firewall rules letting each emulator take part in a linked (LAN) game."""
    return [f'netsh advfirewall firewall add rule name="TeknoArcade {e.stem}" dir=in action=allow '
            f'program="{e}" enable=yes profile=private' for e in exes]


def allow_lan(log=print) -> list[str]:
    """Add the firewall rules for every installed emulator, with one administrator prompt (Windows)."""
    if host_os() != "windows":
        log("Linux: nothing to do unless you run a firewall; allow the emulators there.")
        return []
    exes = []
    for emu_id, emu in load_data("emulators.yaml").items():
        try:
            exes.append(find_exe(emu_id, emu, "windows"))
        except LaunchError:
            pass
    script = data_home() / "lan-rules.cmd"
    script.write_text("\r\n".join(lan_rules(exes)) + "\r\n", encoding="utf-8")
    cmd_args = ps_quote('/c ""' + str(script) + '""')
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Start-Process cmd -ArgumentList {cmd_args} -Verb RunAs -Wait"], check=True)
    return [e.stem for e in exes]
