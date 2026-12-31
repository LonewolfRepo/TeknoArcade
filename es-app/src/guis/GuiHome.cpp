//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiHome.cpp
//
//  Home and the screens opened from it (see GuiHome.h).
//

#if defined(_WIN64)
#include <winsock2.h>
#endif

#include "guis/GuiHome.h"

#include "Settings.h"
#include "Sound.h"
#include "SystemData.h"
#include "Window.h"
#include "components/TextComponent.h"
#include "guis/GuiAddons.h"
#include "guis/GuiDiscover.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiMsgBox.h"
#include "guis/GuiPicturePicker.h"
#include "guis/GuiProfile.h"
#include "guis/GuiSettingsPages.h"
#include "guis/GuiTeknoArcade.h"
#include "guis/GuiTextEditKeyboardPopup.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"
#include "utils/TimeUtil.h"
#include "views/GamelistView.h"
#include "views/ViewController.h"

#include <algorithm>
#include <random>
#include <set>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const std::string DOT {"  \xC2\xB7  "};
    const float COVER {248.0f}; // the width covers are made at, in 1280x720 units
    const int ROW_GAMES {50}, ROW_SHOWN {7};
    const float ART_H {488.0f}; // the hero's background: the picture, blurred
    const float SHOT_RIGHT {1232.0f}, SHOT_Y {84.0f}, SHOT_W {496.0f}, SHOT_H {262.0f}; // the picture as a card
    const float BLEND_W {660.0f}, BLEND_H {352.0f}; // the most of the corner it takes blended
    const unsigned int BASE {0x0D0C12FF};       // what it fades into

    std::mt19937& dice()
    {
        static std::mt19937 generator {std::random_device {}()};
        return generator;
    }

    int roll(int count) { return std::uniform_int_distribution<int> {0, count - 1}(dice()); }

    std::string field(FileData* game, const std::string& key)
    {
        return game->getSourceFileData()->metadata.get(key);
    }

    std::string duration(long long seconds)
    {
        const long long minutes {(seconds + 59) / 60};
        if (minutes < 60)
            return std::to_string(minutes) + " min";
        return std::to_string(minutes / 60) + " h" +
               (minutes % 60 && minutes < 6000 ? " " + std::to_string(minutes % 60) + " min" : "");
    }

    // the most who can play: "1-4" and "1 to 4" are 4
    int mostPlayers(FileData* game)
    {
        int most {0}, number {0};
        for (const char c : field(game, "players") + " ") {
            if (c >= '0' && c <= '9')
                number = std::min(number * 10 + c - '0', 99);
            else {
                most = std::max(most, number);
                number = 0;
            }
        }
        return most;
    }

    std::string playersOf(FileData* game)
    {
        const std::string players {field(game, "players")};
        if (mostPlayers(game) == 0)
            return "";
        return Utils::String::replace(players, "-", " to ") +
               (mostPlayers(game) == 1 ? " player" : " players");
    }
    // whole days since it was last played, -1 for never
    int daysAgo(FileData* game)
    {
        const std::string last {field(game, "lastplayed")};
        if (last.size() < 8 || last.substr(0, 4) == "1970")
            return -1;
        auto day = [](time_t t) {
            std::tm* local {std::localtime(&t)};
            local->tm_hour = 12;
            local->tm_min = local->tm_sec = 0;
            local->tm_isdst = -1;
            return std::mktime(local);
        };
        const double seconds {
            std::difftime(day(Utils::Time::now()), day(Utils::Time::stringToTime(last)))};
        return std::max(0, static_cast<int>(seconds / 86400.0 + 0.5));
    }
} // namespace

std::string GamePages::lastPlayed(FileData* game)
{
    const int days {daysAgo(game)};
    if (days < 0)
        return _("Never played");
    if (days == 0)
        return _("Played today");
    if (days == 1)
        return _("Played yesterday");
    if (days < 14)
        return Utils::String::format(_("Played %i days ago"), days);
    if (days < 60)
        return Utils::String::format(_("Played %i weeks ago"), days / 7);
    if (days < 730)
        return Utils::String::format(_("Played %i months ago"), days / 30);
    return Utils::String::format(_("Played %i years ago"), days / 365);
}

void GamePages::avatar(const glm::mat4& trans, const Players::Player& player, float x, float y, float size,
            bool chosen)
{
    const float s {Renderer::getScreenHeight() / 720.0f};
    if (chosen) {
        const float a {11 * s}, b {5 * s};
        roundRect(trans, x - a, y - a, size + 2 * a, size + 2 * a, 0xFFFFFFFF, 0xFFFFFFFF, false,
                  size / 2 + a);
        roundRect(trans, x - b, y - b, size + 2 * b, size + 2 * b, 0x1C1A26FF, 0x1C1A26FF, false,
                  size / 2 + b);
    }
    playerPicture(trans, player, Players::color(player), x, y, size);
}

// ---- a cover ------------------------------------------------------------------------------

