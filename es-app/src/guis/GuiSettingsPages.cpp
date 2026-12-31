//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiSettingsPages.cpp
//
//  Search, Quick Settings and the button test (see GuiSettingsPages.h).
//

#include "guis/GuiSettingsPages.h"

#include "InputManager.h"
#include "Players.h"
#include "Window.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiHome.h"
#include "guis/GuiTeknoArcade.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/PlatformUtil.h"
#include "utils/StringUtil.h"
#include "views/ViewController.h"

#include <SDL2/SDL.h>

#include <algorithm>
#include <cmath>
#include <sstream>

using namespace TeknoArcadeStyle;
using namespace SettingsLook;

namespace
{
    const int COLUMNS {6}, SPACE {36}, ERASE {37}, KEYS {38}, SHOWN {7}; // A-Z, 0-9, Space, Delete
    const std::vector<int> VOLUMES {0, 25, 50, 60, 70, 80, 90, 100}; // as on TeknoArcade's Sound page

    std::string str(const rapidjson::Value& obj, const char* key)
    {
        return obj.IsObject() && obj.HasMember(key) && obj[key].IsString() ? obj[key].GetString() : "";
    }

    void label(const glm::mat4& trans, const std::string& value, float size, const std::string& font,
               unsigned int color, float x, float middle, float align = 0.0f)
    {
        GamePages::text(trans, value, size, font, color, x, middle - height(size, font) / 2, align);
    }
} // namespace

// ---- the parts --------------------------------------------------------------------------------

namespace SettingsLook
{
    float height(float size, const std::string& font) { return Font::get(size, font)->getHeight(1.5f); }

    unsigned int color(const std::string& hex)
    {
        unsigned int value {0x64748B};
        if (hex.size() == 6 && hex.find_first_not_of("0123456789abcdefABCDEF") == std::string::npos)
            value = static_cast<unsigned int>(std::stoul(hex, nullptr, 16));
        return (value << 8) | 0xFF;
    }

    void sidebar(const glm::mat4& trans, float s)
    {
        roundRect(trans, 24 * s, 24 * s, 350 * s, 636 * s, 0xFFFFFF1A, 0xFFFFFF14, false, 24 * s);
    }

    void iconSquare(const glm::mat4& trans, const std::string& icon, unsigned int color, float x, float y, float size)
    {
        roundRect(trans, x, y, size, size, color, color, false, size * 0.26f);
        GamePages::icon(trans, icon, x + size * 0.17f, y + size * 0.17f, size * 0.66f, 0xFFFFFFFF);
    }

    void toggle(const glm::mat4& trans, bool on, float x, float y, float s)
    {
        const unsigned int track {on ? 0x2FA56CFFu : 0x5B5873FFu};
        roundRect(trans, x, y, 52 * s, 32 * s, track, track, false, 16 * s);
        roundRect(trans, x + (on ? 23 : 3) * s, y + 3 * s, 26 * s, 26 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, 13 * s);
    }
} // namespace SettingsLook

// ---- Search -----------------------------------------------------------------------------------

GuiSettingsSearch::GuiSettingsSearch()
    : mScale {Renderer::getScreenHeight() / 720.0f}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    auto known = GuiTeknoArcade::known();
    if (!known)
        return;
    auto add = [&](const rapidjson::Value& row, const std::string& page, const std::string& where) {
        Found found;
        found.page = page;
        found.id = str(row, "id");
        found.type = str(row, "type");
        found.label = str(row, "label");
        found.where = where;
        found.on = row.HasMember("value") && row["value"].IsBool() && row["value"].GetBool();
        found.text = Utils::String::toLower(found.label + " " + where + " " + str(row, "help") + " " + str(row, "words"));
        // the icon of its section: the longest one its page is under ("controls/wheel" before "controls")
        size_t length {0};
        found.icon = "people";
        found.color = "3B82F6";
        for (auto& section : (*known)["rows"].GetArray())
            if (const std::string id {str(section, "id")};
                id.size() > length && (page == id || Utils::String::startsWith(page, id + "/") ||
                                       (page == "feedback" && id == "controls") || (page == "lan" && id == "system"))) {
                length = id.size();
                found.icon = str(section, "icon");
                found.color = str(section, "color");
            }
        mAll.push_back(found);
    };
    if (known->HasMember("search"))
        for (auto& row : (*known)["search"].GetArray())
            add(row, str(row, "page"), str(row, "where"));
    for (const char* page : {"menu", "menu/layout", "display", "sound", "controls", "library/logos"}) {
        rapidjson::Document rows;
        rows.Parse(GuiTeknoArcade::ownRows(page).c_str());
        std::string where {_("Logos And Descriptions")};
        if ((*known)["pages"].HasMember(page))
            where = str((*known)["pages"][page], "title");
        for (auto& row : rows.GetArray())
            if (str(row, "type") != "header")
                add(row, page, where);
    }
    find();
}

