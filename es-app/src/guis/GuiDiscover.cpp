//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiDiscover.cpp
//

#include "guis/GuiDiscover.h"

#include "CollectionSystemsManager.h"
#include "Window.h"
#include "guis/GuiAuthor.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiTextEditKeyboardPopup.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"
#include "views/ViewController.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const std::string DOT {" \xC2\xB7 "}, FOLLOWED {"*"}; // the choice beside the addons' keys
    const int TYPES {3}, MENU_SHOWN {10};
    const float LEFT {48.0f}, WIDTH {788.0f}, BAR_Y {92.0f}, BAR_H {38.0f}; // in 1280x720 units

    unsigned int rgb(const std::string& color)
    {
        if (color.size() != 7 || color.find_first_not_of("0123456789abcdefABCDEF", 1) != std::string::npos)
            return 0;
        return static_cast<unsigned int>(std::stoul(color.substr(1), nullptr, 16)) << 8 | 0xFF;
    }

    std::string kindIcon(const std::string& tab)
    {
        return tab == "Controls"       ? "sports_esports" :
               tab == "Gameplay"       ? "tune" :
               tab == "Cheats"         ? "bolt" :
               tab == "Look And Sound" ? "photo_library" :
               tab == "Cabinet"        ? "lightbulb" :
                                         "package";
    }
} // namespace

GuiDiscover::GuiDiscover(Type type, const std::string& source)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mType {type}
    , mSource {source}
    , mZone {Zone::BAR}
    , mNav {NAV_DISCOVER}
    , mBar {type}
    , mMenu {0}
    , mCursor {0}
    , mButton {0}
    , mFilterX {0.0f, 0.0f, 0.0f}
    , mStale {false}
    , mAddons {-1}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    askGames(source == "igdb" ? "igdb-popular" : source.empty() || source.find('-') != std::string::npos ? source : source + "-0", "");
    askItems();
}

void GuiDiscover::askGames(const std::string& list, const std::string& system)
{
    mGames.clear();
    mNote.clear();
    mAskedGames = GuiTeknoArcade::askLater("addons/discover/" + list + "/" + system);
    filter();
}

void GuiDiscover::askItems() { mAskedItems = GuiTeknoArcade::askLater("addons/store"); }

void GuiDiscover::takeGames(const rapidjson::Value& reply)
{
    if (reply.HasMember("arcade"))
        mLibrary.read(reply["arcade"]);
    mNote = Titles::text(reply, "note");
    auto pairs = [&reply](const std::string& name, const char* list, const char* chosen, bool whose) {
        Filter filter {name, {}, 0};
        const std::string now {Titles::text(reply, chosen)};
        if (reply.HasMember(list) && reply[list].IsArray())
            for (auto& entry : reply[list].GetArray())
                if (entry.IsArray() && entry.Size() >= 2 && entry[0].IsString() && entry[1].IsString()) {
                    if (entry[0].GetString() == now)
                        filter.chosen = static_cast<int>(filter.choices.size());
                    filter.choices.push_back({entry[0].GetString(),
                                              entry[1].GetString() + (whose && entry.Size() > 2 && entry[2].IsString() ?
                                                                          DOT + entry[2].GetString() :
                                                                          "")});
                }
        return filter;
    };
    const std::string genre {mFilters[GAMES].size() > 2 ? mFilters[GAMES][2].id() : ""};
    mFilters[GAMES] = {pairs(_("List"), "lists", "list", true), pairs(_("System"), "systems", "system", false)};
    mGames.clear();
    std::map<std::string, std::string> genres;
    if (reply.HasMember("games") && reply["games"].IsArray())
        for (auto& entry : reply["games"].GetArray()) {
            mGames.push_back(Titles::title(entry, mLibrary));
            for (const std::string& name : mGames.back().genres)
                genres[name] = name;
        }
    Filter by {_("Genre"), {{"", _("Any")}}, 0};
    for (const auto& name : genres) {
        if (name.first == genre)
            by.chosen = static_cast<int>(by.choices.size());
        by.choices.push_back(name);
    }
    mFilters[GAMES].push_back(by);
    if (mFilters[GAMES][0].choices.empty())
        mFilters[GAMES].clear();
}

