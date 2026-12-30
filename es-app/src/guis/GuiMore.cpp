//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiMore.cpp
//

#include "guis/GuiMore.h"

#include "CollectionSystemsManager.h"
#include "Window.h"
#include "components/TextComponent.h"
#include "guis/GuiGamePages.h"
#include "guis/TeknoArcadeStyle.h"
#include "resources/ResourceManager.h"
#include "utils/FileSystemUtil.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"
#include "views/ViewController.h"

#include <SDL2/SDL.h>

#include <algorithm>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const int SHOWN {7}, ACROSS {3}, LINES {2}; // covers in a row; pictures in a line, and lines
    const size_t AT_ONCE {24}; // pictures asked for together
    const float LEFT {56.0f}, COVER_W {142.0f}, COVER_H {200.0f}, STEP {171.0f}, ROW_STEP {250.0f};

    float unit() { return Renderer::getScreenHeight() / 720.0f; }

    // a small dark label on a picture; right: its right edge is at x
    void label(const glm::mat4& trans, const std::string& value, float x, float y, bool right, unsigned int back = 0x12111AE0,
               unsigned int ink = 0xFFFFFFFF, const std::string& mark = "")
    {
        const float s {unit()}, h {24 * s}, icons {mark.empty() ? 0.0f : 17 * s};
        const auto font = Font::get(14 * s, FONT_BOLD);
        const float w {font->sizeText(value).x + icons + 14 * s};
        const float left {right ? x - w : x};
        roundRect(trans, left, y, w, h, back, back, false, 7 * s);
        if (!mark.empty())
            icon(trans, mark, left + 6 * s, y + 5 * s, 14 * s, 0xFFC05CFF);
        text(trans, value, 14 * s, FONT_BOLD, ink, left + 7 * s + icons, y + (h - font->getHeight(1.5f)) / 2);
    }
} // namespace

namespace Titles
{
    // as titles.py's key(), which has the reasons
    std::string key(const std::string& name)
    {
        static const std::string PLAIN {"aaaaaa_ceeeeiiii_nooooo__uuuuy__aaaaaa_ceeeeiiii_nooooo__uuuuy_y"}; // U+00C0 on
        std::string flat;
        const std::string bare {Utils::String::removeParenthesis(name)};
        for (size_t i {0}; i < bare.size(); ++i) {
            const unsigned char c {static_cast<unsigned char>(bare[i])};
            if (c == 0xC3 && i + 1 < bare.size())
                flat += PLAIN[static_cast<unsigned char>(bare[++i]) & 0x3F];
            else if (c == '&')
                flat += " and ";
            else if (c < 0x80)
                flat += static_cast<char>(c >= 'A' && c <= 'Z' ? c + 32 : c);
        }
        flat = Utils::String::trim(flat);
        for (const std::string article : {"the", "an", "a"}) {
            if (flat.rfind(article + " ", 0) == 0) {
                flat = flat.substr(article.size() + 1);
                break;
            }
        }
        for (const std::string article : {", the", ", an", ", a"}) {
            const size_t at {flat.find(article)};
            if (at != std::string::npos && (at + article.size() == flat.size() || flat[at + article.size()] == ' ')) {
                flat.erase(at, article.size());
                break;
            }
        }
        std::string out;
        for (char c : flat)
            if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'))
                out += c;
        return out;
    }

    void Library::read(const rapidjson::Value& arcade)
    {
        mArcade.clear();
        mGames.clear();
        if (arcade.IsArray())
            for (auto& name : arcade.GetArray())
                if (name.IsString())
                    mArcade.insert(name.GetString());
        for (FileData* game : allGames()) {
            const std::string system {game->getSourceFileData()->getSystem()->getName()};
            mGames.insert({(mArcade.count(system) ? "arcade" : system) + "/" + key(GamePages::title(game)), game});
        }
    }

