"""teknoarcade command line: scan a library, list games and emulators, launch a game."""
from __future__ import annotations

import argparse
import shlex
import sys
from pathlib import Path

from . import esde, launcher, scanner


def main(argv: list[str] | None = None) -> int:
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
    sub.add_parser("controls", help="full-screen controls screen (needs: pip install teknoarcade[ui])")
    ep = sub.add_parser("esde", help="write ES-DE's custom systems file so ES-DE launches games through TeknoArcade")
    ep.add_argument("--out", help=f"default: {esde.default_path()}")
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
                print(f"{emu_id:22} {emu['ship']:14} {emu['license'][:28]:30} {status}")
        elif args.cmd == "controls":
            from . import controls_ui
            return controls_ui.main()
        elif args.cmd == "esde":
            print(f"wrote {esde.write(args.out)}")
        elif args.cmd == "launch":
            path = Path(args.profile)
            if path.suffix.lower() in (".yaml", ".yml") or not path.exists():
                if not path.exists():
                    path = profiles_dir / f"{args.profile}.yaml"
                profile = launcher.load_profile(path)
            else:
                profile = scanner.profile_for_file(path, args.system, profiles_dir)
            launch = launcher.prepare(profile)
            for w in launch.warnings:
                print(f"warning: {w}", file=sys.stderr)
            if args.dry_run:
                print("cwd:", launch.cwd or ".")
                for k, v in launch.env.items():
                    print(f"env: {k}={v}")
                print("cmd:", shlex.join(launch.cmd))
                for f, content in launch.files.items():
                    print(f"--- {f}\n{content}", end="")
                return 0
            return launcher.run(launch)
    except launcher.LaunchError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