GuiDiscover::Item GuiDiscover::readItem(const rapidjson::Value& entry)
{
    Item item {Titles::text(entry, "key"),    Titles::text(entry, "name"),  Titles::text(entry, "tab"),
               Titles::text(entry, "group"),  Titles::text(entry, "state"), Titles::text(entry, "about"),
               Titles::text(entry, "source"), Titles::text(entry, "shop"),  Titles::text(entry, "author"), {}};
    if (entry.HasMember("theme") && entry["theme"].IsObject() && entry["theme"].MemberCount() > 0)
        for (const char* key : {"background", "surface", "accent", "accent_end"})
            item.theme.push_back(rgb(Titles::text(entry["theme"], key)));
    if (const std::string bare {Utils::String::removeParenthesis(item.group)}; !bare.empty())
        item.group = bare; // a game's name without (USA)
    return item;
}

void GuiDiscover::takeItems(const rapidjson::Document& reply)
{
    const std::string was {item() != nullptr ? item()->key : ""};
    mItems.clear();
    if (reply.HasMember("items") && reply["items"].IsArray())
        for (auto& entry : reply["items"].GetArray())
            mItems.push_back(readItem(entry));
    mFollowing.clear();
    if (reply.HasMember("following") && reply["following"].IsArray())
        for (auto& name : reply["following"].GetArray())
            if (name.IsString())
                mFollowing.insert(Utils::String::toLower(name.GetString()));
    mAddons = reply.HasMember("stores") && reply["stores"].IsInt() ? reply["stores"].GetInt() : 0;

    for (Type type : {THEMES, PATCHES}) {
        std::map<std::string, std::string> sources, groups, kinds;
        for (const Item& item : mItems)
            if (item.theme.empty() == (type == PATCHES)) {
                sources[item.source] = item.shop;
                groups[item.group] = item.group;
                kinds[item.tab] = item.tab;
            }
        std::vector<Filter> filters;
        for (const auto& [name, choices] :
             std::vector<std::pair<std::string, std::map<std::string, std::string>>> {
                 {_("From"), sources}, {_("For"), groups}, {_("Kind"), kinds}}) {
            if (type == THEMES && !filters.empty())
                break;
            const size_t place {filters.size()};
            const std::string kept {mFilters[type].size() > place ? mFilters[type][place].id() :
                                    place == 0                    ? mSource :
                                                                    ""};
            Filter filter {name, {{"", place == 1 ? _("My Games") : _("Any")}}, 0};
            if (place == 0 && !mFollowing.empty()) {
                if (kept == FOLLOWED)
                    filter.chosen = 1;
                filter.choices.push_back({FOLLOWED, _("Authors I Follow")});
            }
            for (const auto& choice : choices)
                if (!choice.first.empty()) {
                    if (choice.first == kept)
                        filter.chosen = static_cast<int>(filter.choices.size());
                    filter.choices.push_back(choice);
                }
            filters.push_back(filter);
        }
        mFilters[type] = filters;
    }
    filter();
    for (int i {0}; i < static_cast<int>(mShown.size()); ++i)
        if (mType != GAMES && mItems[mShown[i]].key == was)
            mCursor = i;
}

void GuiDiscover::filter()
{
    mShown.clear();
    const std::string typed {Utils::String::toLower(mSearch)};
    auto fits = [&typed](const std::string& name) {
        return typed.empty() || Utils::String::toLower(name).find(typed) != std::string::npos;
    };
    const auto& by = mFilters[mType];
    if (mType == GAMES) {
        const std::string genre {by.size() > 2 ? by[2].id() : ""};
        for (int i {0}; i < static_cast<int>(mGames.size()); ++i) {
            const auto& genres = mGames[i].genres;
            if (fits(mGames[i].name) &&
                (genre.empty() || std::find(genres.cbegin(), genres.cend(), genre) != genres.cend()))
                mShown.push_back(i);
        }
    }
    else
        for (int i {0}; i < static_cast<int>(mItems.size()); ++i) {
            const Item& item {mItems[i]};
            auto same = [&by](size_t place, const std::string& value) {
                return by.size() <= place || by[place].id().empty() || by[place].id() == value;
            };
            const bool from {!by.empty() && by[0].id() == FOLLOWED ? mFollowing.count(Utils::String::toLower(item.author)) > 0 :
                                                                     same(0, item.source)};
            if (item.theme.empty() == (mType == PATCHES) && fits(item.name + " " + item.group + " " + item.author) && from &&
                same(1, item.group) && same(2, item.tab))
                mShown.push_back(i);
        }
    mCursor = std::clamp(mCursor, 0, std::max(0, static_cast<int>(mShown.size()) - 1));
    if (mShown.empty() && mZone == Zone::GRID) {
        mZone = Zone::BAR;
        mBar = mType;
    }
    mButton = std::min(mButton, buttons() - 1);
}