void GuiSettingsSearch::find()
{
    mFound.clear();
    mCursor = mFirst = 0;
    std::vector<std::string> words;
    std::stringstream typed {Utils::String::toLower(mText)};
    for (std::string word; typed >> word;)
        words.push_back(word);
    std::vector<std::pair<int, size_t>> found;
    for (size_t i {0}; i < mAll.size() && !words.empty(); ++i) {
        const std::string name {Utils::String::toLower(mAll[i].label)};
        int rank {0};
        for (auto& word : words) {
            // at the start of a word; in the name before elsewhere
            auto starts = [&word](const std::string& text) {
                for (size_t at {text.find(word)}; at != std::string::npos; at = text.find(word, at + 1))
                    if (at == 0 || !std::isalnum(static_cast<unsigned char>(text[at - 1])))
                        return true;
                return false;
            };
            if (starts(name))
                continue;
            if (!starts(mAll[i].text)) {
                rank = -1;
                break;
            }
            ++rank;
        }
        if (rank >= 0)
            found.push_back({rank, i});
    }
    std::stable_sort(found.begin(), found.end(), [](auto& a, auto& b) { return a.first < b.first; });
    for (auto& [rank, i] : found)
        mFound.push_back(i);
    if (mFound.empty())
        mOnKeys = true;
}

void GuiSettingsSearch::type(const std::string& key)
{
    if (mText.size() >= 20)
        return;
    mText += Utils::String::toLower(key);
    find();
}

void GuiSettingsSearch::erase()
{
    if (mText.empty())
        return;
    mText.pop_back(); // only a-z, 0-9 and spaces are typed here
    find();
}

void GuiSettingsSearch::move(int dx, int dy)
{
    if (!mOnKeys) {
        if (dx < 0)
            mOnKeys = true;
        mCursor = std::clamp(mCursor + dy, 0, static_cast<int>(mFound.size()) - 1);
        mFirst = std::clamp(mFirst, mCursor - SHOWN + 1, mCursor);
        updateHelpPrompts();
        return;
    }
    const bool wide {mKey >= SPACE};
    if (dy > 0 && !wide)
        mKey = mKey + COLUMNS < SPACE ? mKey + COLUMNS : (mKey % COLUMNS < 3 ? SPACE : ERASE);
    else if (dy < 0 && wide)
        mKey = mKey == SPACE ? 31 : 34;
    else if (dy < 0 && mKey >= COLUMNS)
        mKey -= COLUMNS;
    else if (dx > 0 && (wide ? mKey == ERASE : mKey % COLUMNS == COLUMNS - 1))
        mOnKeys = mFound.empty();
    else if (dx > 0 || (dx < 0 && (wide ? mKey == ERASE : mKey % COLUMNS > 0)))
        mKey += dx;
    updateHelpPrompts();
}

void GuiSettingsSearch::accept()
{
    if (mOnKeys) {
        if (mKey == ERASE)
            erase();
        else
            type(mKey == SPACE ? " " : std::string(1, static_cast<char>(mKey < 26 ? 'a' + mKey : '0' + mKey - 26)));
        return;
    }
    if (mFound.empty())
        return;
    Found& found {mAll[mFound[mCursor]]};
    if (found.type == "switch") {
        found.on = !found.on;
        GuiTeknoArcade::set(found.page, {{found.id, true, found.on ? "true" : "false"}});
        return;
    }
    const bool page {found.type == "page"};
    GuiTeknoArcade::open(page ? found.id : found.page, page ? "" : found.id);
}

