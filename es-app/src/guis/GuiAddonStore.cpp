//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAddonStore.cpp
//

#include "guis/GuiAddonStore.h"

#include "Window.h"
#include "components/TextComponent.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiTeknoArcade.h"
#include "guis/GuiTextEditKeyboardPopup.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    // what the addons call their kind; "" is every addon that isn't a theme
    const std::vector<std::string> TABS {"",       "Themes",         "Controls", "Gameplay",
                                         "Cheats", "Look And Sound", "Cabinet"};
    const int COLUMNS {2}, ROWS {2};

    std::string field(const rapidjson::Value& from, const char* key)
    {
        return from.HasMember(key) && from[key].IsString() ? from[key].GetString() : "";
    }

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

GuiAddonStore::GuiAddonStore(bool themes, const std::string& source, const std::string& name)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mSource {source}
    , mName {name}
    , mZone {Zone::GRID}
    , mChip {themes ? 1 : 0}
    , mCursor {0}
    , mButton {0}
    , mStores {0}
    , mStale {false}
    , mBusy {false}
    , mFinished {false}
    , mOk {false}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mLogo = brandLogo(mScale, mSize.x);
    load();
    if (mShown.empty() && !mAll.empty()) { // only themes: show those first
        mChip = 1;
        filter();
    }
}

GuiAddonStore::~GuiAddonStore()
{
    if (mThread.joinable())
        mThread.join();
}

void GuiAddonStore::load()
{
    rapidjson::Document reply;
    mAll.clear();
    if (!GuiTeknoArcade::ask("addons/store", reply))
        mMessage = _("TeknoArcade did not answer. See es_log.txt for the command.");
    else {
        mStores = reply.HasMember("stores") && reply["stores"].IsInt() ? reply["stores"].GetInt() : 0;
        if (reply.HasMember("items") && reply["items"].IsArray())
            for (auto& entry : reply["items"].GetArray()) {
                if (!mSource.empty() && field(entry, "source") != mSource)
                    continue;
                Item item {field(entry, "key"),   field(entry, "name"),  field(entry, "tab"),
                           field(entry, "group"), field(entry, "state"), field(entry, "about"), {}};
                if (entry.HasMember("theme") && entry["theme"].IsObject() && entry["theme"].MemberCount() > 0)
                    for (const char* key : {"background", "surface", "accent", "accent_end"})
                        item.theme.push_back(rgb(field(entry["theme"], key)));
                mAll.push_back(item);
            }
    }
    filter();
}

void GuiAddonStore::filter()
{
    mChips = {_("For My Games"), _("Themes"), _("Controls"),       _("Gameplay"),
              _("Cheats"),       _("Look And Sound"), _("Cabinet")};
    if (!mSearch.empty())
        mChips.push_back(_("Search") + ": " + mSearch);
    mChip = std::min(mChip, static_cast<int>(mChips.size()) - 1);
    mShown.clear();
    for (int i {0}; i < static_cast<int>(mAll.size()); ++i) {
        const Item& item {mAll[i]};
        const bool fits {mChip == static_cast<int>(TABS.size()) ?
                             Utils::String::toLower(item.name + " " + item.group).find(
                                 Utils::String::toLower(mSearch)) != std::string::npos :
                         mChip == 0 ? item.tab != "Themes" :
                                      item.tab == TABS[mChip]};
        if (fits)
            mShown.push_back(i);
    }
    mCursor = std::clamp(mCursor, 0, std::max(0, static_cast<int>(mShown.size()) - 1));
    if (mShown.empty() && mZone == Zone::GRID)
        mZone = Zone::CHIPS;
}

const GuiAddonStore::Item* GuiAddonStore::chosen() const
{
    return mShown.empty() ? nullptr : &mAll[mShown[mCursor]];
}

void GuiAddonStore::search()
{
    sound(SELECTSOUND);
    mWindow->pushGui(new GuiTextEditKeyboardPopup(
        0.0f, _("Search Patches And Themes"), mSearch,
        [this](const std::string& typed) {
            mSearch = Utils::String::trim(typed);
            mChip = mSearch.empty() ? 0 : static_cast<int>(TABS.size());
            mCursor = 0;
            mZone = Zone::GRID;
            filter();
            updateHelpPrompts();
        },
        false, _("SEARCH"), _("SEARCH?")));
}

void GuiAddonStore::openPage(const std::string& page)
{
    mMessage.clear();
    mStale = true; // read again once it is closed: update() runs only for the top page
    GuiTeknoArcade::open(page);
}

void GuiAddonStore::install()
{
    mBusy = true;
    mFinished = false;
    mMessage.clear();
    mThread = std::thread([this, page = "addons/store/item/" + chosen()->key] {
        mOk = GuiTeknoArcade::act(page, "install", mReply);
        mFinished = true;
    });
    updateHelpPrompts();
}

