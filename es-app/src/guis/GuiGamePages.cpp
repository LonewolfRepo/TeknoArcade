//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiGamePages.cpp
//
//  TeknoArcade's game screens (see GuiGamePages.h).
//

#if defined(_WIN64)
#include <winsock2.h>
#endif

#include "guis/GuiGamePages.h"

#include "CollectionSystemsManager.h"
#include "Players.h"
#include "Settings.h"
#include "Sound.h"
#include "Window.h"
#include "guis/GuiTeknoArcade.h"
#include "guis/TeknoArcadeStyle.h"
#include "resources/ResourceManager.h"
#include "utils/FileSystemUtil.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"
#include "views/ViewController.h"

#include <SDL2/SDL.h>

#include <algorithm>
#include <fstream>
#include <set>
#include <sstream>

using namespace TeknoArcadeStyle;
using namespace GamePages;

namespace
{
    const std::string DOT {"  \xC2\xB7  "};
    const int KEY_COLUMNS {6}, KEYS {38}, SPACE {36}, ERASE {37}; // A-Z, 0-9, Space, Delete
    const int GAME_COLUMNS {4}, GAMES_SHOWN {8};
    // the panel's and the tabs' measures, in 1280x720 units
    const float TABS_H {61.0f}, TAB_SKEW {20.0f};

    // a text file of ours in the app data folder, a game on each line
    std::set<std::string> readLines(const std::string& name)
    {
        const std::string path {Utils::FileSystem::getAppDataDirectory() + "/" + name};
#if defined(_WIN64)
        std::ifstream file {Utils::String::stringToWideString(path), std::ios::binary};
#else
        std::ifstream file {path, std::ios::binary};
#endif
        std::set<std::string> lines;
        for (std::string line; std::getline(file, line);)
            if (!line.empty())
                lines.insert(line);
        return lines;
    }

    std::set<std::string>& hiddenCopies()
    {
        static std::set<std::string> hidden {readLines("hidden-copies.txt")};
        return hidden;
    }

    std::string keyName(int key)
    {
        if (key == SPACE)
            return _("Space");
        if (key == ERASE)
            return _("Delete");
        return std::string(1, static_cast<char>(key < 26 ? 'A' + key : '0' + key - 26));
    }

    std::string nameKey(FileData* game)
    {
        return Utils::String::toLower(GamePages::title(game));
    }
} // namespace

namespace GamePages
{
    std::shared_ptr<ImageComponent> brandLogo(float s, float width)
    {
        auto logo = std::make_shared<ImageComponent>();
        logo->setLinearInterpolation(true);
        logo->setImage(":/graphics/teknoarcade/logo.png");
        logo->setResize(0, 40 * s);
        logo->setPosition(width - 48 * s - logo->getSize().x, 32 * s);
        return logo;
    }

    // ---- The theme ----

    namespace
    {
        std::string sPicture; // behind the pages, "" for none
        std::shared_ptr<ImageComponent> sPictureImage;
    } // namespace

    void applyTheme(const std::string& player)
    {
        rapidjson::Document doc;
        {
            const std::string path {Utils::FileSystem::getAppDataDirectory() + "/players/themes.json"};
#if defined(_WIN64)
            std::ifstream file {Utils::String::stringToWideString(path), std::ios::binary};
#else
            std::ifstream file {path, std::ios::binary};
#endif
            std::stringstream text;
            text << file.rdbuf();
            doc.Parse(text.str().c_str());
        }
        std::unordered_map<unsigned int, unsigned int> colors;
        std::string picture;
        const rapidjson::Value* theme {nullptr};
        if (!doc.HasParseError() && doc.IsObject())
            for (const std::string& id : {player, std::string {}})
                if (theme == nullptr && doc.HasMember(id.c_str()) && doc[id.c_str()].IsObject())
                    theme = &doc[id.c_str()];
        auto color = [theme](const char* key, unsigned int& value) {
            if (!theme->HasMember(key) || !(*theme)[key].IsString())
                return false;
            const std::string text {(*theme)[key].GetString()};
            if (text.size() != 7 || text.find_first_not_of("0123456789abcdefABCDEF", 1) != std::string::npos)
                return false;
            value = static_cast<unsigned int>(std::stoul(text.substr(1), nullptr, 16));
            return true;
        };
        unsigned int dark, light, from, to;
        if (theme != nullptr && color("background", dark) && color("surface", light) &&
            color("accent", from) && color("accent_end", to)) {
            // the pages' dark colors, from the darkest to the lightest, each as far between the theme's two
            auto shade = [](unsigned int c) { return (c >> 16) * 0.3f + (c >> 8 & 0xFF) * 0.59f + (c & 0xFF) * 0.11f; };
            const float low {shade(0x0D0C12)}, high {shade(0x3A3560)};
            for (unsigned int c : {0x0D0C12, 0x12111A, 0x0E0D14, 0x171425, 0x17151F, 0x1C1A26, 0x1C1930,
                                   0x1C1830, 0x1D1930, 0x221E38, 0x252139, 0x26223A, 0x2B2740, 0x2C2845,
                                   0x2D2846, 0x2E2458, 0x2F2B42, 0x3A3750, 0x3A3553, 0x3A3560, 0x4A4560, 0x4A4568}) {
                const float t {std::clamp((shade(c) - low) / (high - low), 0.0f, 1.0f)};
                unsigned int mixed {0};
                for (int shift : {16, 8, 0}) {
                    const float a {static_cast<float>(dark >> shift & 0xFF)}, b {static_cast<float>(light >> shift & 0xFF)};
                    mixed |= static_cast<unsigned int>(a + (b - a) * t + 0.5f) << shift;
                }
                colors[c] = mixed;
            }
            colors[GRAD_A >> 8] = from;
            for (unsigned int c : {GRAD_B >> 8, 0x8E6BE8u, 0x6D5BB8u, 0x5B2FB0u})
                colors[c] = to;
            if (theme->HasMember("picture") && (*theme)["picture"].IsString())
                picture = (*theme)["picture"].GetString();
        }
        Renderer::sColors = colors;
        if (picture != sPicture)
            sPictureImage = nullptr;
        sPicture = picture;
    }

    void background(const glm::mat4& trans, const glm::vec2& size)
    {
        // nothing under this page can be clicked
        Window::getInstance()->addHit(trans, 0.0f, 0.0f, size.x, size.y, nullptr);
        Renderer::getInstance()->setMatrix(trans);
        Renderer::getInstance()->drawRect(0, 0, size.x, size.y, 0x1C1A26FF, 0x0D0C12FF);
        Renderer::getInstance()->drawRect(0, 0, size.x, size.y * 0.55f, 0x2E2458A0, 0x2E245800);
        if (sPicture.empty())
            return;
        if (!sPictureImage) {
            sPictureImage = std::make_shared<ImageComponent>();
            sPictureImage->setLinearInterpolation(true);
            sPictureImage->setCroppedSize(size);
            sPictureImage->setImage(sPicture);
        }
        sPictureImage->render(trans);
        // darkened, so that the text on it can be read whatever it shows
        Renderer::getInstance()->setMatrix(trans);
        Renderer::getInstance()->drawRect(0, 0, size.x, size.y, 0x0D0C12C0, 0x0D0C12D8);
    }

