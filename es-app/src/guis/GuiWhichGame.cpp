//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiWhichGame.cpp
//

#include "guis/GuiWhichGame.h"

#include "SystemData.h"
#include "Window.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiGetGame.h"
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
    const int GAMES_SHOWN {7}, FOUND_SHOWN {4}, SYSTEMS_SHOWN {7}, ACTIONS {3};
    const unsigned int INK {0x1C1A26FF};

    // the menu has read this game already: what was chosen shows without a restart
    void tell(const std::string& system, const std::string& path, const rapidjson::Value& tags)
    {
        for (SystemData* data : SystemData::sSystemVector) {
            if (data->isCollection() || data->getName() != system)
                continue;
            for (FileData* game : data->getRootFolder()->getFilesRecursive(GAME)) {
                if (game->getPath() != path)
                    continue;
                for (auto it = tags.MemberBegin(); it != tags.MemberEnd(); ++it)
                    if (it->value.IsString() && it->value.GetStringLength() > 0)
                        game->metadata.set(it->name.GetString(), it->value.GetString());
                data->onMetaDataSavePoint();
                ViewController::getInstance()->onFileChanged(game, true);
                return;
            }
        }
    }
} // namespace

GuiWhichGame::GuiWhichGame()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mKnown {0}
    , mGame {0}
    , mFirst {0}
    , mPick {0}
    , mAction {0}
    , mSystem {0}
    , mZone {Zone::GAMES}
    , mJob {Job::READ}
    , mLookIn {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mAsked = GuiTeknoArcade::askLater("library/match");
}

void GuiWhichGame::ask(Job job, const std::string& value)
{
    const std::string name {job == Job::SEARCH ? "search" :
                            job == Job::CHOOSE ? "choose" :
                            job == Job::SYSTEM ? "system" :
                                                 "hide"};
    mJob = job;
    mAsked = GuiTeknoArcade::askLater("library/match/" + mGames[mGame].id,
                                      "\"do\":\"" + name + "\",\"value\":" + GuiTeknoArcade::quote(value));
}

void GuiWhichGame::pick(int game)
{
    if (mGames.empty())
        return;
    mGame = std::clamp(game, 0, static_cast<int>(mGames.size()) - 1);
    mFirst = std::clamp(mFirst, std::max(0, mGame - GAMES_SHOWN + 1), mGame);
    mFound.clear();
    mPick = mAction = mSystem = 0;
    mMessage.clear();
    mSearched = mGames[mGame].search;
    // a search still running is for another game: its answer is not waited for
    if (mJob == Job::SEARCH)
        mAsked = nullptr;
    mLookIn = mGames[mGame].system.empty() ? 0 : 450;
}

void GuiWhichGame::look(const std::string& words)
{
    mSearched = words;
    mFound.clear();
    mPick = 0;
    mMessage.clear();
    ask(Job::SEARCH, words);
}

void GuiWhichGame::type()
{
    if (mGames.empty() || mGames[mGame].system.empty() || (mAsked != nullptr && mJob != Job::SEARCH))
        return;
    mWindow->pushGui(new GuiTextEditKeyboardPopup(
        0.0f, _("The Game's Name"), mSearched,
        [this](const std::string& typed) {
            const std::string words {Utils::String::trim(typed)};
            if (words.empty())
                return;
            mLookIn = 0;
            look(words);
        },
        false, _("SEARCH"), _("SEARCH FOR IT?")));
}

