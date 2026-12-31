//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiGetGame.cpp
//

#include "guis/GuiGetGame.h"

#include "Window.h"
#include "components/TextComponent.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiHome.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/FileSystemUtil.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"
#include "views/ViewController.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const int SHOWN {5}; // downloads in the chooser
} // namespace

void GuiGetGame::openNew(const std::string system, const std::string path)
{
    Window* window {Window::getInstance()};
    while (window->peekGui() != ViewController::getInstance())
        delete window->peekGui(); // each takes itself off the window
    ViewController::getInstance()->rescanROMDirectory();
    if (SystemData::sStartupExitSignal || SystemData::sSystemVector.empty())
        return;
    GuiHome::open();
    const std::string file {Utils::FileSystem::getFileName(path)};
    for (SystemData* data : SystemData::sSystemVector)
        if (!data->isCollection() && data->getName() == system)
            for (FileData* game : data->getRootFolder()->getFilesRecursive(GAME))
                if (Utils::FileSystem::getFileName(game->getPath()) == file) {
                    window->pushGui(new GuiGameDetails(game));
                    return;
                }
}

GuiGetGame::GuiGetGame(const Titles::Title& title)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mTitle {title}
    , mCursor {0}
    , mPick {0}
    , mChoosing {false}
    , mPlaced {false}
    , mJob {Action::MORE}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mAsked = GuiTeknoArcade::askLater("addons/more/" + mTitle.system + "/" + mTitle.name);
}

std::vector<GuiGetGame::Action> GuiGetGame::actions() const
{
    const Action own {mPlaced ? Action::LOOK : Action::COPY};
    if (mOffers.empty())
        return {own, Action::MORE};
    return {Action::GET, own, Action::MORE};
}

void GuiGetGame::ask(Action job, const std::string& json)
{
    mJob = job;
    mDoing = GuiTeknoArcade::askLater("addons/more/" + mTitle.system + "/" + mTitle.name, json);
}

void GuiGetGame::get(int offer)
{
    mChoosing = false;
    if (mTitle.store.empty())
        mMessage = _("Checking the file and adding the game comes next.");
    ask(Action::GET, "\"do\":\"get\",\"value\":" + GuiTeknoArcade::quote(mOffers[offer].key));
}

void GuiGetGame::accept()
{
    const Action action {actions()[mCursor]};
    if (action == Action::MORE)
        mWindow->pushGui(new GuiMore(mTitle));
    else if (mDoing != nullptr)
        return;
    else if (action == Action::GET) {
        mPick = 0;
        if (mOffers.size() > 1)
            mChoosing = true;
        else
            get(0);
    }
    else if (action == Action::COPY)
        ask(action, "\"do\":\"folder\"");
    else
        ask(action, "\"do\":\"look\"");
}

bool GuiGetGame::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        if (!mChoosing) {
            delete this;
            return true;
        }
        mChoosing = false;
    }
    else if (config->isMappedTo("a", input)) {
        sound(SELECTSOUND);
        if (mChoosing)
            get(mPick);
        else {
            const bool leaves {actions()[mCursor] == Action::MORE};
            accept();
            if (leaves) // the prompts are that page's now
                return true;
        }
    }
    else {
        int dx, dy;
        if (!direction(config, input, dx, dy))
            return true;
        sound(SCROLLSOUND);
        const int more {static_cast<int>(actions().size()) - 1};
        if (mChoosing)
            mPick = std::clamp(mPick + dy, 0, static_cast<int>(mOffers.size()) - 1);
        else if (dy != 0)
            mCursor = dy > 0 ? more : 0;
        else if (mCursor < more)
            mCursor = std::clamp(mCursor + dx, 0, more - 1);
    }
    updateHelpPrompts();
    return true;
}

void GuiGetGame::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    mPictures.update();
    if (mAsked != nullptr && mAsked->done) {
        const auto got = mAsked;
        mAsked = nullptr;
        if (got->ok && got->reply.HasMember("more") && got->reply["more"].IsObject()) {
            const auto& more = got->reply["more"];
            if (more.HasMember("title") && more["title"].IsObject())
                mTitle = Titles::title(more["title"], Titles::Library {}); // a list may have said less
            if (more.HasMember("downloads") && more["downloads"].IsArray())
                for (auto& entry : more["downloads"].GetArray())
                    mOffers.push_back({Titles::text(entry, "key"), Titles::text(entry, "name"), Titles::text(entry, "from"),
                                       Titles::text(entry, "size")});
            if (mTitle.system == "pc" && !mOffers.empty()) // PC games come only from the user's stores
                mTitle.store = mOffers[0].from;
            if (!mOffers.empty() && mCursor > 0)
                ++mCursor; // More moved
        }
        else
            mMessage = got->message();
        updateHelpPrompts();
    }
    if (mDoing != nullptr && mDoing->done) {
        const auto got = mDoing;
        mDoing = nullptr;
        const std::string path {got->ok ? Titles::text(got->reply, "got") : ""};
        if (!path.empty()) {
            openNew(mTitle.system, path); // closes this
            return;
        }
        mMessage = got->message();
        mPlaced = got->ok && mJob == Action::COPY;
        updateHelpPrompts();
    }
}