bool GuiSettingsSearch::input(InputConfig* config, Input input)
{
    int dx, dy;
    if (GamePages::direction(config, input, dx, dy)) {
        mDx = mDy = 0;
        if (input.value != 0) {
            mDx = dx;
            mDy = dy;
            mHeldTime = -400;
            move(dx, dy);
        }
        return true;
    }
    if (input.value == 0)
        return true;
    const bool keyboard {config->getDeviceId() == DEVICE_KEYBOARD && input.type == TYPE_KEY && !mWindow->isPointerPress()};
    if (keyboard && input.id == SDLK_BACKSPACE && !mText.empty())
        erase();
    else if (keyboard && ((input.id >= SDLK_a && input.id <= SDLK_z) || (input.id >= SDLK_0 && input.id <= SDLK_9)) &&
             !config->isMappedTo("a", input) && !config->isMappedTo("b", input))
        type(std::string(1, static_cast<char>(input.id)));
    else if (config->isMappedTo("b", input)) {
        GuiTeknoArcade::refresh(); // the page under this one, where a switch may have changed
        delete this;
    }
    else if (config->isMappedTo("a", input))
        accept();
    else if (config->isMappedTo("y", input))
        erase();
    else if (GamePages::isSearch(config, input)) {
        mOnKeys = !mOnKeys || mFound.empty();
        updateHelpPrompts();
    }
    return true;
}

void GuiSettingsSearch::update(int deltaTime)
{
    if (mDx != 0 || mDy != 0) {
        mHeldTime += deltaTime;
        while (mHeldTime >= 110) {
            mHeldTime -= 110;
            move(mDx, mDy);
        }
    }
    GuiComponent::update(deltaTime);
}

void GuiSettingsSearch::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    GamePages::background(trans, mSize);
    sidebar(trans, s);
    roundRect(trans, 38 * s, 38 * s, 322 * s, 50 * s, 0xFFFFFF28, 0xFFFFFF28, false, 13 * s);
    GamePages::icon(trans, "search", 52 * s, 53 * s, 20 * s, 0xFFFFFFFF);
    label(trans, mText.empty() ? _("Search Settings") : mText, 20 * s, mText.empty() ? FONT_REG : FONT_BOLD,
          mText.empty() ? DIM : 0xFFFFFFFF, 86 * s, 63 * s);
    const float typed {mText.empty() ? 0.0f : Font::get(20 * s, FONT_BOLD)->sizeText(mText).x};
    Renderer::getInstance()->setMatrix(trans);
    if (!mText.empty())
        Renderer::getInstance()->drawRect(88 * s + typed, 51 * s, 2 * s, 24 * s, 0x5AA0FFFF, 0x5AA0FFFF);

    for (int i {0}; i < KEYS; ++i) {
        const bool wide {i >= SPACE};
        const float w {(wide ? 156.5f : 46.0f) * s}, h {44 * s};
        const float x {(38 + (wide ? (i - SPACE) * 165.5f : (i % COLUMNS) * 55.2f)) * s};
        const float y {(106 + (wide ? 6 : i / COLUMNS) * 53) * s};
        const bool on {mOnKeys && i == mKey};
        roundRect(trans, x, y, w, h, on ? 0xFFFFFFFF : 0xFFFFFF1C, on ? 0xFFFFFFFF : 0xFFFFFF1C, false, 11 * s);
        const std::string name {i == SPACE ? _("Space") :
                                i == ERASE ? _("Delete") :
                                             std::string(1, static_cast<char>(i < 26 ? 'A' + i : '0' + i - 26))};
        label(trans, name, (wide ? 17 : 19) * s, FONT_REG, on ? INK : TEXT, x + w / 2, y + h / 2, 0.5f);
        mWindow->addHit(trans, x, y, w, h, [this, i] {
            mOnKeys = true;
            mKey = i;
            accept();
            updateHelpPrompts();
        });
    }
    label(trans, _("A keyboard works too."), 15 * s, FONT_REG, DIM, 44 * s, 500 * s);

    const float x {410 * s}, w {830 * s}, rowH {66 * s}, top {103 * s};
    const std::string count {std::to_string(mFound.size())};
    GamePages::text(trans,
                    mText.empty()   ? _("Search Settings") :
                    mFound.empty()  ? _("Nothing Found") :
                                      count + " " + (mFound.size() == 1 ? _("Result") : _("Results")),
                    32 * s, FONT_BOLD, 0xFFFFFFFF, x, 20 * s);
    GamePages::text(trans,
                    mText.empty() ? _("By name, or by what it does: volume, blur, duplicates...") :
                                    _("For") + " \"" + mText + "\"",
                    17 * s, FONT_REG, DIM, x, 63 * s);
    const int shown {std::min(SHOWN, static_cast<int>(mFound.size()) - mFirst)};
    if (shown > 0)
        roundRect(trans, x, top, w, shown * rowH, CARD, CARD, false, 18 * s);
    for (int n {0}; n < shown; ++n) {
        const int i {mFirst + n};
        const Found& found {mAll[mFound[i]]};
        const bool on {!mOnKeys && i == mCursor};
        const float y {top + n * rowH};
        if (on)
            roundRect(trans, x, y, w, rowH, 0xFFFFFFFF, 0xFFFFFFFF, false, 16 * s);
        else if (n + 1 < shown && (mOnKeys || i + 1 != mCursor)) {
            Renderer::getInstance()->setMatrix(trans);
            Renderer::getInstance()->drawRect(x + 66 * s, y + rowH - 1.0f, w - 66 * s, 1.0f, LINE, LINE);
        }
        iconSquare(trans, found.icon, color(found.color), x + 20 * s, y + 17 * s, 32 * s);
        GamePages::text(trans, fitText(Font::get(19 * s, FONT_REG), found.label, 660 * s), 19 * s, FONT_REG,
                        on ? INK : TEXT, x + 68 * s, y + 8 * s);
        GamePages::text(trans, found.where, 15 * s, FONT_REG, on ? INK_SOFT : DIM, x + 68 * s, y + 35 * s);
        if (found.type == "switch")
            toggle(trans, found.on, x + w - 72 * s, y + 17 * s, s);
        else
            GamePages::icon(trans, "chevron_right", x + w - 42 * s, y + 22 * s, 22 * s, on ? INK_SOFT : DIM);
        mWindow->addHit(
            trans, x, y, w, rowH,
            [this, i] {
                mOnKeys = false;
                mCursor = i;
                accept();
            },
            [this, i] {
                mOnKeys = false;
                mCursor = i;
                updateHelpPrompts();
            });
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiSettingsSearch::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mOnKeys)
        prompts.push_back(HelpPrompt("a", _("type")));
    else if (!mFound.empty())
        prompts.push_back(HelpPrompt("a", mAll[mFound[mCursor]].type == "switch" ? _("change") : _("open")));
    prompts.push_back(HelpPrompt("b", _("back")));
    prompts.push_back(HelpPrompt("y", _("delete")));
    if (!mFound.empty())
        prompts.push_back(HelpPrompt("search", mOnKeys ? _("results") : _("keys")));
    return prompts;
}

