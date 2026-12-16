# TeknoParrot's game list vs TeknoArcade

Source: the public list at https://teknoparrot.com/en/Compatibility, fetched 2026-12-14: 2510 games.
Only the page's names, systems and TeknoParrot status were used. The full per-game result is in
`teknoparrot-games.csv` (name, tp_system, tp_status, route, verdict, matched_as).

How each game was checked, on a Windows PC with TeknoArcade's loaders installed:
- **Classic boards** (CPS, Neo Geo, ST-V, System 32, Namco, Konami, Taito, Midway...), **NAOMI/Atomiswave** and
  **Model 3**: the game's name is matched against MAME 0.289's game list (`-listxml` descriptions, pinball left out).
  MAME's list stands in for Flycast's (NAOMI/Atomiswave) and Supermodel's (Model 3), which use the same set names.
  Their own lists were not checked.
- **PC-based arcade** (Type X, NESiCA, RingEdge/Nu/ALLS, Raw Thrills, Namco ES, IT Nighthawk, Konami PC...): the name
  is matched against windowsarcadeloader's 449 game profiles, by name and id. Konami PC games that WAL lacks go to
  spice2x.
- **Other loaders**: each loader's own published game list, where it has one:
  - lindbergh-loader: the "Supported Games" table in its docs/guide.md.
  - pcsx2x6: the game pages on its website (Namco System 246/256).
  - xbased: the Chihiro games its README says play.
  - Dolphin: the wiki's Triforce compatibility list (Triforce support since Dolphin 2512).
  - rpcs3 (System 357/369), wangan-arcade-loader and RetroArch DOS/3DO publish no list, so their games stay "board only".