    FileData* Library::find(const std::string& system, const std::string& key) const
    {
        const auto it = mGames.find((mArcade.count(system) ? "arcade" : system) + "/" + key);
        return it == mGames.cend() ? nullptr : it->second;
    }

    std::shared_ptr<ImageComponent> Pictures::get(const Picture& picture, float w, float h, float radius, bool whole)
    {
        if (picture.file.empty())
            return nullptr;
        const std::string id {picture.file + "|" + std::to_string(static_cast<int>(w)) + "x" + std::to_string(static_cast<int>(h)) + (whole ? "w" : "")};
        const auto found = mImages.find(id);
        if (found != mImages.cend())
            return found->second;
        const auto state = mState.find(picture.file);
        if (state != mState.cend() && state->second != 1)
            return nullptr;
        if (!Utils::FileSystem::exists(picture.file)) {
            const bool again {state != mState.cend()};
            mState[picture.file] = again || picture.url.empty() ? 2 : 0;
            if (!again && !picture.url.empty())
                mWanted.push_back(picture);
            return nullptr;
        }
        auto image = std::make_shared<ImageComponent>();
        image->setLinearInterpolation(true);
        image->setMipmapping(true);
        if (whole)
            image->setMaxSize({w, h});
        else
            image->setCroppedSize({w, h});
        image->setCornerRadius(radius);
        image->setImage(picture.file);
        // shortcut: drops them all at once, which shows for a moment; drop the oldest if anyone sees it
        if (mImages.size() > 150)
            mImages.clear();
        mImages[id] = image;
        return image;
    }

    void Pictures::update()
    {
        if (mAsked != nullptr && mAsked->done) {
            for (const Picture& picture : mAsking)
                mState[picture.file] = 1;
            mAsked = nullptr;
        }
        if (mAsked != nullptr || mWanted.empty())
            return;
        // the ones asked for last are the ones on the screen
        const size_t from {mWanted.size() > AT_ONCE ? mWanted.size() - AT_ONCE : 0};
        mAsking.assign(mWanted.begin() + from, mWanted.end());
        mWanted.resize(from);
        std::string urls;
        for (const Picture& picture : mAsking)
            urls += (urls.empty() ? "" : ",") + GuiTeknoArcade::quote(picture.url);
        mAsked = GuiTeknoArcade::askLater("addons/pictures", "\"do\":\"fetch\",\"value\":[" + urls + "]");
    }

    std::string text(const rapidjson::Value& from, const char* field)
    {
        return from.IsObject() && from.HasMember(field) && from[field].IsString() ? from[field].GetString() : "";
    }

    Picture picture(const rapidjson::Value& from, const char* field)
    {
        if (!from.IsObject() || !from.HasMember(field))
            return {};
        return {text(from[field], "url"), text(from[field], "file")};
    }

    Title title(const rapidjson::Value& from, const Library& library)
    {
        Title t;
        t.system = text(from, "system");
        t.label = text(from, "label");
        t.logo = text(from, "logo");
        t.name = text(from, "name");
        t.key = text(from, "key");
        t.year = text(from, "year");
        t.players = text(from, "players");
        t.rating = text(from, "rating");
        t.maker = text(from, "maker");
        t.about = text(from, "about");
        if (from.IsObject() && from.HasMember("genres") && from["genres"].IsArray())
            for (auto& genre : from["genres"].GetArray())
                if (genre.IsString())
                    t.genres.push_back(genre.GetString());
        t.own = library.find(t.system, t.key);
        t.cover = picture(from, "cover");
        if (t.own != nullptr && !t.own->getCoverPath().empty())
            t.cover = {"", t.own->getCoverPath()};
        return t;
    }

    void open(const Title& title)
    {
        Window::getInstance()->pushGui(title.own != nullptr ? static_cast<GuiComponent*>(new GuiGameDetails(title.own)) :
                                                              new GuiMore(title));
    }