int GuiDiscover::buttons() const 
{
    return (game() != nullptr && game()->own != nullptr) || (item() != nullptr && !item()->author.empty()) ? 2 : 1;
}

void GuiDiscover::setType(Type type)
{
    mType = type;
    mCursor = mButton = 0;
    mMessage.clear();
    filter();
}

void GuiDiscover::choose(int choice)
{
    Filter& chosen {mFilters[mType][mBar - TYPES]};
    mZone = Zone::BAR;
    if (choice == chosen.chosen)
        return;
    chosen.chosen = choice;
    mCursor = 0;
    mMessage.clear();
    if (mType == GAMES && mBar - TYPES < 2) // another list or system: TeknoArcade has those
        askGames(mFilters[GAMES][0].id(), mFilters[GAMES][1].id());
    else
        filter();
}

void GuiDiscover::search()
{
    sound(SELECTSOUND);
    mWindow->pushGui(new GuiTextEditKeyboardPopup(
        0.0f, _("Search In This List"), mSearch,
        [this](const std::string& typed) {
            mSearch = Utils::String::trim(typed);
            mCursor = 0;
            filter();
            if (!mShown.empty())
                mZone = Zone::GRID;
            updateHelpPrompts();
        },
        false, _("SEARCH"), _("SEARCH?")));
}

void GuiDiscover::install()
{
    mMessage = _("Downloading...");
    mInstalling = GuiTeknoArcade::askLater("addons/store/item/" + item()->key, "\"do\":\"install\"");
}

void GuiDiscover::press(int button)
{
    if (mInstalling != nullptr)
        return;
    if (mShown.empty())
        openNav(NAV_ADDONS); // closes this
    else if (mType == GAMES && button == 1) {
        CollectionSystemsManager::getInstance()->toggleGameInCollection(game()->own);
        ViewController::getInstance()->onFileChanged(game()->own, true);
    }
    else if (mType == GAMES)
        Titles::open(*game());
    else if (button == 1) {
        mStale = true; // it may install some of these too
        mWindow->pushGui(new GuiAuthor(item()->author, item()->name));
    }
    else if (item()->state == "Installed") {
        mStale = true; // read again once that page is closed: update() runs only for the top one
        GuiTeknoArcade::open("addons/store/item/" + item()->key);
    }
    else
        install();
}