void GuiAddonStore::accept()
{
    sound(SELECTSOUND);
    if (mZone == Zone::BUTTONS && mButton == 1)
        openPage("addons/sources");
    else if (chosen() == nullptr)
        return;
    else if (chosen()->state == "Installed")
        openPage("addons/store/item/" + chosen()->key);
    else
        install();
}

bool GuiAddonStore::input(InputConfig* config, Input input)
{
    if (input.value == 0 || mBusy)
        return true;
    int dx, dy;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
        return true;
    }
    if (isSearch(config, input)) {
        search();
        return true;
    }
    if (config->isMappedTo("a", input)) {
        if (mZone == Zone::CHIPS && !mShown.empty())
            mZone = Zone::GRID;
        else
            accept();
        updateHelpPrompts();
        return true;
    }
    if (!direction(config, input, dx, dy))
        return true;
    sound(SCROLLSOUND);
    const int count {static_cast<int>(mShown.size())};
    if (mZone == Zone::CHIPS) {
        if (dx != 0) {
            mChip = std::clamp(mChip + dx, 0, static_cast<int>(mChips.size()) - 1);
            mCursor = 0;
            mMessage.clear();
            filter();
        }
        else if (dy > 0) {
            if (count > 0 || buttons() > 1)
                mZone = count > 0 ? Zone::GRID : Zone::BUTTONS;
            mButton = count > 0 ? 0 : 1;
        }
    }
    else if (mZone == Zone::GRID) {
        const int before {mCursor};
        if (dy < 0 && mCursor < COLUMNS)
            mZone = Zone::CHIPS;
        else if (dy != 0)
            mCursor = dy > 0 && mCursor / COLUMNS == (count - 1) / COLUMNS ?
                          mCursor :
                          std::min(mCursor + dy * COLUMNS, count - 1);
        else if (dx > 0 && (mCursor % COLUMNS == COLUMNS - 1 || mCursor == count - 1)) {
            mZone = Zone::BUTTONS;
            mButton = 0;
        }
        else if (dx > 0 || mCursor % COLUMNS > 0)
            mCursor += dx;
        if (mCursor != before)
            mMessage.clear();
    }
    else if (dy < 0)
        mZone = Zone::CHIPS;
    else if (dx > 0)
        mButton = buttons() - 1;
    else if (dx < 0 && mButton == 1 && count > 0)
        mButton = 0;
    else if (dx < 0 && count > 0)
        mZone = Zone::GRID;
    updateHelpPrompts();
    return true;
}

void GuiAddonStore::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mBusy && mFinished) {
        mThread.join();
        mBusy = false;
        mMessage = _("TeknoArcade did not answer. See es_log.txt for the command.");
        if (mOk) {
            mMessage.clear();
            if (mReply.HasMember("message") && mReply["message"].IsArray())
                for (auto& line : mReply["message"].GetArray())
                    if (line.IsString())
                        mMessage += (mMessage.empty() ? "" : "\n") + std::string {line.GetString()};
            load();
        }
        updateHelpPrompts();
    }
    else if (mStale) {
        mStale = false;
        load();
        updateHelpPrompts();
    }
}

void GuiAddonStore::renderTile(const glm::mat4& trans, const Item& item, float x, float y, float w, float h)
{
    const float s {mScale};
    if (item.theme.empty()) {
        const unsigned int color {tileColor(item.name)};
        roundRect(trans, x, y, w, h, color, color, false, 10 * s);
        roundRect(trans, x, y, w, h, 0x00000000, 0x00000080, false, 10 * s);
        icon(trans, kindIcon(item.tab), x + (w - 64 * s) / 2, y + (h - 64 * s) / 2, 64 * s, 0xFFFFFFFF);
        return;
    }
    // the menu in the theme's colors: its tabs, covers and the panel at the right
    const unsigned int background {item.theme[0]}, surface {item.theme[1]};
    roundRect(trans, x, y, w, h, background, background, false, 10 * s);
    roundRect(trans, x, y, 56 * s, 30 * s, item.theme[2], item.theme[3], true, 10 * s);
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(x, y + 19 * s, w, h - 30 * s, surface, background);
    const unsigned int covers[] {0xA83632FF, 0x2B57B5FF, 0x2A7B4FFF, 0x8C5A1EFF,
                                 0x4A4660FF, 0x8F3670FF, 0x2B5C72FF, 0x5B5F27FF};
    for (int i {0}; i < 8; ++i) {
        const float cx {x + (12 + i % 4 * 47) * s}, cy {y + (31 + i / 4 * 64) * s};
        roundRect(trans, cx, cy, 40 * s, 55 * s, covers[i], covers[i], false, 3 * s);
        roundRect(trans, cx, cy, 40 * s, 55 * s, 0x00000000, 0x00000080, false, 3 * s);
    }
    roundRect(trans, x + 207 * s, y + 31 * s, 98 * s, 119 * s, 0x00000060, 0x00000060, false, 4 * s);
}

