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
#include "Lists.h"
#include "Players.h"
#include "Settings.h"
#include "Sound.h"
#include "Window.h"
#include "guis/GuiAchievements.h"
#include "guis/GuiDiscs.h"
#include "guis/GuiLists.h"
#include "guis/GuiMore.h"
#include "guis/GuiTeknoArcade.h"
#include "guis/TeknoArcadeStyle.h"
#include "resources/ResourceManager.h"
#include "utils/FileSystemUtil.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"
#include "views/GamelistView.h"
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

    void blurred(const glm::mat4& trans, const std::shared_ptr<ImageComponent>& image, unsigned int shade)
    {
        image->render(trans);
        Renderer::postProcessingParams blur;
        blur.blurPasses = 5;
        blur.blurStrength = 6.0f;
        Renderer::getInstance()->shaderPostprocessing(
            Renderer::Shader::CORE | Renderer::Shader::BLUR_HORIZONTAL | Renderer::Shader::BLUR_VERTICAL, blur);
        Renderer::getInstance()->setMatrix(trans);
        Renderer::getInstance()->drawRect(0.0f, 0.0f, Renderer::getScreenWidth(), Renderer::getScreenHeight(), shade, shade);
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

    float block(const glm::mat4& trans, const std::string& value, float size, unsigned int color, float x,
                float y, float w, float maxHeight)
    {
        if (value.empty())
            return 0.0f;
        const auto font = Font::get(size, FONT_REG);
        TextComponent whole {value, font, color, ALIGN_LEFT, ALIGN_TOP, glm::ivec2 {0, 1},
                             glm::vec3 {x, y, 0.0f}, glm::vec2 {w, 0.0f}};
        if (whole.getSize().y <= maxHeight) {
            whole.render(trans);
            return whole.getSize().y;
        }
        // a text that is cut is one paragraph: the engine doesn't count line breaks against the height
        std::string flat;
        for (const char c : value) {
            const bool gap {c == ' ' || c == '\n' || c == '\r' || c == '\t'};
            if (!gap)
                flat += c;
            else if (!flat.empty() && flat.back() != ' ')
                flat += ' ';
        }
        TextComponent cut {flat, font, color, ALIGN_LEFT, ALIGN_TOP, glm::ivec2 {0, 0},
                           glm::vec3 {x, y, 0.0f}, glm::vec2 {w, maxHeight}};
        cut.render(trans);
        return maxHeight;
    }

    void toggle(const glm::mat4& trans, bool on, float right, float middle)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        const float w {52 * s}, h {32 * s}, knob {26 * s};
        const unsigned int color {on ? 0x2FA56CFFu : 0x55506EFFu};
        roundRect(trans, right - w, middle - h / 2, w, h, color, color, false, h / 2);
        roundRect(trans, on ? right - knob - 3 * s : right - w + 3 * s, middle - knob / 2, knob, knob,
                  0xFFFFFFFF, 0xFFFFFFFF, false, knob / 2);
    }

    void pill(const glm::mat4& trans, const std::string& iconName, const std::string& label, float x, float y,
              float w, float h, unsigned int from, unsigned int to, bool chosen, unsigned int ink)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        if (chosen)
            roundRect(trans, x - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF, false,
                      h / 2 + 4 * s);
        roundRect(trans, x, y, w, h, from, to, true, h / 2);
        const float size {std::min(h * 0.42f, 19 * s)}, mark {iconName.empty() ? 0.0f : size * 1.15f};
        const float gap {iconName.empty() || label.empty() ? 0.0f : 11 * s};
        const auto font = Font::get(size, FONT_BOLD);
        const float words {label.empty() ? 0.0f : font->sizeText(label).x};
        const float left {x + (w - words - mark - gap) / 2};
        if (!iconName.empty())
            icon(trans, iconName, left, y + (h - mark) / 2, mark, ink);
        if (!label.empty())
            text(trans, label, size, FONT_BOLD, ink, left + mark + gap, y + (h - font->getHeight(1.5f)) / 2);
    }

    void backArrow(const glm::mat4& trans, float x, float y)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        roundRect(trans, x * s, y * s, 40 * s, 40 * s, 0x3A3560FF, 0x3A3560FF, false, 20 * s);
        icon(trans, "arrow_back", (x + 8.5f) * s, (y + 8.5f) * s, 23 * s, 0xFFFFFFFF);
        Window::getInstance()->addHit(trans, (x - 8) * s, (y - 8) * s, 56 * s, 56 * s,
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
            return _("Recents");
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

    std::string rating(FileData* game)
    {
        const float value {game->getSourceFileData()->metadata.getFloat("rating") * 5.0f};
        if (value <= 0.0f)
            return "";
        const int tenths {static_cast<int>(std::min(value, 5.0f) * 10.0f + 0.5f)};
        return std::to_string(tenths / 10) + "." + std::to_string(tenths % 10);
    }

    void card(const glm::mat4& trans, float x, float y, float w, float h)
    {
        roundRect(trans, x, y, w, h, 0xFFFFFF24, 0xFFFFFF16, false,
                  22 * Renderer::getScreenHeight() / 720.0f);
    }

    void renderFacts(const glm::mat4& trans, FileData* game, float x, float middle, float width)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        FileData* source {game->getSourceFileData()};
        const std::string developer {source->metadata.get("developer")};
        const std::string players {source->metadata.get("players")};
        const std::string stars {rating(game)};
        std::string count;
        if (!players.empty() && players != "unknown")
            count = players + " " + (players == "1" ? _("Player") : _("Players"));

        static std::string builtFor;
        static std::shared_ptr<ImageComponent> logo;
        static std::string line;
        static float lineWidth;
        const auto font = Font::get(16.5f * s, FONT_REG);
        const float gap {14 * s};
        const float starsWidth {stars.empty() ? 0.0f : 20 * s + font->sizeText(stars).x};
        const std::string key {source->getSystem()->getName() + developer + count + stars + std::to_string(s)};
        if (builtFor != key) {
            builtFor = key;
            logo = systemLogo(source->getSystem(), {88 * s, 26 * s});
            line = logo == nullptr ? systemLabel(source->getSystem()) : "";
            auto add = [](const std::string& part) { line += (line.empty() || part.empty() ? "" : DOT) + part; };
            const std::string maker {developer == "unknown" ? "" : developer};
            const float room {width - (logo == nullptr ? 0.0f : logo->getSize().x + gap) -
                              (stars.empty() ? 0.0f : starsWidth + gap) -
                              font->sizeText(line + (count.empty() ? "" : DOT + count) + (line.empty() ? "" : DOT)).x};
            add(maker.empty() ? "" : fitText(font, maker, room));
            add(count);
            lineWidth = line.empty() ? 0.0f : font->sizeText(line).x;
        }
        float total {0.0f};
        for (float part : {logo == nullptr ? 0.0f : logo->getSize().x, lineWidth, starsWidth})
            if (part > 0.0f)
                total += part + (total > 0.0f ? gap : 0.0f);
        x -= total / 2;
        if (logo != nullptr) {
            logo->setPosition(x, middle - logo->getSize().y / 2);
            logo->render(trans);
            x += logo->getSize().x + gap;
        }
        const float top {middle - font->getHeight(1.5f) / 2};
        if (!line.empty())
            x += text(trans, line, 16.5f * s, FONT_REG, SOFT, x, top) + gap;
        if (!stars.empty()) {
            icon(trans, "star", x, middle - 8.5f * s, 16 * s, 0xFFC05CFF);
            text(trans, stars, 16.5f * s, FONT_BOLD, 0xFFFFFFFF, x + 20 * s, top);
        }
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
        for (const std::string name : {"all", "recent", "favorites", "windows-arcade"})
            for (SystemData* system : SystemData::sSystemVector)
                if (system->getName() == name)
                    front.push_back(system);
        for (SystemData* system : SystemData::sSystemVector)
            if (system->getName() != "teknoarcade" &&
                std::find(front.cbegin(), front.cend(), system) == front.cend())
                rest.push_back(system);
        front.insert(front.end(), rest.begin(), rest.end());
        return front;
    }

    std::vector<Tab> libraryTabs()
    {
        std::vector<Tab> out;
        SystemData* games {nullptr};
        size_t after {0}; // the last of All Games, Recents and Favorites
        for (SystemData* system : tabs()) {
            out.push_back({system, ""});
            if (system->getName() == "all")
                games = system;
            if (system->getName() == "all" || system->getName() == "recent" || system->getName() == "favorites")
                after = out.size();
        }
        if (games != nullptr)
            for (const auto& list : Lists::all())
                out.insert(out.begin() + after++, {games, list.id});
        return out;
    }

    int tabPlace(const std::vector<Tab>& all, SystemData* system)
    {
        const std::string& list {Lists::shown()};
        for (size_t i {0}; i < all.size(); ++i)
            if (all[i].system == system &&
                all[i].list == (system != nullptr && system->getName() == "all" ? list : ""))
                return static_cast<int>(i);
        return -1;
    }

    void openTab(const Tab& tab)
    {
        if (tab.system != nullptr)
            Lists::show(tab.list);
        openTab(tab.system);
    }

    void stepTab(SystemData* from, int dir)
    {
        std::vector<Tab> all {libraryTabs()};
        all.insert(all.begin(), {nullptr, ""}); // Home
        const int count {static_cast<int>(all.size())};
        openTab(all[(std::max(0, tabPlace(all, from)) + dir + count) % count]);
    }

    void relist()
    {
        ViewController* view {ViewController::getInstance()};
        if (active() && view->getState().viewing == ViewController::ViewMode::GAMELIST)
            view->getGamelistView(view->getState().getSystem())->relist();
    }

    std::vector<FileData*> listed()
    {
        ViewController* view {ViewController::getInstance()};
        if (view->getState().viewing != ViewController::ViewMode::GAMELIST)
            return {};
        return view->getGamelistView(view->getState().getSystem())->listed();
    }

    void renderSystems(const glm::mat4& trans, SystemData* current, bool focused, bool onFilter)
    {
        const float s {Renderer::getScreenHeight() / 720.0f};
        const float y {92 * s}, h {38 * s}, right {824 * s};
        const auto font = Font::get(16 * s, FONT_BOLD);
        // Filter comes first and stays there
        const int filters {Lists::filters()};
        const std::string word {_("Filter") + (filters > 0 ? " " + std::to_string(filters) : "")};
        const float filterW {font->sizeText(word).x + 56 * s}, left {48 * s + filterW + 9 * s};
        {
            const float x {48 * s};
            const bool lit {onFilter || filters > 0};
            if (onFilter)
                roundRect(trans, x - 3 * s, y - 3 * s, filterW + 6 * s, h + 6 * s, 0xFFFFFFFF, 0xFFFFFFFF, false, h / 2 + 3 * s);
            roundRect(trans, x, y, filterW, h, lit ? GRAD_A : 0xFFFFFF20, lit ? GRAD_B : 0xFFFFFF20, true, h / 2);
            GamePages::icon(trans, "tune", x + 15 * s, y + 10 * s, 18 * s, 0xFFFFFFFF);
            text(trans, word, 16 * s, FONT_BOLD, 0xFFFFFFFF, x + 40 * s, y + (h - font->getHeight(1.5f)) / 2);
            Window::getInstance()->addHit(trans, x, y, filterW, h, [] {
                GamePages::sound(SELECTSOUND);
                Window::getInstance()->pushGui(new GuiLibraryFilter());
            });
        }
        struct Chip {
            Tab tab;
            bool on;
            std::shared_ptr<GuiComponent> face;
            float x, w;
        };
        static std::map<std::string, std::shared_ptr<GuiComponent>> faces;
        static float builtFor {0.0f};
        if (builtFor != s) {
            faces.clear();
            builtFor = s;
        }
        auto mark = [](const Tab& tab) -> std::string {
            const std::string& name {tab.system->getName()};
            return !tab.list.empty() ? "label" : name == "recent" ? "schedule" : name == "favorites" ? "heart" : "";
        };
        const std::vector<Tab> all {libraryTabs()};
        const int here {tabPlace(all, current)};
        std::vector<Chip> chips;
        float x {left}, shift {0.0f};
        for (const Tab& tab : all) {
            const std::string name {tab.list.empty() ? "" : Lists::find(tab.list)->name};
            auto& face = faces[tab.list.empty() ? tab.system->getName() : "\n" + name];
            if (!face) {
                auto logo = tab.list.empty() ? systemLogo(tab.system, {92 * s, 22 * s}) : nullptr;
                if (logo)
                    face = logo;
                else
                    face = std::make_shared<TextComponent>(tab.list.empty() ? systemLabel(tab.system) : name, font, 0xFFFFFFFF);
            }
            const float w {face->getSize().x + (mark(tab).empty() ? 30 : 54) * s};
            const bool on {static_cast<int>(chips.size()) == here};
            chips.push_back({tab, on, face, x, w});
            if (on && x + w > right - 70 * s)
                shift = x + w - (right - 70 * s); // keep it in view, and a bit of the next one
            x += w + 9 * s;
        }
        shift = std::min(shift, std::max(0.0f, x - 9 * s - right));
        const float clipLeft {left - 5 * s}, clipRight {right + 5 * s};
        Renderer::getInstance()->pushClipRect(
            glm::ivec2 {static_cast<int>(trans[3].x + clipLeft), static_cast<int>(trans[3].y + y - 5 * s)},
            glm::ivec2 {static_cast<int>(clipRight - clipLeft), static_cast<int>(h + 10 * s)});
        for (const Chip& chip : chips) {
            const float cx {chip.x - shift};
            if (cx + chip.w < clipLeft || cx > clipRight)
                continue;
            const bool on {chip.on};
            if (on && focused)
                roundRect(trans, cx - 3 * s, y - 3 * s, chip.w + 6 * s, h + 6 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                          false, h / 2 + 3 * s);
            const unsigned int from {on && focused ? GRAD_A : on ? 0x6E6890FF : 0xFFFFFF20};
            const unsigned int to {on && focused ? GRAD_B : on ? 0x6E6890FF : 0xFFFFFF20};
            roundRect(trans, cx, y, chip.w, h, from, to, true, h / 2);
            chip.face->setOpacity(on ? 1.0f : 0.82f);
            const std::string icon {mark(chip.tab)};
            if (!icon.empty())
                GamePages::icon(trans, icon, cx + 14 * s, y + 10 * s, 18 * s, on ? 0xFFFFFFFF : 0xFFFFFFD1);
            chip.face->setPosition(icon.empty() ? cx + (chip.w - chip.face->getSize().x) / 2 : cx + 38 * s,
                                   y + (h - chip.face->getSize().y) / 2);
            chip.face->render(trans);
            Window::getInstance()->addHit(
                trans, cx, y, chip.w, h,
                [tab = chip.tab, on] {
                    if (on)
                        return;
                    GamePages::sound(QUICKSYSSELECTSOUND);
                    openTab(tab);
                },
                nullptr, {trans[3].x + clipLeft, trans[3].y, trans[3].x + clipRight, trans[3].y + y + h});
        }
        Renderer::getInstance()->popClipRect();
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
        // the discs of one copy are one version: its playlist, else the disc asked for, else the first
        std::map<std::string, FileData*> copies;
        for (FileData* file : all) {
            FileData*& kept {copies[Discs::whole(file)]};
            if (kept == nullptr || (Discs::isDisc(kept) && (!Discs::isDisc(file) || file == source)))
                kept = file;
        }
        all.erase(std::remove_if(all.begin(), all.end(),
                                 [&copies](FileData* file) {
                                     return Discs::isDisc(file) && copies[Discs::whole(file)] != file;
                                 }),
                  all.end());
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
            if (const bool disc {Discs::isDisc(a)}; disc != Discs::isDisc(b)) // all of its discs before one of them
                return !disc;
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
            const int count {counts[shown] + (Discs::isDisc(file) || Discs::isDisc(shown) ? 0 : 1)};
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
    , mAskIn {0}
    , mPatchesOn {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    mVersion = std::find(mVersions.cbegin(), mVersions.cend(), game->getSourceFileData()) -
               mVersions.cbegin();
    if (mVersion == mVersions.size()) // one of the discs of a playlist
        for (mVersion = 0; mVersion + 1 < mVersions.size() &&
                           Discs::whole(mVersions[mVersion]) != Discs::whole(game);)
            ++mVersion;
    mButtons = {{Action::PLAY, "play", _("Play")}, {Action::LISTS, "label", _("My Lists")}};
    if (!Settings::getInstance()->getString("TeknoArcadeCommand").empty()) {
        mButtons.push_back({Action::SETTINGS, "tune", _("Settings")});
        mButtons.push_back({Action::CONTROLS, "sports_esports", _("Controls")});
        mButtons.push_back({Action::HOWTO, "help", _("How To Play")});
        mButtons.push_back({Action::PATCHES, "extension", _("Patches")});
    }
    mButtons.push_back({Action::MORE, "expand_more", _("More")});
    if (mVersions.size() > 1)
        mButtons.push_back({Action::VERSION, "", _("Version")});
    refresh();
}

void GuiGameDetails::refresh()
{
    const float s {mScale};
    FileData* game {mVersions[mVersion]};
    // the game's logo, or its name: smaller on two lines when it is too long for one
    const std::string name {GamePages::title(game)};
    const std::string logo {game->getMarqueePath()};
    if (!logo.empty()) {
        auto image = std::make_shared<ImageComponent>();
        image->setLinearInterpolation(true);
        image->setMipmapping(true);
        image->setMaxSize(400 * s, 140 * s);
        image->setImage(logo);
        image->setPosition(56 * s, 194 * s - image->getSize().y);
        mTitle = image;
    }
    else {
        const bool wide {Font::get(54 * s, FONT_BLACK)->sizeText(name).x > 660 * s};
        mTitle = std::make_shared<TextComponent>(
            name, Font::get((wide ? 40 : 54) * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_BOTTOM,
            glm::ivec2 {0, 0}, glm::vec3 {56 * s, 64 * s, 0.0f}, glm::vec2 {680 * s, 134 * s},
            0x00000000, 1.15f);
    }

    // The cover is shown whole, as high as the screen; a wide one, and the colored tile of a game
    // without one, as a card.
    mCover = nullptr;
    mCoverName = nullptr;
    if (!game->getCoverPath().empty()) {
        mCover = std::make_shared<ImageComponent>();
        mCover->setLinearInterpolation(true);
        mCover->setMipmapping(true);
        mCover->setMaxSize({mSize.x, mSize.y});
        mCover->setImage(game->getCoverPath());
    }
    else {
        mCoverName = std::make_shared<TextComponent>(
            name, Font::get(30 * s, FONT_BLACK), 0xFFFFFFFF, ALIGN_LEFT, ALIGN_BOTTOM, glm::ivec2 {0, 0},
            glm::vec3 {874 * s, 110 * s, 0.0f}, glm::vec2 {272 * s, 379 * s}, 0x00000000, 1.15f);
    }
    mBackdrop = coverImage(game, mSize.x, mSize.y, 0.0f);
    mSystem = systemLogo(game->getSystem(), {92 * s, 28 * s});

    mTags.clear();
    const std::string genre {Utils::String::replace(game->metadata.get("genre"), "/", ",")};
    for (const std::string& list : {genre, game->metadata.get("developer")})
        for (const std::string& part : list == genre ? Utils::String::delimitedStringToVector(list, ",") :
                                                       std::vector<std::string> {list}) {
            const std::string tag {Utils::String::trim(part)};
            if (!tag.empty() && tag != "unknown" && mTags.size() < 4 &&
                std::find(mTags.cbegin(), mTags.cend(), tag) == mTags.cend())
                mTags.push_back(tag);
        }
    mAsked = mAskedWon = nullptr;
    if (mAchievements != nullptr) { // another copy may have others
        const int at {row() + 1};
        mCursor -= mCursor > at;
        mButtons.erase(mButtons.begin() + at);
        mAchievements = nullptr;
    }
    mPatchesOn = 0;
    mAskIn = 400;
}

void GuiGameDetails::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    if (mAskIn > 0 && (mAskIn -= deltaTime) <= 0 &&
        !Settings::getInstance()->getString("TeknoArcadeCommand").empty()) {
        mAsked = GuiTeknoArcade::askLater("romaddons/" + mVersions[mVersion]->getPath());
        mAskedWon = GuiTeknoArcade::askLater("romcheevos/" + mVersions[mVersion]->getPath());
    }
    if (mAsked != nullptr && mAsked->done) {
        mPatchesOn = 0;
        const auto& reply = mAsked->reply;
        if (mAsked->ok && reply.HasMember("patches") && reply["patches"].HasMember("items"))
            for (auto& item : reply["patches"]["items"].GetArray())
                mPatchesOn += item.HasMember("state") && item["state"].IsString() &&
                              std::string {item["state"].GetString()} == "on";
        mAsked = nullptr;
    }
    if (mAskedWon != nullptr && mAskedWon->done) {
        const auto& reply = mAskedWon->reply;
        if (mAskedWon->ok && Titles::text(reply, "state") == "ok" && mAchievements == nullptr) {
            const int at {row() + 1};
            mButtons.insert(mButtons.begin() + at, {Action::ACHIEVEMENTS, "", _("Achievements")});
            mCursor += mCursor >= at;
        }
        if (mAskedWon->ok && Titles::text(reply, "state") == "ok")
            mAchievements = mAskedWon;
        mAskedWon = nullptr;
    }
}

int GuiGameDetails::row() const
{
    int count {0};
    while (mButtons[count].action != Action::MORE)
        ++count;
    return count;
}

void GuiGameDetails::setVersion(int dir)
{
    mVersion = (mVersion + mVersions.size() + dir) % mVersions.size();
    refresh();
}

void GuiGameDetails::accept()
{
    FileData* game {mVersions[mVersion]};
    switch (mButtons[mCursor].action) {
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
        case Action::PATCHES: {
            mAskIn = 1; // count them again once that page is closed: update() runs only for the top one
            GuiTeknoArcade::open("romaddons/" + game->getPath());
            break;
        }
        case Action::CONTROLS: {
            GuiTeknoArcade::open("romkeys/" + game->getPath());
            break;
        }
        case Action::LISTS: {
            mWindow->pushGui(new GuiMyLists(game, this));
            break;
        }
        case Action::ACHIEVEMENTS: {
            mWindow->pushGui(new GuiAchievements(game, mAchievements));
            break;
        }
        case Action::MORE: {
            mWindow->pushGui(new GuiMore(game));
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
    if (config->isMappedTo("y", input)) {
        sound(SELECTSOUND);
        CollectionSystemsManager::getInstance()->toggleGameInCollection(mVersions[mVersion]);
        ViewController::getInstance()->onFileChanged(mVersions[mVersion], true);
        return true;
    }
    int dx, dy;
    if (!direction(config, input, dx, dy))
        return true;
    sound(SCROLLSOUND);
    const int row {this->row()}, last {static_cast<int>(mButtons.size()) - 1};
    if (mCursor >= row) { // on More, Achievements or Version
        const bool version {mButtons[mCursor].action == Action::VERSION};
        if (dy < 0)
            mCursor = 0;
        else if (version && dx != 0)
            setVersion(dx);
        else if (version && dy > 0)
            mCursor = row;
        else
            mCursor = std::clamp(mCursor + dx, row, last);
    }
    else if (dy > 0)
        mCursor = row;
    else
        mCursor = std::clamp(mCursor + dx, 0, row - 1);
    updateHelpPrompts();
    return true;
}

void GamePages::renderPageCover(const glm::mat4& trans, const std::shared_ptr<ImageComponent>& backdrop,
                                const std::shared_ptr<ImageComponent>& cover)
{
    const glm::vec2 size {Renderer::getScreenWidth(), Renderer::getScreenHeight()};
    const float s {size.y / 720.0f};
    auto renderer = Renderer::getInstance();
    if (backdrop) {
        // the cover out of focus behind the page, dark where the text is
        backdrop->setPosition(0.0f, 0.0f);
        blurred(trans, backdrop, 0x0D0C1298);
        renderer->drawRect(0.0f, 0.0f, size.x * 0.32f, size.y, 0x0D0C12F4, 0x0D0C12F4);
        renderer->drawRect(size.x * 0.32f, 0.0f, size.x * 0.4f, size.y, 0x0D0C12F4, 0x0D0C1200, true);
    }
    if (cover) {
        const float w {cover->getSize().x}, h {cover->getSize().y};
        if (w >= size.y * 0.9f) { // a wide one
            const float share {420 * s / std::max(w, h)};
            const glm::mat4 little {glm::scale(
                glm::translate(trans, glm::round(glm::vec3 {1010 * s - w * share / 2, 300 * s - h * share / 2, 0.0f})),
                glm::vec3 {share, share, 1.0f})};
            cover->setPosition(0.0f, 0.0f);
            cover->setCornerRadius(16 * s);
            cover->render(little);
        }
        else {
            // its left edge fades into the picture behind it: slices of it, each less see-through
            cover->setPosition(size.x - w, (size.y - h) / 2);
            const float slice {std::max(1.0f, std::round(2 * s))};
            const int slices {static_cast<int>(w * 0.36f / slice)};
            for (int i {0}; i <= slices; ++i) {
                const float from {std::round(size.x - w) + i * slice};
                renderer->pushClipRect(
                    glm::ivec2 {static_cast<int>(trans[3].x + from), static_cast<int>(trans[3].y)},
                    glm::ivec2 {static_cast<int>(i == slices ? size.x - from : slice), static_cast<int>(size.y)});
                const float share {static_cast<float>(i + 1) / (slices + 1)};
                cover->setOpacity(share * share * (3.0f - 2.0f * share));
                cover->render(trans);
                renderer->popClipRect();
            }
        }
    }
    // for the buttons' names at the bottom
    renderer->setMatrix(trans);
    renderer->drawRect(0.0f, size.y * 0.8f, size.x, size.y * 0.2f, 0x0D0C1200, 0x0D0C12D0);
}

float GamePages::moreButton(const glm::mat4& trans, float x, float y, bool on)
{
    const float s {Renderer::getScreenHeight() / 720.0f}, h {46 * s};
    const auto font = Font::get(18 * s, FONT_BOLD);
    const std::string label {_("More")};
    const float w {font->sizeText(label).x + 66 * s}, line {(on ? 4 : 1.5f) * s};
    const unsigned int edge {on ? 0xFFFFFFFFu : 0xFFFFFF90u};
    roundRect(trans, x - line, y - line, w + 2 * line, h + 2 * line, edge, edge, false, h / 2 + line);
    roundRect(trans, x, y, w, h, on ? GRAD_A : 0x171425FF, on ? GRAD_B : 0x171425FF, true, h / 2);
    text(trans, label, 18 * s, FONT_BOLD, 0xFFFFFFFF, x + 23 * s, y + (h - font->getHeight(1.5f)) / 2);
    icon(trans, "expand_more", x + w - 39 * s, y + 12 * s, 22 * s, 0xFFFFFFFF);
    return w;
}

void GuiGameDetails::renderButtons(const glm::mat4& trans)
{
    const float s {mScale};
    FileData* game {mVersions[mVersion]};
    float x {356 * s}; // of the next round button's middle
    float below {56 * s}; // where the next one under Play starts
    for (int i {0}; i < static_cast<int>(mButtons.size()); ++i) {
        const Button& button {mButtons[i]};
        const bool on {i == mCursor};
        auto click = [this, i] {
            mCursor = i;
            accept();
        };
        auto hover = [this, i] {
            if (mCursor == i)
                return;
            mCursor = i;
            updateHelpPrompts();
        };
        if (button.action == Action::PLAY) {
            const float left {56 * s}, y {466 * s}, w {228 * s}, h {70 * s};
            if (on)
                roundRect(trans, left - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                          false, h / 2 + 4 * s);
            roundRect(trans, left, y, w, h, GRAD_A, GRAD_B, true, h / 2);
            icon(trans, button.icon, left + 28 * s, y + 20 * s, 30 * s, 0xFFFFFFFF);
            text(trans, button.label, 22 * s, FONT_BOLD, 0xFFFFFFFF, left + 70 * s, y + 9 * s);
            text(trans, Utils::Localization::capitalizeWords(lastPlayed(game)), 14 * s, FONT_REG,
                 0xFFFFFFFF, left + 70 * s, y + 38 * s);
            mWindow->addHit(trans, left, y, w, h, click, hover);
            continue;
        }
        if (button.action == Action::MORE) {
            const float left {56 * s}, y {594 * s}, h {46 * s}, w {moreButton(trans, left, y, on)};
            if (mVersions.size() == 1 && mAchievements == nullptr)
                text(trans, _("Related Games, Trailers, Screenshots"), 16 * s, FONT_REG, DIM, left + w + 20 * s, y + 11 * s);
            mWindow->addHit(trans, left, y, w, h, click, hover);
            below = left + w + 19 * s;
            continue;
        }
        if (button.action == Action::ACHIEVEMENTS) {
            const auto& reply = mAchievements->reply;
            const int won {reply["won"].GetInt()}, total {std::max(1, reply["total"].GetInt())};
            const auto font = Font::get(18 * s, FONT_BOLD), thin = Font::get(17 * s, FONT_REG);
            const std::string count {std::to_string(won) + " " + _("Of") + " " + std::to_string(total)};
            const float label {font->sizeText(button.label).x}, bar {mVersions.size() > 1 ? 60 * s : 130 * s};
            const float y {594 * s}, h {46 * s}, w {label + bar + thin->sizeText(count).x + 72 * s}, line {(on ? 4 : 1.5f) * s};
            const unsigned int edge {on ? 0xFFFFFFFFu : 0xFFFFFF90u};
            roundRect(trans, below - line, y - line, w + 2 * line, h + 2 * line, edge, edge, false, h / 2 + line);
            roundRect(trans, below, y, w, h, on ? GRAD_A : 0x171425FF, on ? GRAD_B : 0x171425FF, true, h / 2);
            text(trans, button.label, 18 * s, FONT_BOLD, 0xFFFFFFFF, below + 23 * s, y + (h - font->getHeight(1.5f)) / 2);
            const float left {below + label + 36 * s}, high {8 * s};
            roundRect(trans, left, y + (h - high) / 2, bar, high, 0xFFFFFF38, 0xFFFFFF38, false, high / 2);
            if (won > 0)
                roundRect(trans, left, y + (h - high) / 2, std::max(high, bar * won / total), high, 0xFFC05CFF, 0xFFC05CFF, false, high / 2);
            text(trans, count, 17 * s, FONT_REG, 0xFFFFFFFF, left + bar + 13 * s, y + (h - thin->getHeight(1.5f)) / 2);
            mWindow->addHit(trans, below, y, w, h, click, hover);
            below += w + 14 * s;
            continue;
        }
        if (button.action == Action::VERSION) {
            const auto font = Font::get(17 * s, FONT_BOLD);
            const std::string value {fitText(font, game->getDisplayName(), (mAchievements == nullptr ? 330 : 170) * s)};
            const float label {font->sizeText(button.label).x};
            const float left {below}, y {594 * s}, h {46 * s};
            const float w {label + font->sizeText(value).x + 118 * s};
            if (on)
                roundRect(trans, left - 4 * s, y - 4 * s, w + 8 * s, h + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                          false, h / 2 + 4 * s);
            roundRect(trans, left, y, w, h, 0x2C2845FF, 0x2C2845FF, false, h / 2);
            const float textY {y + (h - font->getHeight(1.5f)) / 2};
            text(trans, button.label, 17 * s, FONT_REG, DIM, left + 22 * s, textY);
            icon(trans, "chevron_left", left + label + 34 * s, y + 13 * s, 20 * s, 0xFFFFFFFF);
            text(trans, value, 17 * s, FONT_BOLD, 0xFFFFFFFF, left + label + 60 * s, textY);
            icon(trans, "chevron_right", left + w - 40 * s, y + 13 * s, 20 * s, 0xFFFFFFFF);
            mWindow->addHit(trans, left, y, w, h, click, hover);
            continue;
        }
        const float size {60 * s}, left {x - size / 2}, y {471 * s};
        if (on)
            roundRect(trans, left - 4 * s, y - 4 * s, size + 8 * s, size + 8 * s, 0xFFFFFFFF, 0xFFFFFFFF,
                      false, size / 2 + 4 * s);
        else
            roundRect(trans, left - s, y - s, size + 2 * s, size + 2 * s, 0xFFFFFF50, 0xFFFFFF50, false,
                      size / 2 + s);
        roundRect(trans, left, y, size, size, on ? GRAD_A : 0x26223AFF, on ? GRAD_B : 0x26223AFF, true, size / 2);
        icon(trans, button.icon, x - 13 * s, y + (size - 26 * s) / 2, 26 * s, 0xFFFFFFFF);
        text(trans, button.label, 15 * s, FONT_BOLD, 0xFFFFFFFF, x, y + 68 * s, 0.5f);
        if (button.action == Action::PATCHES && mPatchesOn > 0) {
            roundRect(trans, left + 42 * s, y - 4 * s, 22 * s, 22 * s, 0x2FA56CFF, 0x2FA56CFF, false, 11 * s);
            text(trans, std::to_string(mPatchesOn), 13 * s, FONT_BOLD, 0xFFFFFFFF, left + 53 * s, y - 3 * s, 0.5f);
        }
        mWindow->addHit(trans, x - 46 * s, y, 92 * s, 94 * s, click, hover);
        x += 97 * s;
    }
}

void GuiGameDetails::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    const glm::mat4 trans {parentTrans * getTransform()};
    FileData* game {mVersions[mVersion]};
    background(trans, mSize);
    renderPageCover(trans, mBackdrop, mCover);
    if (!mCover) {
        tile(trans, game, 850 * s, 86 * s, 320 * s, 427 * s, s);
        mCoverName->render(trans);
    }
    mTitle->render(trans);

    // system, year, players and rating
    const float middle {240 * s}, gap {18 * s};
    const auto font = Font::get(18 * s, FONT_REG);
    const float top {middle - font->getHeight(1.5f) / 2};
    float x {56 * s};
    if (mSystem) {
        mSystem->setPosition(x, middle - mSystem->getSize().y / 2);
        mSystem->render(trans);
        x += mSystem->getSize().x + gap;
    }
    else
        x += text(trans, systemLabel(game->getSystem()), 18 * s, FONT_BOLD, 0xFFFFFFFF, x, top) + gap;
    const std::string year {game->metadata.get("releasedate").substr(0, 4)};
    if (year.size() == 4 && year != "1970" && year != "0000")
        x += text(trans, year, 18 * s, FONT_BOLD, 0xFFFFFFFF, x, top) + gap;
    const std::string players {game->metadata.get("players")};
    if (!players.empty() && players != "unknown")
        x += text(trans, players + " " + (players == "1" ? _("Player") : _("Players")), 18 * s, FONT_REG,
                  TEXT, x, top) + gap;
    if (const std::string stars {rating(game)}; !stars.empty()) {
        icon(trans, "star", x, middle - 9.5f * s, 18 * s, 0xFFC05CFF);
        x += 23 * s + text(trans, stars, 18 * s, FONT_BOLD, 0xFFFFFFFF, x + 23 * s, top) + gap;
    }
    if (game->getFavorite()) {
        icon(trans, "heart", x, middle - 11 * s, 22 * s, 0xFFFFFFFF);
        x += 22 * s + gap;
    }
    if (const int status {Lists::status(game)}; status != Lists::NOT_SET) {
        const float w {Font::get(14 * s, FONT_BOLD)->sizeText(Lists::statusName(status)).x + 28 * s};
        roundRect(trans, x, middle - 14 * s, w, 28 * s, Lists::statusColor(status), Lists::statusColor(status), false, 14 * s);
        text(trans, Lists::statusName(status), 14 * s, FONT_BOLD, 0xFFFFFFFF, x + 14 * s,
             middle - Font::get(14 * s, FONT_BOLD)->getHeight(1.5f) / 2);
    }

    const std::string about {game->metadata.get("desc")};
    const float high {block(trans, about.empty() ? _("No description yet. Settings > Games > Logos And "
                                                     "Descriptions downloads them.") :
                                                   about,
                            17.5f * s, TEXT, 56 * s, 270 * s, 610 * s, 108 * s)};
    x = 56 * s;
    const auto little = Font::get(15 * s, FONT_REG);
    for (const std::string& tag : mTags) {
        const float w {little->sizeText(tag).x + 26 * s}, y {286 * s + high};
        if (x + w > 700 * s)
            break;
        roundRect(trans, x, y, w, 30 * s, 0xFFFFFF24, 0xFFFFFF24, false, 15 * s);
        text(trans, tag, 15 * s, FONT_REG, TEXT, x + 13 * s, y + (30 * s - little->getHeight(1.5f)) / 2);
        x += w + 8 * s;
    }
    renderButtons(trans);
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiGameDetails::getHelpPrompts()
{
    std::vector<HelpPrompt> prompts;
    if (mButtons[mCursor].action == Action::VERSION)
        prompts.push_back(HelpPrompt("a", _("next version")));
    else
        prompts.push_back(HelpPrompt("a", mCursor == 0 ? _("play") : _("ok")));
    prompts.push_back(HelpPrompt("y", _("favorite")));
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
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