bool GuiDiscover::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        if (mZone == Zone::MENU)
            mZone = Zone::BAR;
        else if (mZone == Zone::CARD && !mShown.empty())
            mZone = Zone::GRID;
        else {
            delete this;
            return true;
        }
        updateHelpPrompts();
        return true;
    }
    if (isSearch(config, input) && mZone != Zone::MENU) {
        search();
        return true;
    }
    if (config->isMappedTo("y", input)) {
        if (mZone != Zone::MENU && buttons() == 2) {
            sound(SELECTSOUND);
            press(1);
        }
        return true;
    }
    if (config->isMappedTo("a", input)) {
        if (mZone == Zone::NAV && mNav != NAV_DISCOVER) {
            openNav(mNav); // closes this, but for the player
            return true;
        }
        sound(SELECTSOUND);
        const bool leaves {mZone == Zone::CARD && mShown.empty()};
        if (mZone == Zone::NAV)
            mZone = Zone::BAR;
        else if (mZone == Zone::BAR && mBar >= TYPES) {
            mZone = Zone::MENU;
            mMenu = mFilters[mType][mBar - TYPES].chosen;
        }
        else if (mZone == Zone::BAR)
            mZone = mShown.empty() ? Zone::CARD : Zone::GRID;
        else if (mZone == Zone::MENU)
            choose(mMenu);
        else
            press(mZone == Zone::CARD ? mButton : 0);
        if (!leaves) // this is gone
            updateHelpPrompts();
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy))
        return true;
    sound(SCROLLSOUND);
    const int count {static_cast<int>(mShown.size())}, across {columns()};
    if (mZone == Zone::NAV) {
        if (dy > 0) {
            mZone = Zone::BAR;
            mBar = mType;
        }
        else
            mNav = moveNav(mNav, dx);
    }
    else if (mZone == Zone::MENU)
        mMenu = std::clamp(mMenu + dy, 0, static_cast<int>(mFilters[mType][mBar - TYPES].choices.size()) - 1);
    else if (mZone == Zone::BAR) {
        if (dy < 0) {
            mZone = Zone::NAV;
            mNav = NAV_DISCOVER;
        }
        else if (dy > 0) {
            mZone = count > 0 ? Zone::GRID : Zone::CARD;
            mButton = 0;
        }
        else {
            mBar = std::clamp(mBar + dx, 0, TYPES - 1 + static_cast<int>(mFilters[mType].size()));
            if (mBar < TYPES && mBar != mType)
                setType(static_cast<Type>(mBar));
        }
    }
    else if (mZone == Zone::GRID) {
        const int before {mCursor};
        if (dy < 0 && mCursor < across) {
            mZone = Zone::BAR;
            mBar = mType;
        }
        else if (dy != 0)
            mCursor = dy > 0 && mCursor / across == (count - 1) / across ? mCursor : std::min(mCursor + dy * across, count - 1);
        else if (dx > 0 && (mCursor % across == across - 1 || mCursor == count - 1)) {
            mZone = Zone::CARD;
            mButton = 0;
        }
        else if (dx > 0 || mCursor % across > 0)
            mCursor += dx;
        if (mCursor != before && mInstalling == nullptr)
            mMessage.clear();
    }
    else if (dy < 0) {
        mZone = Zone::BAR;
        mBar = mType;
    }
    else if (dx > 0)
        mButton = buttons() - 1;
    else if (dx < 0 && mButton > 0)
        mButton = 0;
    else if (dx < 0 && count > 0)
        mZone = Zone::GRID;
    updateHelpPrompts();
    return true;
}

void GuiDiscover::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    mPictures.update();
    if (mAskedGames != nullptr && mAskedGames->done) {
        const auto got = mAskedGames;
        mAskedGames = nullptr;
        if (got->ok && got->reply.HasMember("discover") && got->reply["discover"].IsObject())
            takeGames(got->reply["discover"]);
        else
            mNote = got->message();
        filter();
        updateHelpPrompts();
    }
    if (mAskedItems != nullptr && mAskedItems->done) {
        const auto got = mAskedItems;
        mAskedItems = nullptr;
        if (got->ok)
            takeItems(got->reply);
        updateHelpPrompts();
    }
    if (mInstalling != nullptr && mInstalling->done) {
        mMessage = mInstalling->message();
        mInstalling = nullptr;
        askItems();
    }
    if (mStale) {
        mStale = false;
        askItems();
    }
}

