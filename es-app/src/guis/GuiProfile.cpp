//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiProfile.cpp
//

#include "guis/GuiProfile.h"

#include "Settings.h"
#include "SystemData.h"
#include "Window.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiMore.h"
#include "guis/TeknoArcadeStyle.h"
#include "utils/LocalizationUtil.h"
#include "utils/TimeUtil.h"

#include <algorithm>
#include <map>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const int SHOWCASE {4};

    // "14 Hours", or minutes for less than one
    std::string hours(long long seconds)
    {
        const long long whole {seconds >= 3600 ? (seconds + 1800) / 3600 : (seconds + 59) / 60};
        const bool one {whole == 1};
        return std::to_string(whole) + " " +
               (seconds >= 3600 ? (one ? _("Hour") : _("Hours")) : (one ? _("Minute") : _("Minutes")));
    }
} // namespace

GuiProfile::GuiProfile(const std::string& player)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mId {player}
    , mVersion {-1}
    , mYear {0}
    , mCursor {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    read();
    if (!Settings::getInstance()->getString("TeknoArcadeCommand").empty())
        mAsked = GuiTeknoArcade::askLater("profile/" + mId);
}

void GuiProfile::read()
{
    mVersion = Players::version();
    const auto& all = Players::all();
    const auto it = std::find_if(all.cbegin(), all.cend(), [this](const Players::Player& p) { return p.id == mId; });
    if (it == all.cend())
        return; // removed in Edit Profile: update() closes this
    mPlayer = *it;

    std::map<std::string, FileData*> games;
    for (SystemData* system : SystemData::sSystemVector)
        if (!system->isCollection() && system->isGameSystem())
            for (FileData* game : system->getRootFolder()->getFilesRecursive(GAME))
                games[Players::gameKey(game)] = game;

    // what they played: a game that isn't in the library now still counts
    rapidjson::Document doc;
    long long total {0};
    int played {0};
    std::map<std::string, long long> systems;
    std::vector<std::pair<long long, FileData*>> most;
    Players::readFile(mId, doc);
    for (const auto& entry : doc.GetObject()) {
        const long long time {std::atoll(Titles::text(entry.value, "playtime").c_str())};
        const std::string key {entry.name.GetString()};
        if (time <= 0 && std::atoi(Titles::text(entry.value, "playcount").c_str()) <= 0)
            continue;
        ++played;
        total += time;
        systems[key.substr(0, key.find('/'))] += time;
        if (const auto game = games.find(key); game != games.cend() && time > 0)
            most.push_back({time, game->second});
    }
    std::sort(most.begin(), most.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    mShowcase.clear();
    for (size_t i {0}; i < std::min<size_t>(SHOWCASE, most.size()); ++i)
        mShowcase.push_back({most[i].second, hours(most[i].first), coverImage(most[i].second, 124 * mScale, 166 * mScale, 10 * mScale)});
    mBackdrop = most.empty() ? nullptr : coverImage(most.front().second, mSize.x, mSize.y, 0.0f);

    int finished {0};
    Players::readFile("lists-" + mId, doc);
    if (doc.HasMember("status") && doc["status"].IsObject())
        for (const auto& entry : doc["status"].GetObject())
            finished += entry.value.IsString() && std::string {entry.value.GetString()} == "finished";

    const std::string first {systems.empty() ? "" :
                                               std::max_element(systems.cbegin(), systems.cend(), [](const auto& a, const auto& b) {
                                                   return a.second < b.second;
                                               })->first};
    std::string label {"-"};
    for (SystemData* system : SystemData::sSystemVector)
        if (system->getName() == first)
            label = systemLabel(system);
    mFacts = {{hours(total), _("Played In All")},
              {std::to_string(played), _("Games Played")},
              {std::to_string(finished), _("Finished")},
              {"-", _("Achievements")},
              {label, _("Most Played System")}};

    mYear = std::atoi(Utils::Time::timeToString(Utils::Time::now(), "%Y").c_str());
    mMonths.assign(12, 0);
    Players::readFile("history-" + mId, doc);
    for (const auto& entry : doc.GetObject()) { // "2026-12": seconds
        const std::string month {entry.name.GetString()};
        const int number {month.size() == 7 ? std::atoi(month.substr(5).c_str()) : 0};
        if (std::atoi(month.c_str()) == mYear && number >= 1 && number <= 12 && entry.value.IsInt64())
            mMonths[number - 1] = entry.value.GetInt64();
    }
    mCursor = std::min(mCursor, static_cast<int>(mShowcase.size()));
}

void GuiProfile::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mVersion != Players::version()) {
        const auto& all = Players::all();
        if (std::none_of(all.cbegin(), all.cend(), [this](const Players::Player& p) { return p.id == mId; })) {
            delete this;
            return;
        }
        const auto won = mFacts[3];
        read();
        mFacts[3] = won;
    }
    if (mAsked != nullptr && mAsked->done) {
        if (mAsked->ok && mAsked->reply.HasMember("won") && mAsked->reply["won"].IsInt())
            mFacts[3].first = std::to_string(mAsked->reply["won"].GetInt());
        mAsked = nullptr;
    }
}

