# Patches and addons

In the menu, a **patch** changes a game (or the menu: a theme), and an **addon** is a list of patches and themes at a web
address, installed on the Addons tab. The files kept their first names, and so does this page: what it calls an addon is a
patch in the menu, and a store is an addon there.

An addon is a folder (or a zip of one) that changes a game, a system's games or every game. Put it in
TeknoArcade's `addons` folder (Settings > Patches > Open The Patches Folder), then switch it on in the menu.
Addons are data: one that holds a program (`.exe`, `.dll`, a script) is refused. Your original game files are never
changed; replaced files are put back when the addon is off.

## Making one

Open a game's Patches page and choose **Make A Patch For This Game**. It creates the folder with this file filled in:

```yaml
# addon.yaml
name: Red Armor
author: You
version: "1.0"
category: Gameplay            # Gameplay, Cheats, Controls, Look And Sound, Cabinet
description: A new color for the armor.
system: nes                   # leave out for every system
game: Castlevania             # leave out for every game
game_checksum: "1a2b3c4d"     # optional: only for this copy of the game (CRC-32, in quotes)
patch: red-armor.ips
```

An addon has one or more of these parts:

| Part | What it does | Games |
|---|---|---|
| `patch: file.ips` | Applies an IPS, BPS or UPS patch in memory. The patched game keeps its own saves | RetroArch |
| `files: folder` | Replaces the game's files; the folder is laid out as the game's | PC Arcade |
| `cheat: file.cht` | Switches on the cheats in a RetroArch cheat file | RetroArch |
| `frame: file.png` | A picture around the screen, 1920x1080 with a clear middle | RetroArch |
| `dips: {Difficulty: Hard}` | Operator switches, by MAME's own names | MAME |
| `buttons: {b2: b4}` | Panel button 2 acts as the game's button 4 (and 4 as 2) | Every emulator TeknoArcade sets the controls of |
| `aim: {up: b2, down: b4, left: b1, right: b5}` | Twin stick: player 2's stick presses these buttons of player 1. Keyboard encoder panels only; MAME's two-stick games need no addon | As above |
| `guide: {controls: {stick: Move, b1: Jump}, tips: [[Jump + Attack, Special move]]}` | The How To Play screen: what the game's own buttons do, and up to 6 tips | Every game |
| `theme: {...}` | The menu's colors, see below | The menu |
| `settings: {retroarch: {crt: true}}` | A game profile's picture, sound, wheel and gun settings | See `SETTINGS` in `teknoarcade/addons.py` |
| `memory: [...]` | Changes bytes in the running game, see below | PC Arcade on Windows |

### Several changes in one addon

Put them under `options`, and each gets its own switch on the Patches page. An option takes the same parts as an addon.
Parts outside `options` are used whenever the addon is on.

```yaml
name: Castle Remix
system: nes
game: Castlevania
options:
  red:   {name: Red Armor, description: A new color for the armor., patch: red.ips}
  lives: {name: Start With 30 Lives, cheat: lives.cht}
  night: {name: Night Colors, patch: night.ips, default: false}   # off until it is switched on
```

Up to 10 `.ips` patches can be on together. They are applied in the order of the list, so make sure they don't change the
same bytes. `.bps` and `.ups` patches fit only the original game, so one of them can't be on with another patch.
All of an addon's options share its saves.

### Menu themes

```yaml
name: Midnight Blue
author: You
version: "1.0"
category: Look And Sound
description: Dark blue with a green highlight.
theme: {background: "#0b1a2c", surface: "#1d3a5c", accent: "#0f766e", accent_end: "#2563eb", picture: sky.png}
```

`background` is the darkest color, `surface` the lightest one of boxes and buttons, and the highlight goes from `accent` to
`accent_end`. All must be dark enough for the menu's white text. `picture` (PNG or JPEG, optional) is shown darkened behind
the pages. A theme changes nothing else, and is chosen in Settings > Menu & Theme, or for one player in
Settings > Players.

### Memory

```yaml
memory:
  - {at: 0x1a2b0, was: "0A", to: "14"}                       # in the game's exe
  - {module: game.dll, at: 0x400, was: "74 05", to: "90 90"}  # in a DLL from the game's folder
```

`at` counts bytes from where the exe or DLL starts in memory. All lines are written together, once each finds its `was`
bytes, or none is. TeknoArcade looks for them for a minute from the start, and only in the game it started. A change to
something the game does in its very first moments may come too late. Settings > Updates & Help > Troubleshooting shows the last
start's log, which says whether the change was made. TeknoArcade ships no memory addons.

