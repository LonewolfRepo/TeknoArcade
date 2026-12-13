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

## Rules

- No game files, BIOS or firmware are ever shipped. Users supply their own dumps.
- Closed tools (JConfig, RConfig, micetools, GameLoader All RH) are launched if the user
  installs them, never redistributed.
- Loaders emulate cabinet hardware; nothing here patches out copy protection.

License: GPL-3.0-or-later.