void GuiWhichGame::accept()
{
    if (mGames.empty() || (mAsked != nullptr && mJob != Job::SEARCH))
        return; // one thing at a time
    const Game& game {mGames[mGame]};
    if (mZone == Zone::GAMES) {
        mZone = mFound.empty() ? Zone::ACTIONS : Zone::FOUND;
        mAction = game.system.empty() ? 1 : 0;
    }
    else if (mZone == Zone::FOUND) {
        mMessage = _("Getting its cover and description...");
        ask(Job::CHOOSE, std::to_string(mFound[mPick].id) + "\n" + mSearched);
    }
    else if (mZone == Zone::SYSTEMS) {
        mZone = Zone::ACTIONS;
        mMessage = _("One Moment...");
        ask(Job::SYSTEM, game.systems[mSystem].first);
    }
    else if (mAction == 0)
        type();
    else if (mAction == 1) {
        if (game.systems.empty())
            mMessage = _("This file belongs with others in its folder, so it stays where it is.");
        else {
            mZone = Zone::SYSTEMS;
            mSystem = 0;
            for (int i {0}; i < static_cast<int>(game.systems.size()); ++i)
                if (game.systems[i].first == game.system)
                    mSystem = i;
        }
    }
    else
        ask(Job::HIDE);
}

void GuiWhichGame::done(const std::string& message)
{
    mGames.erase(mGames.begin() + mGame);
    mZone = Zone::GAMES;
    mFound.clear();
    pick(mGame);
    mMessage = message;
}

void GuiWhichGame::answered()
{
    const auto got = mAsked;
    mAsked = nullptr;
    const auto& reply = got->reply;
    if (mJob == Job::READ) {
        if (got->ok && reply.HasMember("games") && reply["games"].IsArray()) {
            for (auto& entry : reply["games"].GetArray()) {
                Game game {Titles::text(entry, "id"),   Titles::text(entry, "system"), Titles::text(entry, "label"),
                           Titles::text(entry, "file"), Titles::text(entry, "path"),   Titles::text(entry, "size"),
                           Titles::text(entry, "search"), {}};
                if (entry.HasMember("systems") && entry["systems"].IsArray())
                    for (auto& system : entry["systems"].GetArray())
                        game.systems.push_back({Titles::text(system, "id"), Titles::text(system, "name")});
                mGames.push_back(game);
            }
            if (reply.HasMember("known") && reply["known"].IsInt())
                mKnown = reply["known"].GetInt();
            pick(0);
        }
        else
            mMessage = got->message();
        return;
    }
    if (mJob == Job::SEARCH) {
        if (!got->ok || !reply.HasMember("found") || !reply["found"].IsArray()) {
            mMessage = got->message();
            return;
        }
        if (const std::string used {Titles::text(reply, "searched")}; !used.empty())
            mSearched = used;
        for (auto& entry : reply["found"].GetArray())
            if (entry.HasMember("id") && entry["id"].IsInt())
                mFound.push_back({entry["id"].GetInt(), Titles::title(entry, Titles::Library {})});
        return;
    }
    const Game game {mGames[mGame]};
    if (mJob == Job::CHOOSE && got->ok && reply.HasMember("tags") && reply["tags"].IsObject()) {
        tell(game.system, game.path, reply["tags"]);
        done(game.file + " " + _("is") + " " + Titles::text(reply["tags"], "name") + ".");
    }
    else if (mJob == Job::SYSTEM && got->ok && !Titles::text(reply, "path").empty())
        GuiGetGame::openNew(Titles::text(reply, "system"), Titles::text(reply, "path")); // closes this
    else if (mJob == Job::HIDE && got->ok && got->message().empty()) {
        readHidden();
        done(game.file + " " + _("is hidden. Library Check-Up can show it again."));
    }
    else
        mMessage = got->message();
}

void GuiWhichGame::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    mPictures.update();
    if (mLookIn > 0 && (mLookIn -= deltaTime) <= 0) {
        if (mAsked == nullptr)
            look(mGames[mGame].search);
        else
            mLookIn = 50;
    }
    if (mAsked != nullptr && mAsked->done) {
        if (mJob != Job::SYSTEM || mGames.empty())
            updateHelpPrompts();
        answered(); // may close this page
    }
}