The closest addon wins: a game's own, then its system's, then every game's. The game's own settings win over all of them.
One game patch, one frame and one button layout can be on at a time.

## Making a store

A store is one JSON file on any `https://` address. Add its address on the Addons tab with Add By Address.

```json
{"format": 1, "name": "Arcade Friends", "version": "1.0", "author": "You", "description": "Small fixes.", "entries": [
  {"kind": "addon", "id": "red-armor", "name": "Red Armor", "author": "You", "version": "1.0",
   "category": "Gameplay", "description": "A new color for the armor.", "system": "nes", "game": "Castlevania",
   "url": "red-armor.zip", "sha256": "<the zip's SHA-256>"}]}
```

A menu theme's entry has its four colors under `theme` as well, for the preview.

`version`, `author` and `description` at the top are optional and shown on the Addons tab. The Community tab lists the
entries of kind `source` in an official list: `{"kind": "source", "url": "https://...", "name": "...", "version": "...",
"author": "...", "description": "...", "gives": ["Patches", "Themes"]}`. The official lists are in
[teknoarcade/data/official.yaml](../teknoarcade/data/official.yaml).

`id` uses small letters, digits, `.`, `_` and `-`. `url` may be relative to the list. Its `options` are not listed there. Entries of a `kind` this
version doesn't know are skipped. Share only what you are allowed to share: no game content.

### Games and related lists

A list can also tell about games, for Discover and for the More page of a game:

```json
{"kind": "game", "id": "nes.robo-yard", "name": "Robo Yard", "system": "nes", "year": 2025, "players": "1-2",
 "rating": 4.6, "genres": ["Puzzle"], "maker": "You", "description": "...", "cover": "robo.png",
 "screenshots": ["1.png"], "trailers": [{"name": "Trailer", "url": "https://...", "picture": "t.png"}],
 "downloads": [{"name": "Version 1.2", "url": "robo.nes", "size": 40976, "sha256": "..."}]},
{"kind": "list", "name": "Newest", "games": ["nes.robo-yard"]},
{"kind": "related", "name": "More Like This", "for": ["nes.robo-yard"], "games": ["nes.other-game"]},
{"kind": "order", "name": "Play Order", "games": ["nes.robo-yard", "nes.robo-yard-2"]}
```

`system` is one of [systems.yaml](../teknoarcade/data/systems.yaml), `rating` goes to 5, and pictures are PNG, JPEG or WebP
on `https://` (relative to the list if you like). A game's `id` is its system and name; games in the user's library are found
by name. `related` shows on the More page of the games in `for`, `order` on that of every game in it, numbered. The games
named there must be in this list or in another installed one. Trailers open in the browser. The address of a list isn't told
which game someone looks at, but the pictures' addresses are asked for when they are shown.

Discover shows each `list` as a row of covers, with View All behind it.

`downloads` puts Get This Game on the page of a game the user doesn't have. It is for games you made, or may give away. Each
one is a single file on `https://` with an ending its system plays (a disc game as `.chd`) and its SHA-256: a file that isn't the
one listed is thrown away. `name` tells versions apart, `size` is in bytes; both can be left out. The file goes in the system's
folder, named after the game (for arcade systems it keeps its own name, which MAME needs), and the menu shows Play. PC games
can't be offered this way, because their files would start programs on the user's computer.

### Authors

The menu's author page shows everything with the same `author`: patches, themes and game lists (a `list` may name its own,
else it is the addon's). An author is only a name, so use the same one everywhere. Follow gathers an author's work on
Discover under Authors I Follow; that stays on the user's computer.

### IGDB

IGDB on the Addons tab gives the same for most games. It needs a key. TeknoArcade's own stays on a small server
([igdb-server](../igdb-server/README.md)) that asks IGDB for the app and writes nothing down about who asks. Its address is `SERVER` in
[igdb.py](../teknoarcade/igdb.py). While that is empty, each user types a free key of their own: register an application at
[dev.twitch.tv](https://dev.twitch.tv/console/apps/create) (client type Confidential) and type its Client ID and Client
Secret when you choose Install. They are kept in TeknoArcade's settings.yaml on your computer, and IGDB sees the systems and
games you open on Discover and on More pages. IGDB is free for non-commercial use.