    std::shared_ptr<ImageComponent> coverImage(FileData* game, float w, float h, float radius)
    {
        const std::string path {game->getCoverPath()};
        if (path.empty())
            return nullptr;
        auto image = std::make_shared<ImageComponent>();
        image->setLinearInterpolation(true);
        image->setMipmapping(true);
        image->setCroppedSize({w, h});
        image->setCornerRadius(radius);
        image->setImage(path);
        return image;
    }

    // the white ring around the highlighted cover
    void ring(const glm::mat4& trans, float x, float y, float w, float h, float s)
    {
        roundRect(trans, x - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false,
                  13 * s);
    }

    void tile(const glm::mat4& trans, FileData* game, float x, float y, float w, float h, float s)
    {
        const unsigned int color {tileColor(title(game))};
        roundRect(trans, x, y, w, h, color, ((color >> 1) & 0x7F7F7F00) | 0xFF, false, 10 * s);
    }

    void icon(const glm::mat4& trans, const std::string& name, float x, float y, float size,
              unsigned int color)
    {
        static std::map<std::string, std::shared_ptr<ImageComponent>> icons;
        auto& image = icons[name + std::to_string(static_cast<int>(size))];
        if (!image) {
            image = std::make_shared<ImageComponent>();
            image->setLinearInterpolation(true);
            image->setResize(size, size); // first: then each size is drawn from the SVG on its own
            image->setImage(":/graphics/teknoarcade/" + name + ".svg");
        }
        image->setColorShift(color);
        image->setPosition(x, y);
        image->render(trans);
    }

    float text(const glm::mat4& trans, const std::string& value, float size, const std::string& font,
               unsigned int color, float x, float y, float align)
    {
        TextComponent label {value, Font::get(size, font), color};
        label.setPosition(x - label.getSize().x * align, y);
        label.render(trans);
        return label.getSize().x;
    }

