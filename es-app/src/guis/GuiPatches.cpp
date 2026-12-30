//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiPatches.cpp
//

#include "guis/GuiPatches.h"

#include "Window.h"
#include "guis/GuiAuthor.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiHome.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const std::string DOT {" \xC2\xB7 "};
    const float LIST_TOP {92.0f}, LIST_H {560.0f}, ROW_H {74.0f}, OPTION_H {62.0f}; // in 1280x720 units

    std::string field(const rapidjson::Value& from, const char* key)
    {
        return from.HasMember(key) && from[key].IsString() ? from[key].GetString() : "";
    }

    bool yes(const rapidjson::Value& from, const char* key)
    {
        return from.HasMember(key) && from[key].IsBool() && from[key].GetBool();
    }
} // namespace

GuiPatches::GuiPatches(const std::string& page)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mPage {page}
    , mCursor {0}
    , mCard {-1}
    , mAddons {0}
    , mSure {false}
    , mClose {false}
    , mStale {false}
    , mScroll {0.0f}
    , mJob {Job::NONE}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    load();
}

void GuiPatches::start(Job job, const std::string& page, const std::string& json)
{
    mJob = job;
    mAsked = GuiTeknoArcade::askLater(page, json);
    updateHelpPrompts();
}

void GuiPatches::load() { start(Job::LOAD, mPage, ""); }

void GuiPatches::take(const rapidjson::Document& reply)
{
    const std::string was {chosen() ? chosen()->id : ""};
    const auto& patches = reply["patches"];
    mPage = field(patches, "page"); // the menu may have asked by the ROM's name
    mGame = Utils::String::removeParenthesis(field(patches, "game"));
    if (mGame.empty())
        mGame = field(patches, "game");
    mAddons = patches.HasMember("addons") && patches["addons"].IsInt() ? patches["addons"].GetInt() : 0;
    mPatches.clear();
    for (auto& item : patches["items"].GetArray()) {
        Patch patch;
        patch.id = field(item, "id");
        patch.name = field(item, "name");
        patch.icon = field(item, "icon");
        patch.state = field(item, "state");
        patch.key = field(item, "key");
        patch.about = field(item, "about");
        patch.update = yes(item, "update");
        const std::string author {field(item, "author")}, source {field(item, "source")};
        patch.author = author;
        patch.line = _(field(item, "category").c_str()) + (author.empty() ? "" : DOT + _("By") + " " + author);
        patch.by = author + (author.empty() || source.empty() ? "" : DOT) + source;
        for (auto& option : item["options"].GetArray())
            patch.options.push_back({field(option, "id"), field(option, "name"), field(option, "about"),
                                     yes(option, "on"), !field(option, "why").empty()});
        mPatches.push_back(patch);
    }
    place();
    for (int i {0}; i < static_cast<int>(mRows.size()); ++i)
        if (mRows[i].patch >= 0 && mPatches[mRows[i].patch].id == was)
            mCursor = i;
    if (mCard >= 0) {
        const Patch* patch {chosen()};
        const int last {patch ? static_cast<int>(patch->options.size()) - (button().empty() ? 1 : 0) : -1};
        mCard = std::min(mCard, last);
    }
}

// the rows and where they are
void GuiPatches::place()
{
    mRows.clear();
    float y {0.0f};
    auto heading = [&](const std::string& label) {
        mRows.push_back({-1, "", "", label, "", y, 26.0f});
        y += 26.0f;
    };
    auto add = [&](int patch, const std::string& action, const std::string& mark, const std::string& label,
                   const std::string& about) {
        const float h {patch < 0 ? 54.0f : ROW_H};
        mRows.push_back({patch, action, mark, label, about, y, h});
        y += h + 12.0f;
    };
    for (const bool got : {true, false}) {
        bool first {true};
        for (int i {0}; i < static_cast<int>(mPatches.size()); ++i) {
            const std::string& state {mPatches[i].state};
            if ((state != "get" && state != "elsewhere") != got)
                continue;
            if (first)
                heading(got ? _("Installed") : _("More For This Game"));
            first = false;
            add(i, "", "", "", "");
        }
    }
    heading(mPatches.empty() ? _("No Patches For This Game Yet") : _("Do More"));
    add(-1, "addons", "extension", mAddons == 0 ? _("Get An Addon") : _("Get More Addons"),
        _("Addons are lists of patches and themes other people made. Install one, and what it has for this "
          "game shows up here."));
    add(-1, "make", "create_new_folder", _("Make A Patch For This Game"),
        _("Creates a folder for it, with a file that says what to fill in, and opens it on the desktop."));
    add(-1, "play", "videogame_asset", _("Play Without Patches"),
        _("Starts the original game once. Your switches stay as they are."));
    mCursor = std::clamp(mCursor, 1, static_cast<int>(mRows.size()) - 1);
    if (mRows[mCursor].h < 30.0f)
        ++mCursor; // a heading
}