bool GuiWhichGame::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        if (mZone == Zone::GAMES) {
            delete this;
            return true;
        }
        mZone = mZone == Zone::SYSTEMS ? Zone::ACTIONS : Zone::GAMES;
        updateHelpPrompts();
        return true;
    }
    if (config->isMappedTo("a", input)) {
        sound(SELECTSOUND);
        accept();
        updateHelpPrompts();
        return true;
    }
    if (isSearch(config, input)) {
        type();
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy) || mGames.empty() || (mAsked != nullptr && mJob != Job::SEARCH))
        return true;
    sound(SCROLLSOUND);
    if (mZone == Zone::GAMES) {
        if (dx > 0) {
            mZone = mFound.empty() ? Zone::ACTIONS : Zone::FOUND;
            mAction = mGames[mGame].system.empty() ? 1 : 0;
        }
        else if (dy != 0 && mGame + dy >= 0 && mGame + dy < static_cast<int>(mGames.size()))
            pick(mGame + dy);
    }
    else if (mZone == Zone::FOUND) {
        if (dy > 0)
            mZone = Zone::ACTIONS;
        else if (dx < 0 && mPick == 0)
            mZone = Zone::GAMES;
        else
            mPick = std::clamp(mPick + dx, 0, static_cast<int>(mFound.size()) - 1);
    }
    else if (mZone == Zone::ACTIONS) {
        if (dx < 0)
            mZone = Zone::GAMES;
        else if (dy < 0 && mAction == (mGames[mGame].system.empty() ? 1 : 0))
            mZone = mFound.empty() ? Zone::ACTIONS : Zone::FOUND;
        else
            mAction = std::clamp(mAction + dy, 0, ACTIONS - 1);
    }
    else
        mSystem = std::clamp(mSystem + dy, 0, static_cast<int>(mGames[mGame].systems.size()) - 1);
    updateHelpPrompts();
    return true;
}

void GuiWhichGame::renderGames(const glm::mat4& trans)
{
    const float s {mScale}, x {48 * s}, y {146 * s}, w {560 * s}, row {68 * s};
    const int count {static_cast<int>(mGames.size())}, shown {std::min(count, GAMES_SHOWN)};
    card(trans, x, y, w, shown * row);
    for (int i {mFirst}; i < std::min(count, mFirst + shown); ++i) {
        const Game& game {mGames[i]};
        const float top {y + (i - mFirst) * row};
        const bool on {i == mGame}, focus {on && mZone == Zone::GAMES};
        if (focus)
            roundRect(trans, x, top, w, row, 0xFFFFFFFF, 0xFFFFFFFF, false, 18 * s);
        else if (on)
            roundRect(trans, x, top, w, row, 0xFFFFFF2C, 0xFFFFFF2C, false, 18 * s);
        icon(trans, "folder_question", x + 20 * s, top + 21 * s, 26 * s, focus ? INK : 0xFFC05CFF);
        const std::string state {game.system.empty() ? _("Which System?") : _("Not Sure")};
        const float size {text(trans, state, 15 * s, FONT_BOLD, focus ? INK : 0xFFFFFFFF, x + w - 20 * s, top + 22 * s, 1.0f)};
        const float room {w - 100 * s - size};
        text(trans, fitText(Font::get(18 * s, FONT_BOLD), game.file, room), 18 * s, FONT_BOLD, focus ? INK : 0xFFFFFFFF, x + 60 * s,
             top + 10 * s);
        text(trans, cutText(Font::get(14.5f * s, FONT_REG), game.label + ", " + game.size, room), 14.5f * s, FONT_REG,
             focus ? 0x4A4560FF : DIM, x + 60 * s, top + 36 * s);
        mWindow->addHit(trans, x, top, w, row, [this, i] {
            if (mAsked != nullptr && mJob != Job::SEARCH)
                return;
            sound(SCROLLSOUND);
            mZone = Zone::GAMES;
            if (i != mGame)
                pick(i);
            updateHelpPrompts();
        });
    }
}