    void render(const glm::mat4& trans, Pictures& pictures, const Title& title, float x, float y, float w, float h,
                bool badges)
    {
        const float s {unit()};
        if (const auto cover = pictures.get(title.cover, w, h, 10 * s)) {
            cover->setPosition(x, y);
            cover->render(trans);
        }
        else {
            const unsigned int color {tileColor(title.name)};
            roundRect(trans, x, y, w, h, color, ((color >> 1) & 0x7F7F7F00) | 0xFF, false, 10 * s);
            GamePages::text(trans, title.label, 13 * s, FONT_REG, TEXT, x + 10 * s, y + 34 * s);
            TextComponent name {title.name, Font::get(16 * s, FONT_BOLD), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_BOTTOM,
                                glm::ivec2 {0, 0}, glm::vec3 {x + 10 * s, y + h * 0.35f, 0.0f},
                                glm::vec2 {w - 20 * s, h * 0.65f - 10 * s}};
            name.render(trans);
        }
        if (!badges)
            return;
        if (!title.rating.empty())
            label(trans, title.rating, x + 7 * s, y + 7 * s, false, 0x12111AE0, 0xFFFFFFFF, "star");
        if (title.own != nullptr) {
            roundRect(trans, x + w - 32 * s, y + h - 32 * s, 25 * s, 25 * s, 0x2FA56CFF, 0x2FA56CFF, false, 12.5f * s);
            icon(trans, "check", x + w - 28 * s, y + h - 28 * s, 17 * s, 0xFFFFFFFF);
        }
    }

    float chips(const glm::mat4& trans, const std::vector<std::string>& words, float x, float y, float w)
    {
        const float s {unit()}, right {x + w}, left {x}, top {y};
        const auto font = Font::get(15 * s, FONT_REG);
        for (const std::string& word : words) {
            const float width {font->sizeText(word).x + 26 * s};
            if (x > left && x + width > right) {
                x = left;
                y += 38 * s;
            }
            roundRect(trans, x, y, width, 30 * s, 0xFFFFFF24, 0xFFFFFF24, false, 15 * s);
            GamePages::text(trans, word, 15 * s, FONT_REG, TEXT, x + 13 * s, y + (30 * s - font->getHeight(1.5f)) / 2);
            x += width + 8 * s;
        }
        return y + 30 * s - top;
    }

    void facts(const glm::mat4& trans, const Title& title, float x, float middle, float width)
    {
        const float s {unit()}, gap {15 * s}, right {x + width};
        static std::map<std::string, std::shared_ptr<ImageComponent>> logos;
        const std::string path {":/graphics/teknoarcade/systems/" + title.logo + ".svg"};
        auto& logo = logos[title.logo + std::to_string(static_cast<int>(s * 100))];
        if (!logo && !ResourceManager::getInstance().getResourcePath(path, false).empty()) {
            logo = std::make_shared<ImageComponent>();
            logo->setLinearInterpolation(true);
            logo->setMaxSize({88 * s, 26 * s});
            logo->setImage(path);
        }
        const auto font = Font::get(17 * s, FONT_REG);
        const float top {middle - font->getHeight(1.5f) / 2};
        if (logo) {
            logo->setPosition(x, middle - logo->getSize().y / 2);
            logo->render(trans);
            x += logo->getSize().x + gap;
        }
        else
            x += GamePages::text(trans, title.label, 17 * s, FONT_BOLD, 0xFFFFFFFF, x, top) + gap;
        if (!title.year.empty())
            x += GamePages::text(trans, title.year, 17 * s, FONT_BOLD, 0xFFFFFFFF, x, top) + gap;
        if (!title.players.empty() && x + font->sizeText(title.players).x < right)
            x += GamePages::text(trans, title.players, 17 * s, FONT_REG, TEXT, x, top) + gap;
        if (!title.rating.empty() && x + 50 * s < right) {
            icon(trans, "star", x, middle - 9 * s, 17 * s, 0xFFC05CFF);
            GamePages::text(trans, title.rating, 17 * s, FONT_BOLD, 0xFFFFFFFF, x + 21 * s, top);
        }
    }
} // namespace Titles

