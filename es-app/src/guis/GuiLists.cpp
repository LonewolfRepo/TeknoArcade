//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiLists.cpp
//
//  My Lists, and the Library's Sort And Filter (see GuiLists.h).
//

#include "guis/GuiLists.h"

#include "CollectionSystemsManager.h"
#include "Lists.h"
#include "Window.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiMsgBox.h"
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
    const int LISTS_SHOWN {6}; // the others scroll

    std::string gameCount(int count)
    {
        return std::to_string(count) + " " + (count == 1 ? _("Game") : _("Games"));
    }

    void askName(const std::string& title, const std::string& value, const std::function<void(const std::string&)>& done)
    {
        Window::getInstance()->pushGui(new GuiTextEditKeyboardPopup(0.0f, title, value, done, false, _("SAVE"),
                                                                    _("SAVE CHANGES?")));
    }
} // namespace

// ---- My Lists -----------------------------------------------------------------------------

GuiMyLists::GuiMyLists(FileData* game, GuiComponent* under)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mGame {game}
    , mUnder {under}
    , mRow {0}
    , mFirst {0}
    , mFavorites {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    count();
}

void GuiMyLists::count()
{
    mFavorites = 0;
    mCounts.clear();
    for (FileData* game : allGames()) {
        mFavorites += game->getFavorite();
        for (const auto& list : Lists::all())
            mCounts[list.id] += Lists::has(list, game);
    }
}

int GuiMyLists::rows() const { return static_cast<int>(Lists::all().size()) + 3; }

void GuiMyLists::name()
{
    const bool fresh {mRow == rows() - 1};
    if (!fresh && mRow < 2)
        return;
    const std::string id {fresh ? "" : Lists::all()[mRow - 2].id};
    askName(fresh ? _("Name Of The New List") : _("Name Of This List"), fresh ? "" : Lists::find(id)->name,
            [this, fresh, id](const std::string& typed) {
                if (!fresh) {
                    Lists::rename(id, typed);
                    return;
                }
                const std::string made {Lists::add(typed)};
                if (made.empty())
                    return;
                Lists::put(made, {mGame}, true);
                mRow = rows() - 2; // on it
                count();
                updateHelpPrompts();
            });
}

void GuiMyLists::accept()
{
    if (mRow == 0)
        Lists::setStatus(mGame, (Lists::status(mGame) + 1) % (Lists::FINISHED + 1));
    else if (mRow == 1) {
        CollectionSystemsManager::getInstance()->toggleGameInCollection(mGame);
        ViewController::getInstance()->onFileChanged(mGame, true);
        count();
    }
    else if (mRow == rows() - 1)
        name();
    else {
        const Lists::List& list {Lists::all()[mRow - 2]};
        Lists::put(list.id, {mGame}, !Lists::has(list, mGame));
        count();
    }
}

bool GuiMyLists::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    int dx, dy;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        delete this;
        relist();
        return true;
    }
    if (config->isMappedTo("a", input)) {
        sound(SELECTSOUND);
        accept();
    }
    else if (config->isMappedTo("x", input)) {
        sound(SELECTSOUND);
        name();
    }
    else if (config->isMappedTo("y", input) && mRow >= 2 && mRow < rows() - 1) {
        const Lists::List& list {Lists::all()[mRow - 2]};
        mWindow->pushGui(new GuiMsgBox(
            Utils::String::format(_("Remove the list %s? Its games stay in the Library."), list.name.c_str()),
            _("REMOVE"),
            [this, id = list.id] {
                Lists::remove(id);
                mRow = std::min(mRow, rows() - 1);
                mFirst = 0;
                updateHelpPrompts();
            },
            _("CANCEL"), nullptr));
    }
    else if (direction(config, input, dx, dy)) {
        sound(SCROLLSOUND);
        if (dy != 0)
            mRow = std::clamp(mRow + dy, 0, rows() - 1);
        else if (mRow == 0)
            Lists::setStatus(mGame, std::clamp(Lists::status(mGame) + dx, 0, static_cast<int>(Lists::FINISHED)));
    }
    updateHelpPrompts();
    return true;
}