GameCover::GameCover(FileData* game)
    : game {game}
{
    const float s {Renderer::getScreenHeight() / 720.0f};
    mCover = coverImage(game, COVER * s, COVER * 4 / 3 * s, 14 * s);
    if (mCover)
        return;
    mName = std::make_shared<TextComponent>(
        title(game), Font::get(29 * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_BOTTOM,
        glm::ivec2 {0, 0}, glm::vec3 {17 * s, 60 * s, 0.0f}, glm::vec2 {214 * s, 254 * s}, 0x00000000,
        1.15f);
    mSystem = systemLogo(game->getSourceFileData()->getSystem(), {130 * s, 36 * s});
    if (mSystem == nullptr)
        mSystem = std::make_shared<TextComponent>(systemLabel(game->getSourceFileData()->getSystem()),
                                                  Font::get(20 * s, FONT_REG), 0xFFFFFFD0);
    mSystem->setPosition(17 * s, 18 * s);
}

void GameCover::render(const glm::mat4& trans, float x, float y, float width) const
{
    const float s {Renderer::getScreenHeight() / 720.0f};
    const float scale {width / (COVER * s)};
    const glm::mat4 own {glm::scale(glm::translate(trans, glm::round(glm::vec3 {x, y, 0.0f})),
                                    glm::vec3 {scale, scale, 1.0f})};
    if (mCover) {
        mCover->render(own);
        return;
    }
    tile(own, game, 0.0f, 0.0f, COVER * s, COVER * 4 / 3 * s, s);
    mName->render(own);
    mSystem->render(own);
}

// ---- The bar at the top of Home, Library and Addons ----------------------------------------

int GamePages::moveNav(int item, int dx) { return (item + dx + NAV_PLAYER + 1) % (NAV_PLAYER + 1); }

void GamePages::openNav(int item)
{
    Window* window {Window::getInstance()};
    sound(SELECTSOUND);
    if (item == NAV_PLAYER) {
        window->pushGui(new GuiWhosPlaying());
        return;
    }
    if (item == NAV_SETTINGS) {
        GuiTeknoArcade::open("");
        return;
    }
    // the pages over Home or the lists go first (Addons can be opened from a game's Patches)
    while (window->peekGui() != ViewController::getInstance() && window->peekGui() != GuiHome::page())
        delete window->peekGui(); // each takes itself off the window
    if (item == NAV_HOME)
        openTab(nullptr);
    else if (item == NAV_ADDONS || item == NAV_SEARCH || item == NAV_DISCOVER) {
        ViewController::getInstance()->stopScrolling();
        ViewController::getInstance()->pauseViewVideos();
        window->pushGui(item == NAV_SEARCH ? static_cast<GuiComponent*>(new GuiGameSearch()) :
                        item == NAV_ADDONS ? static_cast<GuiComponent*>(new GuiAddons()) :
                                             new GuiDiscover(GuiDiscover::GAMES));
    }
    else {
        SystemData* to {nullptr};
        for (SystemData* system : tabs())
            if (to == nullptr)
                to = system; // All Games
        if (to != nullptr) {
            GamelistView::sFocus = GamelistView::Focus::GAMES;
            openTab(Tab {to, ""}); // closes Home
        }
        else
            GuiTeknoArcade::open("library");
    }
}

std::string GamePages::navHint(int item)
{
    return item == NAV_PLAYER ? Players::all().empty() ? _("add player") : _("who's playing?") :
           item == NAV_SETTINGS ? _("settings") : _("open");
}

void GamePages::renderCorner(const glm::mat4& trans, int focused, const std::function<void(int)>& hover)
{
    const bool on {focused == NAV_PLAYER};
    const float s {Renderer::getScreenHeight() / 720.0f};
    const float size {46 * s}, x {Renderer::getScreenWidth() - 36 * s - size}, y {24 * s};
    float left {x - 24 * s};
    if (Players::all().empty()) {
        if (on)
            roundRect(trans, x - 4 * s, y - 4 * s, size + 8 * s, size + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                      false, size / 2 + 4 * s);
        roundRect(trans, x, y, size, size, on ? GRAD_A : 0x2C2845FF, on ? GRAD_B : 0x2C2845FF, true,
                  size / 2);
        icon(trans, "person_add", x + 11 * s, y + 11 * s, 24 * s, 0xFFFFFFFF);
    }
    else
        avatar(trans, Players::current(), x, y, size, on);

    if (hover != nullptr) { // the pages with the bar
        const float gear {left - size + 8 * s};
        const bool gearOn {focused == NAV_SETTINGS};
        if (gearOn)
            roundRect(trans, gear - 4 * s, y - 4 * s, size + 8 * s, size + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, size / 2 + 4 * s);
        roundRect(trans, gear, y, size, size, gearOn ? GRAD_A : 0x2C2845FF, gearOn ? GRAD_B : 0x2C2845FF, true, size / 2);
        icon(trans, "settings", gear + 11 * s, y + 11 * s, 24 * s, 0xFFFFFFFF);
        Window::getInstance()->addHit(trans, gear - 4 * s, y - 4 * s, size + 8 * s, size + 8 * s,
                                      [] { openNav(NAV_SETTINGS); }, [hover] { hover(NAV_SETTINGS); });
        left = gear - 16 * s;
    }
    if (Settings::getInstance()->getBool("DisplayClock"))
        text(trans, Utils::Time::timeToString(Utils::Time::now(), "%H:%M"), 18 * s, FONT_BOLD,
             0xFFFFFFFF, left, y + 10 * s, 1.0f);
    Window::getInstance()->addHit(trans, x - 4 * s, y - 4 * s, size + 8 * s, size + 8 * s,
                                  [] { openNav(NAV_PLAYER); }, [hover] { if (hover) hover(NAV_PLAYER); });
}

void GamePages::renderNav(const glm::mat4& trans, int current, int focused,
                          const std::function<void(int)>& hover)
{
    const float s {Renderer::getScreenHeight() / 720.0f};
    static std::shared_ptr<ImageComponent> logo;
    static float builtFor {0.0f};
    if (builtFor != s) {
        builtFor = s;
        logo = std::make_shared<ImageComponent>();
        logo->setLinearInterpolation(true);
        logo->setImage(":/graphics/teknoarcade/logo.png");
        logo->setResize(0, 34 * s);
        logo->setPosition(48 * s, 30 * s);
    }
    logo->render(trans);
    renderCorner(trans, focused, hover);

    const std::pair<std::string, std::string> items[NAV_SETTINGS] {{"explore", _("Discover")},
                                                                 {"home", _("Home")},
                                                                 {"apps", _("Library")},
                                                                 {"extension", _("Addons")},
                                                                 {"search", _("Search")}};
    const auto font = Font::get(18 * s, FONT_BOLD); // as wide as the chosen one, so that nothing moves
    float widths[NAV_SETTINGS], total {12 * s};
    for (int i {0}; i < NAV_SETTINGS; ++i) {
        widths[i] = font->sizeText(items[i].second).x + 63 * s;
        total += widths[i];
    }
    const float y {22 * s}, h {50 * s};
    float x {(Renderer::getScreenWidth() - total) / 2};
    roundRect(trans, x - s, y - s, total + 2 * s, h + 2 * s, 0xFFFFFF30, 0xFFFFFF30, false, h / 2 + s);
    roundRect(trans, x, y, total, h, 0x2C2845E8, 0x2C2845E8, false, h / 2);
    x += 6 * s;
    for (int i {0}; i < NAV_SETTINGS; ++i) {
        const bool lit {i == (focused >= 0 && focused < NAV_SETTINGS ? focused : current)};
        if (lit || i == current)
            roundRect(trans, x, y + 6 * s, widths[i], h - 12 * s, lit ? 0xFFFFFFFF : 0xFFFFFF38,
                      lit ? 0xFFFFFFFF : 0xFFFFFF38, false, h / 2 - 6 * s);
        const unsigned int ink {lit ? 0x171425FF : 0xFFFFFFFF};
        icon(trans, items[i].first, x + 18 * s, y + 15 * s, 20 * s, ink);
        text(trans, items[i].second, 18 * s, lit ? FONT_BOLD : FONT_REG, ink, x + 45 * s,
             y + (h - font->getHeight(1.5f)) / 2);
        Window::getInstance()->addHit(
            trans, x, y, widths[i], h,
            [hover, i, current] {
                hover(i);
                if (i != current)
                    openNav(i);
            },
            [hover, i] { hover(i); });
        x += widths[i];
    }
}

// ---- Home ---------------------------------------------------------------------------------

void GamePages::openTab(SystemData* system)
{
    ViewController* view {ViewController::getInstance()};
    if (!system) {
        view->cancelViewTransitions();
        GuiHome::open();
        return;
    }
    GuiHome::close();
    view->cancelViewTransitions();
    if (view->getState().viewing != ViewController::ViewMode::GAMELIST ||
        view->getState().getSystem() != system) {
        view->getGamelistView(system)->relist();
        view->goToGamelist(system);
    }
    else {
        relist();
        view->startViewVideos();
        view->updateHelpPrompts();
    }
}

void GuiHome::open()
{
    if (sHome)
        return;
    ViewController::getInstance()->stopScrolling();
    ViewController::getInstance()->pauseViewVideos();
    Window::getInstance()->pushGui(new GuiHome());
}

bool GuiHome::close()
{
    if (!sHome)
        return false;
    Window* window {Window::getInstance()};
    while (sHome)
        delete window->peekGui(); // each takes itself off the window
    return true;
}

void GuiHome::gameStarts() { sReturn = close(); }

void GuiHome::gameEnded()
{
    if (sReturn)
        open();
    sReturn = false;
}

GuiHome::GuiHome()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mVersion {-1}
    , mZone {GamelistView::sFocus == GamelistView::Focus::NAV ? Zone::TABS : Zone::HERO}
    , mTab {NAV_HOME}
    , mButton {0}
    , mRow {0}
    , mHero {nullptr}
    , mHeld {0}
    , mHeldTime {0}
{
    sHome = this;
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    load();
}

GuiHome::~GuiHome() { sHome = nullptr; }

void GuiHome::favoritesChanged()
{
    if (sHome)
        sHome->mFavoritesOld = true;
}

void GuiHome::loadFavorites()
{
    mFavoritesOld = false;
    Row row {_("Favorites"), "favorites", {}, {}};
    for (FileData* game : allGames())
        if (game->getFavorite() && static_cast<int>(row.games.size()) < ROW_GAMES)
            row.games.push_back(game);
    if (mRows.size() > 1) { // stay about where it was
        row.at = std::min(mRows[1].at, static_cast<int>(row.games.size()));
        row.first = std::min(mRows[1].first, row.at);
        row.scroll = static_cast<float>(row.first);
        mRows.pop_back();
    }
    if (!row.games.empty())
        mRows.push_back(row);
    else if (mRow > 0) {
        mRow = 0;
        if (mZone == Zone::ROW)
            mZone = Zone::HERO;
    }
}

void GuiHome::load()
{
    if (mVersion == Players::version()) {
        if (mFavoritesOld)
            loadFavorites();
        return;
    }
    mVersion = Players::version();
    std::vector<FileData*> played, rest;
    for (FileData* game : allGames())
        (daysAgo(game) < 0 ? rest : played).push_back(game);
    std::stable_sort(played.begin(), played.end(), [](FileData* a, FileData* b) {
        return field(a, "lastplayed") > field(b, "lastplayed");
    });
    std::shuffle(rest.begin(), rest.end(), dice());
    std::vector<FileData*>& row {played.empty() ? rest : played};
    mRows.clear();
    mRow = 0;
    mRows.push_back({played.empty() ? _("Not Played Yet") : _("Recently Played"), played.empty() ? "" : "recent",
                     {row.cbegin(), row.cbegin() + std::min(static_cast<int>(row.size()), ROW_GAMES)}, {}});
    loadFavorites();
    if (mZone == Zone::ROW && mRows[0].games.empty())
        mZone = Zone::HERO;
    showHero(mRows[0].games.empty() ? nullptr : mRows[0].games.front());
    loadPicture();
}

void GuiHome::showHero(FileData* game)
{
    mHero = game;
    mWait = 180;
    mStars = mAbout = "";
    if (!mHero) {
        mName = _("No Games Yet");
        mFacts = _("Add the folders your games are in.");
        return;
    }
    mName = title(mHero);
    const long long seconds {std::atoll(field(mHero, "playtime").c_str())};
    mFacts = systemLabel(mHero->getSourceFileData()->getSystem()) + DOT + lastPlayed(mHero) +
             (seconds > 0 ? DOT + duration(seconds) + _(" in all") : "");
    mStars = rating(mHero);
    mAbout = field(mHero, "desc");
}

void GuiHome::loadPicture()
{
    mWait = 0;
    mFade = 0.0f;
    mBefore = mPicture;
    mGlowBefore = mGlow;
    mPicture = mGlow = nullptr;
    const bool blend {Settings::getInstance()->getString("HomePicture") == "blend"};
    if (blend != mBlend)
        mBefore = mGlowBefore = nullptr;
    mBlend = blend;
    if (!mHero)
        return;
    FileData* source {mHero->getSourceFileData()};
    std::string picture {source->getFanArtPath()};
    if (picture.empty())
        picture = source->getScreenshotPath();
    if (picture.empty())
        picture = source->getCoverPath();
    if (!picture.empty()) {
        auto smooth = [] {
            auto image = std::make_shared<ImageComponent>();
            image->setLinearInterpolation(true);
            image->setMipmapping(true);
            return image;
        };
        // all of it, whatever its shape, against the right edge
        mPicture = smooth();
        mPicture->setMaxSize(glm::vec2 {mBlend ? BLEND_W : SHOT_W, mBlend ? BLEND_H : SHOT_H} * mScale);
        mPicture->setCornerRadius(mBlend ? 0.0f : 14 * mScale);
        mPicture->setImage(picture);
        if (picture == source->getScreenshotPath() && mPicture->getSize().y > 0.0f) {
            // a TV or arcade monitor made the pixels of these wider or higher: 4:3, or 3:4 upright
            const std::set<std::string> own {"3ds", "gamegear", "gb", "gba", "gbc", "lynx", "nds", "ngp", "ngpc",
                                             "psp", "psvita", "virtualboy", "wswan", "wswanc"};
            const float shape {mPicture->getSize().x / mPicture->getSize().y};
            const float tube {shape >= 1.0f && shape < 1.5f ? 4 / 3.0f : shape > 0.7f && shape < 1.0f ? 0.75f : 0.0f};
            if (tube > 0.0f && own.find(source->getSystem()->getName()) == own.cend()) {
                const float high {std::min(mBlend ? BLEND_H : SHOT_H, (mBlend ? BLEND_W : SHOT_W) / tube) * mScale};
                mPicture->setResize(high * tube, high);
            }
        }
        const glm::vec2 size {mPicture->getSize()};
        if (mBlend)
            mPicture->setPosition(mSize.x - size.x, 0.0f);
        else
            mPicture->setPosition(SHOT_RIGHT * mScale - size.x, SHOT_Y * mScale + (SHOT_H * mScale - size.y) / 2);
        mGlow = smooth();
        mGlow->setCroppedSize({mSize.x, ART_H * mScale});
        mGlow->setImage(picture);
    }
}

FileData* GuiHome::chosen() const
{
    if (mZone == Zone::ROW)
        return onViewAll() ? nullptr : mRows[mRow].games[mRows[mRow].at];
    return mZone == Zone::HERO ? mHero : nullptr;
}

void GuiHome::move(int dx, int dy)
{
    sound(SCROLLSOUND);
    if (mZone == Zone::TABS) {
        if (dy > 0)
            mZone = Zone::HERO;
        else
            mTab = moveNav(mTab, dx);
    }
    else if (mZone == Zone::HERO) {
        if (dy < 0) {
            mZone = Zone::TABS;
            mTab = NAV_HOME;
        }
        else if (dy > 0 && (!mRows[0].games.empty() || mRows.size() > 1)) {
            mZone = Zone::ROW;
            mRow = mRows[0].games.empty() ? 1 : 0;
            mGrow = 0.0f;
        }
        else if (dx > 0 && mButton == buttons() - 1) {
            mZone = Zone::TABS; // the only thing further right
            mTab = NAV_PLAYER;
        }
        else
            mButton = std::clamp(mButton + dx, 0, buttons() - 1);
    }
    else if (dy != 0) {
        mGrow = 0.0f;
        if (mRow + dy < 0 || (dy < 0 && mRows[0].games.empty()))
            mZone = Zone::HERO;
        else
            mRow = std::min(mRow + dy, static_cast<int>(mRows.size()) - 1);
    }
    else if (dx != 0) { // round at the ends when View All is between them
        const Row& row {mRows[mRow]};
        const int count {static_cast<int>(row.games.size()) + (row.system.empty() ? 0 : 1)};
        chooseInRow(row.system.empty() ? row.at + dx : (row.at + dx + count) % count);
    }
    updateHelpPrompts();
}

void GuiHome::chooseInRow(int game)
{
    Row& row {mRows[mRow]};
    const int last {static_cast<int>(row.games.size()) - 1};
    game = std::clamp(game, 0, row.system.empty() ? last : last + 1);
    if (game != row.at)
        mGrow = 0.0f;
    row.at = game;
    if (game <= last)
        row.first = std::clamp(row.first, std::max(0, game - ROW_SHOWN + 1), game);
}

void GuiHome::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mHeld != 0 && mZone == Zone::ROW) {
        mHeldTime += deltaTime;
        if (mHeldTime > 400) {
            mHeldTime -= 100;
            const int next {mRows[mRow].at + mHeld};
            if (next >= 0 && next < static_cast<int>(mRows[mRow].games.size()))
                move(mHeld, 0);
        }
    }
    auto glide = [deltaTime](float& from, float to) {
        from += (to - from) * std::min(1.0f, deltaTime / 80.0f);
        if (std::abs(to - from) < 0.005f)
            from = to;
    };
    for (Row& row : mRows)
        glide(row.scroll, static_cast<float>(row.first));
    glide(mDown, static_cast<float>(mRow));
    if (mZone == Zone::ROW && chosen() && chosen() != mHero)
        showHero(chosen());
    if (mWait > 0 && (mWait -= deltaTime) <= 0)
        loadPicture();
    if (mBlend != (Settings::getInstance()->getString("HomePicture") == "blend"))
        loadPicture(); // changed in Settings
    if (mFade < 1.0f && (mFade = std::min(1.0f, mFade + deltaTime / 250.0f)) == 1.0f)
        mBefore = mGlowBefore = nullptr;
    mGrow = std::min(1.0f, mGrow + deltaTime / 120.0f);
}