// ---- Quick Settings ---------------------------------------------------------------------------

GuiQuickSettings::GuiQuickSettings()
    : mScale {Renderer::getScreenHeight() / 720.0f}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mUnder = mWindow->peekGui();
    read();
    // what it knew is shown at once, and asked again meanwhile
    mThread = std::thread([this] {
        mReply = GuiTeknoArcade::fetch();
        mAnswered = true;
    });
}

GuiQuickSettings::~GuiQuickSettings()
{
    if (mThread.joinable())
        mThread.join();
}

void GuiQuickSettings::read()
{
    auto known = GuiTeknoArcade::known();
    if (!known)
        return;
    mKnown = true;
    for (const char* page : {"display", "sound", "menu"}) {
        if (!(*known)["pages"].HasMember(page))
            continue;
        for (auto& row : (*known)["pages"][page]["rows"].GetArray()) {
            const std::string id {str(row, "id")};
            if (id == "volume")
                mVolume = mVolumeWas = std::atoi(str(row, "value").c_str());
            else if (id == "scanlines" && row["value"].IsBool())
                mScanlines = mScanlinesWas = row["value"].GetBool();
            else if (id == "fps" && row["value"].IsBool())
                mFps = mFpsWas = row["value"].GetBool();
            else if (id == "display/theme")
                mTheme = str(row, "value");
        }
    }
}

void GuiQuickSettings::save()
{
    std::vector<GuiTeknoArcade::Change> display;
    if (mScanlines != mScanlinesWas)
        display.push_back({"scanlines", true, mScanlines ? "true" : "false"});
    if (mFps != mFpsWas)
        display.push_back({"fps", true, mFps ? "true" : "false"});
    if (!display.empty())
        GuiTeknoArcade::set("display", display);
    if (mVolume != mVolumeWas)
        GuiTeknoArcade::set("sound", {{"volume", false, std::to_string(mVolume)}});
    mScanlinesWas = mScanlines;
    mFpsWas = mFps;
    mVolumeWas = mVolume;
}

void GuiQuickSettings::leave(const std::string& page)
{
    save();
    delete this;
    GuiTeknoArcade::open("", page);
}