// ---- The page -----------------------------------------------------------------------------

GuiMore::GuiMore(FileData* game)
    : mTabs {Tab::RELATED, Tab::TRAILERS, Tab::SHOTS}
{
    FileData* source {game->getSourceFileData()};
    mTitle.system = source->getSystem()->getName();
    mTitle.name = GamePages::title(game);
    mTitle.key = Titles::key(mTitle.name);
    mTitle.own = game;
    mTitle.cover = {"", game->getCoverPath()};
    for (const std::string& path : {game->getScreenshotPath(), game->getTitleScreenPath(), game->getFanArtPath()})
        if (!path.empty())
            mShots.push_back({"", path});
    if (!game->getVideoPath().empty())
        mVideos.push_back({_("Video"), _("From Your Library"), "", mShots.empty() ? mTitle.cover : mShots.front()});
    start();
}

GuiMore::GuiMore(const Titles::Title& title)
    : mTitle {title}
    , mTabs {Tab::ABOUT, Tab::RELATED, Tab::TRAILERS, Tab::SHOTS}
{
    start();
}

void GuiMore::start()
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mScale = unit();
    mTab = mRow = mAt = mFirst = mSources = 0;
    mInside = mWhole = false;
    const float s {mScale};
    const std::string logo {mTitle.own != nullptr ? mTitle.own->getMarqueePath() : ""};
    if (!logo.empty()) {
        auto image = std::make_shared<ImageComponent>();
        image->setLinearInterpolation(true);
        image->setMipmapping(true);
        image->setMaxSize(230 * s, 76 * s);
        image->setImage(logo);
        image->setPosition(112 * s, 60 * s - image->getSize().y / 2);
        mName = image;
    }
    else {
        const auto font = Font::get(32 * s, FONT_BLACK);
        mName = std::make_shared<TextComponent>(cutText(font, mTitle.name, 900 * s), font, 0xFFFFFFFF);
        mName->setPosition(112 * s, 60 * s - mName->getSize().y / 2);
    }
    if (!Settings::getInstance()->getString("TeknoArcadeCommand").empty())
        mAsked = GuiTeknoArcade::askLater("addons/more/" + mTitle.system + "/" + mTitle.name);
}

void GuiMore::take(const rapidjson::Value& more)
{
    if (more.HasMember("arcade"))
        mLibrary.read(more["arcade"]);
    if (mTitle.own == nullptr && more.HasMember("title") && more["title"].IsObject())
        mTitle = Titles::title(more["title"], mLibrary); // a list may have said less
    if (more.HasMember("rows") && more["rows"].IsArray())
        for (auto& entry : more["rows"].GetArray()) {
            Row row {Titles::text(entry, "name"), Titles::text(entry, "from"), {}, -1, 0, 0};
            if (entry.HasMember("games") && entry["games"].IsArray())
                for (auto& game : entry["games"].GetArray())
                    row.games.push_back(Titles::title(game, mLibrary));
            if (entry.HasMember("here") && entry["here"].IsInt()) {
                row.here = row.at = std::clamp(entry["here"].GetInt(), 0, std::max(0, static_cast<int>(row.games.size()) - 1));
                row.first = std::max(0, row.here - SHOWN / 2);
            }
            if (!row.games.empty())
                mRows.push_back(row);
        }
    if (more.HasMember("trailers") && more["trailers"].IsArray())
        for (auto& entry : more["trailers"].GetArray())
            mVideos.push_back({Titles::text(entry, "name"), Titles::text(entry, "from"), Titles::text(entry, "url"),
                               Titles::picture(entry, "picture")});
    if (more.HasMember("shots") && more["shots"].IsArray())
        for (auto& entry : more["shots"].GetArray())
            mShots.push_back({Titles::text(entry, "url"), Titles::text(entry, "file")});
    mNote = Titles::text(more, "note");
    mSources = more.HasMember("sources") && more["sources"].IsInt() ? more["sources"].GetInt() : 0;
}