void GuiHome::openHomeTab()
{
    if (mTab != NAV_HOME) {
        openNav(mTab); // closes this for the lists
        return;
    }
    mZone = Zone::HERO;
    updateHelpPrompts();
}

void GuiHome::viewAll()
{
    for (SystemData* system : tabs())
        if (system->getName() == mRows[mRow].system) {
            sound(SELECTSOUND);
            GamelistView::sFocus = GamelistView::Focus::GAMES;
            openTab(Tab {system, ""}); // closes this
            return;
        }
}

void GuiHome::accept()
{
    if (mZone == Zone::TABS)
        openHomeTab();
    else if (onViewAll())
        viewAll();
    else if (!mHero) {
        sound(SELECTSOUND);
        GuiTeknoArcade::open("library");
    }
    else if (mZone == Zone::HERO && mButton > 0) {
        sound(SELECTSOUND);
        if (mButton == 1)
            mWindow->pushGui(new GuiGameDetails(mHero));
        else if (mButton == 2)
            mWindow->pushGui(new GuiSurpriseMe());
        else
            mWindow->pushGui(new GuiTwoPlayerPick());
    }
    else
        ViewController::getInstance()->triggerGameLaunch(chosen()); // closes this
}

bool GuiHome::input(InputConfig* config, Input input)
{
    if (ViewController::getInstance()->gameReturned(config, input))
        return true;
    mHeld = 0;
    if (input.value == 0)
        return true;
    load();
    int dx, dy;
    const bool moves {direction(config, input, dx, dy)};
    const bool previous {config->isMappedLike("leftshoulder", input)};
    if (previous || config->isMappedLike("rightshoulder", input)) {
        sound(QUICKSYSSELECTSOUND);
        stepTab(nullptr, previous ? -1 : 1); // closes this
        return true;
    }
    if (moves) {
        move(dx, dy);
        mHeld = mZone == Zone::ROW ? dx : 0;
        mHeldTime = 0;
    }
    else if (config->isMappedTo("a", input))
        accept();
    else if (config->isMappedTo("x", input)) {
        if (chosen()) {
            sound(SELECTSOUND);
            mWindow->pushGui(new GuiGameDetails(chosen()));
        }
    }
    else if (config->isMappedTo("y", input)) {
        sound(SELECTSOUND);
        mWindow->pushGui(new GuiWhosPlaying());
    }
    else if (isSearch(config, input)) {
        sound(SELECTSOUND);
        mWindow->pushGui(new GuiGameSearch());
    }
    else if (config->isMappedTo("start", input)) {
        mWindow->pushGui(new GuiQuickSettings());
    }
    return true;
}