void GuiQuickSettings::move(int dx, int dy)
{
    if (mPlace == VOLUME && dx != 0) {
        change(dx);
        return;
    }
    static const int GRID[][2] {{PLAYER, PLAYER}, {VOLUME, VOLUME}, {SCANLINES, CONTROLLERS}, {FPS, THEME}, {SETTINGS, QUIT}};
    const int last {4};
    int row {0}, column {0};
    for (int r {0}; r <= last; ++r)
        for (int c {0}; c < 2; ++c)
            if (GRID[r][c] == mPlace) {
                row = r;
                column = c;
                if (GRID[r][0] == mPlace)
                    column = 0;
            }
    row = std::clamp(row + dy, 0, last);
    column = std::clamp(column + dx, 0, 1);
    if (GRID[row][column] != mPlace)
        GamePages::sound(SCROLLSOUND);
    mPlace = GRID[row][column];
    updateHelpPrompts();
}

void GuiQuickSettings::change(int dir)
{
    if (!mKnown)
        return;
    // the next louder or quieter step
    if (dir > 0) {
        auto next = std::upper_bound(VOLUMES.cbegin(), VOLUMES.cend(), mVolume);
        if (next != VOLUMES.cend())
            mVolume = *next;
    }
    else {
        auto next = std::lower_bound(VOLUMES.cbegin(), VOLUMES.cend(), mVolume);
        if (next != VOLUMES.cbegin())
            mVolume = *(next - 1);
    }
}

void GuiQuickSettings::accept()
{
    Window* window {mWindow};
    switch (mPlace) {
        case PLAYER:
            save();
            delete this;
            window->pushGui(new GuiWhosPlaying());
            break;
        case SCANLINES:
            mScanlines = mKnown && !mScanlines;
            break;
        case FPS:
            mFps = mKnown && !mFps;
            break;
        case CONTROLLERS:
            leave("controls");
            break;
        case THEME:
            leave("menu");
            break;
        case SETTINGS:
            leave("");
            break;
        case QUIT:
            save();
            Utils::Platform::quitES();
            break;
        default:
            break;
    }
}

bool GuiQuickSettings::input(InputConfig* config, Input input)
{
    int dx, dy;
    if (GamePages::direction(config, input, dx, dy)) {
        if (input.value != 0)
            move(dx, dy);
        return true;
    }
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input) || config->isMappedTo("start", input)) {
        save();
        delete this;
    }
    else if (config->isMappedTo("a", input))
        accept();
    return true;
}

void GuiQuickSettings::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (!mAnswered || !mThread.joinable())
        return;
    mThread.join();
    if (!mReply)
        return;
    GuiTeknoArcade::keep(mReply);
    if (mVolume == mVolumeWas && mScanlines == mScanlinesWas && mFps == mFpsWas)
        read();
}