GuiPatches::Patch* GuiPatches::chosen()
{
    return mRows.empty() || mRows[mCursor].patch < 0 ? nullptr : &mPatches[mRows[mCursor].patch];
}

std::string GuiPatches::button()
{
    const Patch* patch {chosen()};
    if (patch == nullptr)
        return "";
    if (patch->state == "get")
        return "install";
    if (patch->update)
        return "update";
    return patch->key.empty() ? "" : "remove"; // only those an addon gave can be had again
}

void GuiPatches::move(int dir)
{
    int to {mCursor + dir};
    while (to >= 0 && to < static_cast<int>(mRows.size()) && mRows[to].h < 30.0f)
        to += dir; // over the headings
    if (to >= 0 && to < static_cast<int>(mRows.size()) && to != mCursor) {
        mCursor = to;
        mMessage.clear();
    }
}

// One change is saved at a time; the ones made meanwhile follow, and what is shown is corrected at the end
// (two patches that can't be on together).
void GuiPatches::change(const std::string& page, const std::string& set)
{
    mMessage.clear();
    if (mJob == Job::NONE)
        start(Job::SAVE, page, set);
    else
        mWaiting.push_back({page, set});
}

void GuiPatches::press()
{
    const std::string what {button()};
    if (what == "remove" && !mSure) {
        mSure = true;
        return;
    }
    if (what.empty() || mJob != Job::NONE)
        return;
    mSure = false;
    mMessage.clear();
    start(what == "remove" ? Job::REMOVE : Job::INSTALL, "addons/store/item/" + chosen()->key,
          what == "remove" ? "\"do\":\"uninstall\"" : "\"do\":\"install\"");
}

void GuiPatches::openAuthor()
{
    if (chosen() == nullptr || chosen()->author.empty())
        return;
    sound(SELECTSOUND);
    mStale = true;
    mWindow->pushGui(new GuiAuthor(chosen()->author, chosen()->name));
}

void GuiPatches::accept()
{
    if (mRows.empty())
        return;
    sound(SELECTSOUND);
    Patch* patch {chosen()};
    if (patch == nullptr) {
        const std::string action {mRows[mCursor].action};
        if (action == "addons") {
            mStale = true;
            GuiTeknoArcade::open("addons/sources");
        }
        else if (mJob == Job::NONE) {
            mMessage = action == "play" ? _("The original game is running...") : "";
            start(Job::ACTION, mPage, "\"do\":\"" + action + "\"");
        }
        return;
    }
    if (mCard >= 0) {
        if (mCard == static_cast<int>(patch->options.size())) {
            press();
            return;
        }
        Option& option {patch->options[mCard]};
        if (option.blocked)
            return;
        option.on = !option.on;
        change(mPage + "/" + patch->id, "\"set\":{" + GuiTeknoArcade::quote("o:" + option.id) + ":" +
                                            (option.on ? "true" : "false") + "}");
        return;
    }
    if (patch->state == "get")
        press();
    else if (patch->state == "on" || patch->state == "off") {
        const bool on {patch->state == "off"};
        patch->state = on ? "on" : "off";
        change(mPage, "\"set\":{" + GuiTeknoArcade::quote("a:" + patch->id) + ":" + (on ? "true" : "false") + "}");
    }
}

