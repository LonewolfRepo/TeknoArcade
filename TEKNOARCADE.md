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

## Game screens (GuiGamePages, theme teknoarcade-es-de)

With TeknoArcade's own theme (`themes/teknoarcade-es-de`, GamePages::active()) the menu has no
systems screen: system tabs are above the game grid, with the highlighted game's logo, description and
screenshot on the right (the mockup Satish approved). Any other theme behaves as before.

- Favorites have a heart on their cover.
- One tile for each game: copies in one system share it ("3 versions"), and Details picks another.
  A system's folders are opened into its list.
- B2 opens Details (play, the game's settings and controls, favorite, version), B3 Search (letters can
  also be typed on a keyboard), up from the top row goes to the tabs, Start opens TeknoArcade's Settings;
  ES-DE's own menu and Quit are
  that page's last rows.
- Settings > Games > Logos And Descriptions runs ES-DE's ScreenScraper download, for the games
  without them or for all games (LogoDownload in GuiTeknoArcade.cpp).
- Details has Addons, which opens the game's page of TeknoArcade's Addons.
- Mouse and touch, on every screen: click or tap a row, tab, key or a button prompt at the bottom; a game's
  cover is chosen by the first click and played by the next. The wheel, or dragging up and down, scrolls;
  the right button is Back. Screens call Window::addHit() for each place while they draw. The pointer hides
  after 3 seconds and when a key or button is pressed.
- System logos (resources/graphics/teknoarcade/systems, from linear-es-de, MIT) are on the tabs, in the
  details and on tiles without a cover. A system without a logo keeps its name.
- ES-DE's upper case labels are shown Every Word Capitalized: caseLabel() in LocalizationUtil.cpp.
