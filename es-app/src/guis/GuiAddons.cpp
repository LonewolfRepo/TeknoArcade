//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAddons.cpp
//

#include "guis/GuiAddons.h"

#include "Window.h"
#include "guis/GuiAuthor.h"
#include "guis/GuiDiscover.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiTextEditKeyboardPopup.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const std::string DOT {" \xC2\xB7 "};
    const char* const TAB_IDS[] {"Official", "Community", "Installed"};
    const std::vector<std::string> GIVES {"", "Games", "Related Lists", "Patches", "Themes"};
    const int SHOWN {5}, BAR_GIVES {3}, BAR_ADD {4};
    const float LIST_TOP {146.0f}, ROW_H {88.0f}, ROW_STEP {100.0f}; // in 1280x720 units

    std::string field(const rapidjson::Value& from, const char* key)
    {
        return from.HasMember(key) && from[key].IsString() ? from[key].GetString() : "";
    }
} // namespace

GuiAddons::GuiAddons()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mZone {Zone::BAR}
    , mNav {NAV_ADDONS}
    , mBar {0}
    , mCursor {0}
    , mFirst {0}
    , mButton {0}
    , mTab {0}
    , mGives {0}
    , mSure {false}
    , mJob {Job::NONE}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    if (sLast != nullptr)
        take(sLast->reply);
    if (!mShown.empty())
        mZone = Zone::LIST;
    start(Job::LOAD, "addons/sources", "");
}

void GuiAddons::start(Job job, const std::string& page, const std::string& json)
{
    mJob = job;
    mAsked = GuiTeknoArcade::askLater(page, json);
}

void GuiAddons::take(const rapidjson::Document& reply)
{
    if (!reply.HasMember("sources") || !reply["sources"].IsArray())
        return;
    const std::string was {chosen() ? chosen()->key : ""};
    mAll.clear();
    for (auto& entry : reply["sources"].GetArray()) {
        Source source {field(entry, "key"),  field(entry, "url"),    field(entry, "tab"),
                       field(entry, "name"), field(entry, "version"), field(entry, "author"),
                       field(entry, "description"), entry.HasMember("installed") && entry["installed"].IsTrue(),
                       entry.HasMember("needs_key") && entry["needs_key"].IsTrue(), {}};
        if (entry.HasMember("gives") && entry["gives"].IsArray())
            for (auto& give : entry["gives"].GetArray())
                if (give.IsArray() && give.Size() == 2 && give[0].IsString())
                    source.gives.push_back({give[0].GetString(), give[1].IsInt() ? give[1].GetInt() : -1});
        mAll.push_back(source);
    }
    filter();
    for (int i {0}; i < static_cast<int>(mShown.size()); ++i)
        if (mAll[mShown[i]].key == was)
            mCursor = i;
    if (chosen() == nullptr || !chosen()->installed)
        mButton = 0; // Install, the only one
    mFirst = std::clamp(mFirst, std::max(0, mCursor - SHOWN + 1), mCursor);
}

void GuiAddons::filter()
{
    mShown.clear();
    for (int i {0}; i < static_cast<int>(mAll.size()); ++i) {
        const Source& source {mAll[i]};
        const bool gives {mGives == 0 || std::any_of(source.gives.cbegin(), source.gives.cend(), [this](const auto& give) {
                              return give.first == GIVES[mGives];
                          })};
        if (gives && (mTab == 2 ? source.installed : source.tab == TAB_IDS[mTab]))
            mShown.push_back(i);
    }
    mCursor = std::clamp(mCursor, 0, std::max(0, static_cast<int>(mShown.size()) - 1));
    mFirst = std::clamp(mFirst, 0, mCursor);
    if (mShown.empty() && (mZone == Zone::LIST || mZone == Zone::CARD)) {
        mZone = Zone::BAR;
        mBar = mTab;
    }
}

void GuiAddons::setTab(int tab)
{
    mTab = tab;
    mCursor = mFirst = 0;
    mMessage.clear();
    filter();
}

void GuiAddons::nextGives()
{
    mGives = (mGives + 1) % static_cast<int>(GIVES.size());
    mCursor = mFirst = 0;
    filter();
}