void GuiMore::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    mPictures.update();
    if (mAsked == nullptr || !mAsked->done)
        return;
    if (mAsked->ok && mAsked->reply.HasMember("more") && mAsked->reply["more"].IsObject())
        take(mAsked->reply["more"]);
    else
        mNote = mAsked->message();
    mAsked = nullptr;
    updateHelpPrompts();
}

int GuiMore::count() const
{
    switch (mTabs[mTab]) {
        case Tab::ABOUT:
            return 0;
        case Tab::RELATED:
            return mAsked == nullptr ? std::max(1, static_cast<int>(mRows.size())) : 0; // Get More Lists at least
        case Tab::TRAILERS:
            return static_cast<int>(mVideos.size());
        case Tab::SHOTS:
            return static_cast<int>(mShots.size());
    }
    return 0;
}

const Titles::Title* GuiMore::game() const
{
    if (mTabs[mTab] != Tab::RELATED || mRow >= static_cast<int>(mRows.size()))
        return nullptr;
    const Row& row {mRows[mRow]};
    return row.at < static_cast<int>(row.games.size()) ? &row.games[row.at] : nullptr;
}

void GuiMore::setTab(int tab)
{
    mTab = tab;
    mInside = false;
    mRow = mAt = mFirst = 0;
}

void GuiMore::accept()
{
    if (!mInside) {
        mInside = count() > 0;
        return;
    }
    if (mTabs[mTab] == Tab::RELATED) {
        if (game() == nullptr)
            openNav(NAV_ADDONS); // closes this
        else if (mRows[mRow].at != mRows[mRow].here)
            Titles::open(*game());
    }
    else if (mTabs[mTab] == Tab::SHOTS)
        mWhole = !mWhole;
    else if (mVideos[mAt].url.empty())
        mWindow->startMediaViewer(mTitle.own, false);
    else if (mVideos[mAt].url.rfind("https://", 0) != 0 || SDL_OpenURL(mVideos[mAt].url.c_str()) != 0)
        mNote = _("Your browser could not be opened.");
}

bool GuiMore::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        sound(BACKSOUND);
        if (mWhole)
            mWhole = false;
        else {
            delete this;
            return true;
        }
        updateHelpPrompts();
        return true;
    }
    if (config->isMappedTo("a", input)) {
        sound(SELECTSOUND);
        const bool leaves {mInside && mTabs[mTab] == Tab::RELATED};
        accept();
        if (!leaves) // this may be gone
            updateHelpPrompts();
        return true;
    }
    if (config->isMappedTo("y", input)) {
        const Titles::Title* title {mInside ? game() : nullptr};
        if (title != nullptr && title->own != nullptr) {
            sound(SELECTSOUND);
            CollectionSystemsManager::getInstance()->toggleGameInCollection(title->own);
            ViewController::getInstance()->onFileChanged(title->own, true);
        }
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy))
        return true;
    sound(SCROLLSOUND);
    const int many {count()};
    if (!mInside) {
        if (dy > 0)
            mInside = many > 0;
        else if (dx != 0)
            setTab(std::clamp(mTab + dx, 0, static_cast<int>(mTabs.size()) - 1));
    }
    else if (mTabs[mTab] == Tab::RELATED) {
        if (dy < 0 && mRow == 0)
            mInside = false;
        else if (dy != 0)
            mRow = std::clamp(mRow + dy, 0, many - 1);
        else if (!mRows.empty()) {
            Row& row {mRows[mRow]};
            const int last {static_cast<int>(row.games.size()) - (mRow == many - 1 ? 0 : 1)}; // Get More Lists ends the last one
            row.at = std::clamp(row.at + dx, 0, last);
            row.first = std::clamp(row.first, std::max(0, row.at - SHOWN + 1), row.at);
        }
        mFirst = std::clamp(mFirst, std::max(0, mRow - 1), mRow);
    }
    else {
        if (dy < 0 && mAt < ACROSS && !mWhole)
            mInside = false;
        else if (dy > 0 && !mWhole)
            mAt = mAt / ACROSS == (many - 1) / ACROSS ? mAt : std::min(mAt + ACROSS, many - 1);
        else if (dy < 0 && !mWhole)
            mAt -= ACROSS;
        else
            mAt = std::clamp(mAt + dx, 0, many - 1);
        mFirst = std::clamp(mFirst, std::max(0, mAt / ACROSS - LINES + 1), mAt / ACROSS);
    }
    updateHelpPrompts();
    return true;
}