void GuiHome::render(const glm::mat4& parentTrans)
{
    load();
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    renderHero(trans);
    renderNav(trans, NAV_HOME, mZone == Zone::TABS ? mTab : -1, [this](int item) {
        mZone = Zone::TABS;
        mTab = item;
        updateHelpPrompts();
    });
    for (int r {static_cast<int>(mRows.size()) - 1}; r >= 0; --r)
        if (!mRows[r].games.empty())
            renderRow(trans, r);
    mWindow->renderHelpPromptsEarly();
}

void GuiHome::renderHero(const glm::mat4& trans)
{
    const float s {mScale};
    Renderer* renderer {Renderer::getInstance()};
    renderer->setMatrix(trans);
    if (mHero)
        renderer->drawRect(0.0f, 0.0f, mSize.x, mSize.y, BASE, BASE);
    if (mPicture || mBefore) {
        if (mGlow || mGlowBefore) {
            // blurred behind everything, darker to the left and downwards
            const float h {ART_H * s};
            if (mGlowBefore) {
                mGlowBefore->setOpacity(mGlow ? 1.0f : 1.0f - mFade);
                if (mGlow)
                    mGlowBefore->render(trans);
            }
            if (mGlow)
                mGlow->setOpacity(mFade);
            blurred(trans, mGlow ? mGlow : mGlowBefore, BASE & (mBlend ? 0xFFFFFFB2 : 0xFFFFFF94));
            if (mBlend)
                renderer->drawRect(0.0f, 0.0f, 232 * s, h, BASE, BASE);
            renderer->drawRect(mBlend ? 232 * s : 0.0f, 0.0f, (mBlend ? 680 : 900) * s, h, BASE & (mBlend ? 0xFFFFFFFF : 0xFFFFFFC8),
                               BASE & 0xFFFFFF00, true);
            renderer->drawRect(0.0f, 235 * s, mSize.x, h - 234 * s, BASE & 0xFFFFFF00, BASE);
            renderer->drawRect(0.0f, h, mSize.x, mSize.y - h, BASE, BASE); // the blur runs over its edge
        }
        auto draw = [&](const std::shared_ptr<ImageComponent>& picture, float opacity) {
            if (!picture)
                return;
            if (!mBlend) {
                picture->setOpacity(opacity);
                picture->render(trans);
                return;
            }
            // its left and bottom edges fade into what is behind it
            const auto texture = picture->getTexture();
            if (!texture || !texture->bind(0))
                return;
            const glm::vec2 at {picture->getPosition()}, size {picture->getSize()};
            const float xs[] {0.0f, 0.22f, 1.0f}, ys[] {0.0f, 0.78f, 1.0f};
            renderer->setMatrix(trans);
            for (int i {0}; i < 4; ++i) {
                Renderer::Vertex corners[4];
                for (int c {0}; c < 4; ++c) {
                    const int col {i % 2 + c / 2}, line {i / 2 + c % 2};
                    const float seen {(col == 0 || line == 2 ? 0.0f : 255.0f) * opacity};
                    corners[c] = {glm::round(at + glm::vec2 {xs[col], ys[line]} * size), {xs[col], 1.0f - ys[line]},
                                  0xFFFFFF00u | static_cast<unsigned int>(seen)};
                }
                corners[0].shaderFlags = Renderer::ShaderFlags::PREMULTIPLIED;
                renderer->drawTriangleStrips(corners, 4);
            }
            // and its top is darker, so that the clock can be read on it
            renderer->drawRect(0.0f, 0.0f, mSize.x, 84 * s, BASE & 0xFFFFFF80, BASE & 0xFFFFFF00, false, opacity);
        };
        draw(mBefore, 1.0f - mFade);
        draw(mPicture, mFade);
        renderer->setMatrix(trans);
    }
    const float left {48 * s};
    text(trans, !mHero ? "TeknoArcade" : mRow == 0 && mRows[0].system == "recent" ? _("Continue Playing") : "", 16 * s,
         FONT_BOLD, 0xFFB9A3FF, left, 92 * s);
    const bool wide {Font::get(48 * s, FONT_BOLD)->sizeText(mName).x > 640 * s};
    const float size {(wide ? 32 : 48) * s};
    const auto big = Font::get(size, FONT_BOLD);
    text(trans, fitText(big, mName, 700 * s), size, FONT_BOLD, 0xFFFFFFFF, left,
         143 * s - big->getHeight(1.5f) / 2);
    float end {left + text(trans, mFacts, 17 * s, FONT_REG, SOFT, left, 172 * s)};
    if (!mStars.empty()) {
        end += 16 * s;
        icon(trans, "star", end, 175 * s, 17 * s, 0xFFC05CFF);
        text(trans, mStars, 17 * s, FONT_BOLD, 0xFFFFFFFF, end + 22 * s, 172 * s);
    }
    if (mHero)
        block(trans, mAbout.empty() ? _("No description yet. Settings > Games > Logos And Descriptions downloads them.") : mAbout,
              16 * s, mAbout.empty() ? DIM : TEXT, left, 198 * s, 660 * s, 84 * s);

    // Play is always the colored one; the highlighted one has the white ring
    const float y {287 * s}, h {48 * s};
    float x {left};
    auto button = [&](int i, const std::string& mark, const std::string& label, bool round) {
        const auto font = Font::get(20 * s, FONT_BOLD);
        const float words {round ? 0.0f : font->sizeText(label).x};
        const float gap {round || mark.empty() ? 0.0f : 34 * s};
        const float w {round ? h : words + gap + 56 * s};
        const bool on {mZone == Zone::HERO && mButton == i};
        if (on)
            roundRect(trans, x - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false,
                      h / 2 + 4 * s);
        roundRect(trans, x, y, w, h, i == 0 ? GRAD_A : 0x3A3560FF, i == 0 ? GRAD_B : 0x3A3560FF, true,
                  h / 2);
        if (!mark.empty())
            icon(trans, mark, round ? x + (h - 24 * s) / 2 : x + 26 * s, y + (h - 24 * s) / 2, 24 * s,
                 0xFFFFFFFF);
        if (!round)
            text(trans, label, 20 * s, FONT_BOLD, 0xFFFFFFFF, x + 28 * s + gap,
                 y + (h - font->getHeight(1.5f)) / 2);
        else if (on) // an icon says its name once it is highlighted
            text(trans, label, 16 * s, FONT_BOLD, 0xFFFFFFFF, x + w / 2, y + h + 8 * s, 0.5f);
        auto point = [this, i] {
            mZone = Zone::HERO;
            mButton = i;
            updateHelpPrompts();
        };
        mWindow->addHit(
            trans, x, y, w, h,
            [this, point] {
                point();
                accept();
            },
            point);
        x += w + 14 * s;
    };
    if (!mHero) {
        button(0, "folder", _("Add Games"), false);
    }
    else {
        button(0, "play", _("Play"), false);
        button(1, "", _("Details"), false);
        button(2, "shuffle", _("Surprise Me"), true);
        button(3, "people", _("Two-Player Pick"), true);
    }
}

