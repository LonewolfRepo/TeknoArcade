//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAuthor.cpp
//

#include "guis/GuiAuthor.h"

#include "Window.h"
#include "guis/GuiGamePages.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const int ACROSS {4}, LINES {2};
    const float LEFT {48.0f}, RIGHT {1232.0f}, BAR_Y {262.0f}, BAR_H {38.0f}; // in 1280x720 units
} // namespace

GuiAuthor::GuiAuthor(const std::string& name, const std::string& from)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mName {name}
    , mFrom {from}
    , mKnown {false}
    , mFollowed {false}
    , mStale {false}
    , mCounts {0, 0, 0, 0}
    , mZone {Zone::FOLLOW}
    , mTab {ALL}
    , mBar {ALL}
    , mCursor {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    ask();
}

void GuiAuthor::ask() { mAsked = GuiTeknoArcade::askLater("addons/author/" + mName); }

void GuiAuthor::take(const rapidjson::Value& reply)
{
    mKnown = true;
    mAbout = Titles::text(reply, "about");
    if (mSaving == nullptr)
        mFollowed = reply.HasMember("followed") && reply["followed"].IsTrue();
    auto names = [&reply](const char* key) {
        std::vector<std::string> found;
        if (reply.HasMember(key) && reply[key].IsArray())
            for (auto& name : reply[key].GetArray())
                if (name.IsString())
                    found.push_back(name.GetString());
        return found;
    };
    mSimilar = names("similar");
    mShops.clear();
    const auto shops = names("shops");
    for (size_t i {0}; i < shops.size(); ++i)
        mShops += (i == 0 ? "" : i + 1 < shops.size() ? ", " : " " + _("And") + " ") + shops[i];
    mItems.clear();
    mLists.clear();
    if (reply.HasMember("items") && reply["items"].IsArray())
        for (auto& entry : reply["items"].GetArray())
            mItems.push_back(GuiDiscover::readItem(entry));
    if (reply.HasMember("lists") && reply["lists"].IsArray())
        for (auto& entry : reply["lists"].GetArray())
            mLists.push_back({Titles::text(entry, "key"), Titles::text(entry, "name"), Titles::text(entry, "shop"),
                              entry.HasMember("count") && entry["count"].IsInt() ? entry["count"].GetInt() : 0});
    mCounts[THEMES] = static_cast<int>(
        std::count_if(mItems.cbegin(), mItems.cend(), [](const GuiDiscover::Item& item) { return !item.theme.empty(); }));
    mCounts[PATCHES] = static_cast<int>(mItems.size()) - mCounts[THEMES];
    mCounts[LISTS] = static_cast<int>(mLists.size());
    mBar = std::min(mBar, TABS - 1 + static_cast<int>(mSimilar.size()));
    filter();
}

void GuiAuthor::filter()
{
    mShown.clear();
    for (int i {0}; i < static_cast<int>(mItems.size()); ++i)
        if (mTab == ALL || mTab == (mItems[i].theme.empty() ? PATCHES : THEMES))
            mShown.push_back(i);
    for (int i {0}; i < static_cast<int>(mLists.size()); ++i)
        if (mTab == ALL || mTab == LISTS)
            mShown.push_back(static_cast<int>(mItems.size()) + i);
    mCursor = std::clamp(mCursor, 0, std::max(0, static_cast<int>(mShown.size()) - 1));
    if (mShown.empty() && mZone == Zone::GRID)
        mZone = Zone::BAR;
}

const GuiDiscover::Item* GuiAuthor::item() const
{
    return mShown.empty() || mShown[mCursor] >= static_cast<int>(mItems.size()) ? nullptr : &mItems[mShown[mCursor]];
}

void GuiAuthor::follow()
{
    if (mSaving != nullptr)
        return;
    mFollowed = !mFollowed;
    mMessage = mFollowed ? _("What they make is under Discover, From: Authors I Follow.") : "";
    mSaving = GuiTeknoArcade::askLater("addons/author/" + mName,
                                       std::string {"\"do\":\"follow\",\"value\":"} + (mFollowed ? "true" : "false"));
}

void GuiAuthor::openOther(int which) { mWindow->pushGui(new GuiAuthor(mSimilar[which], mName)); }

