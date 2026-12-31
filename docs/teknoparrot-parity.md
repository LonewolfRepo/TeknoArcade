# TeknoParrot feature parity check (round 3)

Date: 2026-12-14 (round 3; rows for Flycast, firewall, cheats and self-update updated 2026-12-21; round 2 rows re-verified where they could have changed). TeknoParrot install examined read-only at `Downloads\TeknoParrotUi-2`.
Nothing in it was run, copied or modified. Clean room: this lists **features only**. It contains no
TeknoParrot code, data or decompiled code.

**Sources for the TeknoParrot side:**
- **Game profiles:** setting and element names in the 2,613 game profiles, counted only.
- **Screen and service names:** the names of TeknoParrot's screens and internal services.
- **Deeper pass (new in round 2):** the type and member names in the two app assemblies' .NET metadata name tables (14,926 names).
  - REA's member-level inspection failed on both TeknoParrotUi.dll (`ev_f39c9f17…`) and TeknoParrotUi.Common.dll (`ev_b9865e23…`): "metadata exceeds the 64 MB representation budget".
  - So I read only the metadata name table directly. Names only: no method bodies, nothing decompiled.
- **Folder layout.**

TeknoArcade checked: branch `claude/couch-ui` at 4079edd, 58 tests passing and 1 skipped (a Linux-only test) on this PC. I re-read the
current code for each row: game_settings.py, controls_ui.py, feedback.py, verify.py, installer.py,
launcher.py, controls.py, discord.py, emulators.yaml, systems.yaml (100 systems, 24 emulators). The loaders it drives (WAL with 449 game profiles,
MAME 0.289, RetroArch, Flycast, PCSX2) were checked too.

Legend: ✅ have, tested on this PC · 🟡 have but untested on real hardware/files, or partial · ❌ missing ·
⛔ won't do (closed service or policy)

## 1. Emulation targets (TeknoParrot: 2,613 profiles, 54 emulator types)