bool GuiPatches::input(InputConfig* config, Input input)
{
    if (input.value == 0 || mClose)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        if (mCard >= 0) {
            mCard = -1;
            mSure = false;
            updateHelpPrompts();
        }
        else if (mJob == Job::NONE || mJob == Job::LOAD)
            delete this;
        else
            mClose = true; // a game started now would still have the old switches
        return true;
    }
    if (config->isMappedTo("a", input)) {
        accept();
        updateHelpPrompts();
        return true;
    }
    if (config->isMappedTo("y", input)) {
        openAuthor();
        return true;
    }
    const Patch* patch {chosen()};
    const int places {patch == nullptr ? 0 : static_cast<int>(patch->options.size()) + (button().empty() ? 0 : 1)};
    if (config->isMappedTo("x", input)) {
        if (places > 0) {
            sound(SCROLLSOUND);
            mCard = mCard >= 0 ? -1 : 0;
        }
        updateHelpPrompts();
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy) || mRows.empty())
        return true;
    sound(SCROLLSOUND);
    mSure = false;
    if (mCard >= 0) {
        if (dx < 0)
            mCard = -1;
        else
            mCard = std::clamp(mCard + dy, 0, places - 1);
    }
    else if (dx > 0 && places > 0)
        mCard = 0;
    else if (dy != 0)
        move(dy);
    updateHelpPrompts();
    return true;
}

void GuiPatches::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mAsked != nullptr && mAsked->done) {
        const Job job {mJob};
        const auto got = mAsked;
        mJob = Job::NONE;
        mAsked = nullptr;
        if (!got->ok || (job != Job::LOAD && job != Job::SAVE))
            mMessage = got->message();
        if (!mWaiting.empty()) {
            const auto next = mWaiting.front();
            mWaiting.erase(mWaiting.begin());
            start(Job::SAVE, next.first, next.second);
            return;
        }
        if (mClose) {
            delete this;
            return;
        }
        // an option's page says nothing about the others: ask for the whole list again
        if (got->ok && got->reply.HasMember("patches"))
            take(got->reply);
        else if (got->ok && job != Job::LOAD)
            load();
        else if (mMessage.empty())
            mMessage = got->message();
        updateHelpPrompts();
    }
    else if (mStale && mJob == Job::NONE) {
        mStale = false;
        load();
    }
    // the rows glide to where the highlighted one is in view
    if (!mRows.empty()) {
        const Row& row {mRows[mCursor]};
        const float top {mCursor == 1 || mRows[mCursor - 1].h < 30.0f ? mRows[mCursor - 1].y : row.y - 6.0f};
        const float end {mRows.back().y + mRows.back().h + 6.0f};
        float to {std::clamp(mScroll, row.y + row.h + 6.0f - LIST_H, top)};
        to = std::clamp(to, 0.0f, std::max(0.0f, end - LIST_H));
        mScroll += (to - mScroll) * std::min(1.0f, deltaTime / 70.0f);
    }
}