void GuiGetGame::renderChooser(const glm::mat4& trans)
{
    const float s {mScale}, w {600 * s}, row {74 * s};
    const int count {static_cast<int>(mOffers.size())}, shown {std::min(count, SHOWN)};
    const int first {std::clamp(mPick - SHOWN / 2, 0, count - shown)};
    const float h {(142 + shown * 74) * s}, x {(mSize.x - w) / 2}, y {(mSize.y - 40 * s - h) / 2};
    // a click beside it closes it
    mWindow->addHit(trans, 0.0f, 0.0f, mSize.x, mSize.y, [this] {
        mChoosing = false;
        updateHelpPrompts();
    });
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(0.0f, 0.0f, mSize.x, mSize.y, 0x0D0C12A8, 0x0D0C12A8);
    roundRect(trans, x - s, y - s, w + 2 * s, h + 2 * s, 0xFFFFFF40, 0xFFFFFF40, false, 27 * s);
    roundRect(trans, x, y, w, h, 0x26223AFF, 0x26223AFF, false, 26 * s);
    mWindow->addHit(trans, x, y, w, h, nullptr);
    text(trans, cutText(Font::get(25 * s, FONT_BOLD), _("Get") + " " + mTitle.name, w - 56 * s), 25 * s, FONT_BOLD, 0xFFFFFFFF,
         x + 28 * s, y + 18 * s);
    text(trans, _("There is more than one download. Choose one."), 16 * s, FONT_REG, DIM, x + 28 * s, y + 52 * s);
    for (int i {first}; i < first + shown; ++i) {
        const Offer& offer {mOffers[i]};
        const float left {x + 28 * s}, top {y + 90 * s + (i - first) * row}, wide {w - 56 * s}, high {66 * s};
        const bool on {i == mPick};
        roundRect(trans, left, top, wide, high, on ? GRAD_A : 0x3A3553FF, on ? GRAD_B : 0x3A3553FF, true, 16 * s);
        const unsigned int color {tileColor(offer.from)};
        roundRect(trans, left + 16 * s, top + 13 * s, 40 * s, 40 * s, color, color, false, 11 * s);
        icon(trans, "extension", left + 24 * s, top + 21 * s, 24 * s, 0xFFFFFFFF);
        icon(trans, "download", left + wide - 40 * s, top + 22 * s, 22 * s, 0xFFFFFFFF);
        const float size {text(trans, offer.size, 15 * s, FONT_REG, 0xFFFFFFFF, left + wide - 54 * s, top + 21 * s, 1.0f)};
        const float room {wide - 140 * s - size};
        text(trans, cutText(Font::get(18 * s, FONT_BOLD), offer.name.empty() ? mTitle.name : offer.name, room), 18 * s, FONT_BOLD,
             0xFFFFFFFF, left + 72 * s, top + 8 * s);
        text(trans, cutText(Font::get(14.5f * s, FONT_REG), offer.from, room), 14.5f * s, FONT_REG, 0xFFFFFFD8, left + 72 * s,
             top + 34 * s);
        mWindow->addHit(
            trans, left, top, wide, high,
            [this, i] {
                sound(SELECTSOUND);
                get(i);
                updateHelpPrompts();
            },
            [this, i] { mPick = i; });
    }
    text(trans, mTitle.store.empty() ? _("TeknoArcade checks the file and puts it in your library.") :
                                       _("The game is in your library once the store has it ready."),
         14.5f * s, FONT_REG, DIM, x + 28 * s, y + h - 40 * s);
}