void GuiMyLists::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    mUnder->render(parentTrans);
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(0.0f, 0.0f, mSize.x, mSize.y, 0x0D0C12B0, 0x0D0C12B0);
    mWindow->addHit(trans, 0.0f, 0.0f, mSize.x, mSize.y, [this] { mWindow->press("b"); });

    const int lists {rows() - 2}; // Favorites too
    if (mRow > 0) { // they scroll together
        const int row {std::min(mRow, lists)};
        mFirst = std::clamp(mFirst, std::max(0, row - LISTS_SHOWN), row - 1);
    }
    const int shown {std::min(lists, LISTS_SHOWN)};
    const float w {580 * s}, h {(266 + 56 * shown) * s};
    const float x {(mSize.x - w) / 2}, y {(660 * s - h) / 2 + 8 * s}, left {x + 28 * s}, inside {w - 56 * s};
    roundRect(trans, x - s, y - s, w + 2 * s, h + 2 * s, 0x4A4560FF, 0x4A4560FF, false, 27 * s);
    roundRect(trans, x, y, w, h, 0x26223AFF, 0x26223AFF, false, 26 * s);
    mWindow->addHit(trans, x, y, w, h, nullptr); // not outside of it
    const auto big = Font::get(25 * s, FONT_BLACK);
    text(trans, cutText(big, title(mGame), inside), 25 * s, FONT_BLACK, 0xFFFFFFFF, left, y + 20 * s);
    text(trans, _("How Far Are You?"), 15 * s, FONT_REG, DIM, left, y + 60 * s);

    // the four of them in one bar
    const float barY {y + 92 * s}, barH {40 * s}, part {inside / 4};
    if (mRow == 0)
        roundRect(trans, left - 4 * s, barY - 4 * s, inside + 8 * s, barH + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false,
                  barH / 2 + 4 * s);
    roundRect(trans, left, barY, inside, barH, 0x3A3553FF, 0x3A3553FF, false, barH / 2);
    const auto font = Font::get(16 * s, FONT_BOLD);
    for (int i {0}; i <= Lists::FINISHED; ++i) {
        const float at {left + part * i};
        const bool on {Lists::status(mGame) == i};
        if (on) {
            const unsigned int color {i == 0 ? 0x6E6890FF : Lists::statusColor(i)};
            roundRect(trans, at + 3 * s, barY + 3 * s, part - 6 * s, barH - 6 * s, color, color, false, barH / 2 - 3 * s);
        }
        text(trans, Lists::statusName(i), 16 * s, on ? FONT_BOLD : FONT_REG, 0xFFFFFFFF, at + part / 2,
             barY + (barH - font->getHeight(1.5f)) / 2, 0.5f);
        mWindow->addHit(trans, at, barY, part, barH, [this, i] {
            mRow = 0;
            Lists::setStatus(mGame, i);
            updateHelpPrompts();
        });
    }

    text(trans, _("In These Lists"), 15 * s, FONT_REG, DIM, left, y + 145 * s);
    float rowY {y + 172 * s};
    auto row = [&](int i, const std::string& mark, const std::string& name, const std::string& value, int check) {
        const float rowH {52 * s};
        const bool on {mRow == i};
        if (on) {
            roundRect(trans, left - 4 * s, rowY - 4 * s, inside + 8 * s, rowH + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, 18 * s);
            roundRect(trans, left, rowY, inside, rowH, GRAD_A, GRAD_B, true, 14 * s);
        }
        icon(trans, mark, left + 20 * s, rowY + 15 * s, 22 * s, 0xFFFFFFFF);
        const auto face = Font::get(18 * s, on ? FONT_BOLD : FONT_REG);
        text(trans, cutText(face, name, inside - 220 * s), 18 * s, on ? FONT_BOLD : FONT_REG, 0xFFFFFFFF, left + 56 * s,
             rowY + (rowH - face->getHeight(1.5f)) / 2);
        if (check >= 0) {
            const float size {28 * s}, box {left + inside - 48 * s}, boxY {rowY + 12 * s};
            text(trans, value, 15 * s, FONT_REG, on ? 0xFFFFFFFF : DIM, box - 14 * s,
                 rowY + (rowH - Font::get(15 * s, FONT_REG)->getHeight(1.5f)) / 2, 1.0f);
            const unsigned int edge {check ? 0x2FA56CFFu : 0x8D88A8FFu};
            roundRect(trans, box, boxY, size, size, edge, edge, false, 8 * s);
            if (check)
                icon(trans, "check", box + 4 * s, boxY + 4 * s, 20 * s, 0xFFFFFFFF);
            else {
                const unsigned int back {on ? 0x5C62D6FFu : 0x26223AFFu};
                roundRect(trans, box + 2 * s, boxY + 2 * s, size - 4 * s, size - 4 * s, back, back, false, 6 * s);
            }
        }
        mWindow->addHit(trans, left, rowY, inside, rowH,
                        [this, i] {
                            mRow = i;
                            accept();
                        },
                        [this, i] {
                            if (mRow == i)
                                return;
                            mRow = i;
                            updateHelpPrompts();
                        });
        rowY += 56 * s;
    };
    for (int i {mFirst}; i < std::min(mFirst + LISTS_SHOWN, lists); ++i) {
        if (i == 0) {
            row(1, "heart", _("Favorites"), gameCount(mFavorites), mGame->getFavorite());
            continue;
        }
        const Lists::List& list {Lists::all()[i - 1]};
        row(i + 1, "label", list.name, gameCount(mCounts[list.id]), Lists::has(list, mGame));
    }
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(left, rowY + 4 * s, inside, std::max(1.0f, s), 0x4A4560FF, 0x4A4560FF);
    rowY += 14 * s;
    row(rows() - 1, "add", _("Make A New List"), "", -1);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiMyLists::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mRow == 0)
        prompts.push_back(HelpPrompt("left/right", _("choose")));
    else
        prompts.push_back(HelpPrompt("a", mRow == rows() - 1 ? _("ok") : _("add or remove")));
    if (mRow >= 2 && mRow < rows() - 1) {
        prompts.push_back(HelpPrompt("x", _("rename this list")));
        prompts.push_back(HelpPrompt("y", _("remove this list")));
    }
    prompts.push_back(HelpPrompt("b", _("done")));
    return prompts;
}