void GuiHome::renderRow(const glm::mat4& trans, int r)
{
    const float s {mScale};
    Row& row {mRows[r]};
    const bool two {mRows.size() > 1}, here {mZone == Zone::ROW && mRow == r};
    const float width {(two ? 124 : 146) * s}, step {width + 18 * s};
    const float top {(354 + 232 * (r - mDown)) * s}, y0 {top + 40 * s};
    if (top < 354 * s - 200 * s)
        return; // gone under the hero
    const float from {346 * s}, end {655 * s}; // the rows move between these, the next one is cut off
    Renderer::getInstance()->pushClipRect(glm::ivec2 {0, static_cast<int>(from)}, glm::ivec2 {static_cast<int>(mSize.x), static_cast<int>(end - from)});
    const int count {static_cast<int>(row.games.size())};
    float x {48 * s};
    if (row.system == "favorites") {
        icon(trans, "heart", x, top + 4 * s, 20 * s, 0xFFFFFFFF);
        x += 29 * s;
    }
    text(trans, row.title, 19 * s, FONT_BOLD, 0xFFFFFFFF, x, top);
    if (!row.system.empty()) {
        const std::string all {_("View All")};
        const auto font = Font::get(15 * s, FONT_BOLD);
        const float w {font->sizeText(all).x + 48 * s}, left {mSize.x - 48 * s - w};
        const bool on {here && row.at == count};
        if (on)
            roundRect(trans, left - 3 * s, top - 5 * s, w + 6 * s, 38 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, 19 * s);
        roundRect(trans, left, top - 2 * s, w, 32 * s, on ? GRAD_A : 0x322E46FF, on ? GRAD_B : 0x322E46FF, true, 16 * s);
        text(trans, all, 15 * s, FONT_BOLD, 0xFFFFFFFF, left + 17 * s, top + 14 * s - font->getHeight(1.5f) / 2);
        icon(trans, "chevron_right", left + w - 29 * s, top + 5 * s, 18 * s, 0xFFFFFFFF);
        mWindow->addHit(trans, left, top - 2 * s, w, 32 * s, [this, r, count] {
            mZone = Zone::ROW;
            mRow = r;
            mRows[r].at = count;
            viewAll();
        });
    }

    const float grown {here ? 20 * s * mGrow : 0.0f};
    for (int i {std::max(0, static_cast<int>(row.scroll) - 1)}; i < count; ++i) {
        const bool on {here && i == row.at};
        const float left {48 * s + (i - row.scroll) * step + (i > row.at ? grown : 0.0f)};
        if (left > mSize.x)
            break;
        const float w {width + (on ? grown : 0.0f)}, h {w * 4 / 3};
        const float y {on ? y0 - grown * 0.25f : y0};
        if (on)
            ring(trans, left, y, w, h, s);
        row.covers.try_emplace(i, row.games[i]).first->second.render(trans, left, y, w);
        mWindow->addHit(
            trans, left, y, w, h,
            [this, r, i] {
                if (mZone == Zone::ROW && mRow == r && mRows[r].at == i) {
                    accept(); // the second tap plays it
                    return;
                }
                if (mRow != r)
                    mGrow = 0.0f;
                mZone = Zone::ROW;
                mRow = r;
                chooseInRow(i);
                updateHelpPrompts();
            },
            nullptr, {0.0f, from, mSize.x, end});
    }
    Renderer::getInstance()->popClipRect();
    if (r == 1) { // it only shows there is more
        Renderer::getInstance()->setMatrix(trans);
        Renderer::getInstance()->drawRect(0.0f, 600 * s, mSize.x, 55 * s, BASE & 0xFFFFFF00,
                                          (BASE & 0xFFFFFF00) | static_cast<unsigned int>(230 * std::max(0.0f, 1.0f - mDown)));
    }
}

std::vector<HelpPrompt> GuiHome::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mZone == Zone::TABS)
        return {HelpPrompt("a", navHint(mTab)),
                HelpPrompt("lr", _("system")), HelpPrompt("start", _("quick settings"))};
    if (!chosen() || (mZone == Zone::HERO && mButton > 0))
        prompts.push_back(HelpPrompt("a", _("open")));
    else
        prompts.push_back(HelpPrompt("a", _("play")));
    if (chosen())
        prompts.push_back(HelpPrompt("x", _("details")));
    prompts.push_back(HelpPrompt("search", _("search")));
    prompts.push_back(HelpPrompt("y", _("who's playing?")));
    prompts.push_back(HelpPrompt("start", _("quick settings")));
    return prompts;
}

// ---- Who's Playing? -----------------------------------------------------------------------

GuiWhosPlaying::GuiWhosPlaying()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mVersion {-1}
    , mCursor {0}
    , mOnEdit {false}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mLogo = brandLogo(mScale, mSize.x);
    load();
}

void GuiWhosPlaying::load()
{
    if (mVersion == Players::version())
        return;
    const bool first {mVersion == -1};
    mVersion = Players::version();
    mPlaces.clear();
    for (const auto& player : Players::all()) {
        const long long seconds {Players::playTime(player)};
        if (first && player.id == Players::current().id)
            mCursor = static_cast<int>(mPlaces.size());
        mPlaces.push_back(
            {player, false, seconds > 0 ? duration(seconds) + _(" played") : _("Nothing played yet")});
    }
    if (!Players::all().empty()) {
        if (first && Players::current().id.empty())
            mCursor = static_cast<int>(mPlaces.size());
        mPlaces.push_back({Players::guest(), false, _("Nothing is saved to a player")});
    }
    if (Players::all().size() < Players::MAX)
        mPlaces.push_back({{"", _("Add Player"), "guest"}, true, ""});
    mCursor = std::min(mCursor, static_cast<int>(mPlaces.size()) - 1);
    mOnEdit = mOnEdit && canEdit();
    if (!first)
        updateHelpPrompts(); // what the highlighted place is may have changed
}

void GuiWhosPlaying::accept()
{
    const Place& place {mPlaces[mCursor]};
    sound(SELECTSOUND);
    if (mOnEdit) {
        mWindow->pushGui(new GuiProfile(place.player.id));
        return;
    }
    if (place.add) {
        mWindow->pushGui(new GuiTextEditKeyboardPopup(
            0.0f, _("Player Name"), "",
            [this](const std::string& typed) {
                std::string name {Utils::String::trim(typed)};
                while (Utils::String::unicodeLength(name) > 16) {
                    while ((name.back() & 0xC0) == 0x80)
                        name.pop_back(); // the rest of a letter of several bytes
                    name.pop_back();
                }
                if (name.empty())
                    return;
                Players::add(name);
                load();
                mCursor = static_cast<int>(Players::all().size()) - 1;
                updateHelpPrompts();
                mWindow->pushGui(new GuiPicturePicker(mPlaces[mCursor].player));
            },
            false, _("ADD"), _("ADD THIS PLAYER?")));
        return;
    }
    if (!Players::choose(place.player.id)) {
        mWindow->pushGui(new GuiMsgBox(_("This player's file can't be read. See es_log.txt.")));
        return;
    }
    delete this;
}

bool GuiWhosPlaying::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    load();
    const int count {static_cast<int>(mPlaces.size())};
    int dx, dy;
    if (direction(config, input, dx, dy)) {
        const bool onEdit {dy != 0 ? dy > 0 && canEdit() : mOnEdit && dx == 0};
        if (dx != 0 || onEdit != mOnEdit)
            sound(SCROLLSOUND);
        mOnEdit = onEdit;
        mCursor = (mCursor + dx + count) % count;
        updateHelpPrompts();
    }
    else if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
    }
    else if (config->isMappedTo("a", input))
        accept();
    else if (config->isMappedTo("x", input) && !mPlaces[mCursor].player.id.empty())
        mWindow->pushGui(new GuiProfile(mPlaces[mCursor].player.id));
    return true;
}

