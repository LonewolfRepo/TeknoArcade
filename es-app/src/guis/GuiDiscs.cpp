//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiDiscs.cpp
//

#include "guis/GuiDiscs.h"

#include "Settings.h"
#include "SystemData.h"
#include "Window.h"
#include "components/TextComponent.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiMore.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/FileSystemUtil.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"
#include "views/ViewController.h"

#include <algorithm>
#include <regex>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const int SHOWN {4};

    const std::regex& disc()
    {
        static const std::regex tag {R"([ _]*[(\[](disc|disk|cd)[ _]*\d+([ _]*of[ _]*\d+)?[)\]])", // discs.py's
                                     std::regex::icase | std::regex::optimize};
        return tag;
    }

    std::string fileOf(FileData* game)
    {
        return Utils::FileSystem::getStem(game->getSourceFileData()->getPath());
    }

    bool isPlaylist(FileData* game)
    {
        return Utils::String::toLower(Utils::FileSystem::getExtension(game->getSourceFileData()->getPath())) == ".m3u";
    }
} // namespace

namespace Discs
{
    bool isDisc(FileData* game)
    {
        const std::string file {fileOf(game)};
        // most games have no such tag: the slow look is only for the ones that may
        return file.find_first_of("([") != std::string::npos &&
               Utils::String::toLower(file).find_first_of("d") != std::string::npos && std::regex_search(file, disc());
    }

    std::string whole(FileData* game)
    {
        const std::string file {fileOf(game)};
        return isDisc(game) ? std::regex_replace(file, disc(), "") : file;
    }
} // namespace Discs

bool GuiDiscs::before(FileData* game)
{
    if (!active() || Settings::getInstance()->getString("TeknoArcadeCommand").empty() ||
        (!isPlaylist(game) && !Discs::isDisc(game)))
        return false;
    Window::getInstance()->pushGui(new GuiDiscs(game));
    return true;
}

GuiDiscs::GuiDiscs(FileData* game)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mGame {game}
    , mStopped {-1}
    , mCursor {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mAsked = GuiTeknoArcade::askLater("romdiscs/" + game->getSourceFileData()->getPath());
    mBackdrop = coverImage(game, mSize.x, mSize.y, 0.0f);
    if (!game->getCoverPath().empty()) {
        mCover = std::make_shared<ImageComponent>();
        mCover->setLinearInterpolation(true);
        mCover->setMipmapping(true);
        mCover->setMaxSize({mSize.x, mSize.y});
        mCover->setImage(game->getCoverPath());
    }
}

void GuiDiscs::start()
{
    FileData* game {mGame};
    if (!mDiscs.empty() && mDiscs[mCursor].path != game->getSourceFileData()->getPath())
        for (FileData* other : game->getSourceFileData()->getSystem()->getRootFolder()->getFilesRecursive(GAME))
            if (other->getPath() == mDiscs[mCursor].path)
                game = other;
    delete this;
    if (!GuiHowToPlay::before(game))
        ViewController::getInstance()->triggerGameLaunch(game, true);
}

void GuiDiscs::accept()
{
    if (mAsked != nullptr || mSetting != nullptr)
        return;
    // a playlist starts where it was stopped, unless told otherwise; the others start the disc's own file
    if (mCursor != mStopped && isPlaylist(mGame))
        mSetting = GuiTeknoArcade::askLater("romdiscs/" + mGame->getSourceFileData()->getPath(),
                                            "\"do\":\"start\",\"value\":" + std::to_string(mCursor));
    else
        start();
}

void GuiDiscs::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mAsked != nullptr && mAsked->done) {
        const auto got = mAsked;
        mAsked = nullptr;
        const auto& reply = got->reply;
        if (got->ok && reply.HasMember("discs") && reply["discs"].IsArray())
            for (auto& entry : reply["discs"].GetArray())
                mDiscs.push_back({Titles::text(entry, "name"), Titles::text(entry, "path")});
        if (mDiscs.size() < 2) { // nothing to choose, or no answer: the game just starts
            mDiscs.clear();
            start();
            return;
        }
        if (reply.HasMember("at") && reply["at"].IsInt())
            mStopped = mCursor = std::clamp(reply["at"].GetInt(), 0, static_cast<int>(mDiscs.size()) - 1);
        updateHelpPrompts();
    }
    if (mSetting != nullptr && mSetting->done)
        start();
}

bool GuiDiscs::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
        return true;
    }
    if (config->isMappedTo("a", input)) {
        sound(SELECTSOUND);
        accept();
        return true;
    }
    int dx, dy;
    if (direction(config, input, dx, dy) && dy != 0 && !mDiscs.empty() && mSetting == nullptr) {
        sound(SCROLLSOUND);
        mCursor = std::clamp(mCursor + dy, 0, static_cast<int>(mDiscs.size()) - 1);
    }
    return true;
}

