# TeknoArcade's menu

This is ES-DE 3.5.0 (MIT, https://es-de.org) with TeknoArcade's changes, used as TeknoArcade's game menu:

- The Start menu is TeknoArcade's Settings: one row per page with an icon (Controls, Force feedback & outputs,
  Game library, Game settings, Emulators, Linked cabinets, Troubleshooting, Update). Each row runs
  `<TeknoArcadeCommand> settings --page <page>`; TeknoArcade writes TeknoArcadeCommand into es_settings.xml.
  ES-DE's own settings are under MENU SETTINGS. Without TeknoArcadeCommand the menu is ES-DE's as before.
- Window title and app name TeknoArcade; QUIT TEKNOARCADE.
- Icons: Material Icons (Apache-2.0) in resources/graphics/teknoarcade.

Files changed: es-app/src/guis/GuiMenu.{h,cpp}, es-core/src/Settings.cpp, es-core/src/renderers/Renderer.cpp,
es-app/src/main.cpp. Windows build: .github/workflows/windows.yml (a portable zip artifact).

## Settings pages drawn here (GuiTeknoArcade)

Each TeknoArcade Settings row opens a native list. TeknoArcade describes the page as JSON
(`<TeknoArcadeCommand> settings-api <request.json> <reply.json>`, files in the app data folder)
and keeps the settings; this draws switches, choices, texts and actions, captures keys
(and, for controller setup, raw joystick buttons, hats and axes straight from SDL), and sends
the changes back when a page closes. Long actions run on a thread behind a "please wait" box.

Since then the pages are full screen (the mockup Satish approved): GuiTeknoArcade is its own
screen, not a menu box. The Settings system's tile (and its entry) open it instead of a game
list or a launch (ViewController::goToGamelist / triggerGameLaunch). Icons are Material Icons
(Apache-2.0) in resources/graphics/teknoarcade; the font is Inter (OFL-1.1) in
resources/fonts/teknoarcade.