// ---- Sort And Filter ----------------------------------------------------------------------

GuiLibraryFilter::GuiLibraryFilter()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mRow {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    for (int field {0}; field < Lists::FIELDS; ++field) {
        auto choices = Lists::choices(field);
        if (field == Lists::STORE && choices.size() < 2)
            continue;
        mFields.push_back(field);
        mChoices.push_back(choices);
    }
}

size_t GuiLibraryFilter::place(int row) const
{
    const auto& choices = mChoices[row];
    for (size_t i {0}; i < choices.size(); ++i)
        if (choices[i].first == Lists::chosen(mFields[row]))
            return i;
    return 0;
}

void GuiLibraryFilter::refresh() { relist(); }

void GuiLibraryFilter::change(int dir)
{
    if (mRow >= static_cast<int>(mFields.size()))
        return;
    const auto& choices = mChoices[mRow];
    Lists::choose(mFields[mRow], choices[(place(mRow) + choices.size() + dir) % choices.size()].first);
    refresh();
}

void GuiLibraryFilter::close()
{
    sound(BACKSOUND);
    delete this;
}

void GuiLibraryFilter::accept()
{
    const int fields {static_cast<int>(mFields.size())};
    if (mRow < fields)
        change(1);
    else if (mRow == fields) {
        askName(_("Name Of The New List"), "", [this](const std::string& typed) {
            const std::string id {Lists::add(typed)};
            if (id.empty())
                return;
            Lists::put(id, listed(), true);
            Lists::clear(); // the list has them now
            Lists::show(id);
            delete this;
            for (SystemData* system : tabs())
                if (system->getName() == "all")
                    openTab(system);
            relist();
        });
    }
    else {
        Lists::clear();
        refresh();
    }
}

bool GuiLibraryFilter::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    int dx, dy;
    if (config->isMappedTo("b", input)) {
        close();
        return true;
    }
    if (config->isMappedTo("a", input)) {
        sound(SELECTSOUND);
        accept(); // may be gone now
        return true;
    }
    if (config->isMappedTo("x", input)) {
        sound(SELECTSOUND);
        Lists::clear();
        refresh();
    }
    else if (direction(config, input, dx, dy)) {
        sound(SCROLLSOUND);
        if (dy != 0)
            mRow = std::clamp(mRow + dy, 0, static_cast<int>(mFields.size()) + 1);
        else
            change(dx);
    }
    return true;
}