void GuiAddonStore::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    mLogo->render(trans);
    header(trans, mSource.empty() ? _("Settings") : _("Addons"), mSource.empty() ? _("Patches And Themes") : mName);
    renderChips(trans, mChips, mChip, mZone == Zone::CHIPS, 40 * s, mSize.x - 40 * s, 124 * s, [this](int i) {
        if (mBusy)
            return;
        mChip = i;
        mCursor = 0;
        mZone = Zone::CHIPS;
        mMessage.clear();
        filter();
        updateHelpPrompts();
    });

    const int count {static_cast<int>(mShown.size())};
    const int first {std::max(0, mCursor / COLUMNS - ROWS + 1) * COLUMNS};
    for (int i {first}; i < std::min(count, first + COLUMNS * ROWS); ++i) {
        const Item& item {mAll[mShown[i]]};
        const float x {(40 + (i - first) % COLUMNS * 333) * s}, y {(184 + (i - first) / COLUMNS * 231) * s};
        const float w {317 * s}, h {164 * s};
        if (i == mCursor && mZone == Zone::GRID)
            ring(trans, x, y, w, h, s);
        renderTile(trans, item, x, y, w, h);
        const std::string state {item.state.empty() ? _("Get") : _(item.state.c_str())};
        const auto stateFont = Font::get(16 * s, FONT_REG);
        const auto font = Font::get(18 * s, FONT_BOLD);
        text(trans, fitText(font, item.name, w - stateFont->sizeText(state).x - 14 * s), 18 * s, FONT_BOLD,
             0xFFFFFFFF, x, y + 172 * s);
        text(trans, state, 16 * s, FONT_REG, item.state.empty() ? SOFT : 0x7FE0A0FF, x + w, y + 173 * s, 1.0f);
        mWindow->addHit(trans, x, y, w, 196 * s, [this, i] {
            if (mBusy)
                return;
            if (mZone == Zone::GRID && i == mCursor)
                accept(); // the second tap
            else {
                mZone = Zone::GRID;
                mCursor = i;
                mMessage.clear();
            }
            updateHelpPrompts();
        });
    }
    if (count == 0)
        text(trans, mStores == 0 ? _("No Addons Yet") : _("Nothing Here Yet"), 24 * s, FONT_BOLD, SOFT,
             365 * s, 320 * s, 0.5f);

    // the chosen one
    const float x {740 * s};
    auto block = [&](const std::string& value, float size, unsigned int color, float y, float height) {
        TextComponent lines {value, Font::get(size * s, FONT_REG), color, ALIGN_LEFT, ALIGN_TOP, glm::ivec2 {0, 0}};
        lines.setPosition(x, y * s);
        lines.setSize(500 * s, height * s);
        lines.render(trans);
    };
    const Item* item {chosen()};
    if (item != nullptr) {
        text(trans, fitText(Font::get(30 * s, FONT_BOLD), item->name, 500 * s), 30 * s, FONT_BOLD, 0xFFFFFFFF, x,
             178 * s);
        block((item->group.empty() || !item->theme.empty() ? "" : _("For") + " " + item->group + "\n") + item->about,
              18, SOFT, 228, 252);
    }
    else
        block(mStores == 0        ? _("Install an addon to see its patches and themes here.") :
              mSource.empty() ? _("Your addons have nothing of this kind for your games.") :
                                _("This addon has nothing of this kind for your games."),
              18, SOFT, 186, 200);
    for (int i {item == nullptr ? 1 : 0}; i < buttons(); ++i)
        button(
            trans,
            i == 1                         ? "" :
            mBusy                          ? "timer" :
            item->state == "Installed"     ? "settings" :
                                             "download",
            i == 1                     ? _("Your Addons") :
            mBusy                      ? _("Downloading...") :
            item->state == "Installed" ? _("Use Or Remove") :
            item->state.empty()        ? _("Install") :
                                         _("Update"),
            (i == 0 || item == nullptr ? 740 : 987) * s, 493 * s, 227 * s, 53 * s,
            mZone == Zone::BUTTONS && mButton == i,
            [this, i] {
                if (mBusy)
                    return;
                mZone = Zone::BUTTONS;
                mButton = i;
                accept();
            },
            [this, i] {
                if (mBusy)
                    return;
                mZone = Zone::BUTTONS;
                mButton = i;
                updateHelpPrompts();
            });
    if (!mMessage.empty())
        block(mMessage, 17, TEXT, 562, 70);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiAddonStore::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mBusy)
        return prompts;
    const Item* item {chosen()};
    if (mZone == Zone::BUTTONS && mButton == 1)
        prompts.push_back(HelpPrompt("a", _("your addons")));
    else if (item != nullptr)
        prompts.push_back(HelpPrompt("a", mZone == Zone::CHIPS         ? _("choose") :
                                          item->state == "Installed" ? _("use or remove") :
                                          item->state.empty()        ? _("install") :
                                                                       _("update")));
    prompts.push_back(HelpPrompt("search", _("search")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
