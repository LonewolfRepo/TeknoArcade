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