Verdicts:
- **runs**: the route exists and the game is in its list (exact name).
- **runs?**: matched by title only. Region or version tags differ, or the name only starts the same (e.g.
  "Akai Katana Shin for NESiCAxLive" = WAL's akai-katana-shin). Very likely right, but a few may pick the wrong version.
- **board only**: TeknoArcade supports the board, but the game isn't in that loader's list, or the list wasn't checked.
- **not in MAME**: the board runs on MAME, but this game isn't in MAME 0.289.
- **not supported**: no route at all.

Nothing was tested with real game files. "runs" means TeknoArcade has a loader that knows the game.

## Totals

| verdict | games |
|---|---:|
| runs | 1775 |
| runs? | 510 |
| board only | 151 |
| not in MAME | 47 |
| not supported | 27 |
| **total** | **2510** |

## By route

| route | total | runs | runs? | board only | not in MAME | not supported |
|---|---:|---:|---:|---:|---:|---:|
| mame | 1571 | 1134 | 390 |  | 47 |  |
| windowsarcadeloader | 395 | 224 | 73 | 98 |  |  |
| flycast | 341 | 341 |  |  |  |  |
| pcsx2x6 | 48 | 23 | 15 | 10 |  |  |
| lindbergh-loader | 43 | 15 | 28 |  |  |  |
| (none) | 27 |  |  |  |  | 27 |
| supermodel | 25 | 25 |  |  |  |  |
| rpcs3 | 19 |  |  | 19 |  |  |
| xbased | 14 | 6 | 4 | 4 |  |  |
| dolphin | 8 | 7 |  | 1 |  |  |
| spice2x | 7 |  |  | 7 |  |  |
| wangan-arcade-loader | 5 |  |  | 5 |  |  |
| retroarch (dos) | 4 |  |  | 4 |  |  |
| retroarch (3do) | 3 |  |  | 3 |  |  |

## Not supported (no route)

- RAW Thrills Linux PC Based: 10
- Raw Thrills Linux PC Based: 7
- ICE Linux PC Based: 3
- ICE/RT Linux PC Based: 2
- RT Linux PC Based: 1
- Linux PC Based: 1
- PAOKAI Linux PC Based: 1
- AirFrame Linux PC-Based: 1
- COASTAL Linux PC-Based: 1

All of these are Linux-based arcade PCs. windowsarcadeloader only runs Windows games.

## Not in MAME 0.289

- Virtuality SU2000: 9
- Sega ST-V (Titan): 6
- SNK Hyper Neo Geo 64: 4
- Sega System 32 / Multi 32: 4
- Virtuality SU3000: 3
- Taito Type Zero: 2
- Midway Vegas / Voodoo 3: 2
- Atari Flagstaff: 2
- Namco System 147: 1
- Midway Zeus II: 1
- Psikyo SH2: 1
- Taito Triple Screen: 1
- Taito Z: 1
- Incredible Technologies Eagle: 1
- Konami GTI Club: 1
- SNK Neo Geo MVS: 1
- Ritual Entertainmet/Activision Custom: 1
- Taito Type-X2: 1
- Sega Model 1: 1
- Namco System ES3: 1
- Taito Top Speed: 1
- Unknown: 1
- Namco System 21: 1

## Board only

- IT Nighthawk (windowsarcadeloader): 32
- Namco System 369 (rpcs3): 19
- SEGA ALLS (windowsarcadeloader): 5
- Namco N2 (wangan-arcade-loader): 5
- Namco ES1 (windowsarcadeloader): 5
- Namco System 256 (pcsx2x6): 5
- IGS PC-Based (windowsarcadeloader): 5
- PC-based (DOS32) (retroarch (dos)): 4
- Konami PC Based (spice2x): 4
- ICE PC Based (windowsarcadeloader): 4
- Sega Chihiro (xbased): 4
- Raw Thrills PC Based (windowsarcadeloader): 4
- Namco System 246 (pcsx2x6): 4
- Taito NESiCAxLive (windowsarcadeloader): 4
- Taito Type X4 (windowsarcadeloader): 3
- Gaelco PC Based (windowsarcadeloader): 3
- ICE / Play Mechanix VP101 (windowsarcadeloader): 3
- American Laser Games 3DO (retroarch (3do)): 3
- Global VR PC Based (windowsarcadeloader): 2
- Konami PC-Based (spice2x): 2
- SEGA ALLS UX (windowsarcadeloader): 2
- Namco ES3A (windowsarcadeloader): 2
- SEGA RingWide (windowsarcadeloader): 2
- ICE / Play Mechanix VP50 (windowsarcadeloader): 2
- Team Play PC Based (windowsarcadeloader): 2
- KONAMI PC Based (spice2x): 1
- Adrenaline Amusements PC-Based (windowsarcadeloader): 1
- Sega Triforce (dolphin): 1
- SEGA RingEdge 2 (windowsarcadeloader): 1
- dgPIX PC-based (windowsarcadeloader): 1
- Korean PC-Based (windowsarcadeloader): 1
- Taito Type X2 (windowsarcadeloader): 1
- Namco ES3X (windowsarcadeloader): 1
- Namco ES3B (windowsarcadeloader): 1
- Phantom Systems PC Based (windowsarcadeloader): 1
- Cosmodog PC Based (windowsarcadeloader): 1
- Taito Type X3 (windowsarcadeloader): 1
- Coastal PC Based (windowsarcadeloader): 1
- ADRENALINE PC Based (windowsarcadeloader): 1
- Chicago Gaming Company PC Based (windowsarcadeloader): 1
- Namco BNA1 LITE (windowsarcadeloader): 1
- Capcom System 256 (pcsx2x6): 1
- Cecropia PC Based (windowsarcadeloader): 1
- Roxor Games PC Based (windowsarcadeloader): 1
- Coastal PC-Based (windowsarcadeloader): 1
- PC-based (Voodoo Banshee) (windowsarcadeloader): 1

## By TeknoParrot system

| TeknoParrot system | total | runs | runs? | board only | not in MAME | not supported |
|---|---:|---:|---:|---:|---:|---:|
| Capcom CPS2 | 323 | 283 | 40 |  |  |  |
| SNK Neo Geo MVS | 284 | 200 | 83 |  | 1 |  |
| Sega NAOMI | 262 | 262 |  |  |  |  |
| Capcom CPS1 | 239 | 203 | 36 |  |  |  |
| Sega ST-V (Titan) | 69 | 8 | 55 |  | 6 |  |
| Sega System 32 / Multi 32 | 61 | 37 | 20 |  | 4 |  |
| Capcom CPS3 | 61 | 54 | 7 |  |  |  |
| KonamiSystem573 | 56 | 56 |  |  |  |  |
| Taito NESiCAxLive | 47 | 11 | 32 | 4 |  |  |
| Sega NAOMI 2 | 45 | 45 |  |  |  |  |
| SonyZN | 39 | 39 |  |  |  |  |
| Sammy Atomiswave | 34 | 34 |  |  |  |  |
| SEGA Lindbergh Yellow | 33 | 10 | 23 |  |  |  |
| IT Nighthawk | 32 |  |  | 32 |  |  |
| TaitoGNet | 31 | 31 |  |  |  |  |
| SEGA ALLS | 29 | 22 | 2 | 5 |  |  |
| Namco System 246 | 28 | 18 | 6 | 4 |  |  |
| System12 | 25 | 25 |  |  |  |  |
| Taito Type X2 | 25 | 21 | 3 | 1 |  |  |
| SEGA Model 3 | 25 | 25 |  |  |  |  |
| Sega Model 2 | 23 | 23 |  |  |  |  |
| NamcoSystem10 | 21 | 21 |  |  |  |  |
| Atari CoJag | 19 | 13 | 6 |  |  |  |
| Taito JC | 19 | 19 |  |  |  |  |
| Namco System 369 | 19 |  |  | 19 |  |  |
| Raw Thrills PC Based | 18 | 13 | 1 | 4 |  |  |
| Namco System 256 | 18 | 4 | 9 | 5 |  |  |
| SEGA RingEdge 2 | 16 | 13 | 2 | 1 |  |  |
| SEGA RingWide | 15 | 9 | 4 | 2 |  |  |
| Konami PC Based | 14 | 10 |  | 4 |  |  |
| Taito Type X | 14 | 14 |  |  |  |  |
| SEGA Model 2 | 13 | 13 |  |  |  |  |
| SEGA RingEdge | 13 | 11 | 2 |  |  |  |
| Incredible Technologies Eagle | 12 | 1 | 10 |  | 1 |  |
| Sega Chihiro | 12 | 4 | 4 | 4 |  |  |
| Namco Super System 22 | 11 | 4 | 7 |  |  |  |
| Taito Z | 11 |  | 10 |  | 1 |  |
| KonamiGV | 11 | 11 |  |  |  |  |
| RAW Thrills Linux PC Based | 10 |  |  |  |  | 10 |
| Konami Viper | 10 |  | 10 |  |  |  |
| Virtuality SU2000 | 10 |  | 1 |  | 9 |  |
| System11 | 10 | 10 |  |  |  |  |
| Psikyo SH2 | 10 | 7 | 2 |  | 1 |  |
| Konami M2 | 9 |  | 9 |  |  |  |
| Atari Hard Drivin' | 9 | 9 |  |  |  |  |
| SEGA Nu | 9 | 9 |  |  |  |  |
| UNIS PC Based | 8 | 6 | 2 |  |  |  |
| Namco System 21 | 8 |  | 7 |  | 1 |  |
| Sega Hikaru | 8 | 8 |  |  |  |  |
| Konami PC-Based | 8 | 6 |  | 2 |  |  |
| Brezzasoft Crystal System | 8 | 8 |  |  |  |  |
| Sega Triforce | 8 | 7 |  | 1 |  |  |
| Namco ES3X | 8 | 7 |  | 1 |  |  |
| Namco System 22 | 7 | 3 | 4 |  |  |  |
| Global VR PC Based | 7 | 5 |  | 2 |  |  |
| Taito Type Zero | 7 |  | 5 |  | 2 |  |
| SNK Hyper Neo Geo 64 | 7 |  | 3 |  | 4 |  |
| Raw Thrills Linux PC Based | 7 |  |  |  |  | 7 |
| Konami Hornet | 7 | 6 | 1 |  |  |  |
| Psikyo PS4 | 7 |  | 7 |  |  |  |
| Namco ES3B | 7 | 6 |  | 1 |  |  |
| Namco Super System 23 | 6 | 3 | 3 |  |  |  |
| Gaelco G4 | 6 | 6 |  |  |  |  |
| Namco ES1 | 6 |  | 1 | 5 |  |  |
| Taito Type X4 | 6 | 2 | 1 | 3 |  |  |
| SEGA Lindbergh Red | 6 | 4 | 2 |  |  |  |
| ADRENALINE PC Based | 6 | 4 | 1 | 1 |  |  |
| Sega Model 1 | 6 | 4 | 1 |  | 1 |  |
| Namco N2 | 5 |  |  | 5 |  |  |
| ICE PC Based | 5 | 1 |  | 4 |  |  |
| NesicaXLive2 | 5 | 4 | 1 |  |  |  |
| Namco System FL | 5 | 5 |  |  |  |  |
| Atari Vegas / Voodoo 2 | 5 |  | 5 |  |  |  |
| Namco BNA1 | 5 | 1 | 4 |  |  |  |
| IGS PC-Based | 5 |  |  | 5 |  |  |
| PC-based (DOS32) | 4 |  |  | 4 |  |  |
| Examu eX-Board | 4 |  | 4 |  |  |  |
| Midway Seattle | 4 |  | 4 |  |  |  |
| KONAMI PC Based | 4 | 2 | 1 | 1 |  |  |
| Gaelco 3D | 4 |  | 4 |  |  |  |
| Konami GTI Club | 4 |  | 3 |  | 1 |  |
| Namco ES3A | 4 | 1 | 1 | 2 |  |  |
| Capcom CPS Changer | 4 | 2 | 2 |  |  |  |
| Virtuality SU3000 | 4 |  | 1 |  | 3 |  |
| ICE Linux PC Based | 3 |  |  |  |  | 3 |
| Namco System 147 | 3 |  | 2 |  | 1 |  |
| TeknoAppoooh | 3 | 3 |  |  |  |  |
| MIDWAY PC Based | 3 | 3 |  |  |  |  |
| Midway Vegas / Voodoo 3 | 3 |  | 1 |  | 2 |  |
| Midway V Unit | 3 | 2 | 1 |  |  |  |
| SEGA PC Based | 3 | 1 | 2 |  |  |  |
| Namco System 23 | 3 |  | 3 |  |  |  |
| Gaelco PC Based | 3 |  |  | 3 |  |  |
| Midway Quicksilver II | 3 | 1 | 2 |  |  |  |
| ICE / Play Mechanix VP101 | 3 |  |  | 3 |  |  |
| Taito Type X3 | 3 | 2 |  | 1 |  |  |
| American Laser Games 3DO | 3 |  |  | 3 |  |  |
| SEGA PC-Based | 3 | 2 | 1 |  |  |  |
| Konami NWK-TR | 3 | 3 |  |  |  |  |
| Atari Denver / Voodoo 3 | 3 |  | 3 |  |  |  |
| Taito Air System | 2 | 2 |  |  |  |  |
| Midway Graphite | 2 | 1 | 1 |  |  |  |
| Trio-Tech PC Based | 2 | 2 |  |  |  |  |
| Taito Type X+ | 2 | 2 |  |  |  |  |
| Type-X PC Based | 2 | 2 |  |  |  |  |
| Atari Seattle Widget | 2 |  | 2 |  |  |  |
| Taito Under Fire | 2 |  | 2 |  |  |  |
| Midway Zeus II | 2 |  | 1 |  | 1 |  |
| Taito Triple Screen | 2 |  | 1 |  | 1 |  |
| SEGA ALLS UX | 2 |  |  | 2 |  |  |
| Konami Cobra | 2 | 2 |  |  |  |  |
| Namco System 22.5 | 2 | 1 | 1 |  |  |  |
| SEGA Europa-R | 2 | 2 |  |  |  |  |
| Uniana PC Based | 2 | 1 | 1 |  |  |  |
| ICE/RT Linux PC Based | 2 |  |  |  |  | 2 |
| Midway Zeus | 2 |  | 2 |  |  |  |
| Konami ZR107 | 2 |  | 2 |  |  |  |
| Adrenaline PC-Based | 2 | 2 |  |  |  |  |
| CAVE PC Based | 2 | 2 |  |  |  |  |
| Taito Power JC | 2 | 2 |  |  |  |  |
| Konami PolygoNet | 2 |  | 2 |  |  |  |
| SEGA Lindbergh Red EX | 2 | 1 | 1 |  |  |  |
| ICE / Play Mechanix VP50 | 2 |  |  | 2 |  |  |
| Atari Flagstaff | 2 |  |  |  | 2 |  |
| Team Play PC Based | 2 |  |  | 2 |  |  |
| WAHLAP PC Based | 2 | 2 |  |  |  |  |
| Chihiro | 2 | 2 |  |  |  |  |
| GAMEWAX PC Based | 1 |  | 1 |  |  |  |
| Atari MediaGX | 1 |  | 1 |  |  |  |
| RT Linux PC Based | 1 |  |  |  |  | 1 |
| SEGA ALL.Net MULTI Ver.2 | 1 | 1 |  |  |  |  |
| EM-Teck PC Based | 1 | 1 |  |  |  |  |
| Eolith PC Based | 1 | 1 |  |  |  |  |
| Midway Seattle / CarnEvil | 1 |  | 1 |  |  |  |
| PC | 1 | 1 |  |  |  |  |
| Namco System 23 Evolution 2 | 1 | 1 |  |  |  |  |
| Sega Nu | 1 |  | 1 |  |  |  |
| Linux PC Based | 1 |  |  |  |  | 1 |
| KonamiGQ | 1 | 1 |  |  |  |  |
| Taito Darius | 1 |  | 1 |  |  |  |
| Cave PC | 1 |  | 1 |  |  |  |
| D-Gate PC-Based | 1 | 1 |  |  |  |  |
| Sanritsu | 1 | 1 |  |  |  |  |
| Adrenaline Amusements PC-Based | 1 |  |  | 1 |  |  |
| Team-Play PC Based | 1 |  | 1 |  |  |  |
| Unique PC Based | 1 | 1 |  |  |  |  |
| RAW Thrills PC Based | 1 | 1 |  |  |  |  |
| dgPIX PC-based | 1 |  |  | 1 |  |  |
| Taito Galactic Storm | 1 |  | 1 |  |  |  |
| PAOKAI Linux PC Based | 1 |  |  |  |  | 1 |
| Korean PC-Based | 1 |  |  | 1 |  |  |
| Sega Europa-R | 1 | 1 |  |  |  |  |
| Taito Type X Zero | 1 | 1 |  |  |  |  |
| Taito Ground Effects | 1 |  | 1 |  |  |  |
| Taito Gunbuster | 1 |  | 1 |  |  |  |
| Sega Lindbergh | 1 |  | 1 |  |  |  |
| Midway Seattle Widget | 1 |  | 1 |  |  |  |
| Konami ZR107 (GN678) | 1 |  | 1 |  |  |  |
| SEGA Nu 1.1 | 1 | 1 |  |  |  |  |
| Atari Seattle | 1 |  | 1 |  |  |  |
| Acclaim Epidemic | 1 |  | 1 |  |  |  |
| UDC PC Based | 1 | 1 |  |  |  |  |
| Sega RingEdge 2 | 1 |  | 1 |  |  |  |
| Namco ES3 | 1 | 1 |  |  |  |  |
| Midway Vegas / Banshee | 1 |  | 1 |  |  |  |
| MagicEyes VRender0+ | 1 | 1 |  |  |  |  |
| Namco ES4 | 1 | 1 |  |  |  |  |
| PC-Based | 1 | 1 |  |  |  |  |
| Phantom Systems PC Based | 1 |  |  | 1 |  |  |
| Taito Wolf System | 1 |  | 1 |  |  |  |
| COVIELSA PC-Based | 1 | 1 |  |  |  |  |
| PC Based | 1 |  | 1 |  |  |  |
| Gaelco PC Based (Atari License) | 1 |  | 1 |  |  |  |
| Tsunami PC Based | 1 | 1 |  |  |  |  |
| Cosmodog PC Based | 1 |  |  | 1 |  |  |
| Gaelco ROLLing eX.tre.me | 1 |  | 1 |  |  |  |
| Interactive Light PC Based | 1 | 1 |  |  |  |  |
| Interactive Light PC-based | 1 | 1 |  |  |  |  |
| Coastal PC Based | 1 |  |  | 1 |  |  |
| Sega PC based | 1 | 1 |  |  |  |  |
| Ritual Entertainmet/Activision Custom | 1 |  |  |  | 1 |  |
| Midway Atlantis | 1 |  | 1 |  |  |  |
| AirFrame Linux PC-Based | 1 |  |  |  |  | 1 |
| Taito Type-X2 | 1 |  |  |  | 1 |  |
| TouchMagix PC-Based | 1 | 1 |  |  |  |  |
| Chicago Gaming Company PC Based | 1 |  |  | 1 |  |  |
| Taito Super Chase | 1 |  | 1 |  |  |  |
| Namco ES2 | 1 | 1 |  |  |  |  |
| Namco BNA1/ES4 | 1 | 1 |  |  |  |  |
| Namco System ES3 | 1 |  |  |  | 1 |  |
| Namco BNA1 LITE | 1 |  |  | 1 |  |  |
| Capcom System 256 | 1 |  |  | 1 |  |  |
| COASTAL Linux PC-Based | 1 |  |  |  |  | 1 |
| Wahlap PC-Based | 1 | 1 |  |  |  |  |
| Cecropia PC Based | 1 |  |  | 1 |  |  |
| Namco System Super 256 | 1 | 1 |  |  |  |  |
| Taito Top Speed | 1 |  |  |  | 1 |  |
| Unknown | 1 |  |  |  | 1 |  |
| Roxor Games PC Based | 1 |  |  | 1 |  |  |
| MIDWAY Graphite | 1 | 1 |  |  |  |  |
| SEGA Lindbergh Silver | 1 |  | 1 |  |  |  |
| Midway V Unit Plus | 1 |  | 1 |  |  |  |
| Taito Dual Screen | 1 |  | 1 |  |  |  |
| Atari Phoenix | 1 |  | 1 |  |  |  |
| Coastal PC-Based | 1 |  |  | 1 |  |  |
| PC-based (Voodoo Banshee) | 1 |  |  | 1 |  |  |