void GuiWhichGame::renderFound(const glm::mat4& trans)
{
    const float s {mScale}, x {628 * s}, y {146 * s}, w {604 * s}, h {514 * s};
    const Game& game {mGames[mGame]};
    card(trans, x, y, w, h);
    text(trans, fitText(Font::get(23 * s, FONT_BOLD), game.file, w - 48 * s), 23 * s, FONT_BOLD, 0xFFFFFFFF, x + 24 * s, y + 18 * s);
    const bool searching {mLookIn > 0 || (mAsked != nullptr && mJob == Job::SEARCH)};
    const std::string about {game.system.empty() ? _("Several systems have games in such files. Choose its system.") :
                             searching           ? _("Looking for") + " \"" + mSearched + "\"..." :
                             mFound.empty()      ? _("Nothing found for") + " \"" + mSearched + "\". " + _("Search by another name.") :
                                                   _("Looks like one of these")};
    text(trans, cutText(Font::get(16 * s, FONT_REG), about, w - 48 * s), 16 * s, FONT_REG, DIM, x + 24 * s, y + 52 * s);

    const float coverW {112 * s}, coverH {149 * s}, step {139 * s}, top {y + 92 * s};
    const int count {static_cast<int>(mFound.size())};
    const int first {std::clamp(mPick - FOUND_SHOWN + 1, 0, std::max(0, count - FOUND_SHOWN))};
    for (int i {first}; i < std::min(count, first + FOUND_SHOWN); ++i) {
        const float left {x + 24 * s + (i - first) * step};
        const bool on {mZone == Zone::FOUND && i == mPick};
        if (on)
            ring(trans, left, top, coverW, coverH, s);
        Titles::render(trans, mPictures, mFound[i].title, left, top, coverW, coverH, false);
        const float high {block(trans, mFound[i].title.name, 15 * s, on ? 0xFFFFFFFF : TEXT, left, top + coverH + 8 * s, 126 * s, 42 * s)};
        text(trans, mFound[i].title.year, 14.5f * s, FONT_REG, DIM, left, top + coverH + 10 * s + high);
        mWindow->addHit(
            trans, left, top, coverW, coverH + 60 * s,
            [this, i] {
                sound(SELECTSOUND);
                mZone = Zone::FOUND;
                mPick = i;
                accept();
                updateHelpPrompts();
            },
            [this, i] {
                mZone = Zone::FOUND;
                mPick = i;
                updateHelpPrompts();
            });
    }

    const float left {x + 24 * s}, listY {y + 330 * s}, wide {w - 48 * s}, row {50 * s};
    roundRect(trans, left, listY, wide, ACTIONS * row, 0xFFFFFF16, 0xFFFFFF16, false, 18 * s);
    const std::string icons[] {"search", "videogame_asset", "delete"};
    const std::string names[] {_("Search By Name"), game.system.empty() ? _("Choose Its System") : _("Change Its System"),
                               _("It Isn't A Game, Hide It")};
    for (int i {0}; i < ACTIONS; ++i) {
        const float rowY {listY + i * row};
        const bool on {mZone == Zone::ACTIONS && i == mAction}, off {i == 0 && game.system.empty()};
        if (on)
            roundRect(trans, left, rowY, wide, row, 0xFFFFFFFF, 0xFFFFFFFF, false, 18 * s);
        const unsigned int ink {on ? INK : off ? 0xFFFFFF50 : 0xFFFFFFFF};
        icon(trans, icons[i], left + 20 * s, rowY + 14 * s, 22 * s, ink);
        text(trans, names[i], 18 * s, on ? FONT_BOLD : FONT_REG, ink, left + 58 * s, rowY + 11 * s);
        if (i < 2)
            icon(trans, "chevron_right", left + wide - 34 * s, rowY + 16 * s, 18 * s, on ? INK : DIM);
        if (i == 1 && !game.system.empty())
            text(trans, game.label, 16 * s, FONT_REG, on ? 0x4A4560FF : DIM, left + wide - 44 * s, rowY + 13 * s, 1.0f);
        if (!off)
            mWindow->addHit(
                trans, left, rowY, wide, row,
                [this, i] {
                    sound(SELECTSOUND);
                    mZone = Zone::ACTIONS;
                    mAction = i;
                    accept();
                    updateHelpPrompts();
                },
                [this, i] {
                    mZone = Zone::ACTIONS;
                    mAction = i;
                    updateHelpPrompts();
                });
    }
}

