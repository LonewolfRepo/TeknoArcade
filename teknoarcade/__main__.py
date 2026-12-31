"""teknoarcade command line: scan a library, list games and emulators, launch a game."""
from __future__ import annotations

import argparse
import shlex
import sys
import zipfile
import time
from pathlib import Path

from . import esde, launcher, library, scanner, stores


def profile_names(profiles_dir: Path) -> dict[str, str]:
    """Game file stem -> the name its profile gives, for ES-DE's list."""
    names = {}
    for p in profiles_dir.glob("*.yaml"):
        try:
            prof = launcher.load_profile(p)
        except (launcher.LaunchError, OSError, ValueError):
            continue
        if prof.get("rom"):
            names[Path(prof["rom"]).stem] = prof["name"]
    return names


def ask_install(game: str, key: str) -> bool:
    """The full-screen 'this game needs a runtime' prompt: True to install it now."""
    from . import runtimes
    try:
        from . import controls_ui
    except ImportError:
        print(f"{game} needs {runtimes.RUNTIMES[key]['name']}: install it with `teknoarcade runtimes`", file=sys.stderr)
        return False
    rt = runtimes.RUNTIMES[key]
    maker = rt["maker"].split()[0]
    how = ("TeknoArcade can switch it on in Windows (it comes from Windows Update)" if not rt["files"] else
           f"TeknoArcade can download it from {maker} (about {rt['size']}), check that {maker} signed it, and install it")
    scr = controls_ui.Screen()
    scr.message(f"{game} needs {'a' if maker != 'Microsoft' else 'a Microsoft'} runtime", [
        f"It needs {rt['name']}, a free runtime that this PC doesn't have yet.", "",
        f"{how}. Windows will ask you to allow the install. You only do this once; every game that needs it can use it.", "",
        "B4 (OK)  Install it now          B5 (Back)  Not now"])
    while (choice := scr.nav(timeout=120)) not in ("ok", "back"):
        pass
    controls_ui.pygame.quit()  # gone before the installer or the game: no frozen window left behind
    return choice == "ok"


def unknown_version(profile: dict) -> str | None:
    """The game's exe when windowsarcadeloader knows this game but not this copy's version (size and MD5)."""
    from . import verify
    import yaml
    loader = Path(profile["rom"])
    index_file = (library._wal_profiles() or Path("/nonexistent")) / "exe-index.yaml"
    if loader.suffix.lower() != ".windowsloader" or not index_file.is_file() or not loader.is_file():
        return None
    ok, why = verify.check_wal(yaml.safe_load(index_file.read_text(encoding="utf-8")) or [], loader)
    return verify.loader_exe(loader) if not ok and "differs from every known" in why else None


def version_ok(profile: dict) -> bool:
    """Before a game the loader doesn't know in this version: say it may stop at an error screen (Mario Kart DX's
    dongle check), Start anyway or Back. A Start anyway is kept for that copy, not asked again."""
    exe = unknown_version(profile)
    if not exe:
        return True
    import yaml
    from . import verify
    record = launcher.data_home() / "unknown-versions-ok.yaml"
    seen = (yaml.safe_load(record.read_text(encoding="utf-8")) or []) if record.is_file() else []
    digest = verify.md5(Path(profile["rom"]).parent / exe)
    if digest in seen:
        return True
    try:
        from . import controls_ui
    except ImportError:  # no full-screen prompt: say it, then start as before
        print(f"warning: the loader doesn't know this version of {profile['name']}; it may stop at an error screen",
              file=sys.stderr)
        return True
    exe_name = exe.replace("\\", "/").rsplit("/", 1)[-1]  # the loader file holds a Windows path
    scr = controls_ui.Screen()
    scr.message(f"This version of {profile['name']} isn't supported", [
        f"The arcade loader knows {profile['name']}, but not this copy's version of {exe_name}.", "",
        "It may stop at an error screen, such as a missing dongle or a crash. A version the loader supports works best.", "",
        "B4 (OK)  Start anyway          B5 (Back)  Back to the menu"])
    while (choice := scr.nav(timeout=120)) not in ("ok", "back"):
        pass
    controls_ui.pygame.quit()
    if choice == "ok":
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(yaml.safe_dump(seen + [digest]), encoding="utf-8")
    return choice == "ok"