void GuiDiscs::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    renderPageCover(trans, mBackdrop, mCover);
    const std::string name {title(mGame)};
    const bool wide {Font::get(48 * s, FONT_BLACK)->sizeText(name).x > 660 * s};
    TextComponent heading {name, Font::get((wide ? 32 : 48) * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_BOTTOM,
                           glm::ivec2 {0, 0}, glm::vec3 {56 * s, 44 * s, 0.0f}, glm::vec2 {660 * s, 90 * s}, 0x00000000, 1.15f};
    heading.render(trans);
    Titles::Title about; // the line of facts Discover's games have
    about.logo = mGame->getSourceFileData()->getSystem()->getName();
    about.label = systemLabel(mGame->getSourceFileData()->getSystem());
    about.year = mGame->metadata.get("releasedate").substr(0, 4);
    about.rating = rating(mGame);
    Titles::facts(trans, about, 56 * s, 160 * s, 620 * s);

    const int count {static_cast<int>(mDiscs.size())}, shown {std::clamp(count, 2, SHOWN)};
    const int first {std::clamp(mCursor - SHOWN / 2, 0, std::max(0, count - shown))};
    const float x {56 * s}, y {198 * s}, w {560 * s}, step {58 * s}, h {(144 * s) + shown * step};
    card(trans, x, y, w, h);
    text(trans, _("Start With"), 22 * s, FONT_BOLD, 0xFFFFFFFF, x + 24 * s, y + 17 * s);
    if (count > 0)
        text(trans, std::to_string(count) + " " + _("Discs, One Game"), 16 * s, FONT_REG, DIM, x + w - 24 * s, y + 22 * s, 1.0f);
    else
        text(trans, _("One Moment..."), 17 * s, FONT_REG, DIM, x + 24 * s, y + 70 * s);
    for (int i {first}; i < std::min(count, first + shown); ++i) {
        const float left {x + 18 * s}, top {y + 60 * s + (i - first) * step}, across {w - 36 * s}, high {52 * s};
        const bool on {i == mCursor};
        if (on) {
            ring(trans, left, top, across, high, s);
            roundRect(trans, left, top, across, high, GRAD_A, GRAD_B, true, 16 * s);
        }
        const unsigned int color {on ? 0xFFFFFFC0u : 0xFFFFFF90u};
        roundRect(trans, left + 20 * s, top + 10 * s, 32 * s, 32 * s, color, color, false, 16 * s);
        const unsigned int hole {on ? 0x3F66C8FFu : 0x2B2933FFu};
        roundRect(trans, left + 29 * s, top + 19 * s, 14 * s, 14 * s, hole, hole, false, 7 * s);
        text(trans, mDiscs[i].name, 18 * s, FONT_BOLD, 0xFFFFFFFF, left + 68 * s, top + 13 * s);
        if (i == mStopped)
            text(trans, _("You Stopped Here"), 16 * s, FONT_REG, on ? 0xFFFFFFD8 : DIM, left + across - 20 * s, top + 15 * s, 1.0f);
        mWindow->addHit(
            trans, left, top, across, high,
            [this, i] {
                sound(SELECTSOUND);
                mCursor = i;
                accept();
            },
            [this, i] { mCursor = i; });
    }
    block(trans,
          isPlaylist(mGame) ? _("When the game asks for the next disc: hold Coin and press Up, then Right, then Up again. On a "
                                "keyboard: Home, End, Home.") :
                              _("When the game asks for the next disc, use the emulator's own menu."),
          15.5f * s, DIM, x + 24 * s, y + h - 68 * s, w - 48 * s, 60 * s);

    const float top {y + h + 20 * s}, across {236 * s}, high {66 * s};
    roundRect(trans, x, top, across, high, GRAD_A, GRAD_B, true, high / 2);
    icon(trans, mSetting != nullptr ? "timer" : "play", x + 28 * s, top + 18 * s, 30 * s, 0xFFFFFFFF);
    text(trans, _("Play"), 22 * s, FONT_BOLD, 0xFFFFFFFF, x + 70 * s, top + 8 * s);
    text(trans, count > 0 ? mDiscs[mCursor].name : _("One Moment..."), 14 * s, FONT_REG, 0xFFFFFFFF, x + 70 * s, top + 37 * s);
    mWindow->addHit(trans, x, top, across, high, [this] {
        sound(SELECTSOUND);
        accept();
    });
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiDiscs::getHelpPrompts()
{
    return {HelpPrompt("a", _("play this disc")), HelpPrompt("b", _("back"))};
}