void GuiDiscover::renderBar(const glm::mat4& trans)
{
    const float s {mScale}, y {BAR_Y * s}, h {BAR_H * s};
    const auto font = Font::get(16 * s, FONT_BOLD);
    const float textY {y + (h - font->getHeight(1.5f)) / 2};
    const std::string names[TYPES] {_("Games"), _("Themes"), _("Patches")};
    float total {8 * s}, x {LEFT * s};
    for (const std::string& name : names)
        total += font->sizeText(name).x + 32 * s;
    roundRect(trans, x, y, total, h, 0xFFFFFF1C, 0xFFFFFF1C, false, h / 2);
    const float after {x + total + 10 * s};
    x += 4 * s;
    for (int i {0}; i < TYPES; ++i) {
        const float w {font->sizeText(names[i]).x + 32 * s};
        const bool focus {mZone == Zone::BAR && mBar == i};
        if (focus)
            roundRect(trans, x - 3 * s, y + s, w + 6 * s, h - 2 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, h / 2 - s);
        if (i == mType)
            roundRect(trans, x, y + 4 * s, w, h - 8 * s, focus ? GRAD_A : 0x6E6890FF, focus ? GRAD_B : 0x6E6890FF, true,
                      h / 2 - 4 * s);
        text(trans, names[i], 16 * s, i == mType ? FONT_BOLD : FONT_REG, 0xFFFFFFFF, x + w / 2, textY, 0.5f);
        mWindow->addHit(trans, x, y, w, h, [this, i] {
            sound(SELECTSOUND);
            mZone = Zone::BAR;
            mBar = i;
            setType(static_cast<Type>(i));
            updateHelpPrompts();
        });
        x += w;
    }
    x = after;
    const auto& filters = mFilters[mType];
    const float room {(LEFT + WIDTH) * s - after};
    auto shown = [this, &filters](int i) {
        const std::string& full {filters[i].choices[filters[i].chosen].second};
        return i == 0 && mType == GAMES ? full.substr(0, full.rfind(DOT)) : full; // whose list it is, the open menu says
    };
    float natural {0.0f};
    for (int i {0}; i < static_cast<int>(filters.size()); ++i)
        natural += Font::get(15 * s, FONT_REG)->sizeText(filters[i].name).x +
                   Font::get(15 * s, FONT_BOLD)->sizeText(shown(i)).x + 66 * s;
    for (int i {0}; i < static_cast<int>(filters.size()); ++i) {
        const Filter& filter {filters[i]};
        const auto light = Font::get(15 * s, FONT_REG), bold = Font::get(15 * s, FONT_BOLD);
        const float name {light->sizeText(filter.name).x};
        const std::string value {cutText(bold, shown(i), natural <= room ? room : room / filters.size() - name - 66 * s)};
        const float w {name + bold->sizeText(value).x + 58 * s};
        const bool focus {(mZone == Zone::BAR || mZone == Zone::MENU) && mBar == TYPES + i};
        if (focus)
            roundRect(trans, x - 3 * s, y - 3 * s, w + 6 * s, h + 6 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, h / 2 + 3 * s);
        roundRect(trans, x, y, w, h, focus ? GRAD_A : 0x322E46FF, focus ? GRAD_B : 0x322E46FF, true, h / 2);
        const float line {y + (h - light->getHeight(1.5f)) / 2};
        text(trans, filter.name, 15 * s, FONT_REG, focus ? 0xFFFFFFFF : DIM, x + 15 * s, line);
        text(trans, value, 15 * s, FONT_BOLD, 0xFFFFFFFF, x + 23 * s + name, line);
        icon(trans, "expand_more", x + w - 31 * s, y + 9 * s, 20 * s, 0xFFFFFFFF);
        mFilterX[i] = x;
        mWindow->addHit(trans, x, y, w, h, [this, i] {
            sound(SELECTSOUND);
            mBar = TYPES + i;
            mZone = Zone::MENU;
            mMenu = mFilters[mType][i].chosen;
            updateHelpPrompts();
        });
        x += w + 8 * s;
    }
}

void GuiDiscover::renderMenu(const glm::mat4& trans)
{
    const float s {mScale}, row {42 * s}, y {138 * s};
    const Filter& filter {mFilters[mType][mBar - TYPES]};
    const int count {static_cast<int>(filter.choices.size())};
    const auto font = Font::get(16 * s, FONT_REG);
    float w {220 * s};
    for (const auto& choice : filter.choices)
        w = std::max(w, font->sizeText(choice.second).x + 74 * s);
    w = std::min(w, 460 * s);
    const int shown {std::min(count, MENU_SHOWN)}, first {std::clamp(mMenu - MENU_SHOWN / 2, 0, count - shown)};
    const float x {std::min(mFilterX[mBar - TYPES], mSize.x - w - 48 * s)}, h {shown * row + 16 * s};
    // a click beside it closes it
    mWindow->addHit(trans, 0.0f, 0.0f, mSize.x, mSize.y, [this] {
        mZone = Zone::BAR;
        updateHelpPrompts();
    });
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(0.0f, y - 4 * s, mSize.x, mSize.y - y, 0x0D0C1290, 0x0D0C1290);
    roundRect(trans, x - s, y - s, w + 2 * s, h + 2 * s, 0xFFFFFF40, 0xFFFFFF40, false, 17 * s);
    roundRect(trans, x, y, w, h, 0x26223AFF, 0x26223AFF, false, 16 * s);
    for (int i {first}; i < first + shown; ++i) {
        const float top {y + 8 * s + (i - first) * row};
        if (i == mMenu)
            roundRect(trans, x + 8 * s, top, w - 16 * s, row, GRAD_A, GRAD_B, true, 10 * s);
        if (i == filter.chosen)
            icon(trans, "check", x + 18 * s, top + 11 * s, 20 * s, 0xFFFFFFFF);
        text(trans, cutText(font, filter.choices[i].second, w - 64 * s), 16 * s, FONT_REG, 0xFFFFFFFF, x + 46 * s,
             top + (row - font->getHeight(1.5f)) / 2);
        mWindow->addHit(
            trans, x, top, w, row,
            [this, i] {
                sound(SELECTSOUND);
                choose(i);
                updateHelpPrompts();
            },
            [this, i] { mMenu = i; });
    }
}