void GuiWhichGame::renderSystems(const glm::mat4& trans)
{
    const auto& systems = mGames[mGame].systems;
    const float s {mScale}, w {440 * s}, row {50 * s};
    const int count {static_cast<int>(systems.size())}, shown {std::min(count, SYSTEMS_SHOWN)};
    const int first {std::clamp(mSystem - SYSTEMS_SHOWN / 2, 0, count - shown)};
    const float h {(84 + shown * 50) * s}, x {(mSize.x - w) / 2}, y {(mSize.y - 40 * s - h) / 2};
    mWindow->addHit(trans, 0.0f, 0.0f, mSize.x, mSize.y, [this] {
        mZone = Zone::ACTIONS;
        updateHelpPrompts();
    });
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(0.0f, 0.0f, mSize.x, mSize.y, 0x0D0C12A8, 0x0D0C12A8);
    roundRect(trans, x - s, y - s, w + 2 * s, h + 2 * s, 0xFFFFFF40, 0xFFFFFF40, false, 27 * s);
    roundRect(trans, x, y, w, h, 0x26223AFF, 0x26223AFF, false, 26 * s);
    mWindow->addHit(trans, x, y, w, h, nullptr);
    text(trans, _("Its System"), 23 * s, FONT_BOLD, 0xFFFFFFFF, x + 26 * s, y + 18 * s);
    for (int i {first}; i < first + shown; ++i) {
        const float top {y + 64 * s + (i - first) * row};
        const bool on {i == mSystem};
        if (on)
            roundRect(trans, x + 12 * s, top, w - 24 * s, row, 0xFFFFFFFF, 0xFFFFFFFF, false, 16 * s);
        text(trans, systems[i].second, 18 * s, on ? FONT_BOLD : FONT_REG, on ? INK : 0xFFFFFFFF, x + 28 * s, top + 11 * s);
        if (systems[i].first == mGames[mGame].system)
            icon(trans, "check", x + w - 48 * s, top + 14 * s, 22 * s, on ? INK : 0xFFFFFFFF);
        mWindow->addHit(
            trans, x + 12 * s, top, w - 24 * s, row,
            [this, i] {
                sound(SELECTSOUND);
                mSystem = i;
                accept();
                updateHelpPrompts();
            },
            [this, i] { mSystem = i; });
    }
}

void GuiWhichGame::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    header(trans, _("Library Check-Up"), _("Which Game Is It?"));
    const int count {static_cast<int>(mGames.size())};
    std::string note {mMessage.empty() ? "" : Utils::String::replace(mMessage, "\n", " ")};
    if (note.empty())
        note = mJob == Job::READ && mAsked != nullptr ? _("One Moment...") :
               count == 0                             ? _("Every game was found. Nothing to choose here.") :
                                                        std::to_string(mKnown) + " " + _("games were found by themselves. Choose the right one for the other") +
                                         " " + std::to_string(count) + ".";
    text(trans, cutText(Font::get(18 * s, FONT_REG), note, 1180 * s), 18 * s, FONT_REG, SOFT, 48 * s, 108 * s);
    if (count > 0) {
        renderGames(trans);
        renderFound(trans);
        if (mZone == Zone::SYSTEMS)
            renderSystems(trans);
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiWhichGame::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (!mGames.empty())
        prompts.push_back(HelpPrompt("a", mZone == Zone::FOUND ? _("this is it") : _("choose")));
    prompts.push_back(HelpPrompt("b", mZone == Zone::GAMES ? _("later") : _("back")));
    return prompts;
}