void GuiPatches::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    backArrow(trans, 48, 27);
    const auto crumbFont = Font::get(20 * s, FONT_REG);
    const float crumbY {47 * s - crumbFont->getHeight(1.5f) / 2};
    float x {104 * s};
    if (!mGame.empty()) {
        x += text(trans, cutText(crumbFont, mGame, 520 * s), 20 * s, FONT_REG, SOFT, x, crumbY) + 12 * s;
        icon(trans, "chevron_right", x, 37 * s, 20 * s, DIM);
        x += 32 * s;
    }
    x += text(trans, _("Patches"), 20 * s, FONT_BOLD, 0xFFFFFFFF, x, crumbY) + 18 * s;
    const int on {static_cast<int>(std::count_if(mPatches.cbegin(), mPatches.cend(),
                                                 [](const Patch& patch) { return patch.state == "on"; }))};
    if (on > 0) {
        roundRect(trans, x, 34 * s, 56 * s, 26 * s, 0x2FA56CFF, 0x2FA56CFF, false, 13 * s);
        text(trans, std::to_string(on) + " " + _("On"), 15 * s, FONT_BOLD, 0xFFFFFFFF, x + 28 * s, 36 * s, 0.5f);
    }
    renderClockAndPlayer(trans, false, nullptr);

    const float left {48 * s}, w {788 * s}, top {LIST_TOP * s};
    if (mRows.empty())
        text(trans, mJob == Job::LOAD ? _("One Moment...") : mMessage, 20 * s, FONT_BOLD, SOFT, left + w / 2,
             340 * s, 0.5f);
    Renderer::getInstance()->pushClipRect(
        glm::ivec2 {static_cast<int>(trans[3].x + left - 6 * s), static_cast<int>(trans[3].y + top - 5 * s)},
        glm::ivec2 {static_cast<int>(w + 12 * s), static_cast<int>((LIST_H + 5) * s)});
    for (int i {0}; i < static_cast<int>(mRows.size()); ++i) {
        const Row& row {mRows[i]};
        const float y {top + (row.y - mScroll) * s}, h {row.h * s};
        if (y + h < top - 6 * s || y > top + LIST_H * s)
            continue;
        if (row.h < 30.0f) {
            text(trans, row.label, 15 * s, FONT_BOLD, DIM, left + 10 * s, y - 2 * s);
            continue;
        }
        if (i == mCursor)
            roundRect(trans, left - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, mCard >= 0 ? 0xFFFFFF60 : 0xFFFFFFFF,
                      mCard >= 0 ? 0xFFFFFF60 : 0xFFFFFFFF, false, 22 * s);
        roundRect(trans, left, y, w, h, i == mCursor ? 0x3A3750FF : 0xFFFFFF1C, i == mCursor ? 0x2F2B42FF : 0xFFFFFF18,
                  false, 18 * s);
        mWindow->addHit(
            trans, left, y, w, h,
            [this, i] {
                if (i == mCursor && mCard < 0) {
                    accept(); // the second tap
                    return;
                }
                mCursor = i;
                mCard = -1;
                mSure = false;
                mMessage.clear();
                updateHelpPrompts();
            },
            nullptr, {left, top, left + w, top + LIST_H * s});
        const float right {left + w - 18 * s}, middle {y + h / 2};
        if (row.patch < 0) {
            icon(trans, row.icon, left + 20 * s, middle - 12 * s, 24 * s, 0xFFFFFFFF);
            const auto font = Font::get(18 * s, FONT_BOLD);
            text(trans, row.label, 18 * s, FONT_BOLD, 0xFFFFFFFF, left + 60 * s, middle - font->getHeight(1.5f) / 2);
            icon(trans, "chevron_right", right - 20 * s, middle - 11 * s, 22 * s, DIM);
            continue;
        }
        const Patch& patch {mPatches[row.patch]};
        const unsigned int color {tileColor(patch.name)};
        roundRect(trans, left + 9 * s, y + 9 * s, 96 * s, h - 18 * s, color, ((color >> 1) & 0x7F7F7F00) | 0xFF,
                  false, 11 * s);
        icon(trans, patch.icon, left + 39 * s, middle - 18 * s, 36 * s, 0xFFFFFFFF);
        const float room {w - 290 * s};
        text(trans, cutText(Font::get(19 * s, FONT_BOLD), patch.name, room), 19 * s, FONT_BOLD, 0xFFFFFFFF,
             left + 120 * s, y + 11 * s);
        text(trans, cutText(Font::get(15 * s, FONT_REG), patch.line, room), 15 * s, FONT_REG, DIM, left + 120 * s,
             y + 39 * s);
        if (patch.state == "get") {
            const bool busy {mJob == Job::INSTALL && i == mCursor};
            pill(trans, busy ? "timer" : "download", busy ? _("Getting...") : _("Get"), right - (busy ? 130 : 91) * s,
                 middle - 19 * s, (busy ? 130 : 91) * s, 38 * s, 0x3A3560FF, 0x3A3560FF, false);
        }
        else if (patch.state == "elsewhere" || patch.state == "blocked")
            text(trans, patch.state == "blocked" ? _("Can't Be Used") : _("In Settings"), 15 * s, FONT_BOLD, DIM, right,
                 middle - 12 * s, 1.0f);
        else {
            toggle(trans, patch.state == "on", right, middle);
            if (patch.update)
                text(trans, _("Update"), 15 * s, FONT_BOLD, 0x7FE0A0FF, right - 66 * s, middle - 12 * s, 1.0f);
        }
    }
    Renderer::getInstance()->popClipRect();

    // the highlighted one, with its options
    const float cx {878 * s}, cw {332 * s};
    card(trans, 856 * s, 92 * s, 376 * s, 560 * s);
    if (mRows.empty()) {
        mWindow->renderHelpPromptsEarly();
        return;
    }
    const Row& row {mRows[mCursor]};
    const Patch* patch {chosen()};
    float y {112 * s};
    const auto big = Font::get(26 * s, FONT_BOLD);
    text(trans, cutText(big, patch ? patch->name : row.label, cw), 26 * s, FONT_BOLD, 0xFFFFFFFF, cx, y);
    y += 40 * s;
    if (patch && !patch->by.empty()) {
        text(trans, cutText(Font::get(16 * s, FONT_REG), patch->by, cw), 16 * s, FONT_REG, SOFT, cx, y);
        mWindow->addHit(trans, cx, y, cw, 28 * s, [this] { openAuthor(); });
        y += 32 * s;
    }
    y += 6 * s;
    const float buttonY {584 * s};
    const bool options {patch != nullptr && !patch->options.empty()};
    y += block(trans, patch ? patch->about : row.about, 17 * s, TEXT, cx, y, cw, options ? 78 * s : 300 * s) + 14 * s;
    if (options) {
        text(trans, _("Options"), 15 * s, FONT_BOLD, DIM, cx, y);
        y += 26 * s;
        const int count {static_cast<int>(patch->options.size())};
        const int shown {std::max(1, static_cast<int>(((button().empty() ? 640 * s : buttonY - 10 * s) - y) / (OPTION_H * s)))};
        const int first {std::clamp(mCard - shown + 1, 0, std::max(0, count - shown))};
        for (int i {first}; i < std::min(count, first + shown); ++i) {
            const Option& option {patch->options[i]};
            const float h {OPTION_H * s};
            Renderer::getInstance()->setMatrix(trans);
            Renderer::getInstance()->drawRect(cx, y, cw, std::max(1.0f, s), 0xFFFFFF28, 0xFFFFFF28);
            if (mCard == i)
                roundRect(trans, cx - 10 * s, y + 4 * s, cw + 20 * s, h - 7 * s, GRAD_A, GRAD_B, true, 12 * s);
            const float room {cw - 66 * s};
            text(trans, cutText(Font::get(17 * s, FONT_REG), option.name, room), 17 * s, FONT_REG,
                 option.blocked ? DIM : 0xFFFFFFFF, cx, y + 8 * s);
            text(trans, cutText(Font::get(14 * s, FONT_REG), option.about, room), 14 * s, FONT_REG,
                 mCard == i ? 0xFFFFFFFF : DIM, cx, y + 33 * s);
            toggle(trans, option.on && !option.blocked, cx + cw, y + h / 2);
            mWindow->addHit(trans, cx - 10 * s, y, cw + 20 * s, h, [this, i] {
                mCard = i;
                accept();
                updateHelpPrompts();
            });
            y += h;
        }
    }
    if (const std::string what {button()}; !what.empty()) {
        const bool chosenOne {mCard == static_cast<int>(patch->options.size())}, plain {what == "remove"};
        const bool busy {mJob == Job::INSTALL || mJob == Job::REMOVE};
        pill(trans, busy ? "timer" : plain ? "delete" : "download",
             busy                ? _("One Moment...") :
             plain               ? (mSure ? _("Press Again To Remove") : _("Remove This Patch")) :
             what == "install"   ? _("Get This Patch") :
                                   _("Update This Patch"),
             cx, buttonY, cw, 48 * s, plain ? 0x3A3560FF : GRAD_A, plain ? 0x3A3560FF : GRAD_B, chosenOne);
        mWindow->addHit(trans, cx, buttonY, cw, 48 * s, [this] {
            mCard = static_cast<int>(chosen()->options.size());
            accept();
            updateHelpPrompts();
        });
    }
    const std::string note {mClose ? _("Saving...") : mMessage};
    if (!note.empty()) {
        std::string line {Utils::String::replace(note, "\n", " ")};
        text(trans, cutText(Font::get(15 * s, FONT_REG), line, 1180 * s), 15 * s, FONT_REG, SOFT, left, 655 * s);
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiPatches::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    const Patch* patch {chosen()};
    if (patch != nullptr) {
        const bool onButton {mCard == static_cast<int>(patch->options.size())};
        if (mCard < 0 && patch->state == "get")
            prompts.push_back(HelpPrompt("a", _("get")));
        else if (mCard >= 0 && onButton)
            prompts.push_back(HelpPrompt("a", _("ok")));
        else if (mCard >= 0 || patch->state == "on" || patch->state == "off")
            prompts.push_back(HelpPrompt("a", _("turn on or off")));
        if (!patch->options.empty())
            prompts.push_back(HelpPrompt("x", mCard < 0 ? _("options") : _("patches")));
        if (!patch->author.empty())
            prompts.push_back(HelpPrompt("y", _("see author")));
    }
    else if (!mRows.empty())
        prompts.push_back(HelpPrompt("a", _("ok")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