void GuiDiscover::renderItem(const glm::mat4& trans, const Item& item, float x, float y, float w, float h, float picture,
                             bool names)
{
    const float s {Renderer::getScreenHeight() / 720.0f};
    if (names) {
        const auto small = Font::get(14 * s, FONT_REG), bold = Font::get(16 * s, FONT_BOLD);
        const std::string state {item.state.empty() ? _("Get") : item.state == "Installed" ? _("Installed") : _("Update")};
        renderItem(trans, item, x, y, w, h, picture, false);
        text(trans, cutText(bold, item.name, w - 24 * s), 16 * s, FONT_BOLD, 0xFFFFFFFF, x + 12 * s, y + picture + 4 * s);
        text(trans, cutText(small, item.theme.empty() ? item.group : item.shop, w - small->sizeText(state).x - 36 * s), 14 * s,
             FONT_REG, DIM, x + 12 * s, y + picture + 28 * s);
        text(trans, state, 14 * s, FONT_BOLD, item.state.empty() ? 0xFFFFFFFF : item.state == "Installed" ? 0x7FE0A0FF : 0xFFC05CFF,
             x + w - 12 * s, y + picture + 28 * s, 1.0f);
        return;
    }
    if (item.theme.empty()) {
        const unsigned int color {tileColor(item.name)};
        roundRect(trans, x, y, w, h, color, 0x2C2845FF, false, 12 * s);
        icon(trans, kindIcon(item.tab), x + w / 2 - 20 * s, y + picture / 2 - 20 * s, 40 * s, 0xFFFFFFFF);
        return;
    }
    // the menu in the theme's colors: its bar, covers and the card at the right
    const unsigned int background {item.theme[0]}, surface {item.theme[1]};
    roundRect(trans, x, y, w, h, 0x2C2845FF, 0x2C2845FF, false, 12 * s);
    roundRect(trans, x, y, w, picture, surface, background, false, 12 * s);
    const float bar {w * 0.4f};
    roundRect(trans, x + (w - bar) / 2, y + 9 * s, bar, 12 * s, surface, surface, false, 6 * s);
    roundRect(trans, x + (w - bar) / 2, y + 9 * s, bar * 0.36f, 12 * s, item.theme[2], item.theme[3], true, 6 * s);
    const unsigned int covers[] {0xA83632FF, 0x2B57B5FF, 0x2A7B4FFF, 0x8C5A1EFF};
    const float cover {(w * 0.66f - 24 * s) / 4}, high {picture - 42 * s};
    for (int i {0}; i < 4; ++i)
        roundRect(trans, x + 12 * s + i * (cover + 5 * s), y + 30 * s, cover, high, covers[i], covers[i], false, 4 * s);
    roundRect(trans, x + w * 0.72f, y + 30 * s, w * 0.28f - 12 * s, high, 0xFFFFFF30, 0xFFFFFF20, false, 5 * s);
}