void GuiQuickSettings::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    // the page under it, darker; the lists of games are there already, blurred
    if (mUnder != ViewController::getInstance())
        mUnder->render(parentTrans);
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(0.0f, 0.0f, mSize.x, mSize.y, 0x00000099, 0x00000099);
    mWindow->addHit(trans, 0.0f, 0.0f, mSize.x, mSize.y, [] { Window::getInstance()->press("b"); });

    const float x {mSize.x - 460 * s}, y {88 * s}, w {431 * s}, in {20 * s};
    roundRect(trans, x - 1.5f * s, y - 1.5f * s, w + 3 * s, 514 * s, 0x6D5BB8FF, 0x4A4568FF, false, 27 * s);
    roundRect(trans, x, y, w, 511 * s, 0x3A3560FF, 0x2B2740FF, false, 26 * s);
    mWindow->addHit(trans, x, y, w, 511 * s, nullptr);

    auto box = [&](int place, float bx, float by, float bw, float bh, float radius) {
        const bool on {place == mPlace};
        roundRect(trans, bx, by, bw, bh, on ? 0xFFFFFFFF : 0xFFFFFF22, on ? 0xFFFFFFFF : 0xFFFFFF22, false, radius);
        mWindow->addHit(
            trans, bx, by, bw, bh,
            [this, place] {
                mPlace = place;
                accept();
            },
            [this, place] {
                mPlace = place;
                updateHelpPrompts();
            });
        return on;
    };

    // who plays
    {
        const bool nobody {Players::all().empty()}, on {mPlace == PLAYER};
        if (on)
            roundRect(trans, x + 10 * s, y + 10 * s, w - 20 * s, 66 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, 18 * s);
        if (nobody)
            iconSquare(trans, "person_add", 0x3B82F6FF, x + in, y + 20 * s, 46 * s);
        else
            GamePages::avatar(trans, Players::current(), x + in, y + 20 * s, 46 * s);
        const float tx {x + in + 60 * s};
        const auto bold = Font::get(18 * s, FONT_BOLD);
        GamePages::text(trans, nobody ? _("Players") : fitText(bold, Players::current().name, 150 * s), 18 * s, FONT_BOLD,
                        on ? INK : 0xFFFFFFFF, tx, y + 19 * s);
        GamePages::text(trans, nobody ? _("Nobody Yet") : _("Playing Now"), 15 * s, FONT_REG, on ? INK_SOFT : SOFT, tx,
                        y + 43 * s);
        GamePages::icon(trans, "chevron_right", x + w - in - 20 * s, y + 32 * s, 22 * s, on ? INK_SOFT : SOFT);
        label(trans, nobody ? _("Add Player") : _("Switch Player"), 16 * s, FONT_REG, on ? INK : TEXT,
              x + w - in - 24 * s, y + 43 * s, 1.0f);
        mWindow->addHit(
            trans, x + 10 * s, y + 10 * s, w - 20 * s, 66 * s,
            [this] {
                mPlace = PLAYER;
                accept();
            },
            [this] {
                mPlace = PLAYER;
                updateHelpPrompts();
            });
    }
    // the volume
    {
        const bool on {box(VOLUME, x + in, y + 82 * s, w - 2 * in, 82 * s, 18 * s)};
        label(trans, _("Game Volume"), 17 * s, FONT_BOLD, on ? INK : 0xFFFFFFFF, x + in + 16 * s, y + 107 * s);
        label(trans, mKnown ? std::to_string(mVolume) + "%" : "", 17 * s, FONT_REG, on ? INK_SOFT : TEXT,
              x + w - in - 16 * s, y + 107 * s, 1.0f);
        GamePages::icon(trans, "volume_up", x + in + 15 * s, y + 129 * s, 20 * s, on ? INK : 0xFFFFFFFF);
        const float bx {x + in + 50 * s}, bw {w - 2 * in - 66 * s}, by {y + 133 * s};
        roundRect(trans, bx, by, bw, 12 * s, on ? 0x00000028 : 0x00000060, on ? 0x00000028 : 0x00000060, false, 6 * s);
        const unsigned int fill {on ? 0x3B82F6FFu : 0xFFFFFFFFu};
        if (mKnown && mVolume > 0)
            roundRect(trans, bx, by, std::max(12 * s, bw * std::min(mVolume, 100) / 100), 12 * s, fill, fill, false, 6 * s);
        for (int volume : VOLUMES) { // a click on the bar sets that step
            const float part {bw / VOLUMES.size()};
            const auto n = std::find(VOLUMES.cbegin(), VOLUMES.cend(), volume) - VOLUMES.cbegin();
            mWindow->addHit(trans, bx + part * n, by - 14 * s, part, 40 * s, [this, volume] {
                mPlace = VOLUME;
                if (mKnown)
                    mVolume = volume;
            });
        }
    }
    // the four tiles
    int pads {0};
    for (int i {0}; i < SDL_NumJoysticks(); ++i)
        ++pads;
    struct {
        int place;
        const char* icon;
        std::string name, value;
        bool lit;
    } tiles[] {{SCANLINES, "tv", _("CRT Scanlines"), !mKnown ? "" : mScanlines ? _("On") : _("Off"), mScanlines},
               {CONTROLLERS, "sports_esports", _("Controllers"),
                pads == 0 ? _("Arcade Panel") : std::to_string(pads) + " " + _("Connected"), false},
               {FPS, "speed", _("Frame Rate"), !mKnown ? "" : mFps ? _("On") : _("Off"), mFps},
               {THEME, "palette", _("Theme"), mTheme, false}};
    const float tw {(w - 2 * in - 11 * s) / 2}, th {119 * s};
    for (int i {0}; i < 4; ++i) {
        const float tx {x + in + (i % 2) * (tw + 11 * s)}, ty {y + 176 * s + (i / 2) * (th + 11 * s)};
        const bool on {box(tiles[i].place, tx, ty, tw, th, 18 * s)};
        const unsigned int disc {tiles[i].lit ? 0x2F7BE0FFu : on ? 0xD9D6E8FFu : 0xFFFFFF30u};
        roundRect(trans, tx + 16 * s, ty + 13 * s, 40 * s, 40 * s, disc, disc, false, 20 * s);
        GamePages::icon(trans, tiles[i].icon, tx + 25 * s, ty + 22 * s, 22 * s, on && !tiles[i].lit ? INK : 0xFFFFFFFF);
        GamePages::text(trans, tiles[i].name, 17 * s, FONT_BOLD, on ? INK : 0xFFFFFFFF, tx + 16 * s, ty + 60 * s);
        GamePages::text(trans, fitText(Font::get(15 * s, FONT_REG), tiles[i].value, tw - 30 * s), 15 * s, FONT_REG,
                        on ? INK_SOFT : SOFT, tx + 16 * s, ty + 84 * s);
    }
    // all settings, quit
    const float by {y + 441 * s}, quit {116 * s}, all {w - 2 * in - quit - 12 * s};
    {
        const bool on {box(SETTINGS, x + in, by, all, 50 * s, 25 * s)};
        const float text {Font::get(18 * s, FONT_BOLD)->sizeText(_("All Settings")).x}, left {x + in + (all - text - 32 * s) / 2};
        GamePages::icon(trans, "settings", left, by + 14 * s, 22 * s, on ? INK : 0xFFFFFFFF);
        label(trans, _("All Settings"), 18 * s, FONT_BOLD, on ? INK : 0xFFFFFFFF, left + 32 * s, by + 25 * s);
    }
    {
        const float qx {x + w - in - quit};
        const bool on {box(QUIT, qx, by, quit, 50 * s, 25 * s)};
        GamePages::icon(trans, "power", qx + 22 * s, by + 14 * s, 22 * s, on ? 0xC93A40FF : 0xF5887DFF);
        label(trans, _("Quit"), 18 * s, FONT_BOLD, on ? INK : 0xFFFFFFFF, qx + 54 * s, by + 25 * s);
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiQuickSettings::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mPlace == VOLUME)
        prompts.push_back(HelpPrompt("left/right", _("change")));
    else
        prompts.push_back(HelpPrompt("a", mPlace == SCANLINES || mPlace == FPS ? _("change") : _("choose")));
    prompts.push_back(HelpPrompt("b", _("close")));
    return prompts;
}