void GuiProfile::accept()
{
    sound(SELECTSOUND);
    if (mCursor == 0)
        GuiTeknoArcade::open("players/" + mId);
    else
        mWindow->pushGui(new GuiGameDetails(mShowcase[mCursor - 1].game));
}

bool GuiProfile::input(InputConfig* config, Input input)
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
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy))
        return true;
    sound(SCROLLSOUND);
    const int last {static_cast<int>(mShowcase.size())};
    if (dy < 0)
        mCursor = 0;
    else if (dy > 0 && mCursor == 0)
        mCursor = std::min(1, last);
    else if (mCursor > 0)
        mCursor = std::clamp(mCursor + dx, 1, last);
    updateHelpPrompts();
    return true;
}

void GuiProfile::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    auto renderer = Renderer::getInstance();
    if (mBackdrop) { // the game they played most, out of focus, into the page's color
        mBackdrop->setPosition(0.0f, 0.0f);
        blurred(trans, mBackdrop, 0x0D0C1266);
        renderer->setMatrix(trans);
        renderer->drawRect(0.0f, 0.0f, mSize.x, 300 * s, 0x0D0C1230, 0x0D0C12FF);
        renderer->drawRect(0.0f, 300 * s, mSize.x, mSize.y - 300 * s, 0x0D0C12FF, 0x0D0C12FF);
    }
    backArrow(trans);

    const float editW {150 * s}, editH {46 * s}, editX {1232 * s - editW}, editY {26 * s};
    if (mCursor == 0)
        roundRect(trans, editX - 4 * s, editY - 4 * s, editW + 8 * s, editH + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, editH / 2 + 4 * s);
    roundRect(trans, editX, editY, editW, editH, 0x3A3560FF, 0x3A3560FF, false, editH / 2);
    icon(trans, "edit", editX + 18 * s, editY + 14 * s, 18 * s, 0xFFFFFFFF);
    text(trans, _("Edit Profile"), 16 * s, FONT_BOLD, 0xFFFFFFFF, editX + 44 * s, editY + 12 * s);
    mWindow->addHit(
        trans, editX, editY, editW, editH,
        [this] {
            mCursor = 0;
            accept();
        },
        [this] {
            mCursor = 0;
            updateHelpPrompts();
        });

    roundRect(trans, 44 * s, 124 * s, 136 * s, 136 * s, 0x15121FFF, 0x15121FFF, false, 68 * s);
    avatar(trans, mPlayer, 48 * s, 128 * s, 128 * s);
    const bool line {!mPlayer.about.empty()};
    text(trans, cutText(Font::get(42 * s, FONT_BLACK), mPlayer.name, 900 * s), 42 * s, FONT_BLACK, 0xFFFFFFFF, 200 * s,
         (line ? 148 : 162) * s);
    if (line)
        text(trans, cutText(Font::get(18 * s, FONT_REG), mPlayer.about, 960 * s), 18 * s, FONT_REG, 0xFFFFFFFF, 200 * s, 206 * s);

    const float gap {14 * s}, tileW {(1184 * s - 4 * gap) / 5};
    for (size_t i {0}; i < mFacts.size(); ++i) {
        const float x {48 * s + i * (tileW + gap)};
        card(trans, x, 280 * s, tileW, 84 * s);
        text(trans, cutText(Font::get(27 * s, FONT_BOLD), mFacts[i].first, tileW - 32 * s), 27 * s, FONT_BOLD, 0xFFFFFFFF, x + 18 * s, 290 * s);
        text(trans, mFacts[i].second, 15 * s, FONT_REG, DIM, x + 18 * s, 330 * s);
    }

    // hours by month
    const float top {380 * s}, high {276 * s}, leftX {48 * s}, chartW {580 * s};
    card(trans, leftX, top, chartW, high);
    text(trans, _("Hours By Month"), 20 * s, FONT_BOLD, 0xFFFFFFFF, leftX + 22 * s, top + 16 * s);
    const auto busiest = std::max_element(mMonths.cbegin(), mMonths.cend());
    const long long peak {*busiest};
    const std::string names[] {_("January"), _("February"), _("March"),     _("April"),   _("May"),      _("June"),
                               _("July"),    _("August"),   _("September"), _("October"), _("November"), _("December")};
    text(trans, peak > 0 ? names[busiest - mMonths.cbegin()] + " " + _("Was Your Busiest") + ", " + hours(peak) : std::to_string(mYear), 15 * s,
         FONT_REG, DIM, leftX + chartW - 22 * s, top + 21 * s, 1.0f);
    const float base {top + 226 * s}, room {150 * s}, step {(chartW - 44 * s) / 12}, bar {26 * s};
    for (int i {0}; i < 12; ++i) {
        const float x {leftX + 22 * s + i * step + (step - bar) / 2};
        const float h {mMonths[i] > 0 ? std::max(8 * s, room * mMonths[i] / peak) : 4 * s};
        const unsigned int color {peak > 0 && i == busiest - mMonths.cbegin() ? 0xA45CE6FFu : mMonths[i] > 0 ? 0xFFFFFF48u : 0xFFFFFF20u};
        roundRect(trans, x, base - h, bar, h, color, color, false, std::min(h / 2, 6 * s));
        text(trans, names[i].substr(0, (names[i][0] & 0x80) ? 2 : 1), 14 * s, FONT_REG, DIM, x + bar / 2, base + 8 * s, 0.5f);
    }
    if (peak == 0)
        text(trans, _("Every game you play from now on counts here."), 16 * s, FONT_REG, DIM, leftX + chartW / 2, top + 126 * s, 0.5f);

    // the games they played most
    const float x {646 * s}, w {586 * s};
    card(trans, x, top, w, high);
    text(trans, _("Showcase"), 20 * s, FONT_BOLD, 0xFFFFFFFF, x + 22 * s, top + 16 * s);
    if (mShowcase.empty())
        text(trans, _("The games you play most show here."), 16 * s, FONT_REG, DIM, x + w / 2, top + 126 * s, 0.5f);
    for (int i {0}; i < static_cast<int>(mShowcase.size()); ++i) {
        const float coverW {124 * s}, coverH {166 * s}, left {x + 22 * s + i * 139 * s}, y {top + 56 * s};
        const Shown& shown {mShowcase[i]};
        if (mCursor == i + 1)
            ring(trans, left, y, coverW, coverH, s);
        if (shown.cover) {
            shown.cover->setPosition(left, y);
            shown.cover->render(trans);
        }
        else {
            const unsigned int color {tileColor(title(shown.game))};
            roundRect(trans, left, y, coverW, coverH, color, color, false, 10 * s);
            block(trans, title(shown.game), 15 * s, 0xFFFFFFFF, left + 10 * s, y + 12 * s, coverW - 20 * s, coverH - 24 * s);
        }
        text(trans, shown.hours, 15 * s, FONT_REG, DIM, left + coverW / 2, y + coverH + 12 * s, 0.5f);
        mWindow->addHit(
            trans, left, y, coverW, coverH,
            [this, i] {
                mCursor = i + 1;
                accept();
            },
            [this, i] {
                mCursor = i + 1;
                updateHelpPrompts();
            });
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiProfile::getHelpPrompts()
{
    return {HelpPrompt("a", mCursor == 0 ? _("edit profile") : _("details")), HelpPrompt("b", _("back"))};
}
