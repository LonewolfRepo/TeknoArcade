//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAchievements.cpp
//

#include "guis/GuiAchievements.h"

#include "Window.h"
#include "guis/GuiGamePages.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const int SHOWN {6};

    int number(const rapidjson::Value& from, const char* field)
    {
        return from.HasMember(field) && from[field].IsInt() ? from[field].GetInt() : 0;
    }
} // namespace

GuiAchievements::GuiAchievements(FileData* game, const std::shared_ptr<GuiTeknoArcade::Asked>& answer)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mName {title(game)}
    , mUser {Titles::text(answer->reply, "user")}
    , mWon {number(answer->reply, "won")}
    , mPoints {number(answer->reply, "points")}
    , mOf {number(answer->reply, "of")}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    const auto& reply = answer->reply;
    if (reply.HasMember("items") && reply["items"].IsArray())
        for (const auto& item : reply["items"].GetArray())
            mItems.push_back({Titles::text(item, "name"), Titles::text(item, "about"), Titles::text(item, "won"),
                              number(item, "points"), Titles::picture(item, "picture")});
    if (!game->getCoverPath().empty()) {
        mCover = std::make_shared<ImageComponent>();
        mCover->setLinearInterpolation(true);
        mCover->setMipmapping(true);
        mCover->setMaxSize({220 * mScale, 214 * mScale});
        mCover->setCornerRadius(10 * mScale);
        mCover->setImage(game->getCoverPath());
    }
    show(0);
}

void GuiAchievements::show(int which)
{
    mWhich = which;
    mCursor = mFirst = 0;
    mShown.clear();
    for (const Item& item : mItems)
        if (which == 0 || (which == 1) == !item.won.empty())
            mShown.push_back(&item);
}

bool GuiAchievements::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
        return true;
    }
    int dx, dy;
    if (config->isMappedTo("x", input)) {
        sound(SCROLLSOUND);
        show((mWhich + 1) % 3);
    }
    else if (direction(config, input, dx, dy)) {
        sound(SCROLLSOUND);
        if (dx != 0)
            show((mWhich + 3 + dx) % 3);
        else if (!mShown.empty()) {
            mCursor = std::clamp(mCursor + dy, 0, static_cast<int>(mShown.size()) - 1);
            mFirst = std::clamp(mFirst, std::max(0, mCursor - SHOWN + 1), mCursor);
        }
    }
    return true;
}