void GuiWhosPlaying::render(const glm::mat4& parentTrans)
{
    load();
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    mLogo->render(trans);
    backArrow(trans);
    text(trans, _("Who's Playing?"), 51 * s, FONT_BLACK, 0xFFFFFFFF, mSize.x / 2, 112 * s, 0.5f);
    const int count {static_cast<int>(mPlaces.size())};
    const float step {std::min(213.0f, 1180.0f / count) * s}, size {step * 0.69f};
    const float nameSize {std::max(15.0f, 24.0f * step / (213 * s))};
    for (int i {0}; i < count; ++i) {
        const Place& place {mPlaces[i]};
        const float middle {mSize.x / 2 + (i - (count - 1) / 2.0f) * step};
        const float x {middle - size / 2}, y {251 * s};
        if (place.add) {
            const bool on {i == mCursor};
            roundRect(trans, x, y, size, size, on ? 0xFFFFFFFF : 0x6D678CFF, on ? 0xFFFFFFFF : 0x6D678CFF,
                      false, size / 2);
            const float edge {(on ? 5 : 3) * s};
            roundRect(trans, x + edge, y + edge, size - 2 * edge, size - 2 * edge, 0x1C1A26FF,
                      0x1C1A26FF, false, size / 2 - edge);
            icon(trans, "add", x + size * 0.3f, y + size * 0.3f, size * 0.4f, on ? 0xFFFFFFFF : SOFT);
        }
        else
            avatar(trans, place.player, x, y, size, i == mCursor && !mOnEdit);
        const auto font = Font::get(nameSize * s, FONT_BOLD);
        text(trans, fitText(font, place.player.name, step - 12 * s), nameSize * s, FONT_BOLD,
             0xFFFFFFFF, middle, y + size + 20 * s, 0.5f);
        // the note on lines as wide as its place
        TextComponent note {i == mCursor && mOnEdit ? _("Edit Profile") : place.note,
                            Font::get(std::max(12.0f, nameSize * 0.64f) * s, FONT_REG),
                            i == mCursor && mOnEdit ? 0xFFFFFFFF : DIM,
                            ALIGN_CENTER,
                            ALIGN_TOP,
                            glm::ivec2 {0, 1}};
        note.setSize(step - 26 * s, 0.0f);
        note.setPosition(middle - (step - 26 * s) / 2, y + size + 24 * s + nameSize * 1.5f * s);
        note.render(trans);
        mWindow->addHit(
            trans, middle - step / 2, y - 12 * s, step, size + 110 * s,
            [this, i] {
                mCursor = i;
                mOnEdit = false;
                accept();
            },
            [this, i] {
                mCursor = i;
                mOnEdit = false;
                updateHelpPrompts();
            });
        if (place.add || place.player.id.empty())
            continue;
        // the pencil, on the edge of the picture
        const bool on {i == mCursor && mOnEdit};
        const float d {std::max(36 * s, size * 0.3f)}, px {x + size - d * 0.86f}, py {y + size - d * 0.86f}, rim {3 * s};
        roundRect(trans, px - rim, py - rim, d + 2 * rim, d + 2 * rim, 0x1C1A26FF, 0x1C1A26FF, false, d / 2 + rim);
        roundRect(trans, px, py, d, d, on ? 0xFFFFFFFF : 0x4A4468FF, on ? 0xFFFFFFFF : 0x4A4468FF, false, d / 2);
        icon(trans, "edit", px + d * 0.25f, py + d * 0.25f, d * 0.5f, on ? 0x1C1A26FF : 0xFFFFFFFF);
        auto point = [this, i] {
            mCursor = i;
            mOnEdit = true;
            updateHelpPrompts();
        };
        mWindow->addHit(
            trans, px - rim, py - rim, d + 2 * rim, d + 2 * rim,
            [this, point] {
                point();
                accept();
            },
            point);
    }
    text(trans, _("Each player has their own favorites, play time and last played games."), 18 * s,
         FONT_REG, SOFT, mSize.x / 2, 566 * s, 0.5f);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiWhosPlaying::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts {HelpPrompt("a", mOnEdit ? _("profile") : mPlaces[mCursor].add ? _("add") : _("choose"))};
    if (canEdit() && !mOnEdit)
        prompts.push_back(HelpPrompt("x", _("profile")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}

// ---- Surprise Me --------------------------------------------------------------------------

GuiSurpriseMe::GuiSurpriseMe()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mAll {allGames()}
    , mChips {"", "favorites", "never", "two"}
    , mChipTexts {_("Any Game"), _("Favorites"), _("Never Played"), _("Two Players")}
    , mChip {0}
    , mOnChips {false}
    , mButton {0}
    , mFrom {0}
    , mTo {0}
    , mTime {SPIN}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mLogo = brandLogo(mScale, mSize.x);
    for (SystemData* system : tabs())
        if (std::any_of(mAll.cbegin(), mAll.cend(),
                        [system](FileData* game) { return game->getSystem() == system; })) {
            mChips.push_back("system " + system->getName());
            mChipTexts.push_back(systemLabel(system));
        }
    filter();
}

void GuiSurpriseMe::filter()
{
    const std::string& chip {mChips[mChip]};
    mGames.clear();
    for (FileData* game : mAll)
        if (chip.empty() || (chip == "favorites" && game->getFavorite()) ||
            (chip == "never" && daysAgo(game) < 0) || (chip == "two" && mostPlayers(game) >= 2) ||
            chip == "system " + game->getSystem()->getName())
            mGames.push_back(game);
    mReel.clear();
    if (mGames.empty())
        mOnChips = true;
    spin();
}

void GuiSurpriseMe::spin()
{
    if (mGames.empty())
        return;
    // the longer since a game was played, the likelier; never played like some three months
    std::vector<double> weights;
    for (FileData* game : mGames) {
        const int days {daysAgo(game)};
        weights.push_back(days < 0 ? 3.0 : 0.25 + std::min(days / 30.0, 2.75));
    }
    std::discrete_distribution<int> pick {weights.cbegin(), weights.cend()};
    // it starts from the covers now shown
    std::vector<GameCover> reel;
    for (int i {-2}; i <= 2; ++i)
        reel.push_back(mReel.empty() ? GameCover {mGames[roll(static_cast<int>(mGames.size()))]} :
                                       mReel[mTo + i]);
    mFrom = 2;
    mTo = 16;
    for (int i {5}; i <= mTo + 2; ++i) {
        FileData* game {mGames[pick(dice())]};
        // not twice in a row, where there is another
        for (int tries {0}; tries < 20 && game == reel.back().game; ++tries)
            game = mGames[pick(dice())];
        reel.push_back(GameCover {game});
    }
    mReel = reel;
    mTime = 0;
    FileData* game {mReel[mTo].game};
    mName = title(game);
    const std::string players {playersOf(game)};
    mFacts = systemLabel(game->getSourceFileData()->getSystem()) + "\n" +
             (players.empty() ? "" : players + "\n") + lastPlayed(game);
    mButton = 0;
}

void GuiSurpriseMe::accept()
{
    if (mGames.empty())
        return;
    if (spinning())
        mTime = SPIN;
    else if (mOnChips) {
        mOnChips = false;
        spin();
    }
    else if (mButton == 1)
        spin();
    else
        ViewController::getInstance()->triggerGameLaunch(mReel[mTo].game); // closes this
}

bool GuiSurpriseMe::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    int dx, dy;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
        return true;
    }
    if (config->isMappedTo("a", input)) {
        accept();
        return true;
    }
    if (direction(config, input, dx, dy)) {
        sound(SCROLLSOUND);
        if (mOnChips && dx != 0) {
            const int chip {std::clamp(mChip + dx, 0, static_cast<int>(mChips.size()) - 1)};
            if (chip != mChip) {
                mChip = chip;
                filter();
            }
        }
        else if (mOnChips && dy > 0 && !mGames.empty())
            mOnChips = false;
        else if (!mOnChips && dy < 0 && mButton == 0)
            mOnChips = true;
        else if (!mOnChips && dy != 0)
            mButton = dy > 0 ? 1 : 0;
        updateHelpPrompts();
    }
    else if (isSearch(config, input)) {
        if (!spinning())
            spin();
    }
    else if (config->isMappedTo("x", input) && !mGames.empty()) {
        mTime = SPIN;
        mWindow->pushGui(new GuiGameDetails(mReel[mTo].game));
    }
    return true;
}

