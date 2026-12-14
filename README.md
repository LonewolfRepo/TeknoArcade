# TeknoArcade

A free, open-source, controller-first launcher for arcade and console games on Linux and Windows,
later shipped as a bootable OS image. It aims to cover what Batocera, RetroBat and TeknoParrot
run, with open emulators and loaders only. No subscription and no TeknoParrot code.

Design and system matrix: see the project doc "TeknoArcade: system matrix and architecture".

## Status: backend prototype (step 2)

What exists:

- `teknoarcade/data/systems.yaml`: systems, file types and default emulator.
- `teknoarcade/data/emulators.yaml`: emulators and loaders, with license, whether we may bundle
  it, the launch command template, the config file it reads and whether it needs Wine.
- `teknoarcade/launcher.py`: turns a game profile into a command, writes the emulator's config
  (merged into an existing file after a one-time `.orig` backup) and runs Windows-only loaders
  through Wine with one prefix per game.
- `teknoarcade/scanner.py`: finds games in a Batocera-style `roms/<system>/` library.
- `examples/profiles/`: the 10 prototype games.

Not yet: downloading emulators (they are looked up in `<data>/emulators/<id>/` or on `PATH`),
the frontend, and a full controller-mapping layer (only Supermodel gets pad mappings today).
Entries marked `verified: false` have launch arguments still to check against the tool's docs.

## Use

```sh
pip install -e .[test]
teknoarcade scan ~/roms                 # writes profiles to the data folder
teknoarcade list
teknoarcade emulators                   # what is installed, and each license
teknoarcade launch street-fighter-ii --dry-run
pytest
```

Emulators you already have elsewhere: list their folders in `<data>/settings.yaml`, e.g.
`emulator_dirs: {retroarch: C:/path/to/retroarch}`.

Settings for one emulator across all games (controls included) go under `emulator_settings`
in the same file, using that emulator's own config keys; a game's profile can override them
in its `settings`:

```yaml
emulator_settings:
  retroarch: {input_player1_a: x, input_player1_b: z}
```

Data folder: `~/.local/share/teknoarcade` on Linux, `%APPDATA%\TeknoArcade` on Windows,
or `$TEKNOARCADE_HOME`.

## Controls: one arcade panel for every emulator

Every player (1 to 4) has a stick and 8 buttons, plus Start and Coin. Each button sits on a fixed
gamepad position, so a pad, an arcade panel (Arcade1Up with a USB encoder, zero-delay, I-PAC) and
a keyboard mean the same thing in every emulator:

| Panel | Top row | | | | Bottom row | | | |
|---|---|---|---|---|---|---|---|---|
| Button | B1 | B2 | B3 | B4 | B5 | B6 | B7 | B8 |
| Gamepad | X (west) | Y (north) | R1 | L1 | A (south) | B (east) | R2 | L2 |
| P1 keys | L Ctrl | L Alt | Space | C | L Shift | Z | X | V |

Six-button games use B1-B3 and B5-B7. Start/Coin: 1/5 for player 1, 2/6, 3/7, 4/8. Keys are
MAME's, which keyboard encoders send. Exit: Esc, or Coin + Start on a pad.

`teknoarcade controls` (needs `pip install -e .[ui]`) is a full-screen, pad-driven screen: set up a
controller by pressing each button (pads become standard SDL gamepads for every emulator), or
change keys for all emulators, one emulator, or one game. Until you change something, each
emulator keeps its own defaults. Translated today for RetroArch (all players) and
windowsarcadeloader (`--profile` layer); pads reach every SDL-based emulator.

## Using ES-DE as the menu

`teknoarcade esde` writes ES-DE's `custom_systems/es_systems.xml` so that every system launches
through `teknoarcade launch <file> --system <id>`. A game that was scanned uses its profile.

## windowsarcadeloader on Windows (tested on TMNT)

- Keep the release's `payloads` folder where `arcade-launcher.exe` expects it (`dist\payloads`).
- Run a game from a copy of the dump under TeknoArcade, never from the original. Files that get
  patched must be real copies, not hard links into the original.
- TMNT: Windows WAL does not load its input bridge. Build the patch with
  `tools/build-tmnt-patch-win.sh <wal checkout> tmnt-patch.zip`, then run
  `apply-tmnt-patch.bat "<game copy>"`. Keep the dump's BepInEx folder: the bridge needs it.
- Full screen on a scaled display: add a WAL user profile, e.g.
  `userprofiles/rawthrills/<game>.yaml` next to WAL, that sets full screen at the desktop size.

## Rules

- No game files, BIOS or firmware are ever shipped. Users supply their own dumps.
- Closed tools (JConfig, RConfig, micetools, GameLoader All RH) are launched if the user
  installs them, never redistributed.
- Loaders emulate cabinet hardware; nothing here patches out copy protection.

License: GPL-3.0-or-later.