void GuiAchievements::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    const int total {static_cast<int>(mItems.size())};
    background(trans, mSize);
    header(trans, mName, _("Achievements"));

    // All, Won, Not Yet
    const std::string names[] {_("All"), _("Won"), _("Not Yet")};
    const auto font = Font::get(17 * s, FONT_BOLD);
    float w {8 * s};
    for (const std::string& name : names)
        w += font->sizeText(name).x + 34 * s;
    float x {1232 * s - w};
    roundRect(trans, x, 36 * s, w, 38 * s, 0xFFFFFF1C, 0xFFFFFF1C, false, 19 * s);
    x += 4 * s;
    for (int i {0}; i < 3; ++i) {
        const float part {font->sizeText(names[i]).x + 34 * s};
        if (mWhich == i)
            roundRect(trans, x, 40 * s, part, 30 * s, 0x6E6890FF, 0x6E6890FF, false, 15 * s);
        text(trans, names[i], 17 * s, mWhich == i ? FONT_BOLD : FONT_REG, 0xFFFFFFFF, x + part / 2,
             55 * s - font->getHeight(1.5f) / 2, 0.5f);
        mWindow->addHit(trans, x, 36 * s, part, 38 * s, [this, i] { show(i); });
        x += part;
    }

    // the game, and how many there are
    const float left {48 * s}, top {116 * s}, cardW {300 * s}, high {544 * s}, middle {left + cardW / 2};
    card(trans, left, top, cardW, high);
    if (mCover) {
        mCover->setPosition(middle - mCover->getSize().x / 2, top + 24 * s + (214 * s - mCover->getSize().y) / 2);
        mCover->render(trans);
    }
    const std::string won {std::to_string(mWon)}, of {_("Of") + " " + std::to_string(total)};
    const float wonW {Font::get(44 * s, FONT_BLACK)->sizeText(won).x}, ofW {Font::get(24 * s, FONT_BOLD)->sizeText(of).x};
    const float at {middle - (wonW + ofW + 12 * s) / 2};
    text(trans, won, 44 * s, FONT_BLACK, 0xFFFFFFFF, at, top + 244 * s);
    text(trans, of, 24 * s, FONT_BOLD, DIM, at + wonW + 12 * s, top + 265 * s);
    const float bar {cardW - 48 * s}, barY {top + 312 * s};
    roundRect(trans, left + 24 * s, barY, bar, 10 * s, 0xFFFFFF38, 0xFFFFFF38, false, 5 * s);
    if (mWon > 0 && total > 0)
        roundRect(trans, left + 24 * s, barY, std::max(10 * s, bar * mWon / total), 10 * s, 0xFFC05CFF, 0xFFC05CFF, false, 5 * s);
    float y {barY + 30 * s};
    for (const auto& [name, value] : std::vector<std::pair<std::string, std::string>> {
             {_("Points"), std::to_string(mPoints) + " " + _("Of") + " " + std::to_string(mOf)}, {_("Account"), mUser}}) {
        text(trans, name, 18 * s, FONT_REG, DIM, left + 24 * s, y);
        text(trans, cutText(Font::get(18 * s, FONT_BOLD), value, 160 * s), 18 * s, FONT_BOLD, 0xFFFFFFFF, left + cardW - 24 * s, y, 1.0f);
        y += 36 * s;
    }
    block(trans, _("From RetroAchievements.org. RetroArch shows a message when you win one."), 15 * s, DIM, left + 24 * s,
          y + 10 * s, bar, 90 * s);

    const float list {368 * s}, listW {864 * s};
    card(trans, list, top, listW, high);
    text(trans, _("Won") + " " + won + ", " + _("Not Yet") + " " + std::to_string(total - mWon), 15 * s, FONT_REG, DIM,
         list + 26 * s, top + 15 * s);
    if (mShown.empty())
        text(trans, mWhich == 1 ? _("None Won Yet") : _("You Won Them All"), 22 * s, FONT_BOLD, 0xFFFFFFFF,
             list + listW / 2, top + high / 2 - 20 * s, 0.5f);
    const float rowH {82 * s};
    for (int i {mFirst}; i < std::min(mFirst + SHOWN, static_cast<int>(mShown.size())); ++i) {
        const Item& item {*mShown[i]};
        const bool on {i == mCursor};
        const float rowY {top + 46 * s + (i - mFirst) * rowH}, inner {list + 26 * s}, end {list + listW - 26 * s};
        if (on)
            roundRect(trans, list + 6 * s, rowY, listW - 12 * s, rowH, 0xFFFFFFFF, 0xFFFFFFFF, false, 16 * s);
        else {
            Renderer::getInstance()->setMatrix(trans);
            Renderer::getInstance()->drawRect(list + 6 * s, rowY, listW - 12 * s, std::max(1.0f, s), 0xFFFFFF1C, 0xFFFFFF1C);
        }
        const float size {50 * s}, badgeY {rowY + (rowH - size) / 2};
        if (auto picture = mPictures.get(item.picture, size, size, 10 * s)) {
            picture->setPosition(inner, badgeY);
            picture->render(trans);
        }
        else {
            const unsigned int color {item.won.empty() ? 0x4A4568FFu : 0xB87A20FFu};
            roundRect(trans, inner, badgeY, size, size, color, color, false, 10 * s);
            icon(trans, "star", inner + 11 * s, badgeY + 11 * s, 28 * s, 0xFFFFFFFF);
        }
        const std::string points {std::to_string(item.points) + " " + (item.points == 1 ? _("Point") : _("Points"))};
        const auto bold = Font::get(18 * s, FONT_BOLD), thin = Font::get(15 * s, FONT_REG);
        const float middleY {rowY + (rowH - bold->getHeight(1.5f)) / 2};
        float free {end - text(trans, points, 18 * s, FONT_BOLD, on ? 0x1C1A26FF : 0xFFFFFFFF, end, middleY, 1.0f) - 26 * s};
        if (!item.won.empty())
            free -= text(trans, item.won, 16 * s, FONT_BOLD, on ? 0x1E7A4CFF : 0x7BE0A0FF, free,
                         rowY + (rowH - Font::get(16 * s, FONT_BOLD)->getHeight(1.5f)) / 2, 1.0f) + 20 * s;
        const float words {inner + size + 16 * s};
        text(trans, cutText(bold, item.name, free - words), 18 * s, FONT_BOLD, on ? 0x1C1A26FF : 0xFFFFFFFF, words, rowY + 15 * s);
        text(trans, cutText(thin, item.about, free - words), 15 * s, FONT_REG, on ? 0x4A4560FF : DIM, words, rowY + 42 * s);
        mWindow->addHit(trans, list + 6 * s, rowY, listW - 12 * s, rowH, [this, i] { mCursor = i; }, [this, i] { mCursor = i; });
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiAchievements::getHelpPrompts()
{
    return {HelpPrompt("x", _("filter")), HelpPrompt("b", _("back"))};
}