def install_or_stop(game: str, key: str) -> None:
    """Install a runtime the user said yes to; when it doesn't take, stop before a game that would hang without it."""
    from . import runtimes
    if not runtimes.install(key):
        raise launcher.LaunchError(
            f"{runtimes.RUNTIMES[key]['name']} didn't install, so {game} wasn't started. "
            f"If Windows asked to allow the install, it needs a Yes. The details are in "
            f"{launcher.data_home() / 'logs' / 'runtimes.log'}.")


def show_error(title: str, log: Path | None, reason: str = "") -> None:
    """Full screen, so a failure started from the menu isn't a silent flash back to it."""
    lines = [reason] if reason else []
    if log and log.exists():
        lines += log.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]
    print(f"{title}: " + " | ".join(lines), file=sys.stderr)
    try:
        from . import controls_ui
    except ImportError:
        return  # no pygame: the message above is all
    scr = controls_ui.Screen()
    scr.message(title, [*lines,
                        "", "Press any button to go back. Settings > Updates & Help > Troubleshooting has the details."])
    scr.nav(timeout=60)  # never leaves the menu waiting on a screen nobody sees
    controls_ui.pygame.quit()


def sync_library(systems_file: Path, roms: str | None, names: dict, art: bool, only: str | None = None) -> None:
    """New games from the library folders (or only one) into ES-DE's ROM folder, its lists, then missing art
    (for one folder: only its games' systems)."""
    roms = Path(roms) if roms else library.settings()["roms"]
    added = library.sync(roms, only=only)
    print(f"{len(added)} new games")
    path = esde.write(systems_file, roms, names)
    if art and (added or not only):
        saved = library.fetch_art(roms, path.parent.parent / "downloaded_media", names, log=lambda m: None,
                                  systems={sid for sid, _ in added} if only else None)
        saved += stores.fetch_art(roms, path.parent.parent / "downloaded_media", log=lambda m: None)
        print(f"{saved} new pictures")