// ---- the button test --------------------------------------------------------------------------

GuiButtonTest::GuiButtonTest()
    : mScale {Renderer::getScreenHeight() / 720.0f}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
}

bool GuiButtonTest::input(InputConfig* config, Input input)
{
    if (mWindow->isPointerPress() && input.value != 0 && config->isMappedTo("b", input)) {
        delete this; // the arrow on the screen
        return true;
    }
    if (config->getDeviceId() == DEVICE_KEYBOARD && input.type == TYPE_KEY) {
        mKeyDown = input.value != 0;
        if (mKeyDown)
            mKey = SDL_GetKeyName(static_cast<SDL_Keycode>(input.id));
    }
    if (config->isMappedTo("b", input)) {
        mBack = input.value != 0;
        mHeld = 0;
    }
    return true;
}

void GuiButtonTest::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mBack && (mHeld += deltaTime) > 1000)
        delete this;
}

void GuiButtonTest::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    GamePages::background(trans, mSize);
    GamePages::backArrow(trans);
    GamePages::text(trans, _("Settings  \xE2\x80\xBA  Controllers"), 17 * s, FONT_REG, DIM, 96 * s, 30 * s);
    GamePages::text(trans, _("Test Buttons And Stick"), 36 * s, FONT_BOLD, 0xFFFFFFFF, 96 * s, 50 * s);
    label(trans, _("Press anything. Hold Back for a second to leave."), 17 * s, FONT_REG, SOFT, 40 * s, 124 * s);
    if (mBack) {
        roundRect(trans, 1000 * s, 118 * s, 240 * s, 12 * s, 0xFFFFFF28, 0xFFFFFF28, false, 6 * s);
        roundRect(trans, 1000 * s, 118 * s, std::max(12.0f, 240.0f * std::min(1.0f, mHeld / 1000.0f)) * s, 12 * s,
                  GRAD_A, GRAD_B, true, 6 * s);
    }

    int place {0};
    auto card = [&](const std::string& name) {
        const float x {(40 + (place % 2) * 607) * s}, y {(150 + (place / 2) * 252) * s};
        ++place;
        roundRect(trans, x, y, 593 * s, 238 * s, CARD, CARD, false, 18 * s);
        GamePages::text(trans, fitText(Font::get(18 * s, FONT_BOLD), name, 550 * s), 18 * s, FONT_BOLD, 0xFFFFFFFF,
                        x + 20 * s, y + 14 * s);
        return glm::vec2 {x, y};
    };
    {
        const glm::vec2 at {card(_("Keyboard Or Arcade Panel"))};
        const std::string key {mKey.empty() ? _("Press A Key") : mKey};
        const auto font = Font::get(26 * s, FONT_BOLD);
        const float w {std::max(90 * s, font->sizeText(key).x + 48 * s)};
        const unsigned int fill {mKeyDown ? 0x2FA56CFFu : 0xFFFFFF22u};
        roundRect(trans, at.x + 20 * s, at.y + 84 * s, w, 74 * s, fill, fill, false, 16 * s);
        label(trans, key, 26 * s, FONT_BOLD, mKey.empty() ? DIM : 0xFFFFFFFF, at.x + 20 * s + w / 2, at.y + 121 * s, 0.5f);
    }
    // shortcut: three controllers and 20 buttons of each are shown; a fifth player or a big button box would want more
    for (int i {0}; i < SDL_NumJoysticks() && place < 4; ++i) {
        SDL_Joystick* js {SDL_JoystickFromInstanceID(SDL_JoystickGetDeviceInstanceID(i))};
        if (!js)
            continue;
        const char* name {SDL_JoystickName(js)};
        const glm::vec2 at {card(name ? name : _("Controller"))};
        for (int b {0}; b < std::min(20, SDL_JoystickNumButtons(js)); ++b) {
            const float x {at.x + (20 + (b % 10) * 36) * s}, y {at.y + (56 + (b / 10) * 40) * s};
            const unsigned int fill {SDL_JoystickGetButton(js, b) ? 0x2FA56CFFu : 0xFFFFFF22u};
            roundRect(trans, x, y, 32 * s, 32 * s, fill, fill, false, 16 * s);
            label(trans, std::to_string(b + 1), 14 * s, FONT_BOLD, 0xFFFFFFFF, x + 16 * s, y + 16 * s, 0.5f);
        }
        // the sticks, then what is left (triggers, pedals) as bars
        auto stick = [&](float x, float y, float dx, float dy) {
            roundRect(trans, x, y, 80 * s, 80 * s, 0xFFFFFF22, 0xFFFFFF22, false, 40 * s);
            const bool moved {std::abs(dx) > 0.25f || std::abs(dy) > 0.25f};
            const unsigned int fill {moved ? 0x2FA56CFFu : 0xFFFFFFFFu};
            roundRect(trans, x + (27 + 27 * dx) * s, y + (27 + 27 * dy) * s, 26 * s, 26 * s, fill, fill, false, 13 * s);
        };
        const int axes {SDL_JoystickNumAxes(js)};
        auto axis = [js](int a) { return std::clamp(SDL_JoystickGetAxis(js, a) / 32767.0f, -1.0f, 1.0f); };
        if (SDL_JoystickNumHats(js) > 0) {
            const Uint8 hat {SDL_JoystickGetHat(js, 0)};
            stick(at.x + 400 * s, at.y + 50 * s, (hat & SDL_HAT_RIGHT ? 1.0f : hat & SDL_HAT_LEFT ? -1.0f : 0.0f),
                  (hat & SDL_HAT_DOWN ? 1.0f : hat & SDL_HAT_UP ? -1.0f : 0.0f));
        }
        if (axes > 1)
            stick(at.x + 490 * s, at.y + 50 * s, axis(0), axis(1));
        for (int a {2}; a < std::min(axes, 8); ++a) {
            const float x {at.x + (20 + ((a - 2) % 3) * 186) * s}, y {at.y + (150 + ((a - 2) / 3) * 40) * s};
            label(trans, _("Axis") + " " + std::to_string(a + 1), 14 * s, FONT_REG, DIM, x, y + 6 * s);
            roundRect(trans, x + 58 * s, y, 112 * s, 12 * s, 0xFFFFFF22, 0xFFFFFF22, false, 6 * s);
            const float part {(axis(a) + 1) / 2};
            roundRect(trans, x + 58 * s, y, std::max(12.0f, 112 * part) * s, 12 * s, 0x2FA56CFF, 0x2FA56CFF, false, 6 * s);
        }
    }
}