void GuiMore::renderEmpty(const glm::mat4& trans, const std::string& title, const std::string& about)
{
    const float s {mScale};
    text(trans, mAsked != nullptr ? _("One Moment...") : title, 24 * s, FONT_BOLD, SOFT, mSize.x / 2, 330 * s, 0.5f);
    if (mAsked == nullptr)
        text(trans, about, 16 * s, FONT_REG, DIM, mSize.x / 2, 372 * s, 0.5f);
}

void GuiMore::renderAbout(const glm::mat4& trans)
{
    const float s {mScale}, w {720 * s};
    Titles::facts(trans, mTitle, LEFT * s, 206 * s, w);
    float y {236 * s};
    y += block(trans, mTitle.about.empty() ? _("No description yet.") : mTitle.about, 18 * s, TEXT, LEFT * s, y, w, 216 * s) + 20 * s;
    std::vector<std::string> words {mTitle.genres};
    if (!mTitle.maker.empty())
        words.push_back(mTitle.maker);
    y += Titles::chips(trans, words, LEFT * s, y, w) + 24 * s;
    text(trans, _("This game is not in your library."), 16 * s, FONT_REG, DIM, LEFT * s, y);
    Titles::render(trans, mPictures, mTitle, 890 * s, 176 * s, 334 * s, 468 * s, false);
}