    void header(const glm::mat4& trans, const std::string& crumb, const std::string& name)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        backArrow(trans);
        text(trans, crumb, 17 * s, FONT_REG, DIM, 96 * s, 30 * s);
        text(trans, name, 40 * s, FONT_BLACK, 0xFFFFFFFF, 96 * s, 50 * s);
    }

    void button(const glm::mat4& trans, const std::string& iconName, const std::string& label, float x,
                float y, float w, float h, bool chosen, const std::function<void()>& click,
                const std::function<void()>& hover)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        if (chosen)
            roundRect(trans, x - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                      false, 16 * s);
        roundRect(trans, x, y, w, h, chosen ? GRAD_A : 0x2C2845FF, chosen ? GRAD_B : 0x2C2845FF, true,
                  12 * s);
        const auto font = Font::get(20 * s, FONT_BOLD);
        const float mark {iconName.empty() ? 0.0f : 34 * s};
        const float left {x + (w - font->sizeText(label).x - mark) / 2};
        if (!iconName.empty())
            icon(trans, iconName, left, y + (h - 25 * s) / 2, 25 * s, 0xFFFFFFFF);
        text(trans, label, 20 * s, FONT_BOLD, 0xFFFFFFFF, left + mark,
             y + (h - font->getHeight(1.5f)) / 2);
        Window::getInstance()->addHit(trans, x, y, w, h, click, hover);
    }

    // which way this button moves; false when it doesn't
    bool direction(InputConfig* config, Input input, int& dx, int& dy)
    {
        dx = config->isMappedLike("left", input) ? -1 : config->isMappedLike("right", input) ? 1 : 0;
        dy = config->isMappedLike("up", input) ? -1 : config->isMappedLike("down", input) ? 1 : 0;
        return dx != 0 || dy != 0;
    }

    bool isSearch(InputConfig* config, Input input)
    {
        return config->isMappedTo("rightthumbstickclick", input) ||
               config->isMappedTo("leftthumbstickclick", input);
    }

    void sound(NavigationSoundsID id)
    {
        NavigationSounds::getInstance().playThemeNavigationSound(id);
    }

    void backArrow(const glm::mat4& trans)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        roundRect(trans, 40 * s, 36 * s, 40 * s, 40 * s, 0x3A3560FF, 0x3A3560FF, false, 20 * s);
        icon(trans, "arrow_back", 48.5f * s, 44.5f * s, 23 * s, 0xFFFFFFFF);
        Window::getInstance()->addHit(trans, 32 * s, 28 * s, 56 * s, 56 * s,
                                      [] { Window::getInstance()->press("b"); });
    }

    bool active() { return Settings::getInstance()->getString("Theme") == "teknoarcade-es-de"; }

    std::string title(FileData* game)
    {
        const std::string name {game->getSourceFileData()->metadata.get("name")};
        const std::string bare {Utils::String::removeParenthesis(name)};
        return bare.empty() ? name : bare;
    }

    std::string systemLabel(SystemData* system)
    {
        const std::string& name {system->getName()};
        if (name == "recent")
            return _("Recent");
        if (name == "favorites")
            return _("Favorites");
        if (name == "all")
            return _("All Games");
        // short names are the ones people say: NES, SNES, PSX, N64
        return name.size() <= 4 && !system->isCustomCollection() ? Utils::String::toUpper(name) :
                                                                   system->getFullName();
    }

    std::shared_ptr<ImageComponent> systemLogo(SystemData* system, const glm::vec2& size)
    {
        const std::string path {":/graphics/teknoarcade/systems/" + system->getThemeFolder() +
                                ".svg"};
        if (system->isCollection() ||
            ResourceManager::getInstance().getResourcePath(path, false).empty())
            return nullptr;
        auto logo = std::make_shared<ImageComponent>();
        logo->setLinearInterpolation(true);
        logo->setMaxSize(size);
        logo->setImage(path);
        return logo;
    }

    void renderFacts(const glm::mat4& trans, FileData* game, float x, float middle, bool centered)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        FileData* source {game->getSourceFileData()};
        std::string facts;
        const std::string developer {source->metadata.get("developer")};
        const std::string players {source->metadata.get("players")};
        if (!developer.empty() && developer != "unknown")
            facts += DOT + developer;
        if (!players.empty() && players != "unknown")
            facts += DOT + players + " " + (players == "1" ? _("Player") : _("Players"));

        static std::string builtFor;
        static std::shared_ptr<ImageComponent> logo;
        static std::shared_ptr<TextComponent> text;
        const std::string key {source->getSystem()->getName() + facts + std::to_string(s)};
        if (text == nullptr || builtFor != key) {
            builtFor = key;
            logo = systemLogo(source->getSystem(), {88 * s, 26 * s});
            text = std::make_shared<TextComponent>(
                logo == nullptr ? systemLabel(source->getSystem()) + facts :
                facts.empty()   ? "" :
                                  facts.substr(DOT.size()),
                Font::get(16.5f * s, FONT_REG), SOFT);
        }
        const float gap {logo == nullptr || facts.empty() ? 0.0f : 14 * s};
        const float logoWidth {logo == nullptr ? 0.0f : logo->getSize().x + gap};
        if (centered)
            x -= (logoWidth + text->getSize().x) / 2;
        if (logo != nullptr) {
            logo->setPosition(x, middle - logo->getSize().y / 2);
            logo->render(trans);
        }
        text->setPosition(x + logoWidth, middle - text->getSize().y / 2);
        text->render(trans);
    }

    unsigned int tileColor(const std::string& name)
    {
        static const unsigned int colors[] {0x2F5B78FF, 0x4A4560FF, 0x5B5A2EFF, 0x2B57B8FF,
                                            0xA33A32FF, 0x1F7A4AFF, 0x7A3E8CFF, 0x8A5A24FF};
        unsigned int sum {0};
        for (unsigned char c : name)
            sum = sum * 31 + c;
        return colors[sum % 8];
    }

    std::vector<SystemData*> tabs()
    {
        std::vector<SystemData*> front, rest;
        for (const std::string name : {"favorites", "all", "windows-arcade"})
            for (SystemData* system : SystemData::sSystemVector)
                if (system->getName() == name)
                    front.push_back(system);
        for (SystemData* system : SystemData::sSystemVector)
            if (system->getName() != "teknoarcade" && system->getName() != "recent" && // Home has those
                std::find(front.cbegin(), front.cend(), system) == front.cend())
                rest.push_back(system);
        front.insert(front.end(), rest.begin(), rest.end());
        return front;
    }

    SystemData* nextTab(SystemData* from, int dir)
    {
        std::vector<SystemData*> all {tabs()};
        all.insert(all.begin(), nullptr); // Home
        const auto it = std::find(all.cbegin(), all.cend(), from);
        const int count {static_cast<int>(all.size())};
        const int place {it == all.cend() ? 0 : static_cast<int>(it - all.cbegin()) + dir};
        return all[(place + count) % count];
    }

    void renderTabs(const glm::mat4& trans, SystemData* current, bool focused)
    {
        Renderer* renderer {Renderer::getInstance()};
        const float s {Renderer::getScreenHeight() / 720.0f};
        const float width {Renderer::getScreenWidth()}, h {TABS_H * s}, skew {TAB_SKEW * s};
        renderer->setMatrix(trans);
        renderer->drawRect(0.0f, 0.0f, width, h, 0x0D0C12FF, 0x0D0C12FF);

        // a slanted box, from thin slices: the renderer only draws upright ones
        auto slant = [&](float x, float w, unsigned int from, unsigned int to) {
            const int slices {static_cast<int>(h)};
            for (int i {0}; i < slices; ++i)
                renderer->drawRect(x + skew * (1.0f - static_cast<float>(i) / slices),
                                   static_cast<float>(i), w, 1.0f, from, to, true);
        };

        struct Tab {
            SystemData* system;
            float x, w;
        };
        static std::map<std::string, std::shared_ptr<GuiComponent>> texts;
        static float builtFor {0.0f};
        if (builtFor != s) {
            texts.clear();
            builtFor = s;
        }
        auto text = [&](SystemData* system) {
            const bool on {system == current};
            auto& t = texts[(on ? "*" : "") + (system ? system->getName() : "")];
            if (!t) {
                if (!system) {
                    t = std::make_shared<TextComponent>(
                        _("Home"), Font::get(18 * s, on ? FONT_BOLD : FONT_REG),
                        on ? 0xFFFFFFFF : SOFT);
                }
                else if (auto logo = systemLogo(system, {88 * s, 24 * s})) {
                    logo->setColorShift(on ? 0xFFFFFFFF : SOFT);
                    t = logo;
                }
                else {
                    t = std::make_shared<TextComponent>(
                        systemLabel(system), Font::get(18 * s, on ? FONT_BOLD : FONT_REG),
                        on ? 0xFFFFFFFF : SOFT);
                }
            }
            return t;
        };
        std::vector<Tab> all;
        float x {20 * s}, room {width - 190 * s}, shift {0.0f};
        std::vector<SystemData*> systems {tabs()};
        systems.insert(systems.begin(), nullptr); // Home
        const float house {28 * s}; // its icon, before the word
        for (SystemData* system : systems) {
            const float w {text(system)->getSize().x + 54 * s + (system ? 0.0f : house)};
            all.push_back({system, x, w});
            if (system == current && x + w > room)
                shift = x + w - room; // many systems: keep the current one in view
            x += w;
        }
        renderer->pushClipRect(glm::ivec2 {static_cast<int>(trans[3].x), static_cast<int>(trans[3].y)},
                               glm::ivec2 {static_cast<int>(room + skew), static_cast<int>(h)});
        for (const Tab& tab : all) {
            const float left {tab.x - shift};
            if (left + tab.w < 0.0f || left > room)
                continue;
            renderer->setMatrix(trans);
            if (tab.system == current)
                slant(left, tab.w, GRAD_A, GRAD_B);
            slant(left + tab.w, std::max(1.0f, s), 0x3A3553FF, 0x3A3553FF);
            if (tab.system == current && focused)
                renderer->drawRect(left, h - 4 * s, tab.w, 4 * s, 0xFFFFFFFF, 0xFFFFFFFF);
            auto t = text(tab.system);
            const float inset {tab.system ? 0.0f : house};
            t->setPosition(left + skew / 2 + (tab.w - inset - t->getSize().x) / 2 + inset,
                           (h - t->getSize().y) / 2);
            t->render(trans);
            if (!tab.system)
                icon(trans, "home", left + skew / 2 + 24 * s, (h - 22 * s) / 2, 22 * s,
                     current ? SOFT : 0xFFFFFFFF);
            Window::getInstance()->addHit(
                trans, left, 0.0f, tab.w, h,
                [system = tab.system, current] {
                    if (system == current)
                        return;
                    NavigationSounds::getInstance().playThemeNavigationSound(QUICKSYSSELECTSOUND);
                    openTab(system);
                },
                nullptr, {trans[3].x, trans[3].y, trans[3].x + room + skew, trans[3].y + h});
        }
        renderer->popClipRect();
    }

    void readHidden()
    {
        const auto before = hiddenCopies();
        hiddenCopies() = readLines("hidden-copies.txt");
        if (hiddenCopies() == before)
            return;
        for (SystemData* system : SystemData::sSystemVector)
            ViewController::getInstance()->onFileChanged(system->getRootFolder(), true);
        Players::reload(); // Home's cue to look again
    }

    std::vector<FileData*> allGames()
    {
        std::vector<FileData*> games;
        std::map<FileData*, int> counts;
        std::map<FileData*, FileData*> shownFor;
        for (SystemData* system : tabs())
            if (!system->isCollection() && system->isGameSystem())
                for (FileData* game :
                     group(system->getRootFolder()->getFilesRecursive(GAME), counts, shownFor))
                    games.push_back(game);
        std::sort(games.begin(), games.end(),
                  [](FileData* a, FileData* b) { return nameKey(a) < nameKey(b); });
        return games;
    }

    void renderChips(const glm::mat4& trans, const std::vector<std::string>& chips, int chosen,
                     bool focused, float left, float right, float y,
                     const std::function<void(int)>& choose)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        const auto font = Font::get(15 * s, FONT_REG);
        // the chips scroll so that the chosen one stays in view
        float x {left};
        for (int i {0}; i <= chosen; ++i)
            x += font->sizeText(chips[i]).x + 42 * s;
        x = left - std::max(0.0f, x - 10 * s - right);
        Renderer::getInstance()->setMatrix(trans);
        Renderer::getInstance()->pushClipRect(
            glm::ivec2 {static_cast<int>(left - 4 * s), static_cast<int>(y - 12 * s)},
            glm::ivec2 {static_cast<int>(right - left + 8 * s), static_cast<int>(60 * s)});
        for (int i {0}; i < static_cast<int>(chips.size()); ++i) {
            const float w {font->sizeText(chips[i]).x + 32 * s};
            Window::getInstance()->addHit(trans, x, y - 3 * s, w, 42 * s, [choose, i] { choose(i); },
                                          nullptr, {left, 0.0f, right, Renderer::getScreenHeight()});
            const bool on {i == chosen}, focus {on && focused};
            if (focus)
                roundRect(trans, x - 3 * s, y - 3 * s, w + 6 * s, 42 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                          false, 21 * s);
            const unsigned int from {focus ? GRAD_A : on ? 0xFFFFFFFF : 0x2B2740FF};
            roundRect(trans, x, y, w, 36 * s, from, focus ? GRAD_B : from, true, 18 * s);
            text(trans, chips[i], 15 * s, FONT_REG,
                 focus ? 0xFFFFFFFF :
                 on    ? 0x1C1A26FF :
                         TEXT,
                 x + 16 * s, y + (36 * s - font->getHeight(1.5f)) / 2);
            x += w + 10 * s;
        }
        Renderer::getInstance()->popClipRect();
    }

    std::vector<FileData*> versions(FileData* game)
    {
        FileData* source {game->getSourceFileData()};
        const std::string key {nameKey(source)};
        std::vector<FileData*> all;
        for (FileData* file : source->getSystem()->getRootFolder()->getFilesRecursive(GAME))
            if (file == source || nameKey(file) == key)
                all.push_back(file);
        return all;
    }

    std::vector<FileData*> openFolders(FileData* root)
    {
        std::vector<FileData*> out;
        bool folders {false};
        for (FileData* file : root->getChildrenListToDisplay()) {
            if (file->getType() == GAME) {
                out.push_back(file);
                continue;
            }
            folders = true;
            for (FileData* game : file->getFilesRecursive(GAME, true))
                out.push_back(game);
        }
        if (folders) { // shortcut: by name whatever the sort order chosen, if anyone misses it
            const bool favorites {Settings::getInstance()->getBool("FavoritesFirst")};
            std::stable_sort(out.begin(), out.end(), [favorites](FileData* a, FileData* b) {
                if (favorites && a->getFavorite() != b->getFavorite())
                    return a->getFavorite();
                return nameKey(a) < nameKey(b);
            });
        }
        return out;
    }

    std::vector<FileData*> group(const std::vector<FileData*>& files,
                                 std::map<FileData*, int>& counts,
                                 std::map<FileData*, FileData*>& shownFor)
    {
        std::vector<FileData*> out;
        std::map<std::string, size_t> places;
        auto better = [](FileData* a, FileData* b) {
            if (a->getFavorite() != b->getFavorite())
                return a->getFavorite();
            const std::string& lastA {a->getSourceFileData()->metadata.get("lastplayed")};
            const std::string& lastB {b->getSourceFileData()->metadata.get("lastplayed")};
            if (lastA != lastB)
                return lastA > lastB;
            auto usa = [](FileData* game) {
                const std::string file {game->getDisplayName()};
                return file.find("(USA") != std::string::npos ||
                       file.find("(U)") != std::string::npos;
            };
            return usa(a) && !usa(b);
        };
        for (FileData* file : files) {
            if (file->getType() != GAME) {
                out.push_back(file);
                continue;
            }
            if (!hiddenCopies().empty() && hiddenCopies().count(Players::gameKey(file)))
                continue;
            const std::string key {file->getSourceFileData()->getSystem()->getName() + "/" +
                                   nameKey(file)};
            const auto place = places.find(key);
            if (place == places.cend()) {
                places[key] = out.size();
                out.push_back(file);
                counts[file] = 1;
                continue;
            }
            FileData* shown {out[place->second]};
            const int count {counts[shown] + 1};
            if (better(file, shown)) {
                out[place->second] = file;
                counts.erase(shown);
                for (auto& entry : shownFor)
                    if (entry.second == shown)
                        entry.second = file;
                shownFor[shown] = file;
                shown = file;
            }
            else {
                shownFor[file] = shown;
            }
            counts[shown] = count;
        }
        return out;
    }
} // namespace GamePages