void GuiGetGame::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    // whole at the right, and out of focus behind the page
    const auto cover = mPictures.get(mTitle.cover, mSize.x, mSize.y, 0.0f, true);
    renderPageCover(trans, mPictures.get(mTitle.cover, mSize.x, mSize.y, 0.0f), cover);
    if (!cover)
        Titles::render(trans, mPictures, mTitle, 850 * s, 86 * s, 320 * s, 427 * s, false);

    const bool wide {Font::get(54 * s, FONT_BLACK)->sizeText(mTitle.name).x > 660 * s};
    TextComponent name {mTitle.name, Font::get((wide ? 40 : 54) * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_BOTTOM,
                        glm::ivec2 {0, 0}, glm::vec3 {56 * s, 64 * s, 0.0f}, glm::vec2 {680 * s, 134 * s}, 0x00000000, 1.15f};
    name.render(trans);
    Titles::facts(trans, mTitle, 56 * s, 240 * s, 640 * s);
    const float high {block(trans, mTitle.about.empty() ? _("No description yet.") : mTitle.about, 17.5f * s, TEXT, 56 * s, 270 * s,
                            610 * s, 108 * s)};
    std::vector<std::string> words {mTitle.genres.begin(), mTitle.genres.begin() + std::min<size_t>(3, mTitle.genres.size())};
    if (!mTitle.maker.empty())
        words.push_back(mTitle.maker);
    Titles::chips(trans, words, 56 * s, 286 * s + high, 644 * s);

    const auto all = actions();
    for (int i {0}; i < static_cast<int>(all.size()); ++i) {
        const Action action {all[i]};
        const bool on {i == mCursor && !mChoosing}, busy {mDoing != nullptr && mJob == action};
        const std::string mark {busy ? "timer" : action == Action::GET ? "download" : action == Action::LOOK ? "search" : "folder"};
        const std::string label {action == Action::GET ? (mTitle.store.empty() ? _("Get This Game") : _("Install It")) : action == Action::LOOK ? _("Look For It") : _("Add My Copy")};
        auto click = [this, i] {
            sound(SELECTSOUND);
            mCursor = i;
            const bool leaves {actions()[i] == Action::MORE};
            accept();
            if (!leaves)
                updateHelpPrompts();
        };
        auto hover = [this, i] {
            if (mCursor == i)
                return;
            mCursor = i;
            updateHelpPrompts();
        };
        if (action == Action::MORE) {
            const float w {moreButton(trans, 56 * s, 594 * s, on)};
            mWindow->addHit(trans, 56 * s, 594 * s, w, 46 * s, click, hover);
            const std::string note {mMessage.empty() ? _("Related Games, Trailers, Screenshots") :
                                                       Utils::String::replace(mMessage, "\n", " ")};
            block(trans, note, 16 * s, mMessage.empty() ? DIM : TEXT, 76 * s + w, 605 * s, 640 * s - w, 48 * s);
            continue;
        }
        if (i == 0) {
            const float left {56 * s}, y {466 * s}, w {250 * s}, h {70 * s};
            std::string under {mAsked != nullptr ? _("Asking Your Addons...") : _("Not In Your Library Yet")};
            if (busy)
                under = action == Action::GET ? (mTitle.store.empty() ? _("Downloading...") : _("Opening The Store...")) : _("One Moment...");
            else if (action == Action::LOOK)
                under = _("Once It Is In The Folder");
            else if (mOffers.size() > 1)
                under = std::to_string(mOffers.size()) + " " + _("Downloads");
            else if (!mOffers.empty())
                under = mOffers[0].from + (mOffers[0].size.empty() ? "" : " \xC2\xB7 " + mOffers[0].size);
            if (on)
                roundRect(trans, left - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, h / 2 + 4 * s);
            roundRect(trans, left, y, w, h, GRAD_A, GRAD_B, true, h / 2);
            icon(trans, mark, left + 26 * s, y + 21 * s, 28 * s, 0xFFFFFFFF);
            text(trans, label, 20 * s, FONT_BOLD, 0xFFFFFFFF, left + 66 * s, y + 11 * s);
            text(trans, cutText(Font::get(14 * s, FONT_REG), under, w - 90 * s), 14 * s, FONT_REG, 0xFFFFFFFF, left + 66 * s, y + 38 * s);
            mWindow->addHit(trans, left, y, w, h, click, hover);
            continue;
        }
        const float size {60 * s}, x {374 * s}, left {x - size / 2}, y {471 * s};
        const unsigned int edge {on ? 0xFFFFFFFFu : 0xFFFFFF50u};
        const float line {(on ? 4 : 1) * s};
        roundRect(trans, left - line, y - line, size + 2 * line, size + 2 * line, edge, edge, false, size / 2 + line);
        roundRect(trans, left, y, size, size, on ? GRAD_A : 0x26223AFF, on ? GRAD_B : 0x26223AFF, true, size / 2);
        icon(trans, mark, x - 13 * s, y + (size - 26 * s) / 2, 26 * s, 0xFFFFFFFF);
        text(trans, label, 15 * s, FONT_BOLD, 0xFFFFFFFF, x, y + 68 * s, 0.5f);
        mWindow->addHit(trans, x - 50 * s, y, 100 * s, 94 * s, click, hover);
    }
    if (mChoosing)
        renderChooser(trans);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiGetGame::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    const Action action {actions()[mCursor]};
    prompts.push_back(HelpPrompt("a", mChoosing              ? _("get this one") :
                                      action == Action::GET  ? _("get") :
                                      action == Action::COPY ? _("add my copy") :
                                      action == Action::LOOK ? _("look for it") :
                                                               _("more")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