void GuiMore::renderRows(const glm::mat4& trans)
{
    const float s {mScale};
    const int rows {count()};
    if (rows == 0) {
        renderEmpty(trans, "", "");
        return;
    }
    if (mRows.empty()) {
        renderEmpty(trans, _("No Related Games Yet"), mSources == 0 ? _("Addons bring them: IGDB knows most games.") :
                                                      mNote.empty() ? _("Your addons have none for this game.") :
                                                                      mNote);
        const float x {(mSize.x - 230 * s) / 2}, y {424 * s};
        pill(trans, "extension", _("Get More Lists"), x, y, 230 * s, 52 * s, GRAD_A, GRAD_B, mInside);
        mWindow->addHit(trans, x, y, 230 * s, 52 * s, [] { openNav(NAV_ADDONS); });
        return;
    }
    for (int r {mFirst}; r < std::min(rows, mFirst + 2); ++r) {
        const Row& row {mRows[r]};
        const float top {(176 + (r - mFirst) * ROW_STEP) * s}, y {top + 36 * s};
        const auto font = Font::get(19 * s, FONT_BOLD);
        const std::string name {cutText(font, row.name, 700 * s)};
        text(trans, name, 19 * s, FONT_BOLD, 0xFFFFFFFF, LEFT * s, top);
        text(trans, _("From") + " " + row.from, 14.5f * s, FONT_REG, DIM, LEFT * s + font->sizeText(name).x + 14 * s, top + 4 * s);
        const int games {static_cast<int>(row.games.size())};
        if (row.here >= 0)
            text(trans, std::to_string(row.here + 1) + " " + _("Of") + " " + std::to_string(games), 16 * s, FONT_BOLD, TEXT,
                 mSize.x - LEFT * s, top + 2 * s, 1.0f);
        const int last {games + (r == rows - 1 ? 1 : 0)};
        for (int i {row.first}; i < std::min(last, row.first + SHOWN); ++i) {
            const float x {(LEFT + (i - row.first) * STEP) * s}, w {COVER_W * s}, h {COVER_H * s};
            const bool on {mInside && r == mRow && i == row.at};
            if (i == row.here && !on)
                roundRect(trans, x - 3 * s, y - 3 * s, w + 6 * s, h + 6 * s, 0xFFC05CFF, 0xFFC05CFF, false, 13 * s);
            if (on)
                ring(trans, x, y, w, h, s);
            if (i == games) {
                roundRect(trans, x, y, w, h, 0x2C2845FF, 0x2C2845FF, false, 10 * s);
                icon(trans, "extension", x + w / 2 - 18 * s, y + 58 * s, 36 * s, 0xFFFFFFFF);
                text(trans, _("Get More"), 16 * s, FONT_BOLD, 0xFFFFFFFF, x + w / 2, y + 104 * s, 0.5f);
                text(trans, _("Lists"), 16 * s, FONT_BOLD, 0xFFFFFFFF, x + w / 2, y + 126 * s, 0.5f);
            }
            else {
                Titles::render(trans, mPictures, row.games[i], x, y, w, h);
                if (row.here >= 0) {
                    const std::string place {"#" + std::to_string(i + 1)};
                    if (i == row.here)
                        label(trans, place + " " + _("Here"), x + w - 7 * s, y + 7 * s, true, 0xFFC05CFF, 0x171425FF);
                    else if (i == row.here + 1)
                        label(trans, place + " " + _("Next"), x + w - 7 * s, y + 7 * s, true, 0xFFFFFFFF, 0x171425FF);
                    else
                        label(trans, place, x + w - 7 * s, y + 7 * s, true);
                }
            }
            mWindow->addHit(trans, x, y, w, h, [this, r, i, on] {
                mInside = true;
                mRow = r;
                mRows[r].at = i;
                sound(on ? SELECTSOUND : SCROLLSOUND);
                if (on)
                    accept(); // the second tap; may close this
                else
                    updateHelpPrompts();
            });
        }
    }
}

void GuiMore::renderPictures(const glm::mat4& trans)
{
    const float s {mScale}, w {376 * s}, h {212 * s};
    const bool videos {mTabs[mTab] == Tab::TRAILERS};
    const int many {count()};
    if (many == 0) {
        renderEmpty(trans, videos ? _("No Trailers Yet") : _("No Screenshots Yet"), _("Addons can bring them."));
        return;
    }
    for (int i {mFirst * ACROSS}; i < std::min(many, (mFirst + LINES) * ACROSS); ++i) {
        const float x {(LEFT + i % ACROSS * 396) * s}, y {(182 + (i / ACROSS - mFirst) * (videos ? 246 : 232)) * s};
        const float high {videos ? 184 * s : h};
        const bool on {mInside && i == mAt};
        if (on)
            ring(trans, x, y, w, high, s);
        roundRect(trans, x, y, w, high, 0x1C1930FF, 0x1C1930FF, false, 10 * s);
        if (const auto image = mPictures.get(videos ? mVideos[i].picture : mShots[i], w, high, 10 * s)) {
            image->setPosition(x, y);
            image->render(trans);
        }
        else if (!videos)
            icon(trans, "image", x + w / 2 - 20 * s, y + high / 2 - 20 * s, 40 * s, DIM);
        if (videos) {
            roundRect(trans, x + w / 2 - 30 * s, y + high / 2 - 30 * s, 60 * s, 60 * s, 0x12111AD0, 0x12111AD0, false, 30 * s);
            icon(trans, "play", x + w / 2 - 15 * s, y + high / 2 - 16 * s, 32 * s, 0xFFFFFFFF);
            text(trans, cutText(Font::get(16 * s, FONT_BOLD), mVideos[i].name, w * 0.6f), 16 * s, FONT_BOLD, 0xFFFFFFFF, x,
                 y + high + 8 * s);
            text(trans, mVideos[i].from, 14 * s, FONT_REG, DIM, x + w, y + high + 10 * s, 1.0f);
        }
        mWindow->addHit(trans, x, y, w, high, [this, i, on] {
            mInside = true;
            mAt = i;
            sound(on ? SELECTSOUND : SCROLLSOUND);
            if (on)
                accept();
            updateHelpPrompts();
        });
    }
}

