//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiPicturePicker.cpp
//

#include "guis/GuiPicturePicker.h"

#include "FileData.h"
#include "Window.h"
#include "components/TextComponent.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiTeknoArcade.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/FileSystemUtil.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const int COLUMNS {8}, ROWS {4};
    const float LEFT {40}, TOP {184}, STEP_X {110}, STEP_Y {112}, TILE {98}; // in 1280x720 units

    std::vector<std::string> tabNames()
    {
        return {_("Characters"), _("Symbols"), _("Your Games"), _("My Pictures")};
    }

    // filling the square, with these corners
    std::shared_ptr<ImageComponent> squareImage(const std::string& path, float size, float radius)
    {
        auto image = std::make_shared<ImageComponent>();
        image->setLinearInterpolation(true);
        image->setMipmapping(true);
        image->setCroppedSize({size, size});
        image->setCornerRadius(radius);
        image->setImage(path);
        return image;
    }

    std::string pathOf(const std::string& picture, const std::string& file)
    {
        return picture == Players::OWN ? file : Players::characterImage(picture);
    }
} // namespace

void playerPicture(const glm::mat4& trans, const Players::Player& player, unsigned int color, float x,
                   float y, float size)
{
    roundRect(trans, x, y, size, size, color, color, false, size / 2);
    const std::string path {pathOf(player.picture, player.file)};
    if (!path.empty()) {
        static std::map<std::string, std::shared_ptr<ImageComponent>> images;
        auto [it, fresh] = images.try_emplace(path + "|" + std::to_string(static_cast<int>(size)));
        // an image that was deleted since: the guest's
        if (fresh && (path[0] == ':' || Utils::FileSystem::exists(path)))
            it->second = squareImage(path, size, size / 2);
        if (it->second) {
            it->second->setPosition(x, y);
            it->second->render(trans);
            return;
        }
    }
    icon(trans, "avatar_" + (path.empty() ? player.picture : "guest"), x + size * 0.21f,
         y + size * 0.21f, size * 0.58f, 0xFFFFFFFF);
}

GuiPicturePicker::GuiPicturePicker(const Players::Player& player)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mPlayer {player}
    , mFolder {Utils::FileSystem::getAppDataDirectory() + "/My Pictures"}
    , mTab {CHARACTERS}
    , mOnTabs {false}
    , mCursor {0}
    , mFirst {0}
    , mDx {0}
    , mDy {0}
    , mHeldTime {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mLogo = brandLogo(mScale, mSize.x);
    showTab(player.picture == Players::OWN ?
                (Utils::String::startsWith(player.file, mFolder + "/") ? IMAGES : GAMES) :
            Players::characterImage(player.picture).empty() ? SYMBOLS :
                                                              CHARACTERS);
}