// ---- Details ------------------------------------------------------------------------------

GuiGameDetails::GuiGameDetails(FileData* game)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mVersions {GamePages::versions(game)}
    , mVersion {0}
    , mCursor {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    const float s {mScale};
    mVersion = std::find(mVersions.cbegin(), mVersions.cend(), game->getSourceFileData()) -
               mVersions.cbegin();
    mLogo = brandLogo(s, mSize.x);

    std::vector<std::pair<Action, std::string>> rows {{Action::PLAY, _("Play")}};
    if (!Settings::getInstance()->getString("TeknoArcadeCommand").empty()) {
        rows.push_back({Action::HOWTO, _("How To Play")});
        rows.push_back({Action::SETTINGS, _("Game Settings")});
        rows.push_back({Action::ADDONS, _("Addons")});
        rows.push_back({Action::CONTROLS, _("Controls")});
    }
    rows.push_back({Action::FAVORITE, ""});
    if (mVersions.size() > 1)
        rows.push_back({Action::VERSION, _("Version")});
    for (auto& [action, label] : rows)
        mRows.push_back(
            {action,
             std::make_shared<TextComponent>(
                 label, Font::get(20 * s, action == Action::PLAY ? FONT_BOLD : FONT_REG), TEXT),
             std::make_shared<TextComponent>("", Font::get(16 * s, FONT_REG), DIM)});
    refresh();
}