void GuiMore::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    if (!mBackdrop)
        if (const auto cover = mPictures.get(mTitle.cover, mSize.x, mSize.y, 0.0f))
            mBackdrop = cover;
    if (mBackdrop) {
        mBackdrop->setPosition(0.0f, 0.0f);
        blurred(trans, mBackdrop, 0x0D0C12D0);
    }
    if (mWhole) {
        if (const auto image = mPictures.get(mShots[mAt], mSize.x, mSize.y - 56 * s, 0.0f, true)) {
            image->setPosition((mSize.x - image->getSize().x) / 2, (mSize.y - 56 * s - image->getSize().y) / 2);
            image->render(trans);
        }
        mWindow->addHit(trans, 0.0f, 0.0f, mSize.x, mSize.y, [this] {
            mWhole = false;
            updateHelpPrompts();
        });
        mWindow->renderHelpPromptsEarly();
        return;
    }
    backArrow(trans, 56, 40);
    mName->render(trans);

    float x {LEFT * s};
    const float y {118 * s}, h {42 * s};
    const auto font = Font::get(18 * s, FONT_BOLD);
    for (int i {0}; i < static_cast<int>(mTabs.size()); ++i) {
        const std::string name {mTabs[i] == Tab::ABOUT    ? _("About") :
                                mTabs[i] == Tab::RELATED  ? _("Related") :
                                mTabs[i] == Tab::TRAILERS ? _("Trailers") :
                                                            _("Screenshots")};
        const float w {font->sizeText(name).x + 46 * s};
        const bool on {i == mTab};
        if (on)
            roundRect(trans, x, y, w, h, mInside ? 0xFFFFFF38 : 0xFFFFFFFF, mInside ? 0xFFFFFF38 : 0xFFFFFFFF, false, h / 2);
        text(trans, name, 18 * s, FONT_BOLD, on && !mInside ? 0x171425FF : 0xFFFFFFFF, x + 23 * s,
             y + (h - font->getHeight(1.5f)) / 2);
        mWindow->addHit(trans, x, y, w, h, [this, i] {
            sound(SCROLLSOUND);
            setTab(i);
            updateHelpPrompts();
        });
        x += w + 8 * s;
    }
    if (mTabs[mTab] == Tab::ABOUT)
        renderAbout(trans);
    else if (mTabs[mTab] == Tab::RELATED)
        renderRows(trans);
    else
        renderPictures(trans);
    if (!mNote.empty() && !(mTabs[mTab] == Tab::RELATED && mRows.empty()))
        text(trans, cutText(Font::get(14 * s, FONT_REG), Utils::String::replace(mNote, "\n", " "), 620 * s), 14 * s, FONT_REG, DIM,
             mSize.x - LEFT * s, 130 * s, 1.0f);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiMore::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mWhole)
        prompts.push_back(HelpPrompt("left/right", _("next picture")));
    else if (mInside && mTabs[mTab] == Tab::RELATED) {
        const Titles::Title* title {game()};
        if (title == nullptr)
            prompts.push_back(HelpPrompt("a", _("get more lists")));
        else if (mRows[mRow].at != mRows[mRow].here)
            prompts.push_back(HelpPrompt("a", _("open")));
        if (title != nullptr && title->own != nullptr)
            prompts.push_back(HelpPrompt("y", _("favorite")));
    }
    else if (mInside)
        prompts.push_back(HelpPrompt("a", mTabs[mTab] == Tab::TRAILERS ? _("watch") : _("full screen")));
    else if (count() > 0)
        prompts.push_back(HelpPrompt("a", _("ok")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