| TeknoParrot target (profiles) | TeknoArcade | Notes |
|---|---|---|
| PC arcade: TeknoParrot (339), OpenParrot | 🟡 | WAL (449 profiles), segatools, spice2x, jconfig/rconfig/micetools. Only TMNT is tested, and its input needed a hand patch on Windows. |
| TeknoCPS (641) | ✅ | RetroArch with FBNeo. |
| TeknoNaomi (349) | 🟡 | Flycast is installed and gets the panel controls (keyboard and pads). No NAOMI game tested. |
| TeknoMVS (287) | ✅ | RetroArch with FBNeo (same core as CPS). |
| TeknoS11 (230), TeknoS21/22/23, TeknoSTV (69), TeknoSS32 (67), TeknoModel1 (6), TeknoHornet/Viper (10/10), TeknoCoJag (19), TeknoHNG64 (7), TeknoPsikyo (17), TeknoTZ/TZero, TeknoVegas (24), TeknoZeus, TeknoM2, TeknoHDrive, TeknoTJC/TPJC, TeknoG3D, TeknoCobra, TeknoVUnit | 🟡 | **New:** 27 MAME board systems, each checked against MAME 0.289's game list. Real game sets are untested (none on this PC). Emulation quality per MAME: good for CoJag, Hard Drivin', Psikyo, Vegas, V Unit. Imperfect for most of S11/S12/S22, ST-V, SS32, Seibu SPI. Preliminary for S23, Viper, Hikaru, Type Zero, Cobra. |
| TeknoModel2 (36), TeknoModel3 (25) | 🟡 | model2 (MAME), model3 (Supermodel, not installed). |
| ElfLdr2 (101), Lindbergh (17) | 🟡 | lindbergh-loader, Linux only. No Windows path. |
| pcsx2x6 (47), Play (4) | 🟡 | pcsx2x6 entry exists, not installed. Stock PCSX2 is installed. |
| RPCS3 (19) | 🟡 | rpcs3 is in the installer, not installed. Arcade (System 357) game setup is not done. |
| cxbxr (15), Chihiro | 🟡 | xbased entry exists, not installed. |
| Dolphin (9), Triforce | 🟡 | dolphin entry exists, not installed. |
| TeknoDOS (27), Tekno3DO (3) | 🟡 | dos and 3do systems through RetroArch cores, untested. |
| N2 | 🟡 | wangan-arcade-loader, Linux only. |
| SegaTools (2) | 🟡 | Entry exists, not installed. |
| TeknoTZ (22), TeknoAir (2), TeknoFL (5), TeknoGClub (4), TeknoPNet (2), TeknoEagle (12), TeknoRender0 (9), TeknoG4 (6), TeknoVP (5), TeknoAGX (1) | 🟡 | **New in round 3:** 10 more MAME systems: taitoz, taitoair, namcofl, gticlub, plygonet, iteagle, crystal, gaelco4, vp101, mediagx. Checked against MAME 0.289's game list. Ratings: IT Eagle good; Taito Z, Namco FL, GTI Club, Polygonet imperfect; ATV Track, VP101, Media GX preliminary. No real game sets on this PC to test. |
| TeknoMagic, TeknoDrMicro, TeknoGRE, medal/mahjong boards (Appoooh, Bank Panic, Funky Bee, Higemaru, Mouser, Mr. Jong, Time Limit), TeknoMJKidai | 🟡 | **New:** all are in MAME, so they run from the generic `mame` folder. Medal and mahjong games are rated good. Mahjong Kyou Jidai is MAME set `mjkjidai` (Sanritsu 1986, imperfect). Untested. |
| TeknoMacaw (7 Konami PC games) | 🟡 | **New:** 6 have windowsarcadeloader profiles (DDR 2013, Hello! Pop'n Music, Metal Gear Arcade, Road Fighters 3D, Silent Scope: Bone Eater, Steel Chronicle; Silent Hill The Arcade too). LovePlus Arcade goes through spice2x (`konami-pc` system, example profile). spice2x support for it is partial and spice2x isn't installed here. None tested. |
| AndroidLaunchRecipes (157) | ⛔ (later platform) | **Corrected:** these aren't Android-based arcade games. They run TeknoParrot's PC loaders on an Android phone through Winlator. Open-source equivalent: Winlator plus the same loaders. It's a future "TeknoArcade on Android" port, not a missing system. |
| TeknosArcade (35) | ⛔ | TeknoParrot's own packaging. |

## 2. Input

| Feature | TeknoArcade | Notes |
|---|---|---|
| Per-game input API choice (DirectInput / XInput / RawInput / RawInputTrackball / MergedInput) | 🟡 | WAL reads keyboards through Raw Input. Pads go through SDL. There's no per-game API selector, and none is needed with SDL. |
| Button binding UI, per game | ✅ | Press-each-button setup, and keys for all emulators / one emulator / one game. Tested with the keyboard. |
| One common panel layout | ✅ | Ahead of TeknoParrot. WAL now keeps our layout (`pad_layout: false`). |
| Controllers per player (TeknoParrot binds a device per player) | 🟡 | **New:** "Controllers per player" pins a pad, wheel or gun to player 1-4 (WAL `input.devices`). Untested: no wheel or gun here. |
| Wheel and pedal calibration, keyboard-as-axis sensitivity | 🟡 | **New:** "Wheel, shifter & gun setup" opens WAL's own setup tool. I confirmed it opens. The calibration itself is untested with no wheel. WAL's games only; MAME and Supermodel use their own. |
| Gear shifters: sequential and H-pattern 1-6 (WMMT, ID, FnF, SRC, Battle Gear) | 🟡 | Mapped per game in WAL's setup tool. Untested. |
| Light guns: P1-P4, absolute/relative, crosshair, off-screen reload | 🟡 | Light guns on/off, crosshair, recoil (WAL). Gun mapping goes through WAL's tool. No gun calibration screen. Untested. |
| Trackball and spinner | 🟡 | **New:** MAME runs with `-mouse`, so a panel trackball or spinner (USB mouse) drives trackball, dial and paddle games. Untested: no trackball here. Not available for WAL games. |
| Rotary encoder, helm/telegraph analog, keypad | ❌ | Per-game WAL mapping may cover some. No TeknoArcade UI. |
| Two JVS I/O boards / dual JVS | 🟡 | WAL handles it per game. Not in our UI. |
| Service and test buttons | ✅ | F1/F2 and L3/R3. |
| Exit and pause hotkeys (KeyExitGame, KeyPauseGame) | 🟡 | Exit: Esc, or Coin+Start (MAME and RetroArch). **New:** pause with P, or Coin+B1 on pad 1 (MAME and RetroArch). Untested. No pause for WAL games. |

## 3. Force feedback and haptics

| Feature | TeknoArcade | Notes |
|---|---|---|
| FFB on/off and strength | 🟡 | Force feedback card goes to WAL, MAME and Supermodel. Untested: no FFB wheel. |
| Per-effect strength (constant, spring, damper/friction, sine/vibration), reverse direction | 🟡 | **New:** steering force, centering spring, damper, rumble, reverse direction. Untested. |
| FFB device selection, P2 FFB device | 🟡 | Covered by Controllers per player: FFB plays on the player's own device. Untested. |
| Pad rumble for non-wheel games | 🟡 | WAL plays vibration effects as pad rumble ("Rumble" %). Untested. |
| Gun recoil and its strength | 🟡 | **New:** recoil on/off and recoil strength. Untested. |
| FFB for classic boards (Model 1/2/3, NAOMI, Hornet, Viper, Vegas, Zeus, HNG64, Type Zero, V Unit, GTI Club, Cobra, Namco) **(newly found)** | 🟡 | Supermodel FFB for Model 3, and MAME network outputs. No FFB for the other MAME boards. |
| Motion simulator telemetry (AddMotionTelemetry) **(newly found)** | ❌ | |

## 4. Outputs, lamps, LEDs

| Feature | TeknoArcade | Notes |
|---|---|---|
| Game outputs (lamps, recoil, drive board) | 🟡 | WAL and MAME network outputs, "Watch outputs live", Arduino serial sink. TMNT sent no lamp outputs in the one test. |
| Serial/COM-port pass-through to real card readers and I/O boards | 🟡 | **New:** Game settings has a "Real COM ports" option (e.g. COM3), and a windowsarcadeloader patch is in `patches/`. It only works once the installed windowsarcadeloader is rebuilt with that patch; the one on this PC isn't. No real reader to test. |
| LED wall, live monitor | ❌ | |

## 5. Cards, dongles, keychips, cabinet identity

| Feature | TeknoArcade | Notes |
|---|---|---|
| Card readers (Aime, Banapass, NESiCA, WMMT card), insert-card button, new/save card ID | 🟡 | WAL emulates them. **New:** Game settings shows a game's card options where its WAL profile has them (e.g. a NESiCA card number). Untested: TMNT has none. |
| Keychip and dongle emulation, region, cabinet ID | 🟡 | WAL emulates them. Region and keychip choices appear only where a WAL profile exposes them. |

## 6. Network and online

| Feature | TeknoArcade | Notes |
|---|---|---|
| LAN link play (cabinet count and ID, main cabinet address) | 🟡 | **New:** Game settings has "Cabinet number" and "Main cabinet's address", plus split screen where WAL supports it. Untested: one PC. |
| Windows firewall prompt for LAN games (OfferFirewallAsync) **(newly found)** | 🟡 | Settings > Updates & Help > Linked Cabinets adds the rules (one administrator prompt). No undo yet. |
| TeknoParrot Online lobbies, party codes, matchmaking | ⛔ | Closed TeknoParrot service. |
| Account, sign-in, Patreon subscription, activation | ⛔ | TeknoArcade is free. |
| Score submission and YouTube upload | ❌ | **Partial:** MAME's hiscore plugin now keeps high scores locally, untested. No online leaderboard (⛔ if it needs TeknoParrot's server). |
| Discord Rich Presence | 🟡 | **New:** "Playing <game>" while a game runs. Needs `discord: {client_id: …}` in settings.yaml, from a Discord app you create yourself. Untested: no ID set here. |
| Telemetry, voting, announcements, news view | ⛔ | Not wanted. |