void GuiDiscover::renderCard(const glm::mat4& trans)
{
    const float s {mScale}, x {878 * s}, w {332 * s};
    card(trans, 856 * s, 92 * s, 376 * s, 560 * s);
    float y {110 * s};
    auto name = [&](const std::string& value) {
        TextComponent lines {value, Font::get(26 * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_TOP, glm::ivec2 {0, 1},
                             glm::vec3 {x, y, 0.0f}, glm::vec2 {w, 0.0f}, 0x00000000, 1.2f};
        if (lines.getSize().y > 100 * s) // a very long one: three lines of it
            lines.setSize(w, 96 * s);
        lines.render(trans);
        y += lines.getSize().y + 10 * s;
    };
    auto head = [&](const std::string& value) {
        text(trans, value, 14.5f * s, FONT_BOLD, DIM, x, y);
        y += 28 * s;
    };
    std::string mark, label;
    if (const Titles::Title* title = game()) {
        name(title->name);
        Titles::facts(trans, *title, x, y + 14 * s, w);
        y += 40 * s;
        y += block(trans, title->about, 16.5f * s, TEXT, x, y, w, 184 * s) + 14 * s;
        if (!title->genres.empty() && y < 470 * s) {
            head(_("Genres"));
            y += Titles::chips(trans, {title->genres.begin(), title->genres.begin() + std::min<size_t>(2, title->genres.size())},
                               x, y, w) + 14 * s;
        }
        if (!title->maker.empty() && y < 490 * s) {
            head(_("Made By"));
            Titles::chips(trans, {cutText(Font::get(15 * s, FONT_REG), title->maker, w - 26 * s)}, x, y, w);
        }
        mark = "info";
        label = _("See Details");
    }
    else if (const Item* chosen = item()) {
        renderItem(trans, *chosen, x, y, w, 150 * s, 150 * s, false);
        y += 164 * s;
        name(chosen->name);
        if (chosen->theme.empty()) {
            text(trans, cutText(Font::get(16 * s, FONT_REG), _("For") + " " + chosen->group, w), 16 * s, FONT_REG, DIM, x, y);
            y += 32 * s;
        }
        block(trans, chosen->about, 16.5f * s, TEXT, x, y, w, 556 * s - y);
        const bool busy {mInstalling != nullptr};
        mark = busy ? "timer" : chosen->state == "Installed" ? "settings" : "download";
        label = busy                         ? _("Downloading...") :
                chosen->state == "Installed" ? _("Use Or Remove") :
                chosen->state.empty()        ? _("Install") :
                                               _("Update");
    }
    else {
        name(_("What Is Discover?"));
        block(trans, _("It shows what your addons know: games with their ratings and stories, menu themes, and patches for "
                       "your games.\n\nInstall more addons to see more here."),
              16.5f * s, TEXT, x, y, w, 300 * s);
        mark = "extension";
        label = _("Open Addons");
    }
    const float by {578 * s}, bh {54 * s};
    const bool two {buttons() == 2}; // the heart, or the author
    for (int i {0}; i < buttons(); ++i) {
        const float bx {i == 0 ? x : x + w - bh}, bw {i == 1 ? bh : two ? w - bh - 12 * s : w};
        pill(trans, i == 0 ? mark : game() == nullptr ? "face" : game()->own->getFavorite() ? "heart" : "heart_outline", i == 0 ? label : "", bx, by, bw, bh,
             i == 0 ? GRAD_A : 0x3A3560FF, i == 0 ? GRAD_B : 0x3A3560FF, mZone == Zone::CARD && mButton == i);
        mWindow->addHit(trans, bx, by, bw, bh, [this, i] {
            sound(SELECTSOUND);
            const bool leaves {mShown.empty()};
            mZone = Zone::CARD;
            mButton = i;
            press(i);
            if (!leaves)
                updateHelpPrompts();
        });
    }
}

void GuiDiscover::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    renderNav(trans, NAV_DISCOVER, mZone == Zone::NAV ? mNav : -1, [this](int item) {
        if (mZone == Zone::NAV && mNav == item)
            return;
        mZone = Zone::NAV;
        mNav = item;
        updateHelpPrompts();
    });
    renderBar(trans);

    const int count {static_cast<int>(mShown.size())}, across {columns()};
    const int first {std::max(0, mCursor / across - lines() + 1) * across};
    const bool games {mType == GAMES};
    const float w {(games ? 140 : 252) * s}, h {(games ? 198 : 154) * s};
    for (int i {first}; i < std::min(count, first + across * lines()); ++i) {
        const float x {(LEFT + (i - first) % across * (games ? 162 : 268)) * s};
        const float y {((games ? 148 : 146) + (i - first) / across * (games ? 248 : 169)) * s};
        const bool on {i == mCursor && mZone == Zone::GRID};
        if (on)
            ring(trans, x, y, w, h, s);
        if (games) {
            const Titles::Title& title {mGames[mShown[i]]};
            Titles::render(trans, mPictures, title, x, y, w, h);
            const auto font = Font::get(15 * s, i == mCursor ? FONT_BOLD : FONT_REG);
            text(trans, cutText(font, title.name, w), 15 * s, i == mCursor ? FONT_BOLD : FONT_REG, 0xFFFFFFFF, x + w / 2,
                 y + h + 8 * s, 0.5f);
        }
        else
            renderItem(trans, mItems[mShown[i]], x, y, w, h, 98 * s, true);
        mWindow->addHit(trans, x, y, w, h, [this, i, on] {
            sound(on ? SELECTSOUND : SCROLLSOUND);
            mZone = Zone::GRID;
            mCursor = i;
            if (on)
                press(0); // the second tap
            else if (mInstalling == nullptr)
                mMessage.clear();
            updateHelpPrompts();
        });
    }
    if (count == 0) {
        const bool waits {(games ? mAskedGames : mAskedItems) != nullptr};
        const float middle {(LEFT + WIDTH / 2) * s};
        text(trans, waits                              ? _("One Moment...") :
                    !mSearch.empty()                   ? _("Nothing Found") :
                    games && mFilters[GAMES].empty() ? _("No Game Lists Yet") :
                    games                              ? _("No Games Here") :
                    mType == THEMES                    ? _("No Themes Yet") :
                                                         _("No Patches For Your Games Yet"),
             24 * s, FONT_BOLD, SOFT, middle, 320 * s, 0.5f);
        if (!waits && mSearch.empty())
            text(trans, games ? _("Addons bring them: IGDB knows most games.") : _("Addons bring them."), 16 * s, FONT_REG, DIM, middle,
                 362 * s, 0.5f);
    }
    std::string note {!mMessage.empty() ? mMessage : games ? mNote : ""};
    if (note.empty() && !mSearch.empty())
        note = _("Search") + ": " + mSearch;
    else if (note.empty() && games && !mFilters[GAMES].empty() && mFilters[GAMES][0].id().rfind("igdb-", 0) == 0)
        note = _("Data From IGDB.com");
    text(trans, cutText(Font::get(14 * s, FONT_REG), Utils::String::replace(note, "\n", " "), WIDTH * s), 14 * s, FONT_REG,
         mMessage.empty() ? DIM : TEXT, LEFT * s, 648 * s);
    renderCard(trans);
    if (mZone == Zone::MENU)
        renderMenu(trans);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiDiscover::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mZone == Zone::MENU)
        prompts.push_back(HelpPrompt("a", _("choose")));
    else if (mZone == Zone::NAV)
        prompts.push_back(HelpPrompt("a", mNav == NAV_PLAYER ? _("who's playing?") : _("open")));
    else if (mZone == Zone::BAR)
        prompts.push_back(HelpPrompt("a", mBar < TYPES ? _("ok") : _("change")));
    else if (mShown.empty())
        prompts.push_back(HelpPrompt("a", _("open addons")));
    else if (mZone == Zone::CARD && mButton == 1)
        prompts.push_back(HelpPrompt("a", mType == GAMES ? _("favorite") : _("see author")));
    else
        prompts.push_back(HelpPrompt("a", mType == GAMES                 ? _("see details") :
                                          item()->state == "Installed" ? _("use or remove") :
                                          item()->state.empty()        ? _("install") :
                                                                         _("update")));
    if (buttons() == 2 && mZone == Zone::GRID)
        prompts.push_back(HelpPrompt("y", mType == GAMES ? _("favorite") : _("see author")));
    if (mZone != Zone::MENU)
        prompts.push_back(HelpPrompt("search", _("search")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