void GuiAddons::addByAddress()
{
    mWindow->pushGui(new GuiTextEditKeyboardPopup(
        0.0f, _("The Address Of An Addon's List"), "https://",
        [this](const std::string& typed) {
            const std::string url {Utils::String::trim(typed)};
            if (url.empty() || url == "https://" || mJob == Job::INSTALL || mJob == Job::REMOVE)
                return;
            mMessage = _("Reading the list...");
            setTab(2);
            start(Job::INSTALL, "addons/sources", "\"do\":\"add\",\"value\":" + GuiTeknoArcade::quote(url));
        },
        false, _("INSTALL"), _("INSTALL THIS ADDON?")));
}

// IGDB wants to know who asks: the user's own key, two texts from their page at Twitch
void GuiAddons::askKey()
{
    const bool first {mClientId.empty()};
    mWindow->pushGui(new GuiTextEditKeyboardPopup(
        0.0f, first ? _("Your Client ID From dev.twitch.tv") : _("Your Client Secret"), "",
        [this, id = mClientId](const std::string& typed) {
            const std::string value {Utils::String::trim(typed)};
            if (value.empty() || mJob == Job::INSTALL || mJob == Job::REMOVE)
                return;
            if (id.empty()) {
                mClientId = value; // update() asks for the other once this keyboard is gone
                return;
            }
            mMessage = _("Checking your key...");
            start(Job::INSTALL, "addons/source/igdb", "\"do\":\"install\",\"value\":" + GuiTeknoArcade::quote(id + "\n" + value));
        },
        false, _("OK"), _("USE THIS?")));
    mClientId.clear();
}

// Install, or for an installed one: 0 what is in it, 1 look for new ones, 2 remove
void GuiAddons::press(int button)
{
    const Source* source {chosen()};
    if (source == nullptr || mJob == Job::INSTALL || mJob == Job::REMOVE)
        return;
    const std::string page {"addons/source/" + source->key};
    if (source->installed && button == 0) {
        const auto gives = [source](const std::string& what) {
            return std::any_of(source->gives.cbegin(), source->gives.cend(), [&](const auto& give) { return give.first == what; });
        };
        mWindow->pushGui(new GuiDiscover(gives("Games")                         ? GuiDiscover::GAMES :
                                         gives("Themes") && !gives("Patches") ? GuiDiscover::THEMES :
                                                                                GuiDiscover::PATCHES,
                                         source->key));
        return;
    }
    if (button == 2 && !mSure) {
        mSure = true;
        mMessage = _("Press again to remove it. The patches and themes you got from it stay.");
        return;
    }
    mSure = false;
    if (!source->installed && source->asksKey) {
        askKey();
        return;
    }
    mMessage = button == 2 ? "" : _("Reading the list...");
    start(button == 2 ? Job::REMOVE : Job::INSTALL, page,
          button == 2         ? "\"do\":\"remove\"" :
          source->installed ? "\"do\":\"refresh\"" :
                                "\"do\":\"install\"");
}

void GuiAddons::openAuthor()
{
    if (!hasAuthor())
        return;
    sound(SELECTSOUND);
    mWindow->pushGui(new GuiAuthor(chosen()->author, chosen()->name));
}

void GuiAddons::acceptBar()
{
    if (mBar == BAR_GIVES)
        nextGives();
    else if (mBar == BAR_ADD)
        addByAddress();
    else if (!mShown.empty())
        mZone = Zone::LIST;
}