void GuiSurpriseMe::update(int deltaTime)
{
    if (spinning() && !mReel.empty()) {
        auto place = [this] {
            const float t {1.0f - static_cast<float>(mTime) / SPIN};
            return static_cast<int>(mFrom + (mTo - mFrom) * (1.0f - t * t * t));
        };
        const int was {place()};
        mTime = std::min(mTime + deltaTime, static_cast<int>(SPIN));
        if (place() != was)
            sound(SCROLLSOUND);
    }
    GuiComponent::update(deltaTime);
}

void GuiSurpriseMe::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    mLogo->render(trans);
    header(trans, _("Home"), _("Surprise Me"));
    renderChips(trans, mChipTexts, mChip, mOnChips, 40 * s, mSize.x - 40 * s, 124 * s, [this](int i) {
        mChip = i;
        filter();
        updateHelpPrompts();
    });
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(0.0f, 193 * s, mSize.x, 373 * s, 0x00000050, 0x00000050);
    if (mReel.empty()) {
        text(trans, _("No games here."), 24 * s, FONT_BOLD, SOFT, mSize.x / 2, 360 * s, 0.5f);
        mWindow->renderHelpPromptsEarly();
        return;
    }

    const float t {1.0f - static_cast<float>(mTime) / SPIN};
    const float at {mFrom + (mTo - mFrom) * (1.0f - t * t * t)};
    // x, y and width of the places from the third left of the middle to the third right of it
    const glm::vec3 places[] {{-280, 260, 180}, {-60, 260, 180}, {153, 260, 180}, {371, 215, 248},
                              {947, 260, 180},  {1160, 260, 180}, {1380, 260, 180}};
    for (int i {0}; i < static_cast<int>(mReel.size()); ++i) {
        const float away {i - at};
        if (away <= -3.0f || away >= 3.0f)
            continue;
        const int left {static_cast<int>(std::floor(away))};
        const glm::vec3 box {glm::mix(places[left + 3], places[left + 4], away - left) * s};
        if (i == mTo && !spinning())
            ring(trans, box.x, box.y, box.z, box.z * 4 / 3, s);
        mReel[i].render(trans, box.x, box.y, box.z);
        const unsigned int shade {
            static_cast<unsigned int>(std::min(std::abs(away) * 85.0f, 170.0f))};
        if (shade > 0)
            roundRect(trans, box.x, box.y, box.z, box.z * 4 / 3, 0x0D0C1200 | shade,
                      0x0D0C1200 | shade, false, 10 * s);
    }
    if (!spinning()) {
        const float x {656 * s};
        text(trans, _("Your Game Is"), 17 * s, FONT_REG, DIM, x, 224 * s);
        const bool wide {Font::get(46 * s, FONT_BLACK)->sizeText(mName).x > 260 * s};
        const auto font = Font::get((wide ? 27 : 46) * s, FONT_BLACK);
        TextComponent name {mName,      font, 0xFFFFFFFF, ALIGN_LEFT, ALIGN_TOP, glm::ivec2 {0, 0},
                            glm::vec3 {x, 250 * s, 0.0f}, glm::vec2 {280 * s, 72 * s}, 0x00000000,
                            1.15f};
        name.render(trans);
        TextComponent facts {mFacts, Font::get(17 * s, FONT_REG), SOFT, ALIGN_LEFT, ALIGN_TOP,
                             glm::ivec2 {0, 1}};
        facts.setSize(280 * s, 0.0f);
        facts.setPosition(x, 326 * s);
        facts.render(trans);
        for (int i {0}; i < 2; ++i)
            button(
                trans, i == 0 ? "play" : "shuffle", i == 0 ? _("Play") : _("Spin Again"), x,
                (427 + i * 66) * s, 253 * s, 53 * s, !mOnChips && mButton == i,
                [this, i] {
                    mOnChips = false;
                    mButton = i;
                    accept();
                },
                [this, i] {
                    mOnChips = false;
                    mButton = i;
                });
    }
    text(trans, _("Games you haven't played for a while come up more often."), 18 * s, FONT_REG, SOFT,
         mSize.x / 2, 592 * s, 0.5f);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiSurpriseMe::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (!mGames.empty()) {
        prompts.push_back(HelpPrompt("a", mOnChips ? _("spin") : _("ok")));
        prompts.push_back(HelpPrompt("search", _("spin again")));
        prompts.push_back(HelpPrompt("x", _("details")));
    }
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}

// ---- Two-Player Pick ----------------------------------------------------------------------

GuiTwoPlayerPick::GuiTwoPlayerPick()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mAll {allGames()}
    , mOther {0}
    , mStep {Step::FIRST}
    , mWinner {0}
    , mAngle {0.0f}
    , mStart {0.0f}
    , mEnd {0.0f}
    , mTime {0}
    , mDx {0}
    , mDy {0}
    , mHeldTime {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    const float s {mScale};
    mLogo = brandLogo(s, mSize.x);
    const Players::Player& first {Players::current()};
    const bool nobody {Players::all().empty()};
    mSides[0] = {first, nobody ? _("Player 1") : first.name,
                 nobody ? 0x2FA866FF : Players::color(first), 0, nullptr};
    const auto& all = Players::all();
    for (size_t i {0}; i < all.size(); ++i)
        if (all[i].id == first.id)
            mOther = i + 1;
    setOther(mOther);
    for (int i {0}; i < 2; ++i) {
        mWheel[i] = std::make_shared<ImageComponent>();
        mWheel[i]->setLinearInterpolation(true);
        mWheel[i]->setImage(i == 0 ? ":/graphics/teknoarcade/wheel_a.svg" :
                                     ":/graphics/teknoarcade/wheel_b.svg");
        mWheel[i]->setResize(273 * s, 273 * s);
        mWheel[i]->setOrigin(0.5f, 0.5f);
        mWheel[i]->setPosition(mSize.x / 2, 340 * s);
        show(mSides[i], roll(static_cast<int>(mAll.size())));
    }
    mPointer = std::make_shared<ImageComponent>();
    mPointer->setLinearInterpolation(true);
    mPointer->setImage(":/graphics/teknoarcade/wheel_pointer.svg");
    mPointer->setResize(40 * s, 44 * s);
    mPointer->setPosition(mSize.x / 2 - 20 * s, 194 * s);
}

void GuiTwoPlayerPick::setOther(size_t player)
{
    // the players after the first one, then a guest
    const auto& all = Players::all();
    mOther = player % (all.size() + 1);
    if (mOther < all.size() && all[mOther].id == mSides[0].player.id)
        mOther = (mOther + 1) % (all.size() + 1);
    Side& side {mSides[1]};
    side.player = mOther < all.size() ? all[mOther] : Players::guest();
    side.name = side.player.id.empty() ? _("Player 2") : side.player.name;
    side.color = side.player.id.empty() ? 0x1877C4FF : Players::color(side.player);
    if (side.color == mSides[0].color)
        side.color = 0xC4503FFF;
}

void GuiTwoPlayerPick::show(Side& side, int game)
{
    side.game = game;
    side.cover = std::make_shared<GameCover>(mAll[game]);
}

void GuiTwoPlayerPick::browse(int dx, int dy)
{
    if (mStep != Step::FIRST && mStep != Step::SECOND)
        return;
    Side& side {mSides[mStep == Step::FIRST ? 0 : 1]};
    const int count {static_cast<int>(mAll.size())};
    int game {side.game};
    if (dx != 0)
        game = (game + dx + count) % count;
    else {
        // to the next letter, or back to this one's first game and then the one before
        auto letter = [this](int i) { return Utils::String::toLower(title(mAll[i])).substr(0, 1); };
        if (dy > 0) {
            const std::string was {letter(game)};
            do
                game = (game + 1) % count;
            while (letter(game) == was && game != side.game);
        }
        else {
            game = (game - 1 + count) % count;
            while (game > 0 && letter(game - 1) == letter(game))
                --game;
        }
    }
    if (game != side.game) {
        sound(SCROLLSOUND);
        show(side, game);
    }
}