## 7. Video and display

| Feature | TeknoArcade | Notes |
|---|---|---|
| Fullscreen, keep aspect, frame limit | 🟡 | **New:** in Game settings for WAL games (keep picture's shape, frame limit 60/off). Fullscreen is the default. Untested apart from TMNT fullscreen. |
| Resolution, windowed, window size | 🟡 | WAL user profile by hand (done for TMNT). Not in Game settings. |
| Crosshair on/off | 🟡 | **New:** in Game settings. Untested. |
| CRT shaders, sharp pixels, smoothing | 🟡 | **New:** RetroArch CRT look, sharp pixels and smoothing per game. Untested visually. None for PC arcade games. |
| Bezels | ✅ | **New:** Bezel per game (RetroArch overlay). The default is TeknoArcade's own plain frame; your own picture per system or game replaces it. Satish confirmed it shows on Contra. Not available for MAME or PC arcade games. |
| Picture effects, texture packs, ray tracing, VR and stereo 3D, internal resolution | ❌ | |
| Linux: gamescope fullscreen scaling, xrandr output choice **(newly found)** | 🟡 | WAL supports gamescope (profile key). Untested on Linux. |

## 8. Game options

| Feature | TeknoArcade | Notes |
|---|---|---|
| Per-game settings screen | 🟡 | **New:** Game settings. Shows WAL options (free play, volume, screen, crosshair, guns, cabinet/LAN, plus each game's own WAL options), MAME DIP switches, and RetroArch look. Confirmed it lists TMNT's options. Changes are not tested in-game. |
| DIP switches | 🟡 | **New:** MAME DIP switches read from MAME and written to its cfg. Untested on a real set. TeknoParrot's own-board DIPs (Appoooh, Bank Panic, Funky Bee, Mahjong…) aren't mapped. |
| Free play, region | 🟡 | Free play in Game settings (WAL). Region only where a profile exposes it. |
| Cheats | 🟡 | Per game: MAME `-cheat` and RetroArch `apply_cheats_after_load`. Untested. |
| Open the test/operator menu (1,695 profiles) | 🟡 | **New:** "Open the test menu" in Game settings and `launch --test-menu`. WAL holds the test switch at boot through an input script; for APM3 games WAL starts the test program. Tried on TMNT: the game started, but I couldn't confirm the test menu appeared. |
| Two-executable games, admin rights, 4 GB patch, BepInEx | 🟡 | WAL handles these per game. The TMNT BepInEx patch was done by hand. |
| Compatibility presets per game (Wine GStreamer, portrait window, media…) **(newly found)** | 🟡 | WAL profiles carry per-game fixes (447 profiles). |

## 9. Library, scanning, verification

| Feature | TeknoArcade | Notes |
|---|---|---|
| Library with art | ✅ | ES-DE grid, libretro covers, screenshots and title screens. |
| Add game folder, scan, recognise dumps | ✅ | `library add/sync`, Game library screen, WAL exe-index by MD5. |
| Verify game files | ✅ | **New:** `teknoarcade verify`. Tested on 10 NES files and TMNT (known version). MAME checked with fake sets only. |
| Saves and save states | 🟡 | RetroArch saves to our data folder, MAME high scores, WAL saves in its run folder. No UI. |
| Game icons and media download | ✅ | Art download, as above. |
| Media for games (movies, sound folders) **(newly found)** | ❌ | |

## 10. App features

| Feature | TeknoArcade | Notes |
|---|---|---|
| Emulator installer | ✅ | `teknoarcade install` (MAME, Flycast, PCSX2 installed and checked). Also in the first-start wizard. |
| Self-update | 🟡 | `teknoarcade update` (git pull) and Settings "Update available!" for a git copy. The installer copy has no update check yet. |
| First-run setup wizard | 🟡 | **New:** controller, games, emulators, then the menu, each skippable. Waiting for Satish to see it. |
| Troubleshooting / last run log | 🟡 | **New:** Troubleshooting shows the last launch log (command, exit code, output). A Contra launch was logged. WAL's console output didn't reach our redirect in one test, so it isn't confirmed for WAL games. |
| Mods manager (ModInstaller, AvailableMod) | ❌ | |
| Tool apps launcher | 🟡 | Only WAL's setup tool, from the Controls screen. |
| UI language selection (13 languages) **(newly found)** | ❌ | English only. ES-DE has its own languages. |
| UI themes | ✅ | ES-DE themes and Elementerial grid. Navigation sounds and sliding highlight on our screens. |
| App behaviour: start fullscreen, confirm exit, silent mode, remember last played **(newly found)** | 🟡 | ES-DE starts fullscreen and remembers last played. No confirm-exit option. |
| Linux: Proton/Wine runtime download and manager, Wine prefix modes **(newly found)** | 🟡 | WAL manages Wine/GE-Proton itself; other loaders get one prefix per game. No runtime downloader UI. Untested on Linux. |
| Steam Deck / Steam client path **(newly found)** | ❌ | |
| Media keys (play/pause/next) passed to games **(newly found)** | ❌ | Niche. |

## Summary

**Changed since round 2:**
- **10 more MAME boards:** Taito Z, Taito Air, Namco FL, Konami GTI Club and Polygonet, IT Eagle, Crystal System, Gaelco ATV Track, ICE VP101, Atari Media GX (🟡, untested).
- **Single-game, medal and mahjong boards:** play from the generic `mame` folder. Mahjong Kyou Jidai *is* in MAME, which corrects round 1 (🟡).
- **Konami PC games:** 6 of 7 are covered by windowsarcadeloader. LovePlus Arcade goes through spice2x, partial (🟡).
- **Trackball and spinner:** in MAME (🟡, no trackball to test).
- **Pause hotkey:** P, or Coin+B1, in MAME and RetroArch (🟡).
- **Serial/COM-port pass-through:** option plus windowsarcadeloader patch (🟡, not in the installed loader).
- **Discord status:** 🟡, needs a client ID.
- **Bezels:** ✅, confirmed on Contra.

**Still ❌:**
- Rotary encoder, helm/telegraph analog, keypad input.
- Motion simulator telemetry.
- LED wall and live monitor.
- Firewall prompt for LAN games.
- Score submission and online leaderboards (local MAME high scores only).
- Picture effects, texture packs, ray tracing, VR/stereo 3D, internal resolution.
- Cheats UI.
- Game media folders.
- Mods manager.
- UI language selection.
- Steam Deck / Steam client integration.
- Media keys passed to games.

Every TeknoParrot board type now has a route. The rest need real game sets, or loaders not installed yet.

**⛔ (won't do):** TeknoParrot Online lobbies, accounts and Patreon, telemetry, voting, announcements and news, TeknoParrot's own arcade packaging. Android is a later platform port.

**Next:** testing on real hardware and game sets is now the main gap, since most rows are 🟡 for lack of a wheel, gun, trackball, card reader, LAN partner or real MAME/NAOMI/PS2 sets. After that: rotary/helm input, a cheats screen, UI languages, a mods manager.