bool GuiAddons::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        if (mZone == Zone::CARD) {
            mZone = Zone::LIST;
            mSure = false;
            updateHelpPrompts();
        }
        else
            delete this;
        return true;
    }
    if (isSearch(config, input)) {
        openNav(NAV_SEARCH); // closes this
        return true;
    }
    if (config->isMappedTo("y", input)) {
        openAuthor();
        return true;
    }
    if (config->isMappedTo("a", input)) {
        if (mZone == Zone::NAV && mNav != NAV_ADDONS) {
            openNav(mNav); // closes this, but for the player
            return true;
        }
        sound(SELECTSOUND);
        if (mZone == Zone::NAV)
            mZone = Zone::BAR;
        else if (mZone == Zone::BAR)
            acceptBar();
        else
            press(mZone == Zone::CARD ? mButton : 0);
        updateHelpPrompts();
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy))
        return true;
    sound(SCROLLSOUND);
    if (mSure)
        mMessage.clear();
    mSure = false;
    const int count {static_cast<int>(mShown.size())};
    if (mZone == Zone::NAV) {
        if (dy > 0)
            mZone = Zone::BAR;
        else
            mNav = moveNav(mNav, dx);
    }
    else if (mZone == Zone::BAR) {
        if (dy < 0) {
            mZone = Zone::NAV;
            mNav = NAV_ADDONS;
        }
        else if (dy > 0 && count > 0)
            mZone = Zone::LIST;
        else if (dx != 0) {
            mBar = std::clamp(mBar + dx, 0, BAR_ADD);
            if (mBar < BAR_GIVES && mBar != mTab)
                setTab(mBar);
        }
    }
    else if (mZone == Zone::LIST) {
        if (dx > 0) {
            mZone = Zone::CARD;
            mButton = 0;
        }
        else if (dy < 0 && mCursor == 0) {
            mZone = Zone::BAR;
            mBar = mTab;
        }
        else if (dy != 0) {
            mCursor = std::clamp(mCursor + dy, 0, count - 1);
            mFirst = std::clamp(mFirst, std::max(0, mCursor - SHOWN + 1), mCursor);
            mMessage.clear();
        }
    }
    else if (dx < 0 && mButton == 0)
        mZone = Zone::LIST;
    else if (chosen() != nullptr && chosen()->installed)
        mButton = std::clamp(mButton + dx, 0, 2);
    updateHelpPrompts();
    return true;
}

void GuiAddons::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (!mClientId.empty())
        askKey();
    if (mAsked == nullptr || !mAsked->done)
        return;
    const Job job {mJob};
    const auto got = mAsked;
    mJob = Job::NONE;
    mAsked = nullptr;
    if (job == Job::LOAD && got->ok) {
        sLast = got;
        const bool first {mAll.empty()};
        take(got->reply);
        if (first && !mShown.empty() && mZone == Zone::BAR)
            mZone = Zone::LIST;
        // the official lists say what the community has: read again once a day
        static bool asked {false};
        if (!asked && got->reply.HasMember("old") && got->reply["old"].IsTrue()) {
            asked = true;
            start(Job::LISTS, "addons/sources", "\"do\":\"official\"");
        }
    }
    else {
        if (job != Job::LISTS || !got->ok)
            mMessage = got->message();
        if (got->ok) {
            if (job == Job::REMOVE && mZone == Zone::CARD)
                mZone = Zone::LIST; // its buttons are gone
            start(Job::LOAD, "addons/sources", "");
        }
    }
    updateHelpPrompts();
}

std::string GuiAddons::icon(const Source& source) const
{
    return source.key == "igdb"                                                ? "videogame_asset" :
           source.gives.empty()                                                ? "lan" :
           source.gives.size() == 1 && source.gives.front().first == "Themes" ? "palette" :
                                                                                "extension";
}

std::string GuiAddons::givesLine(const Source& source) const
{
    std::string line;
    for (const auto& give : source.gives)
        line += (line.empty() ? "" : " " + _("And") + " ") + _(give.first.c_str());
    return line + (line.empty() || source.author.empty() ? "" : DOT) +
           (source.author.empty() ? "" : _("By") + " " + source.author);
}

