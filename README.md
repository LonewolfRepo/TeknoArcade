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

Not yet: the arcade panel layout for the newer standalone emulators (they use their own pad defaults),
Linux emulator downloads, and real cabinet I/O boards.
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

Every player has a stick, 8 buttons, Start and Coin, numbered like MAME and I-PAC panels.
Button N is the game's own button N (Punch, Attack...); 2- and 3-button games use the top row.

```
stick   B1 B2 B3 (B7)      top row
        B4 B5 B6 (B8)      bottom row
```

| | B1 | B2 | B3 | B4 | B5 | B6 | B7 | B8 | Start | Coin |
|---|---|---|---|---|---|---|---|---|---|---|
| Pad / gamepad panel | X | Y | RB | A | B | RT | LB | LT | Start | Back |
| Player 1 keys (+ arrows) | L Ctrl | L Alt | Space | L Shift | Z | X | C | V | 1 | 5 |
| Player 2 keys (+ R F D G) | A | S | Q | W | I | K | J | L | 2 | 6 |

Players 3 and 4 use pads. Keyboard encoders (I-PAC, Arcade1Up panels modded with one) send these
MAME keys as they are. Exit: Esc, or Coin + Start on a pad. On for every game; a profile with
`controls: native` keeps its emulator's own controls (racing games, whose pedals and wheel the
loader maps itself).

Settings > Controllers in the menu is a full-screen, pad-driven screen: set up a
controller by pressing each button (pads become standard SDL gamepads for every emulator), or
change keys for all emulators, one emulator, or one game. Translated today for RetroArch (all players),
windowsarcadeloader (`--profile` layer), MAME (a `-ctrlr` file, plus its own cfg folder so another frontend's remaps stay out),
Supermodel, Flycast (NAOMI/Atomiswave), segatools (coin, service, test, card) and spice2x (player 1 keys); pads reach every SDL-based emulator.

### Driving games on a pad

Left stick steers, the right trigger is gas, the left trigger is brake; shifting is on RB / LB where the game has it.

| | Xbox | PlayStation, Switch |
|---|---|---|
| windowsarcadeloader | yes | yes |
| Supermodel | yes | yes (a build from March 2025 or later) |
| Flycast (NAOMI) | yes | yes |
| MAME on Windows | yes | yes; gas and brake are on/off |
| segatools (Initial D Zero), spice2x (Road Fighters 3D) | yes | through Steam Input or DS4Windows |

A Switch pad's own triggers are on/off, so its gas and brake are too. A wheel calibrated in Settings comes before
the pad in Supermodel; a wheel set up only in Supermodel's own screen is replaced by the pad (put its lines under
`emulator_settings: {supermodel: ...}` in settings.yaml to keep it).

## Force feedback, outputs and lightguns

`feedback` in settings.yaml (the controls screen's "Force feedback & outputs" card) reaches
every emulator that has these: windowsarcadeloader (wheel force feedback and strength, guns,
network outputs), MAME (`-output network`) and Supermodel (`-force-feedback`, `-outputs=win`).
Outputs use MAME's network protocol on TCP 8000, so MAMEHooker or BackForceFeeder can drive
real lamps and solenoids. `teknoarcade outputs` (or "Watch outputs live" on the card) shows a
running game's lamps, recoil and force feedback on screen, and `--serial COM3` forwards each
change as `name=value` lines to an LED board such as an Arduino (needs `pip install pyserial`).
FFB Arcade Plugin and Output Blaster are not bundled: their licenses are not confirmed open.

## Using ES-DE as the menu

`teknoarcade menu` refreshes the systems and opens ES-DE (found like an emulator: `emulator_dirs: {es-de: ...}`).
`teknoarcade esde` writes ES-DE's `custom_systems/es_systems.xml` so that every system launches
through `teknoarcade launch <file> --system <id>`. A game that was scanned uses its profile.

## Hotkeys and extras

- Pause: P, or Coin + B1 on a pad (RetroArch, MAME). MAME's menu: Tab, or Coin + B7. Exit: Esc, or Coin + Start.
- Trackballs and spinners (USB mice on a panel) drive MAME's trackball, dial and paddle games.
- Cheats, per game (Game settings): MAME with its cheat.7z in MAME's folder; RetroArch with your
  `<data>/cheats/<core>/<game>.cht`.
- Patches (a game's Patches page, or Settings > Patches): new looks and rules, replaced files, cheats, frames and button layouts, made by anyone.
  The Addons tab lists places to get them. How to make one, and an addon: [docs/addons.md](docs/addons.md).
- Linked cabinets: Settings > Updates & Help > Linked Cabinets (LAN) lets every installed emulator through the Windows firewall.
- Settings shows "Update available!" when GitHub has a newer TeknoArcade.
- NAOMI and Atomiswave games in Flycast get the same panel keys.
- Discord status while playing: Settings > Players > Show My Game In Discord.
- Achievements from RetroAchievements.org in RetroArch's games, with an account for each player (Settings > Players).
- Save Backup (Settings > Players): saves are copied to a folder after each game; go back to an older one, or bring everything to a new PC.

## Installing emulators

```
teknoarcade install            # every missing emulator with an official download, RetroArch cores, game tiles
teknoarcade install mame       # just one
```

Downloads come from each project's official releases into `<data>/emulators/<id>/`. Emulators you
already have elsewhere are used as they are (`emulator_dirs` in settings.yaml). On Linux the
emulators that publish an AppImage are installed the same way; use your package manager for the rest. The menu uses TeknoArcade's own game screens (a stock ES-DE gets the Elementerial theme's tile grid) unless you picked a theme.

## Game library with art

```
teknoarcade library add "D:/Games/NES ROMS"   # any folder; games are linked, never copied or changed
teknoarcade library sync                       # new games into the menu, plus missing art
```

Also in the settings screen under **Game library**. Systems come from the file type or the folder
name (`NES ROMS`, `Genesis`, `MAME`...); a folder holding a `.windowsloader` file is one PC arcade game.
Box art, screenshots and title screens come from [libretro-thumbnails](https://github.com/libretro-thumbnails)
by game name into ES-DE's `downloaded_media`. `teknoarcade menu` refreshes both before it opens.

- Games of several discs (`... (Disc 1).chd`) become one game with a playlist; it starts with the disc you stopped at, or
  another. In RetroArch, change the disc with Coin + Up, Coin + Right, Coin + Up (keyboard: Home, End, Home).
- Files it can't name for sure wait in Settings > Games > Library Check-Up > Which Game Is It?: choose the game, its
  system, or hide the file. Files are never renamed or moved.
- Settings > Games > Your Stores finds installed games of Steam, Epic, GOG, Battle.net, Ubisoft, EA and others. Games you own
  but haven't installed are on Discover (Steam's need your own free Steam key).
- Settings > Menu & Theme > Layout: covers beside the game's details, a wall of covers, a list of names, or one game at a time.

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