void GuiPicturePicker::showTab(int tab)
{
    mTab = tab;
    mChoices.clear();
    mImages.clear();
    mCursor = mFirst = 0;
    if (tab == CHARACTERS || tab == SYMBOLS) {
        for (const std::string& picture : Players::pictures(tab == CHARACTERS))
            mChoices.push_back({picture, "", Utils::String::toCapitalized(picture),
                                tab == CHARACTERS ? Players::characterGame(picture) : ""});
    }
    else if (tab == GAMES) {
        for (FileData* game : allGames()) {
            std::string file {game->getSourceFileData()->getCoverPath()};
            if (file.empty())
                file = game->getSourceFileData()->getScreenshotPath();
            if (!file.empty())
                mChoices.push_back({Players::OWN, file, title(game),
                                    systemLabel(game->getSourceFileData()->getSystem())});
        }
    }
    else {
        Utils::FileSystem::createDirectory(mFolder);
        for (const std::string& file : Utils::FileSystem::getDirContent(mFolder)) {
            const std::string ending {
                Utils::String::toLower(Utils::FileSystem::getExtension(file))};
            for (const char* kind : {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"})
                if (ending == kind)
                    mChoices.push_back(
                        {Players::OWN, file, Utils::FileSystem::getStem(file), ""});
        }
        std::sort(mChoices.begin(), mChoices.end(), [](const Choice& a, const Choice& b) {
            return Utils::String::toLower(a.name) < Utils::String::toLower(b.name);
        });
    }
    for (int i {0}; i < static_cast<int>(mChoices.size()); ++i)
        if (mChoices[i].picture == mPlayer.picture && mChoices[i].file == mPlayer.file)
            mCursor = i;
    mOnTabs = mOnTabs || mChoices.empty();
    move(0, 0);
}

void GuiPicturePicker::move(int dx, int dy)
{
    const int count {static_cast<int>(mChoices.size())};
    const int tabs {static_cast<int>(tabNames().size())};
    if (mOnTabs) {
        if (dx != 0) {
            sound(SCROLLSOUND);
            showTab((mTab + dx + tabs) % tabs);
            return;
        }
        if (dy > 0 && count > 0) {
            sound(SCROLLSOUND);
            mOnTabs = false;
        }
    }
    else {
        const int before {mCursor};
        if (dy < 0 && mCursor < COLUMNS)
            mOnTabs = true;
        else if (dy > 0 && mCursor / COLUMNS < (count - 1) / COLUMNS)
            mCursor = std::min(mCursor + COLUMNS, count - 1);
        else if (dy < 0)
            mCursor -= COLUMNS;
        mCursor = std::clamp(mCursor + dx, 0, std::max(0, count - 1));
        if (mCursor != before || mOnTabs)
            sound(SCROLLSOUND);
    }
    const int row {mCursor / COLUMNS};
    mFirst = std::clamp(mFirst / COLUMNS, std::max(0, row - ROWS + 1), row) * COLUMNS;
    for (auto it = mImages.begin(); it != mImages.end();)
        it = it->first < mFirst || it->first >= mFirst + COLUMNS * ROWS ? mImages.erase(it) :
                                                                         std::next(it);
    updateHelpPrompts();
}

void GuiPicturePicker::accept()
{
    if (mOnTabs || mChoices.empty()) {
        move(0, 1);
        return;
    }
    sound(SELECTSOUND);
    Players::setPicture(mPlayer.id, mChoices[mCursor].picture, mChoices[mCursor].file);
    delete this;
    GuiTeknoArcade::refresh();
}

bool GuiPicturePicker::input(InputConfig* config, Input input)
{
    int dx, dy;
    if (direction(config, input, dx, dy)) {
        mDx = input.value != 0 ? dx : 0;
        mDy = input.value != 0 && dx == 0 ? dy : 0;
        mHeldTime = -400;
        if (input.value != 0)
            move(mDx, mDy);
        return true;
    }
    if (input.value == 0)
        return true;
    const bool previous {config->isMappedLike("leftshoulder", input)};
    if (previous || config->isMappedLike("rightshoulder", input)) {
        const int tabs {static_cast<int>(tabNames().size())};
        sound(SCROLLSOUND);
        mOnTabs = false;
        showTab((mTab + (previous ? tabs - 1 : 1)) % tabs);
    }
    else if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
    }
    else if (config->isMappedTo("a", input))
        accept();
    return true;
}

void GuiPicturePicker::update(int deltaTime)
{
    // held on the tabs: only step by step
    if (!mOnTabs && (mDx != 0 || mDy != 0)) {
        mHeldTime += deltaTime;
        while (mHeldTime >= 110 && !mOnTabs) {
            mHeldTime -= 110;
            move(mDx, mDy);
        }
    }
    GuiComponent::update(deltaTime);
}

void GuiPicturePicker::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    mLogo->render(trans);
    header(trans, _("Players") + "  \xE2\x80\xBA  " + mPlayer.name, _("Choose A Picture"));
    renderChips(trans, tabNames(), mTab, mOnTabs, LEFT * s, 900 * s, 124 * s, [this](int tab) {
        sound(SCROLLSOUND);
        mOnTabs = false;
        showTab(tab);
    });

    const int count {static_cast<int>(mChoices.size())};
    for (int i {mFirst}; i < std::min(count, mFirst + COLUMNS * ROWS); ++i) {
        const Choice& choice {mChoices[i]};
        const float x {(LEFT + (i - mFirst) % COLUMNS * STEP_X) * s};
        const float y {(TOP + (i - mFirst) / COLUMNS * STEP_Y) * s}, size {TILE * s};
        const bool on {i == mCursor && !mOnTabs};
        if (on)
            roundRect(trans, x - 5 * s, y - 5 * s, size + 10 * s, size + 10 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                      false, 21 * s);
        roundRect(trans, x, y, size, size, on ? GRAD_A : 0x2C2845FF, on ? GRAD_B : 0x2C2845FF, true,
                  16 * s);
        const std::string path {pathOf(choice.picture, choice.file)};
        if (path.empty())
            icon(trans, "avatar_" + choice.picture, x + 23 * s, y + 23 * s, 52 * s, 0xFFFFFFFF);
        else {
            auto& image = mImages[i];
            if (!image)
                image = squareImage(path, size, 16 * s);
            image->setPosition(x, y);
            image->render(trans);
        }
        mWindow->addHit(
            trans, x, y, size, size,
            [this, i] {
                mOnTabs = false;
                mCursor = i;
                accept();
            },
            [this, i] {
                mOnTabs = false;
                mCursor = i;
                updateHelpPrompts();
            });
    }
    const std::string folder {Utils::FileSystem::getPreferredPath(mFolder)};
    if (count == 0) {
        text(trans, mTab == GAMES ? _("None of your games has artwork yet.") : _("No pictures yet."),
             24 * s, FONT_BOLD, 0xFFFFFFFF, LEFT * s, 210 * s);
        text(trans,
             mTab == GAMES ? _("Settings > Games downloads covers for them.") :
                             _("Put images (PNG, JPG, WEBP, GIF or SVG) in this folder, then come back:"),
             18 * s, FONT_REG, SOFT, LEFT * s, 252 * s);
        if (mTab == IMAGES)
            text(trans, fitText(Font::get(18 * s, FONT_BOLD), folder, mSize.x - 380 * s), 18 * s,
                 FONT_BOLD, 0xFFFFFFFF, LEFT * s, 284 * s);
    }
    else if (mTab == IMAGES)
        text(trans, fitText(Font::get(15 * s, FONT_REG), _("Folder: ") + folder, 870 * s), 15 * s,
             FONT_REG, DIM, LEFT * s, 636 * s);

    // how it will look
    Players::Player shown {mPlayer};
    std::string name {mPlayer.name}, from {_("The picture now")};
    if (count > 0) {
        shown.picture = mChoices[mCursor].picture;
        shown.file = mChoices[mCursor].file;
        name = mChoices[mCursor].name;
        from = mChoices[mCursor].from;
    }
    playerPicture(trans, shown, Players::color(mPlayer), 972 * s, 196 * s, 236 * s);
    text(trans, fitText(Font::get(26 * s, FONT_BOLD), name, 330 * s), 26 * s, FONT_BOLD, 0xFFFFFFFF,
         1090 * s, 452 * s, 0.5f);
    text(trans, fitText(Font::get(17 * s, FONT_REG), from, 330 * s), 17 * s, FONT_REG, SOFT, 1090 * s,
         494 * s, 0.5f);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiPicturePicker::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (!mChoices.empty() && !mOnTabs)
        prompts.push_back(HelpPrompt("a", _("choose")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