void GuiAuthor::accept()
{
    sound(SELECTSOUND);
    if (mZone == Zone::FOLLOW)
        follow();
    else if (mZone == Zone::BAR && mBar >= TABS)
        openOther(mBar - TABS);
    else if (mZone == Zone::BAR)
        mZone = mShown.empty() ? Zone::BAR : Zone::GRID;
    else if (const GuiDiscover::Item* chosen = item()) {
        if (chosen->state == "Installed") {
            mStale = true; // read again once that page is closed: update() runs only for the top one
            GuiTeknoArcade::open("addons/store/item/" + chosen->key);
        }
        else if (mInstalling == nullptr) {
            mMessage = _("Downloading...");
            mInstalling = GuiTeknoArcade::askLater("addons/store/item/" + chosen->key, "\"do\":\"install\"");
        }
    }
    else
        mWindow->pushGui(new GuiDiscover(GuiDiscover::GAMES, mLists[mShown[mCursor] - mItems.size()].key));
}

bool GuiAuthor::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
        return true;
    }
    if (config->isMappedTo("a", input)) {
        accept();
        updateHelpPrompts();
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy))
        return true;
    sound(SCROLLSOUND);
    const int count {static_cast<int>(mShown.size())}, before {mCursor};
    if (mZone == Zone::FOLLOW) {
        if (dy > 0)
            mZone = Zone::BAR;
    }
    else if (mZone == Zone::BAR) {
        if (dy < 0)
            mZone = Zone::FOLLOW;
        else if (dy > 0 && count > 0)
            mZone = Zone::GRID;
        else if (dx != 0) {
            mBar = std::clamp(mBar + dx, 0, TABS - 1 + static_cast<int>(mSimilar.size()));
            if (mBar < TABS && mBar != mTab) {
                mTab = mBar;
                mCursor = 0;
                filter();
            }
        }
    }
    else if (dy < 0 && mCursor < ACROSS) {
        mZone = Zone::BAR;
        mBar = mTab;
    }
    else if (dy != 0)
        mCursor = dy > 0 && mCursor / ACROSS == (count - 1) / ACROSS ? mCursor : std::min(mCursor + dy * ACROSS, count - 1);
    else
        mCursor = std::clamp(mCursor + dx, 0, count - 1);
    if (mCursor != before && mInstalling == nullptr)
        mMessage.clear();
    updateHelpPrompts();
    return true;
}

void GuiAuthor::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mSaving != nullptr && mSaving->done) {
        if (!mSaving->ok) {
            mFollowed = !mFollowed;
            mMessage = mSaving->message();
        }
        mSaving = nullptr;
    }
    if (mInstalling != nullptr && mInstalling->done) {
        mMessage = mInstalling->message();
        mInstalling = nullptr;
        mStale = true;
    }
    if (mAsked != nullptr && mAsked->done) {
        const auto got = mAsked;
        mAsked = nullptr;
        if (got->ok && got->reply.HasMember("author") && got->reply["author"].IsObject())
            take(got->reply["author"]);
        else
            mMessage = got->message();
        updateHelpPrompts();
    }
    if (mStale && mAsked == nullptr) {
        mStale = false;
        ask();
    }
}