void GuiTwoPlayerPick::accept()
{
    if (mStep == Step::SPINNING)
        return;
    mDx = mDy = 0;
    if (mStep == Step::DONE) {
        ViewController::getInstance()->triggerGameLaunch(mAll[mSides[mWinner].game]); // closes this
        return;
    }
    sound(SELECTSOUND);
    if (mStep == Step::READY) {
        // a slice of the winner's color stops under the pointer, which is at the top (270 degrees):
        // slices are 30 degrees wide, the first player's are the even ones
        mWinner = roll(2);
        const float slice {roll(6) * 2.0f + mWinner};
        const float inside {15.0f + (roll(21) - 10)};
        mStart = std::fmod(mAngle, 360.0f);
        mEnd = 360.0f * 6 + std::fmod(630.0f - (slice * 30.0f + inside), 360.0f);
        mTime = 0;
        mStep = Step::SPINNING;
    }
    else
        mStep = mStep == Step::FIRST ? Step::SECOND : Step::READY;
    updateHelpPrompts();
}

void GuiTwoPlayerPick::back()
{
    sound(BACKSOUND);
    mDx = mDy = 0;
    if (mStep == Step::FIRST) {
        delete this;
        return;
    }
    mStep = mStep == Step::SECOND ? Step::FIRST : mStep == Step::READY ? Step::SECOND : Step::READY;
    updateHelpPrompts();
}

bool GuiTwoPlayerPick::input(InputConfig* config, Input input)
{
    int dx, dy;
    if (direction(config, input, dx, dy)) {
        mDx = mDy = 0;
        if (input.value != 0) {
            mDx = dx;
            mDy = dy;
            mHeldTime = -400;
            browse(dx, dy);
        }
        return true;
    }
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input))
        back();
    else if (config->isMappedTo("a", input) ||
             (config->isMappedTo("start", input) && mStep == Step::READY))
        accept();
    else if (config->isMappedTo("y", input) && mStep == Step::SECOND) {
        setOther(mOther + 1);
        sound(SCROLLSOUND);
    }
    return true;
}

void GuiTwoPlayerPick::update(int deltaTime)
{
    if (mDx != 0 || mDy != 0) {
        mHeldTime += deltaTime;
        while (mHeldTime >= 110) {
            mHeldTime -= 110;
            browse(mDx, mDy);
        }
    }
    if (mStep == Step::SPINNING) {
        const int was {static_cast<int>(mAngle / 30.0f)};
        mTime = std::min(mTime + deltaTime, static_cast<int>(SPIN));
        const float t {1.0f - static_cast<float>(mTime) / SPIN};
        mAngle = mStart + (mEnd - mStart) * (1.0f - t * t * t);
        if (static_cast<int>(mAngle / 30.0f) != was)
            sound(SCROLLSOUND);
        if (mTime == SPIN) {
            mStep = Step::DONE;
            sound(SELECTSOUND);
            updateHelpPrompts();
        }
    }
    GuiComponent::update(deltaTime);
}

void GuiTwoPlayerPick::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    mLogo->render(trans);
    header(trans, _("Home"), _("Two-Player Pick"));
    for (int i {0}; i < 2; ++i) {
        const Side& side {mSides[i]};
        const float x {(i == 0 ? 60.0f : 820.0f) * s}, y {123 * s}, w {400 * s}, h {510 * s};
        const bool turn {mStep == (i == 0 ? Step::FIRST : Step::SECOND)};
        const bool picked {!turn && (i == 0 || mStep != Step::FIRST)};
        const bool won {mStep == Step::DONE && mWinner == i};
        const float edge {(turn || won ? 5 : 3) * s};
        const unsigned int line {turn || won ? 0xFFFFFFFF : side.color};
        roundRect(trans, x, y, w, h, line, line, false, 17 * s);
        roundRect(trans, x + edge, y + edge, w - 2 * edge, h - 2 * edge, 0x1C1930FF, 0x1C1930FF, false,
                  17 * s - edge);
        playerPicture(trans, side.player, side.color, x + 24 * s, y + 20 * s, 51 * s);
        const std::string state {won    ? _("Wins!") :
                                 turn   ? _("Choosing") :
                                 mStep == Step::DONE ? "" :
                                 picked ? _("Ready") :
                                          _("Next")};
        const float room {w - 106 * s - Font::get(17 * s, FONT_BOLD)->sizeText(state).x - 36 * s};
        text(trans, fitText(Font::get(25 * s, FONT_BOLD), side.name, room), 25 * s, FONT_BOLD,
             0xFFFFFFFF, x + 90 * s, y + 27 * s);
        text(trans, state, 17 * s, FONT_BOLD, picked ? 0x7FE0ABFF : DIM, x + w - 24 * s, y + 33 * s,
             1.0f);
        if (i == 1 && mStep == Step::FIRST) {
            icon(trans, "help", x + w / 2 - 60 * s, y + 200 * s, 120 * s, 0x4A4568FF);
            continue;
        }
        const float cx {x + 85.5f * s}, cy {y + 92 * s}, cw {229 * s};
        side.cover->render(trans, cx, cy, cw);
        if (mStep == Step::DONE && !won)
            roundRect(trans, cx, cy, cw, cw * 4 / 3, 0x0D0C12A0, 0x0D0C12A0, false, 13 * s);
        const auto font = Font::get(18 * s, FONT_BOLD);
        text(trans, fitText(font, title(mAll[side.game]), w - 50 * s), 18 * s, FONT_BOLD, 0xFFFFFFFF,
             x + w / 2, y + 414 * s, 0.5f);
        text(trans, systemLabel(mAll[side.game]->getSourceFileData()->getSystem()), 15 * s, FONT_REG,
             DIM, x + w / 2, y + 446 * s, 0.5f);
        if (!turn)
            continue;
        icon(trans, "chevron_left", x + 22 * s, y + 222 * s, 44 * s, 0xFFFFFFFF);
        icon(trans, "chevron_right", x + w - 66 * s, y + 222 * s, 44 * s, 0xFFFFFFFF);
        mWindow->addHit(trans, x, cy, 85 * s, cw * 4 / 3, [this] { browse(-1, 0); });
        mWindow->addHit(trans, x + w - 85 * s, cy, 85 * s, cw * 4 / 3, [this] { browse(1, 0); });
        mWindow->addHit(trans, cx, cy, cw, cw * 4 / 3, [this] { accept(); });
    }

    roundRect(trans, mSize.x / 2 - 137 * s, 203 * s, 274 * s, 274 * s, 0x0D0C12FF, 0x0D0C12FF, false,
              137 * s);
    for (int i {0}; i < 2; ++i) {
        mWheel[i]->setColorShift(mSides[i].color);
        mWheel[i]->setRotationDegrees(mAngle);
        mWheel[i]->render(trans);
    }
    roundRect(trans, mSize.x / 2 - 41 * s, 299 * s, 82 * s, 82 * s, 0xFFFFFFFF, 0xFFFFFFFF, false,
              41 * s);
    text(trans, "VS", 24 * s, FONT_BLACK, 0x171425FF, mSize.x / 2, 322 * s, 0.5f);
    mPointer->render(trans);
    if (mStep == Step::READY || mStep == Step::DONE)
        button(trans, mStep == Step::DONE ? "play" : "", mStep == Step::DONE ? _("Play") : _("Spin"),
               523 * s, 527 * s, 234 * s, 53 * s, true, [this] { accept(); }, nullptr);
    else if (mStep != Step::SPINNING)
        text(trans, mSides[mStep == Step::FIRST ? 0 : 1].name + _(", pick a game"), 17 * s, FONT_BOLD,
             SOFT, mSize.x / 2, 538 * s, 0.5f);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiTwoPlayerPick::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mStep == Step::SPINNING)
        return prompts;
    if (mStep == Step::FIRST || mStep == Step::SECOND) {
        prompts.push_back(HelpPrompt("left/right", _("game")));
        prompts.push_back(HelpPrompt("up/down", _("letter")));
        prompts.push_back(HelpPrompt("a", _("pick")));
        if (mStep == Step::SECOND && Players::all().size() > 1)
            prompts.push_back(HelpPrompt("y", _("other player")));
    }
    else
        prompts.push_back(HelpPrompt("a", mStep == Step::READY ? _("spin") : _("play")));
    prompts.push_back(HelpPrompt("b", mStep == Step::FIRST ? _("back") : _("change your pick")));
    return prompts;
}
