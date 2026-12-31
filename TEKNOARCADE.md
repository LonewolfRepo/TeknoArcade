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
- My Lists and how far a player is (Want To Play, Playing, Finished): Lists.cpp keeps both for each player in
  `players/lists-<id>.json`. GuiLists.cpp has the popup on a game's page and Library's Sort And Filter, which stays
  on until the menu closes. Lists are chips in Library, after Favorites. B1 still switches Favorite.
- Achievements (GuiAchievements): TeknoArcade's achievements.py answers for one game (page `romcheevos/<path>`); the
  button beside More only appears for a game that has them.
- Layouts (Settings > Menu & Theme > Layout): Showcase, Big Wall, Arcade List and Carousel are the theme's variants, Cover
  Size its font sizes and Corners its color schemes, so ES-DE keeps and applies them. Leaving Settings builds the lists again.
- Discs (GuiDiscs): the discs of one copy are one version, and Play asks which disc to start with; TeknoArcade's discs.py
  (`romdiscs/<path>`) writes where RetroArch starts.
- Stores: owned games on Discover carry their store's badge and Install It opens the store's app (GuiGetGame).
- Which Game Is It? (GuiWhichGame, page `library/match`): files TeknoArcade isn't sure about, from Library Check-Up.
- A page row's icon must exist in resources/graphics/teknoarcade; an unknown one becomes the gear.
- System logos (resources/graphics/teknoarcade/systems, from linear-es-de, MIT) are on the tabs, in the
  details and on tiles without a cover. A system without a logo keeps its name.
- ES-DE's upper case labels are shown Every Word Capitalized: caseLabel() in LocalizationUtil.cpp.

## Home and players (GuiHome, Players; theme teknoarcade-es-de)

- Home is the first tab and where the menu starts: the last game played, the games before it, Surprise Me and
  Two-Player Pick. The games before it scroll sideways, 50 at most, so ES-DE's last played list has no tab. It is a page over the game lists (GamePages::openTab goes from one to the other); a game
  started from it comes back to it (GuiHome::gameStarts / gameEnded). Back on a game list goes Home.
- Surprise Me: the longer since a game was played, the likelier it is. Chips: any game, favorites, never
  played, two players, a system.
- How To Play (GuiHowToPlay): the game's buttons on the panel before it starts, from TeknoArcade's howto.py; games
  switched off are listed in `how-to-play-off.txt`, and a game nobody wrote the buttons of starts at once.
- Library Check-Up is a Settings page (TeknoArcade's checkup.py); the copies it leaves out of the lists are in
  `hidden-copies.txt` (GamePages::group skips them), never deleted.
- Addon Store (GuiAddonStore): TeknoArcade's page addons/store as tiles by kind, with a preview of each menu theme;
  its other pages (one addon, Your Stores) stay Settings pages. Another ES-DE theme shows it as a Settings page too.
- Menu themes (addons, TeknoArcade's themes.py): players/themes.json has the colors and picture of everyone's and
  each player's. GamePages::applyTheme turns the pages' own colors into them for all of Renderer::drawRect
  (Renderer::sColors); a new dark color on a page goes in its list. GamePages::background draws the picture.
- Profile (GuiProfile, the pencil on Who's Playing?): hours in all and in each month (`players/history-<id>.json`, counted
  when a game ends), games played, achievements (`profile/<id>`) and the most played games.
- Two-Player Pick: each player picks a game on the same controls, the wheel chooses one.
- Players (Players.cpp): each has their own favorites, play time and last played games, in the app data folder's
  players/<id>.json; the gamelist.xml files hold the current player's. Without players nothing is different, the
  first player takes over what the menu has, and removing the last one leaves it their data. The guest starts
  empty and nothing of theirs is kept. Names, pictures and switches are TeknoArcade's Settings > Players
  (players.py); with Own Saves on, games are started with TEKNOARCADE_PLAYER=<id>.
- A player's picture (GuiPicturePicker, opened from Who's Playing?, after Add Player and from Settings > Players):
  characters of free games (resources/graphics/teknoarcade/PlayerPictures.md), symbols, the covers of their games, and the images in
  `My Pictures` in the app data folder. For an image, players.json has `"picture": "own"` and its path in `file`.
- Every page over the lists has a back arrow at the top left (GamePages::backArrow).
- The new icons are Material Design Icons (pictogrammers.com, Apache-2.0).
