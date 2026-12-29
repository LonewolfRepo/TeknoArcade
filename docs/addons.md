# Addons

An addon is a folder (or a zip of one) that changes a game, a system's games or every game. Put it in
TeknoArcade's `addons` folder (Settings > Games > Addons > Open The Addons Folder), then switch it on in the menu.
Addons are data: one that holds a program (`.exe`, `.dll`, a script) is refused. Your original game files are never
changed; replaced files are put back when the addon is off.

## Making one

Open a game's Addons page and choose **Make An Addon For This Game**. It creates the folder with this file filled in:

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
| `settings: {retroarch: {crt: true}}` | A game profile's picture, sound, wheel and gun settings | See `SETTINGS` in `teknoarcade/addons.py` |

The closest addon wins: a game's own, then its system's, then every game's. The game's own settings win over all of them.
One game patch, one frame and one button layout can be on at a time.

## Making a store

A store is one JSON file on any `https://` address. Add its address under Addon Store > Your Stores.

```json
{"format": 1, "name": "Arcade Friends", "entries": [
  {"kind": "addon", "id": "red-armor", "name": "Red Armor", "author": "You", "version": "1.0",
   "category": "Gameplay", "description": "A new color for the armor.", "system": "nes", "game": "Castlevania",
   "url": "red-armor.zip", "sha256": "<the zip's SHA-256>"}]}
```

`id` uses small letters, digits, `.`, `_` and `-`. `url` may be relative to the list. Entries of a `kind` this
version doesn't know are skipped. Share only what you are allowed to share: no game content.