void GuiAddons::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    renderNav(trans, NAV_ADDONS, mZone == Zone::NAV ? mNav : -1, [this](int item) {
        if (mZone == Zone::NAV && mNav == item)
            return;
        mZone = Zone::NAV;
        mNav = item;
        updateHelpPrompts();
    });

    // the tabs, what they give, and adding one
    const float left {48 * s}, w {788 * s}, barY {92 * s}, barH {38 * s};
    auto bar = [&](int place, float x, float width) {
        mWindow->addHit(trans, x, barY, width, barH, [this, place] {
            sound(SELECTSOUND);
            mZone = Zone::BAR;
            mBar = place;
            if (place < BAR_GIVES)
                setTab(place);
            else
                acceptBar();
            updateHelpPrompts();
        });
        return mZone == Zone::BAR && mBar == place;
    };
    const auto font = Font::get(16 * s, FONT_BOLD);
    const float textY {barY + (barH - font->getHeight(1.5f)) / 2};
    float widths[3], total {8 * s};
    for (int i {0}; i < 3; ++i) {
        widths[i] = font->sizeText(_(TAB_IDS[i])).x + 32 * s;
        total += widths[i];
    }
    roundRect(trans, left, barY, total, barH, 0xFFFFFF1C, 0xFFFFFF1C, false, barH / 2);
    float x {left + 4 * s};
    for (int i {0}; i < 3; ++i) {
        const bool focus {bar(i, x, widths[i])};
        if (focus)
            roundRect(trans, x - 3 * s, barY + s, widths[i] + 6 * s, barH - 2 * s, 0xFFFFFFFF, 0xFFFFFFFF, false,
                      barH / 2 - s);
        if (i == mTab)
            roundRect(trans, x, barY + 4 * s, widths[i], barH - 8 * s, focus ? GRAD_A : 0x6E6890FF,
                      focus ? GRAD_B : 0x6E6890FF, true, barH / 2 - 4 * s);
        text(trans, _(TAB_IDS[i]), 16 * s, i == mTab ? FONT_BOLD : FONT_REG, 0xFFFFFFFF, x + widths[i] / 2, textY, 0.5f);
        x += widths[i];
    }
    auto box = [&](int place, float bx, float bw, unsigned int color) {
        const bool focus {bar(place, bx, bw)};
        if (focus)
            roundRect(trans, bx - 3 * s, barY - 3 * s, bw + 6 * s, barH + 6 * s, 0xFFFFFFFF, 0xFFFFFFFF, false,
                      barH / 2 + 3 * s);
        roundRect(trans, bx, barY, bw, barH, focus ? GRAD_A : color, focus ? GRAD_B : color, true, barH / 2);
    };
    const std::string gives {mGives == 0 ? _("Anything") : _(GIVES[mGives].c_str())};
    x = left + total + 10 * s;
    const float givesW {font->sizeText(_("Gives")).x + font->sizeText(gives).x + 44 * s};
    box(BAR_GIVES, x, givesW, 0x322E46FF);
    x += 16 * s + text(trans, _("Gives"), 16 * s, FONT_REG, mZone == Zone::BAR && mBar == BAR_GIVES ? 0xFFFFFFFF : DIM, x + 16 * s,
                       textY) + 10 * s;
    text(trans, gives, 16 * s, FONT_BOLD, 0xFFFFFFFF, x, textY);
    const float addW {font->sizeText(_("Add By Address")).x + 58 * s};
    box(BAR_ADD, left + w - addW, addW, 0x3A3560FF);
    GamePages::icon(trans, "add", left + w - addW + 14 * s, barY + 9 * s, 20 * s, 0xFFFFFFFF);
    text(trans, _("Add By Address"), 16 * s, FONT_BOLD, 0xFFFFFFFF, left + w - addW + 42 * s, textY);

    const int count {static_cast<int>(mShown.size())};
    for (int i {mFirst}; i < std::min(count, mFirst + SHOWN); ++i) {
        const Source& source {mAll[mShown[i]]};
        const float y {(LIST_TOP + (i - mFirst) * ROW_STEP) * s}, h {ROW_H * s};
        const bool on {i == mCursor}, ringed {on && (mZone == Zone::LIST || mZone == Zone::CARD)};
        if (ringed)
            roundRect(trans, left - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, mZone == Zone::CARD ? 0xFFFFFF60 : 0xFFFFFFFF,
                      mZone == Zone::CARD ? 0xFFFFFF60 : 0xFFFFFFFF, false, 22 * s);
        roundRect(trans, left, y, w, h, ringed ? 0x3A3750FF : 0xFFFFFF1C, ringed ? 0x2F2B42FF : 0xFFFFFF18, false, 18 * s);
        const unsigned int color {tileColor(source.name)};
        roundRect(trans, left + 18 * s, y + 15 * s, 58 * s, 58 * s, color, color, false, 14 * s);
        GamePages::icon(trans, icon(source), left + 32 * s, y + 29 * s, 30 * s, 0xFFFFFFFF);
        const float tx {left + 92 * s}, room {w - 240 * s};
        const auto nameFont = Font::get(19 * s, FONT_BOLD);
        const std::string name {cutText(nameFont, source.name, room - 60 * s)};
        text(trans, name, 19 * s, FONT_BOLD, 0xFFFFFFFF, tx, y + 7 * s);
        text(trans, source.version, 15 * s, FONT_REG, DIM, tx + nameFont->sizeText(name).x + 10 * s, y + 11 * s);
        text(trans, cutText(Font::get(15.5f * s, FONT_REG), source.about, room), 15.5f * s, FONT_REG, TEXT, tx, y + 34 * s);
        text(trans, cutText(Font::get(14 * s, FONT_REG), givesLine(source), room), 14 * s, FONT_REG, DIM, tx, y + 58 * s);
        const bool busy {mJob == Job::INSTALL && on};
        const unsigned int back {source.installed ? 0xFFFFFF24 : 0x3A3560FF};
        pill(trans, "", busy ? _("One Moment...") : source.installed ? _("Installed") : _("Install"),
             left + w - 140 * s, y + 23 * s, 122 * s, 42 * s, back, back, false,
             source.installed && !busy ? 0x7FE0A0FF : 0xFFFFFFFF);
        mWindow->addHit(trans, left, y, w, h, [this, i] {
            if (i == mCursor && mZone == Zone::LIST) {
                sound(SELECTSOUND);
                press(0); // the second tap
            }
            else {
                mZone = Zone::LIST;
                mCursor = i;
                mSure = false;
                mMessage.clear();
            }
            updateHelpPrompts();
        });
    }
    if (count == 0) {
        const bool waits {mAll.empty() && mJob != Job::NONE}, reads {mJob == Job::LISTS};
        text(trans, waits     ? _("One Moment...") :
                    reads     ? _("Reading The Lists...") :
                    mGives > 0 ? _("Nothing Of This Kind Here") :
                    mTab == 2  ? _("No Addons Installed Yet") :
                                 _("No Community Addons Yet"),
             24 * s, FONT_BOLD, SOFT, left + w / 2, 320 * s, 0.5f);
        if (!waits && !reads && mGives == 0)
            text(trans, mTab == 2 ? _("Official and Community have some. You can also add one by its address.") :
                                    _("The ones other people make will be listed here."),
                 16 * s, FONT_REG, DIM, left + w / 2, 362 * s, 0.5f);
    }
    const std::string note {!mMessage.empty() ? mMessage :
                            mTab == 0         ? _("Official addons are made or checked by TeknoArcade.") :
                            mTab == 1         ? _("Community addons are made by other people. TeknoArcade does not check them.") :
                                                ""};
    text(trans, cutText(Font::get(14 * s, FONT_REG), Utils::String::replace(note, "\n", " "), w), 14 * s, FONT_REG,
         mMessage.empty() ? DIM : TEXT, left, 643 * s);

    // the highlighted one
    card(trans, 856 * s, 92 * s, 376 * s, 560 * s);
    const float cx {878 * s}, cw {332 * s};
    const Source* source {chosen()};
    if (source == nullptr) {
        text(trans, _("What Is An Addon?"), 23 * s, FONT_BOLD, 0xFFFFFFFF, cx, 112 * s);
        block(trans, _("A list of games, patches or menu themes at a web address. Install one to see what it has on "
                       "Discover.\n\nAnyone can make one. If you know its address, choose Add By Address."),
              16.5f * s, TEXT, cx, 154 * s, cw, 300 * s);
    }
    else {
        const unsigned int color {tileColor(source->name)};
        roundRect(trans, cx, 112 * s, 64 * s, 64 * s, color, color, false, 15 * s);
        GamePages::icon(trans, icon(*source), cx + 15 * s, 127 * s, 34 * s, 0xFFFFFFFF);
        const float nx {cx + 79 * s}, nw {cw - 79 * s};
        const float size {(Font::get(23 * s, FONT_BOLD)->sizeText(source->name).x > nw ? 19 : 23) * s};
        text(trans, cutText(Font::get(size, FONT_BOLD), source->name, nw), size, FONT_BOLD, 0xFFFFFFFF, nx,
             131 * s - Font::get(size, FONT_BOLD)->getHeight(1.5f) / 2);
        if (!source->author.empty())
            text(trans, cutText(Font::get(16 * s, FONT_REG), _("By") + " " + source->author, nw), 16 * s, FONT_REG, DIM,
                 nx, 147 * s);
        mWindow->addHit(trans, nx, 147 * s, nw, 28 * s, [this] { openAuthor(); });
        float y {190 * s};
        y += block(trans, source->about, 16.5f * s, TEXT, cx, y, cw, 126 * s) + 14 * s;
        if (!source->gives.empty()) {
            text(trans, _("What It Gives You"), 15 * s, FONT_BOLD, DIM, cx, y);
            y += 34 * s;
            for (const auto& [what, many] : source->gives) {
                GamePages::icon(trans, what == "Themes" ? "palette" : what == "Games" ? "videogame_asset" : what == "Related Lists" ? "apps" : "extension", cx, y + 2 * s, 20 * s, 0xFFFFFFFF);
                text(trans, _(what.c_str()), 17 * s, FONT_REG, 0xFFFFFFFF, cx + 30 * s, y - s);
                if (many >= 0)
                    text(trans, std::to_string(many), 17 * s, FONT_BOLD, 0xFFFFFFFF, cx + cw, y - s, 1.0f);
                y += 38 * s;
            }
        }
        y += 6 * s;
        text(trans, _("Address"), 15 * s, FONT_BOLD, DIM, cx, y);
        text(trans, fitText(Font::get(14 * s, FONT_REG), source->url, cw), 14 * s, FONT_REG, SOFT, cx, y + 26 * s);

        const float by {578 * s}, bh {54 * s};
        const bool busy {mJob == Job::INSTALL || mJob == Job::REMOVE};
        auto press = [&](int i, const std::string& mark, const std::string& label, float bx, float bw, bool main) {
            pill(trans, mark, label, bx, by, bw, bh, main ? GRAD_A : 0x3A3560FF, main ? GRAD_B : 0x3A3560FF,
                 mZone == Zone::CARD && mButton == i);
            mWindow->addHit(trans, bx, by, bw, bh, [this, i] {
                sound(SELECTSOUND);
                mZone = Zone::CARD;
                mButton = i;
                this->press(i);
                updateHelpPrompts();
            });
        };
        if (busy)
            press(0, "timer", _("One Moment..."), cx, cw, true);
        else if (!source->installed)
            press(0, "download", _("Install"), cx, cw, true);
        else {
            press(0, "", _("See What's In It"), cx, cw - 128 * s, true);
            press(1, "refresh", "", cx + cw - 118 * s, bh, false);
            press(2, mSure ? "check" : "delete", "", cx + cw - bh, bh, false);
        }
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiAddons::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    const Source* source {chosen()};
    if (mZone == Zone::NAV)
        prompts.push_back(HelpPrompt("a", navHint(mNav)));
    else if (mZone == Zone::BAR && (mBar >= BAR_GIVES || source != nullptr))
        prompts.push_back(HelpPrompt("a", mBar == BAR_GIVES ? _("change") : mBar == BAR_ADD ? _("add") : _("ok")));
    else if (source != nullptr && mZone != Zone::BAR)
        prompts.push_back(HelpPrompt("a", !source->installed                         ? _("install") :
                                          mZone == Zone::LIST || mButton == 0 ? _("see what's in it") :
                                          mButton == 1                               ? _("look for new ones") :
                                                                                       _("remove")));
    if (hasAuthor())
        prompts.push_back(HelpPrompt("y", _("see author")));
    prompts.push_back(HelpPrompt("search", _("search")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