void GuiGameDetails::refresh()
{
    const float s {mScale};
    FileData* game {mVersions[mVersion]};
    // the game's logo, or its name: on two smaller lines when it is too long for one
    const std::string name {GamePages::title(game)};
    const std::string logo {game->getMarqueePath()};
    if (!logo.empty()) {
        auto image = std::make_shared<ImageComponent>();
        image->setLinearInterpolation(true);
        image->setMipmapping(true);
        image->setMaxSize(460 * s, 122 * s);
        image->setImage(logo);
        image->setPosition(426 * s, 162 * s - image->getSize().y);
        mTitle = image;
    }
    else {
        const bool wide {Font::get(48 * s, FONT_BLACK)->sizeText(name).x > 800 * s};
        mTitle = std::make_shared<TextComponent>(
            name, Font::get((wide ? 38 : 48) * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_BOTTOM,
            glm::ivec2 {0, 0}, glm::vec3 {426 * s, 42 * s, 0.0f}, glm::vec2 {(wide ? 670 : 800) * s, 120 * s},
            0x00000000, 1.15f);
    }
    mCover = coverImage(game, 320 * s, 427 * s, 11 * s);
    mCoverName = nullptr;
    mBackdrop = coverImage(game, mSize.x * 0.7f, mSize.y, 0.0f);
    if (mBackdrop) {
        mBackdrop->setPosition(mSize.x * 0.3f, 0.0f);
        mBackdrop->setOpacity(0.8f);
    }
    if (mCover)
        mCover->setPosition(56 * s, 100 * s);
    else {
        mCoverName = std::make_shared<TextComponent>(
            GamePages::title(game), Font::get(30 * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT,
            ALIGN_BOTTOM, glm::ivec2 {0, 0}, glm::vec3 {0.0f}, glm::vec2 {272 * s, 379 * s},
            0x00000000, 1.15f);
        mCoverName->setPosition(80 * s, 124 * s);
    }

    std::string played {_("Never")};
    const std::string last {game->metadata.get("lastplayed")};
    if (last.size() >= 8 && last.substr(0, 4) != "1970")
        played = last.substr(0, 4) + "-" + last.substr(4, 2) + "-" + last.substr(6, 2);
    const std::pair<std::string, std::string> stats[] {
        {_("Last Played"), played},
        {_("Times Played"), game->metadata.get("playcount")},
        {_("Play Time"), Utils::Localization::capitalizeWords(
                               game->getPlayTimeString(game->metadata.get("playtime")))}};
    mStats.clear();
    float x {426 * s};
    for (auto& [label, value] : stats) {
        auto name = std::make_shared<TextComponent>(label, Font::get(15 * s, FONT_REG), DIM);
        auto text = std::make_shared<TextComponent>(value, Font::get(22 * s, FONT_BOLD), 0xFFFFFFFF);
        name->setPosition(x, 220 * s);
        text->setPosition(x, 243 * s);
        x += std::max(name->getSize().x, text->getSize().x) + 42 * s;
        mStats.push_back(name);
        mStats.push_back(text);
    }

    for (Row& row : mRows) {
        if (row.action == Action::FAVORITE)
            row.label->setText(game->getFavorite() ? _("Remove From Favorites") :
                                                     _("Add To Favorites"));
        if (row.action == Action::VERSION)
            row.value->setText(fitText(row.value->getFont(),
                                       "<  " + game->getDisplayName() + "  >", 380 * s));
    }
}

void GuiGameDetails::setVersion(int dir)
{
    mVersion = (mVersion + mVersions.size() + dir) % mVersions.size();
    refresh();
}

void GuiGameDetails::accept()
{
    FileData* game {mVersions[mVersion]};
    switch (mRows[mCursor].action) {
        case Action::PLAY: {
            delete this;
            ViewController::getInstance()->triggerGameLaunch(game);
            return;
        }
        case Action::HOWTO: {
            GuiHowToPlay::open(game);
            break;
        }
        case Action::SETTINGS: {
            GuiTeknoArcade::open("rom/" + game->getPath());
            break;
        }
        case Action::ADDONS: {
            GuiTeknoArcade::open("romaddons/" + game->getPath());
            break;
        }
        case Action::CONTROLS: {
            GuiTeknoArcade::open("romkeys/" + game->getPath());
            break;
        }
        case Action::FAVORITE: {
            CollectionSystemsManager::getInstance()->toggleGameInCollection(game);
            ViewController::getInstance()->onFileChanged(game, true);
            refresh();
            break;
        }
        case Action::VERSION: {
            setVersion(1);
            break;
        }
    }
}

bool GuiGameDetails::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    const int count {static_cast<int>(mRows.size())};
    if (config->isMappedTo("b", input)) {
        delete this;
        return true;
    }
    if (config->isMappedTo("a", input))
        accept();
    else if (config->isMappedLike("up", input))
        mCursor = (mCursor + count - 1) % count;
    else if (config->isMappedLike("down", input))
        mCursor = (mCursor + 1) % count;
    else if (mRows[mCursor].action == Action::VERSION && config->isMappedLike("left", input))
        setVersion(-1);
    else if (mRows[mCursor].action == Action::VERSION && config->isMappedLike("right", input))
        setVersion(1);
    return true;
}

void GuiGameDetails::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    if (mBackdrop) {
        // the cover out of focus behind the page, fading to dark on the left and at the bottom
        auto renderer = Renderer::getInstance();
        mBackdrop->render(trans);
        Renderer::postProcessingParams blur;
        blur.blurPasses = 2;
        blur.blurStrength = 3.0f;
        renderer->shaderPostprocessing(Renderer::Shader::CORE | Renderer::Shader::BLUR_HORIZONTAL |
                                           Renderer::Shader::BLUR_VERTICAL,
                                       blur);
        renderer->setMatrix(trans);
        renderer->drawRect(0.0f, 0.0f, mSize.x * 0.3f, mSize.y, 0x1C1830FF, 0x1C1830FF);
        renderer->drawRect(mSize.x * 0.3f, 0.0f, mSize.x * 0.7f, mSize.y, 0x1C1830FF, 0x1C183030,
                           true);
        renderer->drawRect(0.0f, 0.0f, mSize.x, mSize.y * 0.6f, 0x0D0C1200, 0x0D0C12FF);
        renderer->drawRect(0.0f, mSize.y * 0.6f, mSize.x, mSize.y * 0.4f, 0x0D0C12FF, 0x0D0C12FF);
    }
    mLogo->render(trans);
    backArrow(trans);
    if (mCover)
        mCover->render(trans);
    else {
        tile(trans, mVersions[mVersion], 56 * s, 100 * s, 320 * s, 427 * s, s);
        mCoverName->render(trans);
    }
    mTitle->render(trans);
    GamePages::renderFacts(trans, mVersions[mVersion], 426 * s, 184 * s, false);
    for (auto& text : mStats)
        text->render(trans);
    const float w {560 * s}, h {48 * s};
    for (int i {0}; i < static_cast<int>(mRows.size()); ++i) {
        Row& row {mRows[i]};
        const float x {426 * s}, y {302 * s + i * h};
        const bool sel {i == mCursor};
        mWindow->addHit(
            trans, x, y, w, h,
            [this, i] {
                mCursor = i;
                accept();
            },
            [this, i] { mCursor = i; });
        if (sel)
            roundRect(trans, x, y, w, h, GRAD_A, GRAD_B, true, 11 * s);
        row.label->setColor(sel ? 0xFFFFFFFF : TEXT);
        row.label->setPosition(x + 18 * s, y + (h - row.label->getSize().y) / 2);
        row.label->render(trans);
        row.value->setColor(sel ? 0xFFFFFFFF : DIM);
        row.value->setPosition(x + w - 18 * s - row.value->getSize().x,
                               y + (h - row.value->getSize().y) / 2);
        row.value->render(trans);
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiGameDetails::getHelpPrompts()
{
    return {HelpPrompt("a", _("ok")), HelpPrompt("b", _("back"))};
}

// ---- How To Play --------------------------------------------------------------------------

namespace
{
    const std::string QUIET {"how-to-play-off.txt"}; // the games that start without it

    std::string pathOf(FileData* game) { return game->getSourceFileData()->getPath(); }

    std::vector<std::pair<std::string, std::string>> pairs(const rapidjson::Value& reply, const char* key)
    {
        std::vector<std::pair<std::string, std::string>> out;
        if (reply.HasMember(key) && reply[key].IsArray())
            for (auto& p : reply[key].GetArray())
                if (p.IsArray() && p.Size() == 2 && p[0].IsString() && p[1].IsString())
                    out.push_back({p[0].GetString(), p[1].GetString()});
        return out;
    }
} // namespace

bool GuiHowToPlay::before(FileData* game)
{
    if (!active() || Settings::getInstance()->getString("TeknoArcadeCommand").empty() ||
        readLines(QUIET).count(Players::gameKey(game)))
        return false;
    rapidjson::Document reply;
    // nothing to show, or no answer: the game just starts
    if (!GuiTeknoArcade::ask("romhowto/" + pathOf(game), reply) || !reply.HasMember("panel") ||
        !reply["panel"].IsObject() || reply["panel"].ObjectEmpty())
        return false;
    Window::getInstance()->pushGui(new GuiHowToPlay(game, reply));
    return true;
}

void GuiHowToPlay::open(FileData* game)
{
    rapidjson::Document reply;
    if (GuiTeknoArcade::ask("romhowto/" + pathOf(game), reply) && reply.HasMember("panel"))
        Window::getInstance()->pushGui(new GuiHowToPlay(game, reply));
}

GuiHowToPlay::GuiHowToPlay(FileData* game, const rapidjson::Document& reply)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mGame {game}
    , mName {GamePages::title(game)}
    , mKeys {pairs(reply, "keys")}
    , mBefore {readLines(QUIET).count(Players::gameKey(game)) == 0}
    , mOnSwitch {false}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    const float s {mScale};
    mLogo = brandLogo(s, mSize.x);
    if (reply["panel"].IsObject())
        for (auto it = reply["panel"].MemberBegin(); it != reply["panel"].MemberEnd(); ++it)
            if (it->value.IsString())
                mPanel[it->name.GetString()] = it->value.GetString();
    auto tips = pairs(reply, "tips");
    const std::string players {game->getSourceFileData()->metadata.get("players")};
    if (!players.empty() && players != "unknown")
        tips.push_back({_("Players"), Utils::String::replace(players, "-", " to ")});
    float y {182 * s};
    for (auto& [what, does] : tips)
        for (const bool heading : {true, false}) {
            auto tip = std::make_shared<TextComponent>(
                heading ? what : does, Font::get(18 * s, heading ? FONT_BOLD : FONT_REG),
                heading ? 0xFFFFFFFF : SOFT, ALIGN_LEFT, ALIGN_TOP, glm::ivec2 {0, 1});
            tip->setSize(345 * s, 0);
            tip->setPosition(900 * s, y);
            y += tip->getSize().y + (heading ? 0 : 20 * s);
            mTips.push_back(tip);
        }
}

void GuiHowToPlay::accept()
{
    if (mOnSwitch) {
        toggle();
        return;
    }
    FileData* game {mGame};
    delete this;
    ViewController::getInstance()->triggerGameLaunch(game, true);
}

void GuiHowToPlay::toggle()
{
    mBefore = !mBefore;
    auto games = readLines(QUIET);
    if (mBefore)
        games.erase(Players::gameKey(mGame));
    else
        games.insert(Players::gameKey(mGame));
    const std::string path {Utils::FileSystem::getAppDataDirectory() + "/" + QUIET};
#if defined(_WIN64)
    std::ofstream file {Utils::String::stringToWideString(path), std::ios::binary};
#else
    std::ofstream file {path, std::ios::binary};
#endif
    for (auto& game : games)
        file << game << "\n";
    updateHelpPrompts();
}

bool GuiHowToPlay::input(InputConfig* config, Input input)
{
    if (input.value == 0)
        return true;
    if (config->isMappedTo("b", input)) {
        delete this;
        return true;
    }
    if (config->isMappedTo("a", input))
        accept();
    else if (config->isMappedTo("x", input))
        toggle();
    else if (config->isMappedLike("left", input) || config->isMappedLike("right", input)) {
        mOnSwitch = !mOnSwitch;
        updateHelpPrompts();
    }
    return true;
}

void GuiHowToPlay::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    mLogo->render(trans);
    header(trans, mName, _("How To Play"));
    roundRect(trans, 40 * s, 127 * s, 827 * s, 426 * s, 0x1D1930FF, 0x1D1930FF, false, 14 * s);

    auto circle = [&](float x, float y, float r, bool on) {
        roundRect(trans, (x - r) * s, (y - r) * s, 2 * r * s, 2 * r * s, on ? GRAD_A : 0x252139FF,
                  on ? GRAD_B : 0x252139FF, true, r * s);
    };
    auto name = [&](const std::string& id, float x, float y) {
        const auto font = Font::get(19 * s, FONT_BOLD);
        text(trans, fitText(font, mPanel[id], 126 * s), 19 * s, FONT_BOLD, 0xFFFFFFFF, x * s, y * s,
             0.5f);
    };
    const bool stick {mPanel.count("stick") > 0};
    roundRect(trans, 100 * s, 220 * s, 154 * s, 154 * s, 0x2D2846FF, 0x2D2846FF, false, 77 * s);
    circle(177, 297, 40, stick);
    icon(trans, "open_with", 157 * s, 277 * s, 40 * s, stick ? 0xFFFFFFFF : 0x6D678CFF);
    if (stick)
        name("stick", 177, 390);
    const std::tuple<std::string, float, float> places[] {
        {"b1", 380, 233}, {"b2", 511, 216}, {"b3", 641, 216}, {"b7", 772, 216},
        {"b4", 380, 387}, {"b5", 511, 370}, {"b6", 641, 370}, {"b8", 772, 370}};
    for (auto& [id, x, y] : places) {
        const bool on {mPanel.count(id) > 0};
        circle(x, y, 40, on);
        text(trans, Utils::String::toUpper(id), 23 * s, FONT_BOLD, on ? 0xFFFFFFFF : 0x6D678CFF, x * s,
             (y - 17) * s, 0.5f);
        if (on)
            name(id, x, y + 45);
    }
    float x {73 * s};
    for (auto& [keys, does] : mKeys) {
        x += text(trans, keys, 17 * s, FONT_BOLD, 0xFFFFFFFF, x, 492 * s) + 10 * s;
        x += text(trans, does, 17 * s, FONT_REG, SOFT, x, 492 * s) + 36 * s;
    }

    if (!mTips.empty())
        text(trans, _("Good To Know"), 28 * s, FONT_BOLD, 0xFFFFFFFF, 900 * s, 130 * s);
    for (auto& tip : mTips)
        tip->render(trans);

    // Start, and the switch
    if (!mOnSwitch)
        roundRect(trans, 36 * s, 571 * s, 208 * s, 61 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, 15 * s);
    roundRect(trans, 40 * s, 575 * s, 200 * s, 53 * s, GRAD_A, GRAD_B, true, 11 * s);
    icon(trans, "play", 98 * s, 589 * s, 25 * s, 0xFFFFFFFF);
    text(trans, _("Start"), 20 * s, FONT_BOLD, 0xFFFFFFFF, 133 * s, 586 * s);
    mWindow->addHit(trans, 40 * s, 575 * s, 200 * s, 53 * s, [this] {
        mOnSwitch = false;
        accept();
    });
    if (mOnSwitch)
        roundRect(trans, 264 * s, 575 * s, 603 * s, 53 * s, 0x3A3560FF, 0x3A3560FF, false, 11 * s);
    text(trans, _("Show This Before The Game Starts"), 21 * s, FONT_REG, TEXT, 285 * s, 585 * s);
    const unsigned int track {mBefore ? 0x2BB673FFu : 0x3A3750FFu}, knob {mBefore ? 0xFFFFFFFF : 0x8A86A3FF};
    roundRect(trans, 799 * s, 587 * s, 50 * s, 28 * s, track, track, false, 14 * s);
    roundRect(trans, (mBefore ? 825 : 803) * s, 591 * s, 20 * s, 20 * s, knob, knob, false, 10 * s);
    mWindow->addHit(trans, 264 * s, 575 * s, 603 * s, 53 * s, [this] {
        mOnSwitch = true;
        toggle();
    });
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiHowToPlay::getHelpPrompts()
{
    return {HelpPrompt("a", mOnSwitch ? _("change") : _("start")),
            HelpPrompt("x", mBefore ? _("don't show again for this game") : _("show before this game")),
            HelpPrompt("b", _("back"))};
}

// ---- Search -------------------------------------------------------------------------------

GuiGameSearch::GuiGameSearch()
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mZone {Zone::KEYS}
    , mKey {0}
    , mChip {0}
    , mGame {0}
    , mFirst {0}
    , mDx {0}
    , mDy {0}
    , mHeldTime {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    const float s {mScale};
    mLogo = brandLogo(s, mSize.x);
    mTitle = std::make_shared<TextComponent>(_("Search"), Font::get(40 * s, FONT_BLACK), 0xFFFFFFFF);
    mTitle->setPosition(96 * s, 36 * s);
    mTyped = std::make_shared<TextComponent>("", Font::get(23 * s, FONT_BOLD), 0xFFFFFFFF);
    mCount = std::make_shared<TextComponent>("", Font::get(20 * s, FONT_BOLD), 0xFFFFFFFF);
    mCount->setPosition(526 * s, 180 * s);
    for (int i {0}; i < KEYS; ++i)
        mKeyTexts.push_back(std::make_shared<TextComponent>(
            keyName(i), Font::get((i < SPACE ? 20 : 17) * s, i < SPACE ? FONT_BOLD : FONT_REG), TEXT));

    auto chip = [&](const std::string& system, const std::string& label) {
        mChips.push_back(system);
        mChipTexts.push_back(label);
    };
    chip("", _("All"));
    chip("favorites", _("Favorites"));
    for (SystemData* system : GamePages::tabs()) {
        if (system->isCollection() || !system->isGameSystem())
            continue;
        if (!system->getRootFolder()->getFilesRecursive(GAME).empty())
            chip(system->getName(), GamePages::systemLabel(system));
    }
    mAll = GamePages::allGames();
    find();
}

void GuiGameSearch::find()
{
    mFound.clear();
    const std::string text {Utils::String::toLower(mText)};
    const std::string& chip {mChips[mChip]};
    for (FileData* game : mAll) {
        if (chip == "favorites" ? !game->getFavorite() :
                                  !chip.empty() && game->getSystem()->getName() != chip)
            continue;
        if (nameKey(game).find(text) != std::string::npos)
            mFound.push_back(game);
    }
    mGame = 0;
    mFirst = 0;
    mTyped->setText(mText);
    const std::string count {std::to_string(mFound.size())};
    mCount->setText(mFound.empty() ? _("No Games Found") :
                                     count + " " + (mFound.size() == 1 ? _("Game") : _("Games")));
    if (mFound.empty() && mZone == Zone::GAMES)
        mZone = Zone::KEYS;
    showPage();
}

void GuiGameSearch::showPage()
{
    const float s {mScale};
    mTiles.clear();
    for (int i {mFirst}; i < static_cast<int>(mFound.size()) && i < mFirst + GAMES_SHOWN; ++i) {
        FileData* game {mFound[i]};
        const float x {(526 + ((i - mFirst) % GAME_COLUMNS) * 172) * s};
        const float y {(218 + ((i - mFirst) / GAME_COLUMNS) * 214) * s};
        Tile t {game, coverImage(game, 150 * s, 200 * s, 10 * s), nullptr, nullptr};
        if (t.cover)
            t.cover->setPosition(x, y);
        else {
            t.name = std::make_shared<TextComponent>(
                GamePages::title(game), Font::get(15 * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT,
                ALIGN_BOTTOM, glm::ivec2 {0, 0}, glm::vec3 {0.0f}, glm::vec2 {130 * s, 178 * s},
                0x00000000, 1.15f);
            t.name->setPosition(x + 10 * s, y + 10 * s);
            t.system = GamePages::systemLogo(game->getSystem(), {80 * s, 24 * s});
            if (t.system == nullptr)
                t.system = std::make_shared<TextComponent>(
                    GamePages::systemLabel(game->getSystem()), Font::get(12 * s, FONT_REG),
                    0xFFFFFFD0);
            t.system->setPosition(x + 10 * s, y + 12 * s);
        }
        mTiles.push_back(t);
    }
}

void GuiGameSearch::type(const std::string& key)
{
    if (mText.size() >= 24)
        return;
    mText += key;
    find();
}

void GuiGameSearch::erase()
{
    if (mText.empty())
        return;
    mText.pop_back(); // only A-Z, 0-9 and spaces are typed here
    find();
}

void GuiGameSearch::move(int dx, int dy)
{
    if (mZone == Zone::KEYS) {
        const bool wide {mKey >= SPACE};
        if (dy != 0) {
            if (dy > 0 && !wide)
                mKey = mKey + KEY_COLUMNS < SPACE ? mKey + KEY_COLUMNS :
                                                    (mKey % KEY_COLUMNS < 3 ? SPACE : ERASE);
            else if (dy < 0 && wide)
                mKey = mKey == SPACE ? 31 : 34;
            else if (dy < 0 && mKey >= KEY_COLUMNS)
                mKey -= KEY_COLUMNS;
        }
        else if (dx > 0 && (wide ? mKey == ERASE : mKey % KEY_COLUMNS == KEY_COLUMNS - 1))
            mZone = mFound.empty() ? Zone::CHIPS : Zone::GAMES;
        else if (dx > 0 || (wide ? mKey == ERASE : mKey % KEY_COLUMNS > 0))
            mKey += dx;
    }
    else if (mZone == Zone::CHIPS) {
        if (dy > 0)
            mZone = mFound.empty() ? Zone::KEYS : Zone::GAMES;
        else if (dx < 0 && mChip == 0)
            mZone = Zone::KEYS;
        else if (dx != 0 && mChip + dx < static_cast<int>(mChips.size())) {
            mChip += dx;
            find();
        }
    }
    else {
        const int column {(mGame - mFirst) % GAME_COLUMNS};
        const int last {static_cast<int>(mFound.size()) - 1};
        if (dx < 0 && column == 0)
            mZone = Zone::KEYS;
        else if (dy < 0 && mGame < GAME_COLUMNS)
            mZone = Zone::CHIPS;
        else if (dx != 0 && mGame + dx <= last && column + dx < GAME_COLUMNS)
            mGame += dx;
        else if (dy != 0 && (dy < 0 || mGame / GAME_COLUMNS < last / GAME_COLUMNS))
            mGame = std::min(mGame + dy * GAME_COLUMNS, last);
        const int was {mFirst};
        if (mGame < mFirst)
            mFirst -= GAME_COLUMNS;
        if (mGame >= mFirst + GAMES_SHOWN)
            mFirst += GAME_COLUMNS;
        if (mFirst != was)
            showPage();
    }
    updateHelpPrompts();
}

void GuiGameSearch::accept()
{
    if (mZone == Zone::KEYS) {
        if (mKey == ERASE)
            erase();
        else
            type(mKey == SPACE ? " " : keyName(mKey));
    }
    else if (mZone == Zone::GAMES) {
        FileData* game {mFound[mGame]};
        delete this;
        ViewController::getInstance()->triggerGameLaunch(game);
    }
}

bool GuiGameSearch::input(InputConfig* config, Input input)
{
    const bool vertical {config->isMappedLike("up", input) || config->isMappedLike("down", input)};
    const bool sideways {config->isMappedLike("left", input) ||
                         config->isMappedLike("right", input)};
    if (vertical || sideways) {
        mDx = mDy = 0;
        if (input.value != 0) {
            if (vertical)
                mDy = config->isMappedLike("up", input) ? -1 : 1;
            else
                mDx = config->isMappedLike("left", input) ? -1 : 1;
            mHeldTime = -400;
            move(mDx, mDy);
        }
        return true;
    }
    if (input.value == 0)
        return true;
    const bool keyboard {config->getDeviceId() == DEVICE_KEYBOARD && input.type == TYPE_KEY};
    if (keyboard && !mWindow->isPointerPress() && input.id == SDLK_BACKSPACE && !mText.empty())
        erase();
    else if (config->isMappedTo("b", input))
        delete this;
    else if (config->isMappedTo("a", input))
        accept();
    else if (config->isMappedTo("y", input))
        erase();
    else if (config->isMappedTo("x", input)) {
        if (mZone == Zone::GAMES)
            mWindow->pushGui(new GuiGameDetails(mFound[mGame]));
    }
    else if (config->isMappedTo("rightthumbstickclick", input) ||
             config->isMappedTo("leftthumbstickclick", input)) {
        mZone = mZone != Zone::KEYS || mFound.empty() ? Zone::KEYS : Zone::GAMES;
        updateHelpPrompts();
    }
    else if (keyboard && ((input.id >= SDLK_a && input.id <= SDLK_z) ||
                          (input.id >= SDLK_0 && input.id <= SDLK_9)))
        // shortcut: the panel's own keys (Z, 1, 5) keep their button here; on-screen keys type them
        type(Utils::String::toUpper(std::string(1, static_cast<char>(input.id))));
    return true;
}

void GuiGameSearch::update(int deltaTime)
{
    if (mDx != 0 || mDy != 0) {
        mHeldTime += deltaTime;
        while (mHeldTime >= 110) {
            mHeldTime -= 110;
            move(mDx, mDy);
        }
    }
    GuiComponent::update(deltaTime);
}

void GuiGameSearch::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    background(trans, mSize);
    mLogo->render(trans);
    mTitle->render(trans);
    backArrow(trans);

    roundRect(trans, 56 * s, 113 * s, 414 * s, 58 * s, 0x6D5BB8FF, 0x6D5BB8FF, false, 11 * s);
    roundRect(trans, 57.5f * s, 114.5f * s, 411 * s, 55 * s, 0x12111AFF, 0x12111AFF, false, 10 * s);
    mTyped->setPosition(76 * s, 113 * s + (58 * s - mTyped->getSize().y) / 2);
    mTyped->render(trans);
    Renderer::getInstance()->setMatrix(trans);
    Renderer::getInstance()->drawRect(78 * s + (mText.empty() ? 0.0f : mTyped->getSize().x), 128 * s,
                                      2 * s, 28 * s, 0x8E6BE8FF, 0x8E6BE8FF);

    for (int i {0}; i < KEYS; ++i) {
        const bool wide {i >= SPACE};
        const float w {(wide ? 203.0f : 62.0f) * s}, h {52 * s};
        const float x {(56 + (wide ? (i - SPACE) * 211.0f : (i % KEY_COLUMNS) * 70.4f)) * s};
        const float y {(191 + (wide ? 6 : i / KEY_COLUMNS) * 60) * s};
        const bool sel {mZone == Zone::KEYS && i == mKey};
        mWindow->addHit(trans, x, y, w, h, [this, i] {
            mZone = Zone::KEYS;
            mKey = i;
            accept();
            updateHelpPrompts();
        });
        roundRect(trans, x, y, w, h, sel ? GRAD_A : 0x2B2740FF, sel ? GRAD_B : 0x2B2740FF, true,
                  9 * s);
        auto& text = mKeyTexts[i];
        text->setColor(sel ? 0xFFFFFFFF : TEXT);
        text->setPosition(x + (w - text->getSize().x) / 2, y + (h - text->getSize().y) / 2);
        text->render(trans);
    }

    GamePages::renderChips(trans, mChipTexts, mChip, mZone == Zone::CHIPS, 526 * s,
                           mSize.x - 48 * s, 122 * s, [this](int i) {
                               mZone = Zone::CHIPS;
                               mChip = i;
                               find();
                               updateHelpPrompts();
                           });

    mCount->render(trans);
    for (int i {0}; i < static_cast<int>(mTiles.size()); ++i) {
        Tile& t {mTiles[i]};
        const float tx {(526 + (i % GAME_COLUMNS) * 172) * s};
        const float ty {(218 + (i / GAME_COLUMNS) * 214) * s};
        mWindow->addHit(trans, tx, ty, 150 * s, 200 * s, [this, game = mFirst + i] {
            if (mZone == Zone::GAMES && game == mGame) {
                accept(); // the second tap plays it
                return;
            }
            mZone = Zone::GAMES;
            mGame = game;
            updateHelpPrompts();
        });
        if (mZone == Zone::GAMES && mFirst + i == mGame)
            ring(trans, tx, ty, 150 * s, 200 * s, s);
        if (t.cover)
            t.cover->render(trans);
        else {
            tile(trans, t.game, tx, ty, 150 * s, 200 * s, s);
            t.name->render(trans);
            t.system->render(trans);
        }
    }
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiGameSearch::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts {HelpPrompt("b", _("back"))};
    if (mZone == Zone::GAMES) {
        prompts.push_back(HelpPrompt("a", _("play")));
        prompts.push_back(HelpPrompt("x", _("details")));
        prompts.push_back(HelpPrompt("search", _("keys")));
    }
    else {
        if (mZone == Zone::KEYS)
            prompts.push_back(HelpPrompt("a", _("type")));
        prompts.push_back(HelpPrompt("y", _("delete")));
        if (!mFound.empty())
            prompts.push_back(HelpPrompt("search", _("go to games")));
    }
    return prompts;
}