void GuiAuthor::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    backArrow(trans, 48, 27);
    const auto crumb = Font::get(20 * s, FONT_REG);
    const float crumbY {47 * s - crumb->getHeight(1.5f) / 2};
    float x {104 * s};
    x += text(trans, cutText(crumb, mFrom, 420 * s), 20 * s, FONT_REG, SOFT, x, crumbY) + 12 * s;
    icon(trans, "chevron_right", x, 37 * s, 20 * s, DIM);
    x += 32 * s;
    text(trans, cutText(Font::get(20 * s, FONT_BOLD), mName, 1040 * s - x), 20 * s, FONT_BOLD, 0xFFFFFFFF, x, crumbY);
    renderClockAndPlayer(trans, false, nullptr);

    // who it is
    const float left {LEFT * s}, right {RIGHT * s};
    card(trans, left, 92 * s, right - left, 150 * s);
    const unsigned int color {tileColor(mName)};
    roundRect(trans, 74 * s, 115 * s, 104 * s, 104 * s, color, color, false, 52 * s);
    size_t letter {1};
    while (letter < mName.size() && (mName[letter] & 0xC0) == 0x80)
        ++letter; // a whole one
    const auto huge = Font::get(48 * s, FONT_BLACK);
    text(trans, Utils::String::toUpper(mName.substr(0, letter)), 48 * s, FONT_BLACK, 0xFFFFFFFF, 126 * s,
         167 * s - huge->getHeight(1.5f) / 2, 0.5f);
    const float followW {158 * s}, followX {right - 22 * s - followW};
    const std::string kinds[TABS] {_("All"), _("Patches"), _("Themes"), _("Game Lists")};
    float cx {followX - 30 * s};
    for (int i {LISTS}; i > ALL; --i) {
        const std::string number {mKnown ? std::to_string(mCounts[i]) : "-"};
        const float w {std::max(92 * s, Font::get(15 * s, FONT_REG)->sizeText(kinds[i]).x + 36 * s)};
        cx -= w;
        text(trans, number, 25 * s, FONT_BOLD, 0xFFFFFFFF, cx + w / 2, 136 * s, 0.5f);
        text(trans, kinds[i], 15 * s, FONT_REG, DIM, cx + w / 2, 171 * s, 0.5f);
        roundRect(trans, cx, 141 * s, std::max(1.0f, s), 52 * s, 0xFFFFFF30, 0xFFFFFF30, false, 0.0f);
    }
    const float nx {200 * s}, nw {cx - 224 * s};
    const auto lines = [&](const std::string& value, float size, const std::string& font, unsigned int ink, float y) {
        text(trans, cutText(Font::get(size, font), value, nw), size, font, ink, nx, y);
    };
    lines(mName, 32 * s, FONT_BLACK, 0xFFFFFFFF, 112 * s);
    const std::string told {Utils::String::replace(mAbout, "\n", " ")}, where {mShops.empty() ? "" : _("Publishes In") + " " + mShops};
    if (!told.empty())
        lines(told, 16.5f * s, FONT_REG, TEXT, 163 * s);
    lines(where, 15 * s, FONT_REG, DIM, (told.empty() ? 165 : 190) * s);
    pill(trans, mFollowed ? "check" : "add", mFollowed ? _("Following") : _("Follow"), followX, 140 * s, followW, 54 * s,
         mFollowed ? 0x3A3560FF : GRAD_A, mFollowed ? 0x3A3560FF : GRAD_B, mZone == Zone::FOLLOW);
    mWindow->addHit(trans, followX, 140 * s, followW, 54 * s, [this] {
        mZone = Zone::FOLLOW;
        accept();
        updateHelpPrompts();
    });

    // what to show, and who else
    const auto bold = Font::get(16 * s, FONT_BOLD);
    const float y {BAR_Y * s}, h {BAR_H * s}, textY {y + (h - bold->getHeight(1.5f)) / 2};
    float total {8 * s};
    for (const std::string& name : kinds)
        total += bold->sizeText(name).x + 32 * s;
    roundRect(trans, left, y, total, h, 0xFFFFFF1C, 0xFFFFFF1C, false, h / 2);
    x = left + 4 * s;
    for (int i {0}; i < TABS; ++i) {
        const float w {bold->sizeText(kinds[i]).x + 32 * s};
        const bool focus {mZone == Zone::BAR && mBar == i};
        if (focus)
            roundRect(trans, x - 3 * s, y + s, w + 6 * s, h - 2 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, h / 2 - s);
        if (i == mTab)
            roundRect(trans, x, y + 4 * s, w, h - 8 * s, focus ? GRAD_A : 0x6E6890FF, focus ? GRAD_B : 0x6E6890FF, true, h / 2 - 4 * s);
        text(trans, kinds[i], 16 * s, i == mTab ? FONT_BOLD : FONT_REG, 0xFFFFFFFF, x + w / 2, textY, 0.5f);
        mWindow->addHit(trans, x, y, w, h, [this, i] {
            sound(SELECTSOUND);
            mZone = Zone::BAR;
            mBar = mTab = i;
            mCursor = 0;
            filter();
            updateHelpPrompts();
        });
        x += w;
    }
    if (!mSimilar.empty()) {
        const auto font = Font::get(15 * s, FONT_BOLD);
        std::vector<std::string> names;
        float room {0.0f};
        for (const std::string& name : mSimilar) {
            names.push_back(cutText(font, name, 130 * s));
            room += font->sizeText(names.back()).x + 38 * s;
        }
        x = right - room + 8 * s;
        text(trans, _("Similar Authors"), 15 * s, FONT_REG, DIM, x - 12 * s, textY, 1.0f);
        for (int i {0}; i < static_cast<int>(names.size()); ++i) {
            const float w {font->sizeText(names[i]).x + 30 * s};
            pill(trans, "", names[i], x, y, w, h, 0x322E46FF, 0x322E46FF, mZone == Zone::BAR && mBar == TABS + i);
            mWindow->addHit(trans, x, y, w, h, [this, i] {
                sound(SELECTSOUND);
                openOther(i);
            });
            x += w + 8 * s;
        }
    }

    const int count {static_cast<int>(mShown.size())}, first {std::max(0, mCursor / ACROSS - LINES + 1) * ACROSS};
    const float w {284 * s}, high {156 * s};
    for (int i {first}; i < std::min(count, first + ACROSS * LINES); ++i) {
        const float tx {left + (i - first) % ACROSS * 300 * s}, ty {(318 + (i - first) / ACROSS * 171) * s};
        const bool on {mZone == Zone::GRID && i == mCursor};
        if (on)
            ring(trans, tx, ty, w, high, s);
        if (mShown[i] < static_cast<int>(mItems.size()))
            GuiDiscover::renderItem(trans, mItems[mShown[i]], tx, ty, w, high, 98 * s, true);
        else {
            const List& list {mLists[mShown[i] - mItems.size()]};
            roundRect(trans, tx, ty, w, high, tileColor(list.name), 0x2C2845FF, false, 12 * s);
            icon(trans, "videogame_asset", tx + w / 2 - 20 * s, ty + 29 * s, 40 * s, 0xFFFFFFFF);
            const std::string games {std::to_string(list.count) + " " + (list.count == 1 ? _("Game") : _("Games"))};
            text(trans, cutText(bold, list.name, w - 24 * s), 16 * s, FONT_BOLD, 0xFFFFFFFF, tx + 12 * s, ty + 102 * s);
            text(trans, cutText(Font::get(14 * s, FONT_REG), list.shop, w - 110 * s), 14 * s, FONT_REG, DIM, tx + 12 * s, ty + 126 * s);
            text(trans, games, 14 * s, FONT_BOLD, 0xFFFFFFFF, tx + w - 12 * s, ty + 126 * s, 1.0f);
        }
        mWindow->addHit(trans, tx, ty, w, high, [this, i, on] {
            mZone = Zone::GRID;
            mCursor = i;
            if (on)
                accept(); // the second tap
            else
                sound(SCROLLSOUND);
            updateHelpPrompts();
        });
    }
    if (count == 0) {
        text(trans, !mKnown ? _("One Moment...") : _("Nothing Here Yet"), 24 * s, FONT_BOLD, SOFT, mSize.x / 2, 430 * s, 0.5f);
        if (mKnown && mTab <= PATCHES)
            text(trans, _("Patches show up here when they are for games you have."), 16 * s, FONT_REG, DIM, mSize.x / 2, 472 * s, 0.5f);
    }
    text(trans, cutText(Font::get(14 * s, FONT_REG), Utils::String::replace(mMessage, "\n", " "), right - left), 14 * s, FONT_REG, TEXT,
         left, 652 * s);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiAuthor::getHelpPrompts()
{
    const GuiDiscover::Item* chosen {item()};
    return {HelpPrompt("a", mZone == Zone::FOLLOW ? (mFollowed ? _("stop following") : _("follow")) :
                            mZone == Zone::BAR    ? _("ok") :
                            chosen == nullptr     ? _("see games") :
                            chosen->state.empty() ? _("install") :
                            chosen->state == "Installed" ? _("use or remove") :
                                                           _("update")),
            HelpPrompt("b", _("back"))};
}