void GuiLibraryFilter::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    ViewController::getInstance()->render(parentTrans);
    mWindow->addHit(trans, 0.0f, 0.0f, mSize.x, mSize.y, [this] { mWindow->press("b"); });
    const float x {872 * s}, y {92 * s}, w {360 * s}, h {568 * s}, left {x + 32 * s}, right {x + w - 32 * s};
    roundRect(trans, x - 16 * s, y, w + 16 * s, h, 0x1C1A26FF, 0x12111AFF, false, 22 * s);
    card(trans, x - 16 * s, y, w + 16 * s, h);
    mWindow->addHit(trans, x - 16 * s, y, w + 16 * s, h, nullptr);
    text(trans, _("Sort And Filter"), 25 * s, FONT_BLACK, 0xFFFFFFFF, left - 8 * s, y + 18 * s);
    text(trans, gameCount(static_cast<int>(listed().size())), 16 * s, FONT_REG, DIM, right, y + 25 * s, 1.0f);

    const int fields {static_cast<int>(mFields.size())};
    float rowY {y + 66 * s};
    const auto font = Font::get(18 * s, FONT_REG);
    for (int i {0}; i < fields; ++i) {
        const float rowH {50 * s};
        const bool on {mRow == i};
        if (on)
            roundRect(trans, x - 4 * s, rowY, w - 8 * s, rowH, 0xFFFFFFFF, 0xFFFFFFFF, false, 14 * s);
        else {
            Renderer::getInstance()->setMatrix(trans);
            Renderer::getInstance()->drawRect(x - 4 * s, rowY - 1 * s, w - 8 * s, std::max(1.0f, s), 0xFFFFFF1C, 0xFFFFFF1C);
        }
        const float textY {rowY + (rowH - font->getHeight(1.5f)) / 2};
        const unsigned int ink {on ? 0x1C1A26FFu : 0xFFFFFFFFu};
        const float label {text(trans, Lists::fieldName(mFields[i]), 18 * s, FONT_REG, on ? 0x1C1A26FF : SOFT, left - 8 * s, textY)};
        const float end {on ? right - 58 * s : right};
        const auto bold = Font::get(18 * s, FONT_BOLD);
        text(trans, cutText(bold, mChoices[i][place(i)].second, end - left - label - 8 * s), 18 * s, FONT_BOLD, ink, end, textY, 1.0f);
        auto hover = [this, i] { mRow = i; };
        mWindow->addHit(trans, x - 4 * s, rowY, w - 8 * s, rowH, [this, i] {
            mRow = i;
            change(1);
        }, hover);
        if (on) {
            icon(trans, "chevron_left", right - 48 * s, rowY + 14 * s, 22 * s, ink);
            icon(trans, "chevron_right", right - 16 * s, rowY + 14 * s, 22 * s, ink);
            mWindow->addHit(trans, right - 56 * s, rowY, 34 * s, rowH, [this] { change(-1); }, hover);
        }
        rowY += rowH;
    }
    const float buttonY {y + h - 126 * s};
    for (int i {0}; i < 2; ++i) {
        const bool on {mRow == fields + i};
        const float at {buttonY + i * 56 * s};
        pill(trans, "", i == 0 ? _("Save As A List") : _("Clear Filters"), left - 8 * s, at, right - left + 8 * s, 46 * s,
             on ? GRAD_A : 0x4A4560FF, on ? GRAD_B : 0x4A4560FF, on);
        mWindow->addHit(trans, left - 8 * s, at, right - left + 8 * s, 46 * s,
                        [this, i, fields] {
                            mRow = fields + i;
                            accept();
                        },
                        [this, i, fields] { mRow = fields + i; });
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiLibraryFilter::getHelpPrompts()
{
    return {HelpPrompt("a", _("change")), HelpPrompt("x", _("clear")), HelpPrompt("b", _("back to games"))};
}