def fill_gaps(data: Path, roms: Path, names: dict) -> None:
    """While the menu is open: logos, then what IGDB knows about games without a description or pictures."""
    from . import igdb
    library.fetch_art(roms, data / "downloaded_media", names, log=lambda m: None, art=library.LOGOS)
    if igdb.on():
        igdb.fill(data)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["settings-api"]:  # the menu's Settings pages (our ES-DE build): see settings_api
        from . import settings_api
        return settings_api.main(argv[1:])
    ap = argparse.ArgumentParser(prog="teknoarcade")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="find games under a Batocera-style roms folder and write profiles")
    s.add_argument("root")
    sub.add_parser("list", help="list game profiles")
    sub.add_parser("emulators", help="list emulators, their license and whether they are installed")
    lp = sub.add_parser("launch", help="start a game from its profile")
    lp.add_argument("profile", help="profile file, a profile id from the profiles folder, or a game file")
    lp.add_argument("--system", help="system of a game file (default: its folder name)")
    lp.add_argument("--dry-run", action="store_true", help="print the command and config files, start nothing")
    lp.add_argument("--test-menu", action="store_true", help="start in the cabinet's test (operator) menu")
    lp.add_argument("--show-errors", action="store_true", help="a full-screen message when the game fails (the menu's)")
    sub.add_parser("controls", help="Settings are in the menu now: says how to open them")
    sub.add_parser("settings", help="Settings are in the menu now: says how to open them")
    op = sub.add_parser("outputs", help="show a game's lamps, recoil and force feedback live (MAME network outputs)")
    op.add_argument("--port", type=int, help="default: settings feedback.outputs.port, else 8000")
    op.add_argument("--serial", help="also send each change to an LED board on this serial port (COM3, /dev/ttyACM0)")
    mp = sub.add_parser("menu", help="open the game menu (ES-DE) full screen, its systems refreshed first")
    mp.add_argument("--roms", help="the ROM folder ES-DE shows (default: settings library.roms)")
    sub.add_parser("update", help="update TeknoArcade itself (git pull)")
    ip = sub.add_parser("install", help="download missing emulators, RetroArch cores and the game-tiles theme")
    ip.add_argument("emulators", nargs="*", help="only these (default: every one with an official download)")
    sub.add_parser("runtimes", help="install the Windows runtimes games need (Visual C++, PhysX) that are missing")
    lb = sub.add_parser("library", help="your game folders in the menu, with covers, screenshots and title screens")
    lsub = lb.add_subparsers(dest="action", required=True)
    la = lsub.add_parser("add", help="add a game folder (your original game files are never changed)")
    la.add_argument("folder")
    ls = lsub.add_parser("sync", help="bring new games into the menu and download missing art")
    ls.add_argument("--no-art", action="store_true")
    ep = sub.add_parser("esde", help="write ES-DE's custom systems file so ES-DE launches games through TeknoArcade")
    ep.add_argument("--out", help=f"default: {esde.default_path()}")
    ep.add_argument("--roms", help="ES-DE's ROM folder: adds the TeknoArcade settings entries there")
    vp = sub.add_parser("verify", help="check game files: MAME sets, windowsarcadeloader dumps, readable ROMs")
    vp.add_argument("games", nargs="*", help="game files or profile ids (default: every game in the ROM folder)")
    args = ap.parse_args(argv)

    profiles_dir = launcher.data_home() / "profiles"
    try:
        if args.cmd == "scan":
            games = scanner.scan(args.root)
            written = scanner.write_profiles(games, profiles_dir)
            print(f"found {len(games)} games, wrote {len(written)} new profiles to {profiles_dir}")
        elif args.cmd == "list":
            for p in sorted(profiles_dir.glob("*.yaml")):
                prof = launcher.load_profile(p)
                print(f"{p.stem:40} {prof['system']:14} {prof['name']}")
        elif args.cmd == "emulators":
            os_name = launcher.host_os()
            for emu_id, emu in launcher.load_data("emulators.yaml").items():
                try:
                    status = str(launcher.find_exe(emu_id, emu, os_name))
                except launcher.LaunchError:
                    status = "not installed"
                print(f"{emu_id:22} {emu['ship']:14} {emu['license']:30} {status}")
        elif args.cmd in ("controls", "settings"):
            print("Settings are inside the menu now: start it (python -m teknoarcade menu) and open the Settings tile.")
            return 0
        elif args.cmd == "outputs":
            from . import feedback, outputs
            port = args.port or feedback.resolve({}, launcher.user_settings())["outputs"]["port"]
            sink = outputs.serial_sink(args.serial) if args.serial else None
            return outputs.view(outputs.Hub(port=int(port), on_change=sink).start())
        elif args.cmd == "menu":
            held = esde.only_one(launcher.data_home() / "menu.lock")  # freed when this process ends
            if not held:
                print("TeknoArcade is already open.")
                return 0
            try:
                exe = launcher.find_exe("es-de", launcher.load_data("emulators.yaml")["es-de"], launcher.host_os())
            except launcher.LaunchError as e:
                raise launcher.LaunchError(f"{e}. Install it with: teknoarcade install es-de") from e
            sync_library(esde.default_path(exe), args.roms, profile_names(profiles_dir), art=True)
            try:  # a fresh install: the tile theme comes from its own site (we may not ship it)
                from .installer import install_theme
                install_theme(exe)
            except (OSError, zipfile.BadZipFile) as e:
                print(f"theme: {e}", file=sys.stderr)
            esde.brand(exe)
            esde.retitle()
            from .installer import esde_settings_file, own_theme
            esde.collections(esde_settings_file(exe), ("all", "favorites", "recent") if own_theme(exe) else ("all", "favorites"))
            esde.set_command(esde_settings_file(exe))
            esde.customize(esde.default_path(exe).parent.parent / "themes" / "elementerial-es-de")
            import threading
            threading.Thread(target=fill_gaps, daemon=True, args=(  # ends with the menu, goes on at the next start
                esde.default_path(exe).parent.parent, Path(args.roms) if args.roms else library.settings()["roms"],
                profile_names(profiles_dir))).start()
            return launcher.run(launcher.Launch(cmd=[str(exe)], cwd=str(exe.parent), env={}),
                                  log=launcher.log_path().with_name("menu.log"))  # keeps the last game's log
        elif args.cmd == "update":
            import subprocess
            repo = Path(__file__).resolve().parent.parent
            if not (repo / ".git").exists():
                print("installed as a package: pip install --upgrade teknoarcade", file=sys.stderr)
                return 1
            return subprocess.call(["git", "-C", str(repo), "pull", "--ff-only"])
        elif args.cmd == "install":
            from . import installer
            problems = installer.setup(args.emulators)
            for p in problems:
                print(f"not installed: {p}", file=sys.stderr)
            return 1 if problems else 0
        elif args.cmd == "runtimes":
            from . import runtimes
            keys = [k for k in ("vcrun2005", "vcrun2008", "vcrun2022", "physx") if not runtimes.installed(k)]
            return 0 if all([runtimes.install(k, print) for k in keys]) else 1
        elif args.cmd == "library":
            if args.action == "add":
                library.add_folder(args.folder)
                print(f"added {args.folder}")
            try:
                exe = launcher.find_exe("es-de", launcher.load_data("emulators.yaml")["es-de"], launcher.host_os())
            except launcher.LaunchError:
                exe = None
            sync_library(esde.default_path(exe), None, profile_names(profiles_dir),
                         art=not getattr(args, "no_art", False))
        elif args.cmd == "verify":
            from . import verify
            results = verify.verify(args.games)
            for _, line in results:
                print(line)
            return 0 if all(ok for ok, _ in results) else 1
        elif args.cmd == "esde":
            print(f"wrote {esde.write(args.out, args.roms, profile_names(profiles_dir))}")
        elif args.cmd == "launch":
            path = Path(args.profile)
            if path.suffix.lower() == stores.EXT:  # a Steam, GOG or itch.io game: its store starts it
                return stores.launch(path)
            if path.suffix.lower() in (".yaml", ".yml") or not path.exists():
                if not path.exists():
                    path = profiles_dir / f"{args.profile}.yaml"
                profile = launcher.load_profile(path)
            else:
                profile = scanner.profile_for_file(path, args.system, profiles_dir)
            if profile["system"] == "windows-arcade" and profile.get("rom"):
                from . import runtimes
                dump = Path(profile["rom"]).parent
                verbs = library.wal_profile(dump)["tricks"] + runtimes.remembered(profile["id"])
                for key in runtimes.missing(verbs, dump) if args.show_errors else []:
                    if ask_install(profile["name"], key):
                        install_or_stop(profile["name"], key)
                if args.show_errors and not version_ok(profile):
                    return 0
                missing = library.fill_extras(dump)
                if missing:
                    name = missing[0].rsplit("/", 1)[-1]
                    what = library.EXTRA_INFO.get(name.lower(), "a file its loader needs")
                    more = f" (and {len(missing) - 1} more)" if len(missing) > 1 else ""
                    raise launcher.LaunchError(
                        f"{profile['name']} needs {name}{more}, {what}. This copy of the game doesn't have it. "
                        f"Put it in {library.extras_dir()} once, and every game that needs it will find it there.")
            launch = launcher.prepare(profile, test_menu=args.test_menu)
            for w in launch.warnings:
                print(f"warning: {w}", file=sys.stderr)
            if args.dry_run:
                print("cwd:", launch.cwd or ".")
                for k, v in launch.env.items():
                    print(f"env: {k}={v}")
                print("cmd:", shlex.join(launch.cmd))
                for f, content in launch.files.items():
                    print(f"--- {f}\n{content.decode('latin-1') if isinstance(content, bytes) else content}", end="")
                return 0
            started = time.monotonic()
            presence = None
            client_id = (launcher.user_settings().get("discord") or {}).get("client_id")
            if client_id:
                from .discord import Presence
                presence = Presence(client_id)
                system = launcher.load_data("systems.yaml").get(profile["system"], {})
                presence.set(profile["name"], system.get("name", profile["system"]))
            try:
                code = launcher.run(launch)
            finally:
                if presence:
                    presence.close()
            if profile["system"] == "windows-arcade" and launcher.log_path().exists():
                from . import runtimes
                found = runtimes.from_log(launcher.log_path().read_text(encoding="utf-8", errors="replace"))
                runtimes.remember(profile["id"], found)
                for key in runtimes.missing(found, Path(profile["rom"]).parent) if args.show_errors else []:  # seen only once it ran: offer it now
                    if ask_install(profile["name"], key):
                        install_or_stop(profile["name"], key)
                        code = 0  # the error below would only repeat what was just fixed
            if code and time.monotonic() - started < 10 and args.show_errors:  # it never really started
                show_error(f"{profile['name']} did not start", launcher.log_path())
            return code
    except launcher.LaunchError as e:
        print(f"error: {e}", file=sys.stderr)
        if args.cmd == "launch" and args.show_errors:
            show_error("The game can't start", None, str(e))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
