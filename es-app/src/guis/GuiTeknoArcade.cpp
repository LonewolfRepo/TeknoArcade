//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiTeknoArcade.cpp
//
//  TeknoArcade's Settings pages drawn as this menu's own lists (see GuiTeknoArcade.h).
//

#if defined(_WIN64)
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

#include "guis/GuiTeknoArcade.h"
#include "guis/TeknoArcadeStyle.h"

#include "FileData.h"
#include "Log.h"
#include "PlatformId.h"
#include "Players.h"
#include "Settings.h"
#include "SystemData.h"
#include "Window.h"
#include "renderers/Renderer.h"
#include "components/TextComponent.h"
#include "guis/GuiDiscover.h"
#include "guis/GuiAddons.h"
#include "guis/GuiPatches.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiDetectDevice.h"
#include "guis/GuiMsgBox.h"
#include "guis/GuiPicturePicker.h"
#include "guis/GuiScraperMulti.h"
#include "guis/GuiWhichGame.h"
#include "guis/GuiSettingsPages.h"
#include "guis/GuiTextEditKeyboardPopup.h"
#include "resources/ResourceManager.h"
#include "utils/FileSystemUtil.h"
#include "utils/PlatformUtil.h"
#include "utils/StringUtil.h"

#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>

#include <SDL2/SDL.h>

#if !defined(_WIN64)
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>
extern char** environ;
#endif

#include <algorithm>
#include <atomic>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <mutex>
#include <set>
#include <sstream>
#include <thread>

using namespace TeknoArcadeStyle;

namespace
{
    // Logos and descriptions, with ES-DE's own ScreenScraper download: for the games without them
    // (what a game already has stays), or for all games again. The user's own scraper choices come
    // back afterwards.
    class LogoDownload : public GuiScraperMulti
    {
    public:
        static void start(Window* window, bool all)
        {
            std::pair<std::queue<ScraperSearchParams>, std::map<SystemData*, int>> games;
            for (SystemData* system : SystemData::sSystemVector) {
                if (system->isCollection() || system->getPlatformIds().empty() ||
                    system->hasPlatformId(PlatformIds::PLATFORM_IGNORE))
                    continue;
                for (FileData* game : system->getRootFolder()->getScrapeFilesRecursive(
                         false, false, true)) {
                    if (!all && !game->getMarqueePath().empty() && !game->metadata.get("desc").empty())
                        continue;
                    ScraperSearchParams search;
                    search.system = system;
                    search.game = game;
                    games.first.push(search);
                    ++games.second[system];
                }
            }
            if (games.first.empty()) {
                window->pushGui(new GuiMsgBox(all ? _("No games to look up yet.") :
                                                    _("Every game has its logo and description.")));
                return;
            }
            auto settings = Settings::getInstance();
            std::map<std::string, bool> bools;
            for (auto& name :
                 {"ScrapeGameNames", "ScrapeRatings", "ScrapeVideos", "ScrapeScreenshots",
                  "ScrapeTitleScreens", "ScrapeCovers", "ScrapeBackCovers", "Scrape3DBoxes",
                  "ScrapePhysicalMedia", "ScrapeFanArt", "ScrapeManuals", "ScraperOverwriteData",
                  "ScraperInteractive", "MiximageGenerate", "ScrapeMetadata", "ScrapeMarquees"}) {
                bools[name] = settings->getBool(name);
                settings->setBool(name, false);
            }
            settings->setBool("ScrapeMetadata", true);
            settings->setBool("ScrapeMarquees", true);
            settings->setBool("ScraperOverwriteData", all);
            const std::string service {settings->getString("Scraper")};
            settings->setString("Scraper", "screenscraper");
            window->pushGui(new LogoDownload(games, bools, service));
        }

        ~LogoDownload()
        {
            for (auto& [name, value] : mBools)
                Settings::getInstance()->setBool(name, value);
            Settings::getInstance()->setString("Scraper", mService);
        }

    private:
        LogoDownload(
            const std::pair<std::queue<ScraperSearchParams>, std::map<SystemData*, int>>& games,
            const std::map<std::string, bool>& bools,
            const std::string& service)
            : GuiScraperMulti {games, false}
            , mBools {bools}
            , mService {service}
        {
        }

        std::map<std::string, bool> mBools;
        std::string mService;
    };

    // the settings-api run in progress, so B can stop a long one (finding games)
    std::mutex childMutex;
#if defined(_WIN64)
    HANDLE child {nullptr};
#else
    pid_t child {0};
#endif

    std::string jsonQuote(const std::string& s)
    {
        rapidjson::StringBuffer buffer;
        rapidjson::Writer<rapidjson::StringBuffer> writer {buffer};
        writer.String(s.c_str(), static_cast<rapidjson::SizeType>(s.size()));
        return buffer.GetString();
    }

    std::string str(const rapidjson::Value& obj, const char* key)
    {
        return obj.IsObject() && obj.HasMember(key) && obj[key].IsString() ? obj[key].GetString() :
                                                                               "";
    }

    // Runs TeknoArcade with these arguments, hidden, and waits for it.
    bool runTeknoArcade(const std::string& args, bool stoppable = true)
    {
        const std::string command {Settings::getInstance()->getString("TeknoArcadeCommand") +
                                   " " + args};
        LOG(LogDebug) << "TeknoArcade: " << command;
#if defined(_WIN64)
        std::wstring wide {Utils::String::stringToWideString(command)};
        STARTUPINFOW si {};
        si.cb = sizeof(si);
        PROCESS_INFORMATION pi {};
        if (!CreateProcessW(nullptr, wide.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW,
                            nullptr, nullptr, &si, &pi))
            return false;
        {
            std::lock_guard<std::mutex> lock {childMutex};
            if (stoppable)
                child = pi.hProcess;
        }
        WaitForSingleObject(pi.hProcess, INFINITE);
        DWORD code {1};
        GetExitCodeProcess(pi.hProcess, &code);
        {
            std::lock_guard<std::mutex> lock {childMutex};
            if (stoppable)
                child = nullptr;
        }
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return code == 0;
#else
        posix_spawnattr_t attr;
        posix_spawnattr_init(&attr);
        posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETPGROUP); // its own group: stop takes its children too
        posix_spawnattr_setpgroup(&attr, 0);
        const char* argv[] {"sh", "-c", command.c_str(), nullptr};
        pid_t pid {0};
        const int err {posix_spawn(&pid, "/bin/sh", nullptr, &attr, const_cast<char**>(argv), environ)};
        posix_spawnattr_destroy(&attr);
        if (err != 0)
            return false;
        {
            std::lock_guard<std::mutex> lock {childMutex};
            if (stoppable)
                child = pid;
        }
        int status {1};
        waitpid(pid, &status, 0);
        {
            std::lock_guard<std::mutex> lock {childMutex};
            if (stoppable)
                child = 0;
        }
        return WIFEXITED(status) && WEXITSTATUS(status) == 0;
#endif
    }

    void stopTeknoArcade()
    {
        std::lock_guard<std::mutex> lock {childMutex};
#if defined(_WIN64)
        if (child)
            TerminateProcess(child, 1);
#else
        if (child)
            kill(-child, SIGTERM);
#endif
    }

    // One request to TeknoArcade's settings-api; false (and a logged error) when it fails.
    bool call(const std::string& request, rapidjson::Document& reply)
    {
        // Each page's requests share their files, so they wait for each other. The ones that are read from the internet
        // and change no settings have files of their own: a slow answer must not hold up Settings.
        static std::mutex waits[3];
        const int lane {request.rfind("{\"page\":\"addons/pictures", 0) == 0 ? 2 :
                        request.rfind("{\"page\":\"addons/discover", 0) == 0 ||
                                request.rfind("{\"page\":\"addons/more/", 0) == 0 ?
                                                                              1 :
                                                                              0};
        std::lock_guard<std::mutex> lock {waits[lane]};
        const std::string dir {Utils::FileSystem::getAppDataDirectory()};
        const std::string number {lane == 0 ? "" : "-" + std::to_string(lane)};
        const std::string in {dir + "/teknoarcade-request" + number + ".json"};
        const std::string out {dir + "/teknoarcade-reply" + number + ".json"};
        Utils::FileSystem::removeFile(out);
        {
#if defined(_WIN64)
            std::ofstream file {Utils::String::stringToWideString(in), std::ios::binary};
#else
            std::ofstream file {in, std::ios::binary};
#endif
            file << request;
        }
        const bool ran {runTeknoArcade("settings-api \"" + in + "\" \"" + out + "\"", lane == 0)};
        Utils::FileSystem::removeFile(in); // it may hold a key the user typed: not kept, and not in the log
        const std::string page {request.substr(0, request.find(','))};
        if (!ran) {
            LOG(LogError) << "TeknoArcade settings-api failed for " << page;
            return false;
        }
#if defined(_WIN64)
        std::ifstream file {Utils::String::stringToWideString(out), std::ios::binary};
#else
        std::ifstream file {out, std::ios::binary};
#endif
        std::stringstream text;
        text << file.rdbuf();
        reply.Parse(text.str().c_str());
        if (reply.HasParseError() || !reply.IsObject()) {
            LOG(LogError) << "TeknoArcade settings-api: no reply for " << page;
            return false;
        }
        return true;
    }

    std::string linesOf(const rapidjson::Value& reply)
    {
        std::string text;
        if (reply.IsObject() && reply.HasMember("message") && reply["message"].IsArray())
            for (auto& line : reply["message"].GetArray())
                if (line.IsString())
                    text += (text.empty() ? "" : "\n") + std::string {line.GetString()};
        return text;
    }

    std::string iconPath(const std::string& icon)
    {
        if (Utils::String::startsWith(icon, "avatar_")) { // a player's picture (GuiPicturePicker)
            const std::string character {Players::characterImage(icon.substr(7))};
            if (!character.empty())
                return character;
            if (icon.substr(7) == Players::OWN)
                return ":/graphics/teknoarcade/face.svg";
        }
        // TeknoArcade may know a newer icon than this menu has, and a picture that isn't there ends the program
        const std::string path {":/graphics/teknoarcade/" + icon + ".svg"};
        return !icon.empty() && ResourceManager::getInstance().fileExists(path) ? path : ":/graphics/teknoarcade/settings.svg";
    }

    std::map<std::string, std::string> panelOf(const rapidjson::Value& obj)
    {
        std::map<std::string, std::string> panel;
        if (obj.IsObject() && obj.HasMember("panel") && obj["panel"].IsObject())
            for (auto m {obj["panel"].MemberBegin()}; m != obj["panel"].MemberEnd(); ++m)
                if (m->value.IsString())
                    panel[m->name.GetString()] = m->value.GetString();
        return panel;
    }

    // The menu's own settings, kept in its es_settings.xml and not by TeknoArcade: rows whose id
    // is "menu:" and the setting's name, added to TeknoArcade's pages.
    const std::string OWN_ROW {"menu:"};
    bool sNewLayout {false}; // the game lists are built again once Settings closes

    void saveOwnRow(const std::string& id, const std::string& value)
    {
        const std::string name {id.substr(OWN_ROW.size())};
        auto settings = Settings::getInstance();
        if (Utils::String::startsWith(name, "Theme")) { // the Library's layout
            sNewLayout = sNewLayout || settings->getString(name) != value;
            settings->setString(name, value);
        }
        else if (name == "DisplayClock" || name == "NavigationSounds" ||
            name == "ScraperUseAccountScreenScraper")
            settings->setBool(name, value == "true");
        else if (name == "ScreensaverType" || name == "HomePicture" || Utils::String::startsWith(name, "Scraper"))
            settings->setString(name, value);
        else
            settings->setInt(name, std::atoi(value.c_str()));
        settings->saveFile();
    }

    // a small drawing of the Library in one of its layouts, 168 by 94.5
    void renderLayout(const glm::mat4& trans, const std::string& layout, float x, float y, float s)
    {
        roundRect(trans, x, y, 168 * s, 94.5f * s, 0x2B2145FF, 0x14121CFF, false, 8 * s);
        auto box = [&](float bx, float by, float w, float h, bool lit) {
            const unsigned int color {lit ? 0x8E44D9FF : 0xFFFFFF50};
            roundRect(trans, x + bx * s, y + by * s, w * s, h * s, color, color, false, std::min(2.5f, h / 2) * s);
        };
        box(60, 5, 48, 4, false);
        if (layout == "wall")
            for (int i {0}; i < 27; ++i)
                box(12 + (i % 9) * 16.2f, 15 + (i / 9) * 25.0f, 14, 22, i == 0);
        else if (layout == "carousel")
            for (int i {-2}; i <= 2; ++i) {
                const float h {i == 0 ? 60.0f : i * i == 1 ? 46.0f : 34.0f}, w {h * 0.73f};
                box(84 + i * (i * i == 1 ? 38.0f : 31.5f) - w / 2, 47 - h / 2, w, h, i == 0);
            }
        else {
            if (layout == "list")
                for (int i {0}; i < 7; ++i)
                    box(12, 15 + i * 10.6f, 88, 7.5f, i == 1);
            else
                for (int i {0}; i < 15; ++i)
                    box(12 + (i % 5) * 18.0f, 15 + (i / 5) * 25.0f, 15.5f, 22, i == 0);
            box(108, 15, 48, 5, false);
            box(108, 24, 48, 34, false);
            box(108, 62, 48, 4, false);
            box(108, 70, 34, 4, false);
        }
        if (layout == "carousel")
            box(62, 84, 44, 4, false);
    }

    struct PanelButton {
        const char* id;
        float x, y;
        unsigned int color;
    };
    // the arcade panel: centers, relative to the panel's corner
    const PanelButton BUTTONS[] {{"b1", 227, 97, 0xE23C3CFF},  {"b2", 317, 77, 0xFAC828FF},
                                 {"b3", 407, 77, 0x3CBE5AFF},  {"b7", 497, 97, 0x3C82E6FF},
                                 {"b4", 227, 207, 0xE23C3CFF}, {"b5", 317, 187, 0xFAC828FF},
                                 {"b6", 407, 187, 0x3CBE5AFF}, {"b8", 497, 207, 0x3C82E6FF}};
    const float PANEL_X {700}, PANEL_Y {150};

} // namespace

bool GuiTeknoArcade::own(const std::string& id) { return Utils::String::startsWith(id, OWN_ROW); }

std::string GuiTeknoArcade::ownRows(const std::string& page)
{
    rapidjson::StringBuffer buffer;
    rapidjson::Writer<rapidjson::StringBuffer> json {buffer};
    auto settings = Settings::getInstance();
    auto start = [&](const std::string& id, const char* type, const std::string& label,
                     const std::string& help, const char* icon) {
        json.StartObject();
        for (auto& [key, text] : std::vector<std::pair<const char*, std::string>> {
                 {"id", id}, {"type", type}, {"label", label}, {"help", help}, {"icon", icon}}) {
            json.Key(key);
            json.String(text.c_str());
        }
    };
    auto toggle = [&](const char* name, const std::string& label, const std::string& help,
                      const char* icon) {
        start(OWN_ROW + name, "switch", label, help, icon);
        json.Key("value");
        json.Bool(settings->getBool(name));
        json.EndObject();
    };
    auto choice = [&](const char* name, const std::string& label, const std::string& help,
                      const char* icon, const std::string& value,
                      std::vector<std::pair<std::string, std::string>> choices, bool pictures = false) {
        if (std::none_of(choices.cbegin(), choices.cend(),
                         [&](auto& c) { return c.first == value; }))
            choices.push_back({value, value}); // typed into the settings file: shown, not lost
        start(OWN_ROW + name, "choice", label, help, icon);
        json.Key("value");
        json.String(value.c_str());
        if (pictures) {
            json.Key("pictures");
            json.Bool(true);
        }
        json.Key("choices");
        json.StartArray();
        for (auto& [id, shown] : choices) {
            json.StartArray();
            json.String(id.c_str());
            json.String(shown.c_str());
            json.EndArray();
        }
        json.EndArray();
        json.EndObject();
    };
    auto text = [&](const char* name, const std::string& label, const std::string& help) {
        start(OWN_ROW + name, "text", label, help, "tune");
        json.Key("value");
        json.String(settings->getString(name).c_str());
        json.EndObject();
    };
    auto header = [&](const char* id, const std::string& label) {
        start(id, "header", label, "", "");
        json.EndObject();
    };
    json.StartArray();
    if (page == "menu") {
        toggle("DisplayClock", _("Show Clock"), _("The time, at the top of Home"), "timer");
        choice("HomePicture", _("Home Picture"), _("How the top of Home shows the highlighted game's picture"),
               "image", settings->getString("HomePicture"),
               {{"card", _("Card On The Right")}, {"blend", _("Blended Into The Background")}});
        header("h-screensaver", _("Screensaver"));
        choice("ScreensaverTimer", _("Start After"),
               _("Rests the screen when nobody touches the controls"), "timer",
               std::to_string(settings->getInt("ScreensaverTimer")),
               {{"0", _("Never")},
                {"60000", _("1 Minute")},
                {"300000", _("5 Minutes")},
                {"600000", _("10 Minutes")},
                {"1800000", _("30 Minutes")}});
        choice("ScreensaverType", _("Show"),
               _("What the screen shows meanwhile. Pictures and videos come from your games."),
               "photo_library", settings->getString("ScreensaverType"),
               {{"dim", _("A Dimmed Menu")},
                {"black", _("A Black Screen")},
                {"slideshow", _("Game Pictures")},
                {"video", _("Game Videos")}});
    }
    else if (page == "menu/layout") {
        // the theme's own names; one kept from another theme counts as the usual one
        auto themed = [&](const char* name, const std::string& label, const std::string& help, const char* icon,
                          const std::vector<std::pair<std::string, std::string>>& choices, size_t usual, bool pictures) {
            const std::string kept {settings->getString(name)};
            const bool known {std::any_of(choices.cbegin(), choices.cend(), [&](auto& c) { return c.first == kept; })};
            choice(name, label, help, icon, known ? kept : choices[usual].first, choices, pictures);
        };
        themed("ThemeVariant", _("Library Layout"), _("How the Library shows your games"), "image",
               {{"showcase", _("Showcase")}, {"wall", _("Big Wall")}, {"list", _("Arcade List")}, {"carousel", _("Carousel")}}, 0, true);
        header("h-any", _("With Any Layout"));
        themed("ThemeFontSize", _("Cover Size"), _("How large the Library's covers are, or the names in Arcade List"), "image",
               {{"small", _("Small")}, {"medium", _("Medium")}, {"large", _("Large")}}, 1, false);
        themed("ThemeColorScheme", _("Corners"), _("Of the Library's covers"), "image",
               {{"round", _("Round")}, {"square", _("Square")}}, 0, false);
    }
    else if (page == "display") {
        header("h-screen", _("Screen"));
        const int monitors {SDL_GetNumVideoDisplays()};
        if (monitors > 1) {
            std::vector<std::pair<std::string, std::string>> choices;
            for (int i {0}; i < monitors; ++i) {
                const char* name {SDL_GetDisplayName(i)};
                choices.push_back({std::to_string(i + 1), std::to_string(i + 1) + (name ? ": " + std::string {name} : "")});
            }
            choice("DisplayIndex", _("Monitor"),
                   _("The screen TeknoArcade opens on, from its next start"), "tv",
                   std::to_string(settings->getInt("DisplayIndex")), choices);
        }
        choice("ScreenRotate", _("Turn The Menu"),
               _("For a monitor mounted on its side or upside down, from the next start"),
               "sync_alt", std::to_string(settings->getInt("ScreenRotate")),
               {{"0", _("Not Turned")}, {"90", "90°"}, {"180", "180°"}, {"270", "270°"}});
    }
    else if (page == "sound") {
        header("h-menu", _("The Menu"));
        toggle("NavigationSounds", _("Menu Sounds"), _("Clicks when you move and choose"),
               "volume_up");
        std::vector<std::pair<std::string, std::string>> steps;
        for (int v {10}; v <= 100; v += 10)
            steps.push_back({std::to_string(v), std::to_string(v) + "%"});
        choice("SoundVolumeNavigation", _("Menu Volume"), _("How loud the menu's clicks are"),
               "volume_up", std::to_string(settings->getInt("SoundVolumeNavigation")), steps);
    }
    else if (page == "controls") {
        header("h-menu", _("The Menu"));
        start("menu-buttons", "action", _("Menu Buttons"),
              _("Which buttons move around, choose and go back in TeknoArcade itself. Games "
                "keep their own."),
              "sports_esports");
        json.EndObject();
    }
    else if (page == "library/logos") {
        header("h-account", _("Your ScreenScraper Account"));
        toggle("ScraperUseAccountScreenScraper", _("Use My Account"),
               _("A free account at screenscraper.fr makes these downloads faster"), "people");
        text("ScraperUsernameScreenScraper", _("Name"), _("Your ScreenScraper user name"));
        text("ScraperPasswordScreenScraper", _("Password"),
             _("Kept on this PC, in the menu's settings file"));
    }
    json.EndArray();
    return buffer.GetString();
}

bool GuiTeknoArcade::ask(const std::string& page, rapidjson::Document& reply)
{
    return call("{\"page\":" + jsonQuote(page) + "}", reply);
}

std::string GuiTeknoArcade::quote(const std::string& text) { return jsonQuote(text); }

std::string GuiTeknoArcade::Asked::message() const
{
    return ok ? linesOf(reply) : _("TeknoArcade did not answer. See es_log.txt for the command.");
}

std::shared_ptr<GuiTeknoArcade::Asked> GuiTeknoArcade::askLater(const std::string& page, const std::string& json)
{
    auto asked = std::make_shared<Asked>();
    // on its own: the page that asked may be closed before the reply is in
    std::thread([asked, request = "{\"page\":" + jsonQuote(page) + (json.empty() ? "" : "," + json) + "}"] {
        asked->ok = call(request, asked->reply);
        asked->done = true;
    }).detach();
    return asked;
}

bool GuiTeknoArcade::act(const std::string& page, const std::string& id, rapidjson::Document& reply)
{
    return call("{\"page\":" + jsonQuote(page) + ",\"do\":" + jsonQuote(id) + "}", reply);
}

namespace
{
    std::shared_ptr<rapidjson::Document> sKnown;
    bool sStale {false}; // something changed since: the first page asks again

    // a row TeknoArcade answered with, wherever it is kept, gets its new value
    void remember(const std::string& page, const std::string& id, bool isSwitch, const std::string& value)
    {
        if (!sKnown)
            return;
        auto& all = sKnown->GetAllocator();
        auto put = [&](rapidjson::Value& row) {
            if (str(row, "id") != id || !row.HasMember("value"))
                return;
            if (isSwitch)
                row["value"].SetBool(value == "true");
            else
                row["value"].SetString(value.c_str(), all);
        };
        auto& doc = *sKnown;
        if (doc.HasMember("pages") && doc["pages"].HasMember(page.c_str()))
            for (auto& row : doc["pages"][page.c_str()]["rows"].GetArray())
                put(row);
        if (doc.HasMember("search"))
            for (auto& row : doc["search"].GetArray())
                if (str(row, "page") == page)
                    put(row);
    }

    unsigned int soft(unsigned int color, float part) // that much of its alpha
    {
        return (color & 0xFFFFFF00) | static_cast<unsigned int>((color & 0xFF) * part);
    }
} // namespace

GuiTeknoArcade* GuiTeknoArcade::sRoot {nullptr};

std::shared_ptr<rapidjson::Document> GuiTeknoArcade::known() { return sKnown; }

std::shared_ptr<rapidjson::Document> GuiTeknoArcade::fetch()
{
    auto reply = std::make_shared<rapidjson::Document>();
    if (!ask("", *reply) || !reply->HasMember("pages"))
        return nullptr;
    return reply;
}

void GuiTeknoArcade::keep(const std::shared_ptr<rapidjson::Document>& reply)
{
    if (reply)
        sKnown = reply;
}

void GuiTeknoArcade::set(const std::string& page, const std::vector<Change>& changes)
{
    std::string json;
    for (auto& [id, isSwitch, value] : changes) {
        if (own(id)) {
            saveOwnRow(id, value);
            continue;
        }
        json += (json.empty() ? "" : ",") + jsonQuote(id) + ":" + (isSwitch ? value : jsonQuote(value));
        remember(page, id, isSwitch, value);
    }
    rapidjson::Document reply;
    if (!json.empty() && !call("{\"page\":" + jsonQuote(page) + ",\"set\":{" + json + "}}", reply))
        LOG(LogError) << "TeknoArcade: the changes on page \"" << page << "\" were not saved";
}

void GuiTeknoArcade::open(const std::string& page, const std::string& row)
{
    Window* window {Window::getInstance()};
    if (GamePages::active()) {
        // the pages with a screen of their own; what they change shows on the pages under them
        GuiComponent* own {nullptr};
        if (page == "addons/store" || page == "addons/sources")
            own = new GuiAddons();
        else if (page == "addons/store/themes")
            own = new GuiDiscover(GuiDiscover::THEMES);
        else if (page.rfind("romaddons/", 0) == 0 ||
                 (page.rfind("addons/game/", 0) == 0 && page.find('/', 12) == std::string::npos))
            own = new GuiPatches(page);
        else if (page == "library/match")
            own = new GuiWhichGame();
        if (own != nullptr) {
            sStale = true;
            window->pushGui(own);
            return;
        }
    }
    if (GamePages::active())
        for (const auto& player : Players::all())
            if (page == "players/" + player.id + "/picture") {
                window->pushGui(new GuiPicturePicker(player));
                return;
            }
    auto reply = std::make_shared<rapidjson::Document>();
    if (page.empty()) {
        // what it answered last is shown at once, and asked again meanwhile
        sStale = sKnown != nullptr;
        if (!sKnown)
            sKnown = fetch();
        reply = sKnown;
    }
    else if (!ask(page, *reply)) {
        reply = nullptr;
    }
    if (!reply) {
        window->pushGui(
            new GuiMsgBox(_("TeknoArcade did not answer. See es_log.txt for the command."), _("OK"),
                          nullptr, _("QUIT"), [] { Utils::Platform::quitES(); }));
        return;
    }
    auto gui = new GuiTeknoArcade(page);
    if (page.empty()) {
        gui->start(reply, row);
    }
    else {
        gui->mShown = reply;
        gui->load(*reply);
        for (size_t i {0}; i < gui->mRows.size(); ++i)
            if (!row.empty() && gui->mRows[i].id == row)
                gui->mCursor = static_cast<int>(i);
        gui->move(0);
    }
    window->pushGui(gui);
}

void GuiTeknoArcade::refresh()
{
    sStale = true;
    if (auto top = dynamic_cast<GuiTeknoArcade*>(Window::getInstance()->peekGui()))
        top->reload();
}

GuiTeknoArcade::GuiTeknoArcade(const std::string& page)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mPage {page}
    , mCursor {0}
    , mMode {Mode::LIST}
    , mCapturePads {false}
    , mLeft {0}
    , mStep {0}
    , mFinished {false}
    , mHeld {0}
    , mHeldTime {0}
{
    setSize(Renderer::getScreenWidth(), Renderer::getScreenHeight());
    const float s {mScale};
    mSideIcon = std::make_shared<ImageComponent>();
    mSideIcon->setLinearInterpolation(true);
    mSideTitle = std::make_shared<TextComponent>("", Font::get(30 * s, FONT_BOLD), 0xFFFFFFFF);
    mSideText = std::make_shared<TextComponent>("", Font::get(19 * s, FONT_REG), SOFT, ALIGN_LEFT,
                                                ALIGN_TOP, glm::ivec2 {0, 1});
    mSideText->setSize(490 * s, 0);
    mSideItems = std::make_shared<TextComponent>("", Font::get(17 * s, FONT_REG), DIM, ALIGN_LEFT,
                                                 ALIGN_TOP, glm::ivec2 {0, 1});
    mSideItems->setSize(490 * s, 0);
    mNote = std::make_shared<TextComponent>("", Font::get(18 * s, FONT_REG), SOFT, ALIGN_LEFT,
                                            ALIGN_TOP, glm::ivec2 {0, 1});
    mNote->setSize(540 * s, 0);
}

GuiTeknoArcade::~GuiTeknoArcade()
{
    if (mThread.joinable())
        mThread.join();
    if (mAsk.joinable())
        mAsk.join();
    endCapture();
    leaveSection();
    if (sRoot == this)
        sRoot = nullptr;
}

void GuiTeknoArcade::leaveSection()
{
    if (Utils::String::startsWith(mPage, "players"))
        Players::reload();
    if (Utils::String::startsWith(mPage, "library/checkup"))
        GamePages::readHidden();
    if (sNewLayout) {
        sNewLayout = false;
        ViewController::getInstance()->reloadAll();
    }
}

// ---- the sections ---------------------------------------------------------------------------

void GuiTeknoArcade::start(const std::shared_ptr<rapidjson::Document>& reply, const std::string& section)
{
    sRoot = this;
    mInSide = true;
    keep(reply);
    readSections();
    int first {2};
    for (size_t i {1}; i < mSections.size() && !section.empty(); ++i)
        if (mSections[i].id == section) {
            first = static_cast<int>(i);
            mInSide = false;
        }
    showSection(first);
}

void GuiTeknoArcade::readSections()
{
    mSections.clear();
    mSections.push_back({"search", _("Search Settings"), "search", "", 0, false});
    mSections.push_back({"players", _("Players"), "people", "", 0x3B82F6FF, false});
    if (sKnown && sKnown->HasMember("rows"))
        for (auto& r : (*sKnown)["rows"].GetArray())
            mSections.push_back({str(r, "id"), str(r, "label"), str(r, "icon"), str(r, "value"),
                                 SettingsLook::color(str(r, "color")),
                                 r.HasMember("group") && r["group"].IsBool() && r["group"].GetBool()});
    mSections.push_back({"quit", _("Quit TeknoArcade"), "power", "", 0x64748BFF, false});
}

void GuiTeknoArcade::showSection(int i)
{
    sendChanges();
    leaveSection();
    mSection = i;
    const Section& section {mSections[i]};
    mPage = section.id == "search" || section.id == "quit" ? "" : section.id;
    mMode = Mode::LIST;
    mMessage.clear();
    mCursor = mCard = 0;
    mScroll = mScrollTo = 0.0f;
    if (mPage.empty()) {
        mRows.clear();
        mTiles.clear();
        mCards.clear();
        mPreview = mOnCards = false;
        mTitle = section.label;
        mAbout = "";
        mMessage = section.id == "quit" ? _("Closes TeknoArcade and goes back to the desktop.") :
                                          _("Finds a setting by its name or by what it does.");
        showSide();
        return;
    }
    const auto& pages = (*sKnown)["pages"];
    if (pages.HasMember(mPage.c_str())) {
        mShown = std::make_shared<rapidjson::Document>();
        mShown->CopyFrom(pages[mPage.c_str()], mShown->GetAllocator());
        load(*mShown);
    }
    else {
        reload();
    }
    mOnCards = !mCards.empty();
}

void GuiTeknoArcade::moveSide(int dir)
{
    const int count {static_cast<int>(mSections.size())};
    if (mSection + dir < 0 || mSection + dir >= count)
        return;
    GamePages::sound(SCROLLSOUND);
    showSection(mSection + dir);
    updateHelpPrompts();
}

void GuiTeknoArcade::toSide(bool on)
{
    mInSide = on;
    mMode = Mode::LIST;
    mHeld = 0;
    if (!mRows.empty())
        showValue(mRows[mCursor]);
    showSide();
    updateHelpPrompts();
}

void GuiTeknoArcade::pickSection(int i)
{
    // the pages above the first one close; this one may be among them
    GuiTeknoArcade* root {sRoot};
    while (mWindow->peekGui() != root && dynamic_cast<GuiTeknoArcade*>(mWindow->peekGui())) {
        auto top = static_cast<GuiTeknoArcade*>(root->mWindow->peekGui());
        top->sendChanges();
        delete top;
    }
    if (root->mSections[i].id == "search") {
        root->mWindow->pushGui(new GuiSettingsSearch());
        return;
    }
    if (root->mSections[i].id == "quit" && root->mSection == i) { // the second click
        Utils::Platform::quitES();
        return;
    }
    root->showSection(i);
    root->toSide(root->mRows.empty());
}

// ---- a page ---------------------------------------------------------------------------------

void GuiTeknoArcade::showCard(int i)
{
    mCard = i;
    mCursor = 0;
    load(*mShown);
}

void GuiTeknoArcade::load(const rapidjson::Value& reply)
{
    const float s {mScale};
    mTitle = str(reply, "title");
    mCrumb = str(reply, "crumb");
    mAbout = str(reply, "about");
    const std::string message {linesOf(reply)};
    if (!message.empty())
        mMessage = message;
    mPagePanel = panelOf(reply);

    mTiles.clear();
    if (reply.HasMember("tiles") && reply["tiles"].IsArray())
        for (auto& t : reply["tiles"].GetArray())
            mTiles.push_back({str(t, "page"), str(t, "icon"), str(t, "value"), str(t, "label"),
                              SettingsLook::color(str(t, "color"))});
    if (!mTiles.empty()) {
        // the menu knows its games best
        const std::vector<FileData*> games {GamePages::allGames()};
        std::set<SystemData*> systems;
        int bare {0};
        for (FileData* game : games) {
            systems.insert(game->getSystem());
            bare += game->getCoverPath().empty();
        }
        for (auto& tile : mTiles)
            if (tile.value == "covers")
                tile.value = std::to_string(bare);
        mAbout = std::to_string(games.size()) + " " + (games.size() == 1 ? _("game") : _("games")) + " " +
                 _("in") + " " + std::to_string(systems.size()) + " " +
                 (systems.size() == 1 ? _("system") : _("systems"));
    }
    mCards.clear();
    if (reply.HasMember("cards") && reply["cards"].IsArray())
        for (auto& c : reply["cards"].GetArray())
            mCards.push_back({str(c, "title"), str(c, "name"), str(c, "state"), str(c, "icon")});
    mCard = std::clamp(mCard, 0, std::max(0, static_cast<int>(mCards.size()) - 1));
    mOnCards = mOnCards && !mCards.empty();
    mPreview = reply.HasMember("preview");
    if (!mCards.empty())
        mAbout = _("Press any button to see which controller is yours");

    mRows.clear();
    auto add = [&](const rapidjson::Value& r) {
        // a player's own rows, when a card is chosen above them
        if (r.HasMember("player") && r["player"].IsInt() && r["player"].GetInt() != mCard + 1)
            return;
        Row row;
        row.id = str(r, "id");
        row.type = str(r, "type");
        row.label = str(r, "label");
        row.help = str(r, "help");
        row.icon = str(r, "icon");
        row.image = str(r, "image");
        row.heading = str(r, "heading");
        row.value = str(r, "value");
        row.confirm = str(r, "confirm");
        row.busy = str(r, "busy");
        if (r.HasMember("value") && r["value"].IsBool())
            row.on = r["value"].GetBool();
        row.pictures = r.HasMember("pictures");
        if (r.HasMember("seconds") && r["seconds"].IsInt())
            row.seconds = r["seconds"].GetInt();
        if (r.HasMember("choices") && r["choices"].IsArray())
            for (auto& c : r["choices"].GetArray())
                if (c.IsArray() && c.Size() == 2 && c[0].IsString() && c[1].IsString()) {
                    if (row.value == c[0].GetString())
                        row.choice = row.choices.size();
                    row.choices.push_back({c[0].GetString(), c[1].GetString()});
                }
        if (r.HasMember("steps") && r["steps"].IsArray())
            for (auto& c : r["steps"].GetArray())
                if (c.IsArray() && c.Size() == 2 && c[0].IsString() && c[1].IsString())
                    row.steps.push_back({c[0].GetString(), c[1].GetString()});
        row.panel = panelOf(r);
        if (r.HasMember("card") && r["card"].IsObject() && r["card"].HasMember("lines") &&
            r["card"]["lines"].IsArray()) {
            row.cardTitle = str(r["card"], "title");
            for (auto& c : r["card"]["lines"].GetArray())
                if (c.IsArray() && c.Size() == 4 && c[0].IsString() && c[1].IsString() &&
                    c[2].IsString() && c[3].IsBool())
                    row.card.push_back(
                        {c[0].GetString(), c[1].GetString(), c[2].GetString(), c[3].GetBool()});
        }
        if (r.HasMember("items") && r["items"].IsArray())
            for (auto& c : r["items"].GetArray())
                if (c.IsString())
                    row.items.push_back(c.GetString());
        row.startValue = row.type == "switch" ? (row.on ? "true" : "false") : row.value;
        row.labelText = row.type == "header" ?
            std::make_shared<TextComponent>(row.label,
                                            Font::get(15 * s, FONT_REG), DIM) :
            std::make_shared<TextComponent>(row.label, Font::get(20 * s, FONT_REG), TEXT);
        row.valueText = std::make_shared<TextComponent>("", Font::get(18 * s, FONT_REG), DIM,
                                                        ALIGN_RIGHT);
        showValue(row);
        mRows.push_back(std::move(row));
    };
    if (reply.HasMember("rows") && reply["rows"].IsArray())
        for (auto& r : reply["rows"].GetArray())
            add(r);
    rapidjson::Document own;
    own.Parse(ownRows(mPage).c_str());
    for (auto& r : own.GetArray())
        add(r);

    mFull = sRoot != this && !mPagePanel.empty();
    if (sRoot != this)
        for (auto& row : mRows)
            mFull = mFull || !row.panel.empty() || !row.card.empty() || !row.image.empty() ||
                    !row.items.empty();
    place();
    mCursor = std::clamp(mCursor, 0, std::max(0, static_cast<int>(mRows.size()) - 1));
    move(0);
}

void GuiTeknoArcade::place()
{
    const float s {mScale};
    mTop = (!mTiles.empty() ? 128 : !mCards.empty() ? 163 : mPreview ? 183 : 0) * s;
    float y {mTop};
    bool inBox {false};
    for (size_t i {0}; i < mRows.size(); ++i) {
        Row& row {mRows[i]};
        if (row.type == "header") {
            inBox = false;
            row.h = (row.label.empty() ? 14 : i == 0 && mTop == 0.0f ? 30 : 38) * s;
        }
        else {
            const bool next {i + 1 < mRows.size() && mRows[i + 1].type != "header" &&
                             !mRows[i + 1].pictures && !row.pictures};
            row.first = !inBox;
            row.last = !next;
            inBox = next;
            row.h = (row.pictures ? 183 : 48) * s;
        }
        row.y = y;
        y += row.h;
    }
    mScrollTo = std::clamp(mScrollTo, 0.0f, std::max(0.0f, y - mRoom));
}

void GuiTeknoArcade::showValue(Row& row)
{
    std::string text;
    if (row.type == "choice" && !row.choices.empty())
        text = row.choices[row.choice].second;
    else if (row.type != "switch" && row.type != "choice" && row.type != "header")
        text = (row.id == "menu:ScraperPasswordScreenScraper" || row.id == "password" || row.id == "key") && !row.value.empty() ? "••••••" :
                                                                                     row.value;
    const bool isCursor {!mRows.empty() && &row == &mRows[mCursor]};
    if (isCursor && mMode == Mode::CAPTURE)
        text = row.type == "calibrate" ?
                   _("STEP") + " " + std::to_string(mStep + 1) + " / " + std::to_string(row.steps.size()) :
                   (row.type == "wizard" ? _("PRESS") : _("PRESS A KEY")) + "...  " +
                       std::to_string((mLeft + 999) / 1000);
    else if (isCursor && mMode == Mode::CONFIRM)
        text = _("PRESS A AGAIN");
    else if (isCursor && mMode == Mode::KEEP)
        text = _("A: KEEP   B: DISCARD");
    else if (isCursor && mMode == Mode::BUSY)
        text = _("WORKING...");
    // a long value (a path) leaves the label its half of the row
    row.valueText->setText(fitText(row.valueText->getFont(), text, 330 * mScale));
}

void GuiTeknoArcade::showSide()
{
    if (mRows.empty()) {
        mNote->setText(mMessage);
        mSideTitle->setText("");
        mSideText->setText(mMessage);
        mSideItems->setText("");
        return;
    }
    Row& row {mRows[mCursor]};
    // the panel drawn: this row's own (a player's keys), else the page's
    const auto& panel = row.panel.empty() ? mPagePanel : row.panel;
    if (panel != mPanel) {
        mPanel = panel;
        mPanelText.clear();
        for (auto& [id, key] : mPanel)
            mPanelText[id] = std::make_shared<TextComponent>(
                key, Font::get(13 * mScale, FONT_REG), SOFT, ALIGN_CENTER);
    }
    // a picture of its own (a system's logo, whole, in the tile's place), else the row's icon
    mSideImage = !row.image.empty() && Utils::FileSystem::exists(row.image);
    if (mSideImage) {
        mSideIcon->setImage(row.image);
        mSideIcon->setMaxSize(200 * mScale, 134 * mScale);
    }
    else {
        mSideIcon->setImage(iconPath(row.icon));
        mSideIcon->setResize(72 * mScale, 72 * mScale);
    }
    mSideTitle->setText(fitText(mSideTitle->getFont(), row.heading.empty() ? row.label : row.heading,
                                490 * mScale));
    std::string text {row.help};
    if (mMode == Mode::CONFIRM && !row.confirm.empty())
        text = row.confirm + " " + _("Press A again to go ahead.");
    else if (mMode == Mode::BUSY)
        text = row.busy;
    else if (mMode == Mode::CAPTURE && row.type == "calibrate" && mStep < row.steps.size())
        text = row.steps[mStep].second + "\n" + _("Hold it there: it moves on by itself. Esc stops.");
    else if (mMode == Mode::CAPTURE && row.type == "wizard" && mStep < row.steps.size())
        text = row.steps[mStep].second + "\n" + _("No such button? Wait, it skips. Esc stops.");
    else if (mMode == Mode::CAPTURE)
        text = _("Press the new key now. A key already used elsewhere swaps places. Esc cancels.");
    else if (mMode == Mode::KEEP)
        text = std::to_string(mGot.size()) + " / " + std::to_string(row.steps.size()) + " " +
               _("inputs set. A keeps them, B throws them away.");
    else if (!mMessage.empty())
        text = mMessage;
    mSideText->setText(text);
    mNote->setText(text);
    std::string items;
    for (auto& item : row.items)
        items += (items.empty() ? "" : "\n") + std::string {"•  "} + item;
    mSideItems->setText(items);
    if (side() && (mOnCards || (mInSide && sRoot == this)))
        mNote->setText(mMessage);
}

void GuiTeknoArcade::keepInView()
{
    // the first row brings along what is above it, others their section's header
    const Row& row {mRows[mCursor]};
    float top {row.y};
    bool first {true};
    for (int i {mCursor - 1}; i >= 0 && first; --i)
        first = mRows[i].type == "header";
    if (first)
        top = 0.0f;
    else if (mRows[mCursor - 1].type == "header")
        top = mRows[mCursor - 1].y;
    if (row.y + row.h > mScrollTo + mRoom)
        mScrollTo = row.y + row.h - mRoom;
    if (top < mScrollTo)
        mScrollTo = top;
}

void GuiTeknoArcade::move(int dir)
{
    if (dir != 0 && mInSide && sRoot == this) {
        moveSide(dir);
        return;
    }
    if (mRows.empty()) {
        showSide();
        return;
    }
    if (dir != 0 && mOnCards) {
        if (dir > 0)
            mOnCards = false;
        showSide();
        updateHelpPrompts();
        return;
    }
    const int last {static_cast<int>(mRows.size()) - 1};
    const int was {mCursor};
    mCursor = std::clamp(mCursor + dir, 0, last);
    // section headers are never highlighted: step past them (back where it was at an end)
    const int step {dir < 0 ? -1 : 1};
    while (mRows[mCursor].type == "header") {
        if (mCursor + step < 0 || mCursor + step > last) {
            mCursor = mRows[was].type == "header" ? mCursor : was;
            break;
        }
        mCursor += step;
    }
    if (mRows[mCursor].type == "header" && dir == 0) // a page that starts with headers only
        for (int i {0}; i <= last; ++i)
            if (mRows[i].type != "header") {
                mCursor = i;
                break;
            }
    if (dir < 0 && mCursor == was && !mCards.empty()) {
        mOnCards = true;
        mScrollTo = 0.0f;
    }
    keepInView();
    if (dir != 0) {
        mMessage.clear();
        updateHelpPrompts();
    }
    showSide();
}

void GuiTeknoArcade::point(int i)
{
    if (i >= static_cast<int>(mRows.size()) || (i == mCursor && !mInSide && !mOnCards))
        return;
    const int was {mCursor};
    mInSide = mOnCards = false;
    mCursor = i;
    mMode = Mode::LIST; // away from a row that asked to press A again
    mMessage.clear();
    showValue(mRows[was]);
    showSide();
    updateHelpPrompts();
}

std::string GuiTeknoArcade::current(const Row& row)
{
    return row.type == "switch"                          ? (row.on ? "true" : "false") :
           row.type == "choice" && !row.choices.empty() ? row.choices[row.choice].first :
           row.type == "text"                            ? row.value :
                                                           row.startValue;
}

void GuiTeknoArcade::sendChanges()
{
    std::string set;
    for (auto& row : mRows) {
        if (own(row.id))
            continue; // saved as it changes
        const std::string now {current(row)};
        if (now == row.startValue)
            continue;
        set += (set.empty() ? "" : ",") + jsonQuote(row.id) + ":" +
               (row.type == "switch" ? now : jsonQuote(now));
        row.startValue = now;
        remember(mPage, row.id, row.type == "switch", now);
    }
    if (set.empty())
        return;
    sStale = true;
    rapidjson::Document reply;
    if (!call("{\"page\":" + jsonQuote(mPage) + ",\"set\":{" + set + "}}", reply))
        LOG(LogError) << "TeknoArcade: the changes on page \"" << mPage << "\" were not saved";
}

void GuiTeknoArcade::reload()
{
    sendChanges();
    auto reply = std::make_shared<rapidjson::Document>();
    if (!mPage.empty() && ask(mPage, *reply)) {
        mShown = reply;
        load(*reply);
    }
}

void GuiTeknoArcade::accept()
{
    if (mRows.empty())
        return;
    Row& row {mRows[mCursor]};
    mMessage.clear();
    if (row.type == "page") {
        sendChanges();
        open(row.id);
    }
    else if (row.type == "switch" || row.type == "choice") {
        change(1);
    }
    else if (row.type == "action") {
        if (!row.confirm.empty() && mMode != Mode::CONFIRM) {
            mMode = Mode::CONFIRM;
            showValue(row);
            showSide();
            return;
        }
        mMode = Mode::LIST;
        doAction(row.id, "null", row.busy);
    }
    else if (row.type == "key") {
        startCapture(false);
    }
    else if (row.type == "wizard" || row.type == "calibrate") {
        mGot.clear();
        mStep = 0;
        startCapture(true);
        mRest.clear();
        for (auto& pad : mPads)
            mRest.push_back(pad.axes); // the wheel centred, the pedals up: what every step is measured from
    }
    else if (row.type == "text") {
        const std::string id {row.id};
        mWindow->pushGui(new GuiTextEditKeyboardPopup(
            0.0f, row.label, row.value,
            [this, id](const std::string& value) {
                for (auto& r : mRows)
                    if (r.id == id) {
                        r.value = value;
                        if (own(id))
                            saveOwnRow(id, value);
                        showValue(r);
                    }
            },
            false, _("SAVE"), _("SAVE CHANGES?")));
    }
    else if (row.type == "run") {
        // an outside window (a calibration tool, the outputs viewer): run like a game
        const std::string command {Settings::getInstance()->getString("TeknoArcadeCommand") +
                                   " settings-api run " + row.id};
#if defined(_WIN64)
        Utils::Platform::launchGameWindows(Utils::String::stringToWideString(command), L"", false,
                                           true);
#else
        Utils::Platform::launchGameUnix(command, "", false);
#endif
    }
}

void GuiTeknoArcade::change(int dir)
{
    if (mRows.empty())
        return;
    Row& row {mRows[mCursor]};
    if (row.type == "switch")
        row.on = !row.on;
    else if (row.type == "choice" && !row.choices.empty())
        row.choice = (row.choice + row.choices.size() + dir) % row.choices.size();
    else
        return;
    if (own(row.id))
        saveOwnRow(row.id, row.type == "switch" ? (row.on ? "true" : "false") :
                                                  row.choices[row.choice].first);
    showValue(row);
}

void GuiTeknoArcade::doAction(const std::string& id,
                              const std::string& valueJson,
                              const std::string& busy)
{
    if (id == "menu-buttons") {
        mWindow->pushGui(new GuiDetectDevice(false, false, nullptr));
        return;
    }
    if (id == "quit") {
        Utils::Platform::quitES();
        return;
    }
    if (id == "logos" || id == "logos-all") {
        LogoDownload::start(mWindow, id == "logos-all");
        return;
    }
    if (id == "test-buttons") {
        mWindow->pushGui(new GuiButtonTest());
        return;
    }
    sendChanges();
    sStale = true;
    const std::string request {"{\"page\":" + jsonQuote(mPage) + ",\"do\":" + jsonQuote(id) +
                               ",\"value\":" + valueJson + "}"};
    mReply = std::make_shared<rapidjson::Document>();
    mOk = std::make_shared<bool>(false);
    if (busy.empty()) {
        *mOk = call(request, *mReply);
        mFinished = true;
        update(0);
        return;
    }
    mMode = Mode::BUSY;
    mStopped = false;
    showValue(mRows[mCursor]);
    showSide();
    updateHelpPrompts();
    mFinished = false;
    auto reply = mReply;
    auto ok = mOk;
    mThread = std::thread([this, request, reply, ok] {
        *ok = call(request, *reply);
        mFinished = true;
    });
}

void GuiTeknoArcade::startCapture(bool pads)
{
    endCapture();
    mMode = Mode::CAPTURE;
    mCapturePads = pads;
    mLeft = mRows[mCursor].seconds * 1000;
    if (pads) {
        for (int i {0}; i < SDL_NumJoysticks(); ++i) {
            SDL_Joystick* js {SDL_JoystickOpen(i)};
            if (!js)
                continue;
            Pad pad {js, {}, {}, {}};
            for (int b {0}; b < SDL_JoystickNumButtons(js); ++b)
                pad.buttons.push_back(SDL_JoystickGetButton(js, b));
            for (int h {0}; h < SDL_JoystickNumHats(js); ++h)
                pad.hats.push_back(SDL_JoystickGetHat(js, h));
            for (int a {0}; a < SDL_JoystickNumAxes(js); ++a)
                pad.axes.push_back(SDL_JoystickGetAxis(js, a));
            mPads.push_back(pad);
        }
    }
    showValue(mRows[mCursor]);
    showSide();
    updateHelpPrompts();
}

void GuiTeknoArcade::endCapture()
{
    for (auto& pad : mPads)
        SDL_JoystickClose(pad.js);
    mPads.clear();
}

std::string GuiTeknoArcade::currentStepPanel() const
{
    if (mRows.empty())
        return "";
    const Row& row {mRows[mCursor]};
    if (row.type == "wizard")
        return mMode == Mode::CAPTURE && mStep < row.steps.size() ? row.steps[mStep].first : "";
    return row.id;
}

void GuiTeknoArcade::captured(const std::string& json)
{
    Row& row {mRows[mCursor]};
    if (row.type == "key") {
        endCapture();
        mMode = Mode::LIST;
        updateHelpPrompts();
        if (!json.empty())
            doAction(row.id, json, "");
        else
            showValue(row);
        return;
    }
    if (!json.empty())
        mGot.push_back({row.steps[mStep].first, json});
    if (++mStep < row.steps.size()) {
        startCapture(true); // a new resting state: a held button can't answer the next step
        return;
    }
    endCapture();
    mMode = Mode::KEEP;
    showValue(row);
    showSide();
    updateHelpPrompts();
}

bool GuiTeknoArcade::input(InputConfig* config, Input input)
{
    if (mMode == Mode::BUSY) {
        if (config->isMappedTo("b", input) && input.value != 0 && !mStopped) {
            mStopped = true;
            stopTeknoArcade();
        }
        return true;
    }
    if (mMode == Mode::CAPTURE && mRows[mCursor].type == "calibrate" &&
        config->isMappedTo("b", input) && input.value != 0) {
        endCapture();
        mBars.clear();
        mMode = Mode::LIST;
        showValue(mRows[mCursor]);
        showSide();
        updateHelpPrompts();
        return true;
    }
    if (mMode == Mode::CAPTURE) {
        if (input.type == TYPE_KEY && input.value != 0) {
            if (input.id == SDLK_ESCAPE) {
                endCapture();
                mBars.clear();
                mMode = Mode::LIST;
                showValue(mRows[mCursor]);
                showSide();
                updateHelpPrompts();
            }
            else {
                captured(jsonQuote(Utils::String::toLower(
                    SDL_GetKeyName(static_cast<SDL_Keycode>(input.id)))));
            }
        }
        return true; // pads are read in update()
    }
    if (input.value == 0) {
        if (config->isMappedLike("up", input) || config->isMappedLike("down", input))
            mHeld = 0;
        return true;
    }
    if (mMode == Mode::KEEP) {
        const Row& row {mRows[mCursor]};
        mMode = Mode::LIST;
        if (config->isMappedTo("a", input)) {
            std::string value;
            for (auto& [panel, json] : mGot)
                value += (value.empty() ? "" : ",") + jsonQuote(panel) + ":" + json;
            doAction(row.id, "{" + value + "}", "");
        }
        showValue(mRows[mCursor]);
        showSide();
        updateHelpPrompts();
        return true;
    }
    if (mMode == Mode::CONFIRM && !config->isMappedTo("a", input)) {
        mMode = Mode::LIST;
        showValue(mRows[mCursor]);
        showSide();
        return true;
    }
    if (sRoot && GamePages::isSearch(config, input)) {
        sendChanges();
        mWindow->pushGui(new GuiSettingsSearch());
        return true;
    }
    if (config->isMappedLike("up", input) || config->isMappedLike("down", input)) {
        mHeld = config->isMappedLike("up", input) ? -1 : 1;
        mHeldTime = 0;
        move(mHeld);
        return true;
    }
    const int sideways {config->isMappedLike("left", input)  ? -1 :
                        config->isMappedLike("right", input) ? 1 :
                                                               0};
    const bool ok {config->isMappedTo("a", input)}, back {config->isMappedTo("b", input)};
    if (sRoot == this && mInSide) {
        if (back || config->isMappedTo("start", input)) {
            sendChanges();
            delete this;
        }
        else if (ok || sideways == 1) {
            const std::string& id {mSections[mSection].id};
            if (id == "search")
                mWindow->pushGui(new GuiSettingsSearch());
            else if (id == "quit" && ok)
                Utils::Platform::quitES();
            else if (!mRows.empty())
                toSide(false);
        }
        return true;
    }
    if (mOnCards && (ok || sideways != 0)) {
        if (ok)
            move(1);
        else if (mCard + sideways < 0)
            toSide(sRoot == this);
        else if (mCard + sideways < static_cast<int>(mCards.size()))
            showCard(mCard + sideways);
        return true;
    }
    if (sideways == -1 && sRoot == this && !mRows.empty() && mRows[mCursor].type != "choice" &&
        mRows[mCursor].type != "switch") {
        toSide(true);
        return true;
    }
    if (back) {
        if (sRoot == this) {
            sendChanges();
            toSide(true);
            return true;
        }
        sendChanges();
        delete this;
        return true;
    }
    if (ok) {
        accept();
        return true;
    }
    if (sideways != 0) {
        change(sideways);
        return true;
    }
    return GuiComponent::input(config, input);
}

void GuiTeknoArcade::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
    mScroll += (mScrollTo - mScroll) * std::min(1.0f, deltaTime * 0.02f);
    if (std::abs(mScrollTo - mScroll) < 0.5f)
        mScroll = mScrollTo;

    // the first page: every section again after a change, without waiting for it
    if (sRoot == this && mMode == Mode::LIST) {
        if (sStale && !mAsk.joinable()) {
            sStale = false;
            mAnswered = false;
            mAsk = std::thread([this] {
                mAnswer = fetch();
                mAnswered = true;
            });
        }
        else if (mAnswered) {
            mAsk.join();
            mAnswered = false;
            const bool changed {std::any_of(mRows.cbegin(), mRows.cend(), [](const Row& row) {
                return !own(row.id) && row.startValue != current(row);
            })};
            if (changed || sStale) {
                sStale = true; // changed meanwhile: what came is old already
            }
            else if (mAnswer) {
                keep(mAnswer);
                readSections();
                const auto& pages = (*sKnown)["pages"];
                if (!mPage.empty() && pages.HasMember(mPage.c_str())) {
                    mShown = std::make_shared<rapidjson::Document>();
                    mShown->CopyFrom(pages[mPage.c_str()], mShown->GetAllocator());
                    load(*mShown);
                }
            }
            mAnswer.reset();
        }
    }
    if (!mCards.empty()) {
        mCardTime -= deltaTime;
        if (mCardTime <= 0)
            mCardLit = -1;
        for (int i {0}; i < SDL_NumJoysticks(); ++i) {
            SDL_Joystick* js {SDL_JoystickFromInstanceID(SDL_JoystickGetDeviceInstanceID(i))};
            const char* name {js ? SDL_JoystickName(js) : nullptr};
            for (int b {0}; name && b < SDL_JoystickNumButtons(js); ++b)
                if (SDL_JoystickGetButton(js, b))
                    for (size_t c {0}; c < mCards.size(); ++c)
                        if (mCards[c].name == name) {
                            mCardLit = static_cast<int>(c);
                            mCardTime = 400;
                        }
        }
    }
    if (mMode == Mode::BUSY || (mFinished && mReply)) {
        if (!mFinished)
            return;
        if (mThread.joinable())
            mThread.join();
        mFinished = false;
        auto reply = mReply;
        auto ok = mOk;
        mReply.reset();
        mMode = Mode::LIST;
        updateHelpPrompts();
        if (!*ok) {
            mMessage = mStopped ? _("Stopped. What was done before that is kept.") :
                                  _("TeknoArcade did not answer. See es_log.txt for the command.");
            mStopped = false;
            showValue(mRows[mCursor]);
            showSide();
            return;
        }
        const std::string message {linesOf(*reply)};
        const std::string back {str(*reply, "back")};
        if (!back.empty()) {
            // close the pages under back (the folder browser), then show the one below fresh
            Window* window {mWindow};
            GuiTeknoArcade* top;
            while ((top = dynamic_cast<GuiTeknoArcade*>(window->peekGui())) &&
                   Utils::String::startsWith(top->mPage, back)) {
                top->sendChanges();
                delete top; // this one too: nothing below touches it
            }
            if ((top = dynamic_cast<GuiTeknoArcade*>(window->peekGui()))) {
                top->reload();
                top->mMessage = message;
                top->showSide();
            }
            return;
        }
        reload();
        if (Utils::String::endsWith(mPage, "/theme"))
            Players::reload(); // its colors at once
        mMessage = message;
        showSide();
        return;
    }
    if (mMode == Mode::CAPTURE && mRows[mCursor].type == "calibrate") {
        updateCalibration(deltaTime);
        return;
    }
    if (mMode == Mode::CAPTURE) {
        for (auto& pad : mPads) {
            std::string raw;
            for (size_t b {0}; b < pad.buttons.size() && raw.empty(); ++b) {
                const Uint8 now {SDL_JoystickGetButton(pad.js, static_cast<int>(b))};
                if (now && !pad.buttons[b])
                    raw = "b" + std::to_string(b);
                pad.buttons[b] = now;
            }
            for (size_t h {0}; h < pad.hats.size() && raw.empty(); ++h) {
                const Uint8 now {SDL_JoystickGetHat(pad.js, static_cast<int>(h))};
                if (now && now != pad.hats[h]) {
                    // one direction, as pygame's capture: up 1, right 2, down 4, left 8
                    const int bit {now & SDL_HAT_UP   ? 1 :
                                   now & SDL_HAT_DOWN ? 4 :
                                   now & SDL_HAT_RIGHT ? 2 :
                                                         8};
                    raw = "h" + std::to_string(h) + "." + std::to_string(bit);
                }
                pad.hats[h] = now;
            }
            for (size_t a {0}; a < pad.axes.size() && raw.empty(); ++a) {
                const int now {SDL_JoystickGetAxis(pad.js, static_cast<int>(a))};
                const int limit {static_cast<int>(32767 * 0.6)};
                // past 60% away from rest (a trigger rests at one end, not the middle)
                if (std::abs(now - pad.axes[a]) > limit && std::abs(now) > limit)
                    raw = (now < 0 ? "-a" : "+a") + std::to_string(a);
            }
            if (!raw.empty()) {
                char guid[64];
                SDL_JoystickGetGUIDString(SDL_JoystickGetGUID(pad.js), guid, sizeof(guid));
                const char* name {SDL_JoystickName(pad.js)};
                captured("{\"guid\":" + jsonQuote(guid) + ",\"name\":" +
                         jsonQuote(name ? name : "") + ",\"raw\":" + jsonQuote(raw) + "}");
                return;
            }
        }
        const int before {(mLeft + 999) / 1000};
        mLeft -= deltaTime;
        if (mLeft <= 0) {
            captured("");
            return;
        }
        if ((mLeft + 999) / 1000 != before)
            showValue(mRows[mCursor]);
        return;
    }
    if (mHeld != 0) {
        mHeldTime += deltaTime;
        if (mHeldTime > 400) {
            mHeldTime -= 100;
            move(mHeld);
        }
    }
}

void GuiTeknoArcade::updateCalibration(int deltaTime)
{
    // the axis that moved furthest from rest, on any device; once it holds still for a moment, that's the step's answer
    const int MOVED {8000}, STILL {600}, HOLD_MS {700};
    mBars.clear();
    int bestPad {-1}, bestAxis {-1}, bestDist {0};
    for (size_t p {0}; p < mPads.size() && p < mRest.size(); ++p) {
        for (size_t a {0}; a < mPads[p].axes.size() && a < mRest[p].size(); ++a) {
            const int now {SDL_JoystickGetAxis(mPads[p].js, static_cast<int>(a))};
            const int dist {std::abs(now - mRest[p][a])};
            if (dist > bestDist) {
                bestDist = dist;
                bestPad = static_cast<int>(p);
                bestAxis = static_cast<int>(a);
            }
        }
    }
    // the bars: each axis of the device that is moving (the first one before anything moves)
    const int barPad {bestPad >= 0 && bestDist > MOVED ? bestPad : (mPads.empty() ? -1 : 0)};
    if (barPad >= 0) {
        mBarPad = barPad;
        for (size_t a {0}; a < mPads[barPad].axes.size() && mBars.size() < 6; ++a) {
            const int now {SDL_JoystickGetAxis(mPads[barPad].js, static_cast<int>(a))};
            std::string name {_("Axis") + " " + std::to_string(a)};
            for (auto& [step, json] : mGot)
                if (json.find("\"axis\":" + std::to_string(a) + ",") != std::string::npos &&
                    json.find("\"pad\":" + std::to_string(barPad) + ",") != std::string::npos)
                    name = step == "left" || step == "right" ? _("Steering") :
                           step == "gas" ? _("Gas") : step == "brake" ? _("Brake") :
                           step == "clutch" ? _("Clutch") : step;
            mBars.push_back({name, (now + 32768) / 65535.0f});
        }
    }
    if (bestPad >= 0 && bestDist > MOVED) {
        const int now {SDL_JoystickGetAxis(mPads[bestPad].js, bestAxis)};
        if (bestPad == mHoldPad && bestAxis == mHoldAxis && std::abs(now - mHoldValue) < STILL) {
            mHoldTime += deltaTime;
            if (mHoldTime >= HOLD_MS) {
                char guid[64];
                SDL_JoystickGetGUIDString(SDL_JoystickGetGUID(mPads[bestPad].js), guid, sizeof(guid));
                const char* name {SDL_JoystickName(mPads[bestPad].js)};
                const std::string json {"{\"pad\":" + std::to_string(bestPad) + ",\"axis\":" +
                                        std::to_string(bestAxis) + ",\"rest\":" +
                                        std::to_string(mRest[bestPad][bestAxis]) + ",\"value\":" +
                                        std::to_string(now) + ",\"guid\":" + jsonQuote(guid) +
                                        ",\"name\":" + jsonQuote(name ? name : "") + "}"};
                mHoldPad = mHoldAxis = -1;
                mHoldTime = 0;
                calibrated(json);
                return;
            }
        }
        else {
            mHoldPad = bestPad;
            mHoldAxis = bestAxis;
            mHoldValue = now;
            mHoldTime = 0;
        }
    }
    else {
        mHoldPad = mHoldAxis = -1;
        mHoldTime = 0;
    }
    mLeft -= deltaTime;
    if (mLeft <= 0) // nothing held: this step is skipped (no clutch)
        calibrated("");
}

void GuiTeknoArcade::calibrated(const std::string& json)
{
    Row& row {mRows[mCursor]};
    if (!json.empty())
        mGot.push_back({row.steps[mStep].first, json});
    if (++mStep < row.steps.size()) {
        mLeft = row.seconds * 1000;
        showValue(row);
        showSide();
        return;
    }
    endCapture();
    mBars.clear();
    mMode = Mode::KEEP;
    showValue(row);
    showSide();
    updateHelpPrompts();
}

int GuiTeknoArcade::sectionOf(const std::string& page) const
{
    // the longest section id the page's own starts with; a page opened from search has its own
    const std::string id {Utils::String::startsWith(page, "feedback") ? "controls" :
                          Utils::String::startsWith(page, "lan")      ? "system" :
                          Utils::String::startsWith(page, "display/theme") ? "menu" :
                                                                        page};
    int found {mSection};
    size_t length {0};
    for (size_t i {1}; i < mSections.size(); ++i)
        if (mSections[i].id.size() > length && Utils::String::startsWith(id, mSections[i].id)) {
            found = static_cast<int>(i);
            length = mSections[i].id.size();
        }
    return found;
}

void GuiTeknoArcade::renderSide(const glm::mat4& trans, const std::string& page)
{
    const float s {mScale};
    const bool focus {mInSide && mWindow->peekGui() == this};
    SettingsLook::sidebar(trans, s);
    float y {160 * s};
    const int shown {page.empty() ? mSection : sectionOf(page)};
    for (int i {0}; i < static_cast<int>(mSections.size()); ++i) {
        const Section& section {mSections[i]};
        const bool here {i == shown}, on {here && focus};
        const float x {38 * s}, w {322 * s};
        float top, h;
        if (i == 0) {
            top = 38 * s;
            h = 40 * s;
        }
        else if (i == 1) {
            top = 88 * s;
            h = 60 * s;
        }
        else {
            if (section.group && i > 2)
                y += 11 * s;
            top = y;
            h = 40 * s;
            y += h;
        }
        mWindow->addHit(trans, x, top, w, h, [this, i] { pickSection(i); });
        if (on || here || i < 2)
            roundRect(trans, x, top, w, h, on ? 0xFFFFFFFF : here ? 0xFFFFFF30 : 0xFFFFFF16,
                      on ? 0xFFFFFFFF : here ? 0xFFFFFF30 : 0xFFFFFF16, false, 12 * s);
        const unsigned int ink {on ? SettingsLook::INK : TEXT};
        if (i == 0) {
            GamePages::icon(trans, "search", x + 12 * s, top + 10 * s, 20 * s, on ? ink : DIM);
            GamePages::text(trans, section.label, 18 * s, FONT_REG, on ? ink : DIM, x + 46 * s,
                            top + (h - SettingsLook::height(18 * s, FONT_REG)) / 2);
        }
        else if (i == 1) {
            const bool nobody {Players::all().empty()};
            if (nobody)
                SettingsLook::iconSquare(trans, "person_add", section.color, x + 12 * s, top + 9 * s, 42 * s);
            else
                GamePages::avatar(trans, Players::current(), x + 12 * s, top + 9 * s, 42 * s);
            GamePages::text(trans,
                            nobody ? section.label :
                                     fitText(Font::get(18 * s, FONT_BOLD), Players::current().name, 210 * s),
                            18 * s, FONT_BOLD, ink, x + 68 * s, top + 7 * s);
            GamePages::text(trans, _("Players, Pictures, Saves"), 15 * s, FONT_REG,
                            on ? SettingsLook::INK_SOFT : DIM, x + 68 * s, top + 31 * s);
            GamePages::icon(trans, "chevron_right", x + w - 32 * s, top + 19 * s, 22 * s,
                            on ? SettingsLook::INK_SOFT : DIM);
        }
        else {
            SettingsLook::iconSquare(trans, section.icon, section.color, x + 12 * s, top + 6 * s, 28 * s);
            GamePages::text(trans, section.label, 19 * s, FONT_REG, ink, x + 56 * s,
                            top + (h - SettingsLook::height(19 * s, FONT_REG)) / 2);
            if (!section.badge.empty()) {
                const float bw {std::max(27 * s, Font::get(15 * s, FONT_BOLD)->sizeText(section.badge).x + 16 * s)};
                roundRect(trans, x + w - 12 * s - bw, top + 9 * s, bw, 22 * s, 0xE5484DFF, 0xE5484DFF, false, 11 * s);
                GamePages::text(trans, section.badge, 15 * s, FONT_BOLD, 0xFFFFFFFF, x + w - 12 * s - bw / 2,
                                top + 20 * s - SettingsLook::height(15 * s, FONT_BOLD) / 2, 0.5f);
            }
        }
    }
}

void GuiTeknoArcade::renderGame(
    const glm::mat4& trans, const std::string& shape, float x, float y, float w, float h)
{
    const float s {mScale}, radius {14 * s * w / (300 * s)};
    if (mGameName.empty()) {
        mGameName = " ";
        for (FileData* game : GamePages::allGames())
            if (const std::string path {game->getScreenshotPath()}; !path.empty()) {
                mGameName = GamePages::title(game);
                mGame = std::make_shared<ImageComponent>();
                mGame->setImage(path);
                break;
            }
    }
    roundRect(trans, x, y, w, h, 0x000000FF, 0x000000FF, false, radius);
    bool smooth {true}, lines {false};
    for (auto& row : mRows) {
        if (row.id == "smooth")
            smooth = row.on;
        if (row.id == "scanlines")
            lines = row.on;
    }
    const float gh {shape == "integer" ? h * 0.86f : h};
    const float gw {shape == "stretch" ? w : gh * 4 / 3};
    const float gx {x + (w - gw) / 2}, gy {y + (h - gh) / 2};
    if (mGame) {
        mGame->setLinearInterpolation(smooth);
        mGame->setResize(gw, gh);
        mGame->setCornerRadius(shape == "stretch" ? radius : 0.0f);
        mGame->setPosition(gx, gy);
        mGame->render(trans);
    }
    else {
        const float r {shape == "stretch" ? radius : 0.0f};
        roundRect(trans, gx, gy, gw, gh, 0x4B3A9BFF, 0xF2994AFF, false, r);
        roundRect(trans, gx + gw * 0.62f, gy + gh * 0.2f, gh * 0.24f, gh * 0.24f, 0xFFE3A8FF, 0xFFE3A8FF, false, gh * 0.12f);
        roundRect(trans, gx, gy + gh * 0.8f, gw, gh * 0.2f, 0x2A1E4DFF, 0x2A1E4DFF, false, r);
        roundRect(trans, gx + gw * 0.2f, gy + gh * 0.56f, gw * 0.1f, gh * 0.24f, 0xE5484DFF, 0xE5484DFF, false, 0.0f);
    }
    if (lines) {
        Renderer::getInstance()->setMatrix(trans);
        const float step {std::max(3.0f, std::round(3 * s))};
        for (float line {gy + step - std::round(step / 3)}; line < gy + gh; line += step)
            Renderer::getInstance()->drawRect(gx, line, gw, std::round(step / 3), 0x00000070, 0x00000070);
    }
}

void GuiTeknoArcade::renderTop(const glm::mat4& trans, float x, float w, float y)
{
    const float s {mScale}, gap {14 * s};
    const bool aside {mInSide && sRoot == this};
    for (size_t i {0}; i < mTiles.size(); ++i) {
        const Tile& tile {mTiles[i]};
        const float tw {(w - gap * (mTiles.size() - 1)) / mTiles.size()}, tx {x + i * (tw + gap)};
        roundRect(trans, tx, y, tw, 118 * s, SettingsLook::CARD, SettingsLook::CARD, false, 18 * s);
        SettingsLook::iconSquare(trans, tile.icon, tile.color, tx + 18 * s, y + 12 * s, 32 * s);
        GamePages::text(trans, tile.value, 26 * s, FONT_BOLD, 0xFFFFFFFF, tx + 18 * s, y + 48 * s);
        GamePages::text(trans, tile.label, 15 * s, FONT_REG, DIM, tx + 18 * s, y + 85 * s);
        mWindow->addHit(trans, tx, y, tw, 118 * s, [this, page = tile.page] {
            sendChanges();
            open(page);
        });
    }
    for (int i {0}; i < static_cast<int>(mCards.size()); ++i) {
        const Card& card {mCards[i]};
        const float cw {(w - gap * (mCards.size() - 1)) / mCards.size()}, cx {x + i * (cw + gap)}, h {155 * s};
        const bool on {i == mCard && mOnCards && !aside}, lit {i == mCardLit};
        const unsigned int fill {on ? 0xFFFFFFFF : lit ? 0x2FA56CFF : i == mCard ? 0xFFFFFF30 : SettingsLook::CARD};
        roundRect(trans, cx, y, cw, h, fill, fill, false, 18 * s);
        const bool empty {card.icon == "add_circle"};
        const unsigned int soft {on ? SettingsLook::INK_SOFT : lit ? 0xFFFFFFFF : DIM};
        GamePages::text(trans, card.title, 15 * s, FONT_REG, soft, cx + cw / 2, y + 12 * s, 0.5f);
        GamePages::icon(trans, card.icon, cx + cw / 2 - 30 * s, y + 35 * s, 60 * s,
                        empty ? soft : on ? SettingsLook::INK : 0xFFFFFFFF);
        const auto bold = Font::get(17 * s, FONT_BOLD);
        GamePages::text(trans, fitText(bold, card.name, cw - 20 * s), 17 * s, FONT_BOLD,
                        on ? SettingsLook::INK : 0xFFFFFFFF, cx + cw / 2, y + 98 * s, 0.5f);
        GamePages::text(trans, card.state, 15 * s, FONT_REG, soft, cx + cw / 2, y + 122 * s, 0.5f);
        mWindow->addHit(trans, cx, y, cw, h, [this, i] {
            mInSide = false;
            mOnCards = true;
            showCard(i);
        });
    }
    if (mPreview) {
        std::string shape {"keep"};
        for (auto& row : mRows)
            if (row.id == "shape" && !row.choices.empty())
                shape = row.choices[row.choice].first;
        renderGame(trans, shape, x, y, 300 * s, 169 * s);
        GamePages::text(trans, _("Live Preview"), 21 * s, FONT_BOLD, 0xFFFFFFFF, x + 324 * s, y + 42 * s);
        GamePages::text(trans, _("Shows each change before you start a game."), 17 * s, FONT_REG, DIM,
                        x + 324 * s, y + 74 * s);
        if (mGame)
            GamePages::text(trans, fitText(Font::get(17 * s, FONT_REG), mGameName, w - 330 * s), 17 * s,
                            FONT_REG, DIM, x + 324 * s, y + 99 * s);
    }
}

void GuiTeknoArcade::renderPictures(const glm::mat4& trans, Row& row, float x, float y, float w)
{
    const float s {mScale};
    const bool on {!mRows.empty() && &row == &mRows[mCursor] && !mOnCards && !(mInSide && sRoot == this)};
    row.labelText->setColor(TEXT);
    row.labelText->setPosition(x + 20 * s, y + 10 * s);
    row.labelText->render(trans);
    const float col {w / std::max<size_t>(1, row.choices.size())}, tw {168 * s}, th {94.5f * s};
    for (size_t i {0}; i < row.choices.size(); ++i) {
        const float tx {x + col * i + (col - tw) / 2}, ty {y + 46 * s};
        const bool chosen {i == row.choice};
        if (chosen) {
            const float edge {(on ? 7 : 5) * s};
            const unsigned int color {on ? 0xFFFFFFFF : 0x3B82F6FF};
            roundRect(trans, tx - edge, ty - edge, tw + 2 * edge, th + 2 * edge, color, color, false, 13 * s);
            roundRect(trans, tx - 3 * s, ty - 3 * s, tw + 6 * s, th + 6 * s, 0x1C1A26FF, 0x1C1A26FF, false, 10 * s);
        }
        if (row.id == "menu:ThemeVariant")
            renderLayout(trans, row.choices[i].first, tx, ty, s);
        else
            renderGame(trans, row.choices[i].first, tx, ty, tw, th);
        GamePages::text(trans, row.choices[i].second, 17 * s, chosen ? FONT_BOLD : FONT_REG,
                        chosen ? 0xFFFFFFFF : DIM, tx + tw / 2, y + 150 * s, 0.5f);
        mWindow->addHit(trans, tx, ty, tw, th + 30 * s, [this, i, id = row.id] {
            for (size_t r {0}; r < mRows.size(); ++r)
                if (mRows[r].id == id) {
                    point(static_cast<int>(r));
                    mRows[r].choice = i;
                }
        });
    }
}

void GuiTeknoArcade::renderList(const glm::mat4& trans, float x, float w, float top, float bottom)
{
    const float s {mScale};
    Renderer* renderer {Renderer::getInstance()};
    if (mRoom != bottom - top) { // a longer or shorter text under it
        mRoom = bottom - top;
        const bool aside {mInSide || mOnCards};
        if (!aside && !mRows.empty())
            keepInView();
    }
    const glm::vec4 clip {trans[3].x + x - 8 * s, trans[3].y + top, trans[3].x + x + w + 8 * s, trans[3].y + bottom};
    renderer->pushClipRect(glm::ivec2 {static_cast<int>(clip.x), static_cast<int>(clip.y)},
                           glm::ivec2 {static_cast<int>(clip.z - clip.x), static_cast<int>(clip.w - clip.y)});
    const float from {top - std::round(mScroll)};
    if (mTop > 0.0f && from + mTop > top)
        renderTop(trans, x, w, from);

    const bool noFocus {mOnCards || (mInSide && sRoot == this)};
    for (int i {0}; i < static_cast<int>(mRows.size()); ++i) {
        Row& row {mRows[i]};
        const float y {from + row.y}, h {row.h};
        if (y + h < top || y > bottom)
            continue;
        if (row.type == "header") {
            row.labelText->setPosition(x + 20 * s, y + h - row.labelText->getSize().y - 6 * s);
            row.labelText->render(trans);
            continue;
        }
        const bool sel {i == mCursor && !noFocus};
        // the box around the rows that belong together
        if (row.first) {
            float boxH {h};
            for (size_t n {static_cast<size_t>(i) + 1}; n < mRows.size() && mRows[n].type != "header" && !mRows[n].first; ++n)
                boxH += mRows[n].h;
            roundRect(trans, x, y, w, boxH, SettingsLook::CARD, SettingsLook::CARD, false, 18 * s);
        }
        if (row.pictures) {
            renderPictures(trans, row, x, y, w);
            continue;
        }
        if (mMode == Mode::LIST || mMode == Mode::CONFIRM)
            mWindow->addHit(
                trans, x, y, w, h,
                [this, i] {
                    point(i);
                    accept();
                },
                [this, i] { point(i); }, clip);
        if (sel)
            roundRect(trans, x, y, w, h, 0xFFFFFFFF, 0xFFFFFFFF, false, 14 * s);
        else if (!row.last && !(i + 1 == mCursor && !noFocus)) {
            renderer->setMatrix(trans);
            renderer->drawRect(x + 20 * s, y + h - 1.0f, w - 20 * s, 1.0f, SettingsLook::LINE, SettingsLook::LINE);
        }
        float right {x + w - 20 * s};
        {
            // a long label (a folder path) gives up its middle rather than run into the value
            float room {right - 34 * s - x - 20 * s};
            if (row.type == "switch")
                room -= 60 * s;
            else if (!row.valueText->getValue().empty())
                room -= row.valueText->getSize().x + 24 * s;
            const std::string text {fitText(row.labelText->getFont(), row.label, room)};
            if (text != row.labelText->getValue())
                row.labelText->setText(text);
        }
        row.labelText->setColor(sel ? SettingsLook::INK : row.type == "info" ? SOFT : TEXT);
        row.labelText->setPosition(x + 20 * s, y + (h - row.labelText->getSize().y) / 2);
        row.labelText->render(trans);
        const unsigned int softInk {sel ? SettingsLook::INK_SOFT : DIM};
        if (row.type == "page" || row.type == "run") {
            GamePages::icon(trans, "chevron_right", right - 22 * s, y + 13 * s, 22 * s, softInk);
            right -= 30 * s;
        }
        if (row.type == "switch") {
            SettingsLook::toggle(trans, row.on, right - 52 * s, y + 8 * s, s);
        }
        else if (!row.valueText->getValue().empty()) {
            const bool asks {sel && mMode != Mode::LIST}, chooses {sel && row.type == "choice" && !asks};
            const float vw {row.valueText->getSize().x};
            if (chooses) {
                GamePages::icon(trans, "chevron_right", right - 20 * s, y + 14 * s, 20 * s, softInk);
                right -= 24 * s;
                GamePages::icon(trans, "chevron_left", right - vw - 24 * s, y + 14 * s, 20 * s, softInk);
            }
            row.valueText->setColor(asks ? 0x5B2FB0FF : softInk);
            row.valueText->setPosition(right - vw, y + (h - row.valueText->getSize().y) / 2);
            row.valueText->render(trans);
        }
    }
    renderer->popClipRect();

    // more above or below: where this is in the whole list
    const float all {mRows.empty() ? 0.0f : mRows.back().y + mRows.back().h};
    if (all > mRoom + 1.0f) {
        const float bar {std::max(30 * s, mRoom * mRoom / all)};
        const float at {top + (mRoom - bar) * std::clamp(mScroll / (all - mRoom), 0.0f, 1.0f)};
        roundRect(trans, x + w + 10 * s, at, 4 * s, bar, 0xFFFFFF40, 0xFFFFFF40, false, 2 * s);
    }
}

void GuiTeknoArcade::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    glm::mat4 trans {parentTrans * getTransform()};
    GamePages::background(trans, mSize);

    // a calibration: what each axis does right now, live
    auto bars = [&](float x, float y, float w) {
        for (auto& [name, frac] : mBars) {
            GamePages::text(trans, name, 16 * s, FONT_REG, SOFT, x, y);
            y += 24 * s;
            roundRect(trans, x, y, w, 14 * s, 0x2F2B42FF, 0x2F2B42FF, false, 7 * s);
            const float fw {std::max(14.0f * s, w * std::clamp(frac, 0.0f, 1.0f))};
            roundRect(trans, x, y, fw, 14 * s, GRAD_A, GRAD_B, true, 7 * s);
            y += 26 * s;
        }
    };

    if (side()) {
        sRoot->renderSide(trans, mPage);
        const float x {410 * s}, w {830 * s};
        float tx {x};
        if (sRoot != this) {
            roundRect(trans, x, 30 * s, 36 * s, 36 * s, 0xFFFFFF20, 0xFFFFFF20, false, 18 * s);
            GamePages::icon(trans, "arrow_back", x + 8 * s, 38 * s, 20 * s, 0xFFFFFFFF);
            mWindow->addHit(trans, x - 6 * s, 24 * s, 48 * s, 48 * s, [] { Window::getInstance()->press("b"); });
            tx += 50 * s;
        }
        GamePages::text(trans, fitText(Font::get(32 * s, FONT_BOLD), mTitle, w - 60 * s), 32 * s, FONT_BOLD,
                        0xFFFFFFFF, tx, 20 * s);
        GamePages::text(trans, fitText(Font::get(17 * s, FONT_REG), sRoot == this ? mAbout : mCrumb, w - 60 * s),
                        17 * s, FONT_REG, DIM, tx, 63 * s);
        mNote->setSize(w - 40 * s, 0);
        const float noteH {mNote->getValue().empty() ? 0.0f : mNote->getSize().y};
        const float bottom {664 * s - std::max(noteH, 48 * s) - 8 * s};
        renderList(trans, x, w, 103 * s, bottom);
        if (noteH > 0.0f) {
            mNote->setPosition(x + 20 * s, mRows.empty() ? 110 * s : bottom + 8 * s);
            mNote->render(trans);
        }
        if (!mBars.empty() && !mRows.empty())
            bars(x + 20 * s, 103 * s + mRows.back().y + mRows.back().h - mScroll + 14 * s, w - 40 * s);
        mWindow->renderHelpPromptsEarly();
        return;
    }

    GamePages::backArrow(trans);
    GamePages::text(trans, mCrumb, 17 * s, FONT_REG, DIM, 96 * s, 30 * s);
    GamePages::text(trans, fitText(Font::get(36 * s, FONT_BOLD), mTitle, 1130 * s), 36 * s, FONT_BOLD,
                    0xFFFFFFFF, 96 * s, 50 * s);
    renderList(trans, 40 * s, 640 * s, 128 * s, 656 * s);

    // the right side: the arcade panel (keys and controller setup), else what the row does
    if (!mPanel.empty()) {
        const float px {PANEL_X * s}, py {PANEL_Y * s};
        const std::string hi {currentStepPanel()};
        auto circle = [&](float cx, float cy, float r, unsigned int color) {
            Renderer::getInstance()->setMatrix(trans);
            roundRect(trans, cx - r, cy - r, 2 * r, 2 * r, color, color, false, r);
        };
        Renderer::getInstance()->setMatrix(trans);
        roundRect(trans, px, py, 540 * s, 320 * s, 0x26223AFF, 0x17151FFF, false, 20 * s);
        const bool stickHi {hi == "up" || hi == "down" || hi == "left" || hi == "right"};
        if (stickHi)
            circle(px + 95 * s, py + 135 * s, 63 * s, 0xFFFFFFFF);
        circle(px + 95 * s, py + 135 * s, 55 * s, 0x0E0D14FF);
        circle(px + 95 * s, py + 135 * s, 23 * s, 0xD33333FF);
        auto label = [&](const std::string& id, float cx, float cy) {
            auto it = mPanelText.find(id);
            if (it == mPanelText.end())
                return;
            it->second->setPosition(cx - it->second->getSize().x / 2, cy);
            it->second->render(trans);
        };
        label(stickHi ? hi : "up", px + 95 * s, py + 200 * s);
        for (auto& b : BUTTONS) {
            const float cx {px + b.x * s}, cy {py + b.y * s};
            if (hi == b.id) {
                circle(cx, cy, 45 * s, 0xFFFFFFFF);
                circle(cx, cy, 41 * s, 0x1C1A26FF);
            }
            circle(cx, cy, 37 * s, b.color);
            TextComponent name {Utils::String::toUpper(b.id), Font::get(18 * s, FONT_BOLD),
                                0xFFFFFFFF, ALIGN_CENTER};
            name.setPosition(cx - name.getSize().x / 2, cy - name.getSize().y / 2);
            name.render(trans);
            label(b.id, cx, cy + 42 * s);
        }
        TextComponent start {_("START") + "  " + mPanel["start"] +
                                 "        " + _("COIN") + "  " +
                                 mPanel["coin"],
                             Font::get(14 * s, FONT_REG),
                             hi == "start" || hi == "coin" ? 0xFFFFFFFF : DIM};
        start.setPosition(px + 200 * s, py + 288 * s);
        start.render(trans);
        mNote->setPosition(px, py + 340 * s);
        mNote->render(trans);
    }
    else if (!mRows.empty()) {
        const float sx {740 * s};
        float sy {150 * s};
        Renderer::getInstance()->setMatrix(trans);
        const Row& current {mRows[mCursor]};
        if (!current.card.empty()) {
            const float top {137 * s}, height {(66 + 62 * current.card.size()) * s};
            roundRect(trans, sx, top, 500 * s, height, 0x1D1930FF, 0x1D1930FF, false, 14 * s);
            const auto bold = Font::get(20 * s, FONT_BOLD);
            GamePages::text(trans, fitText(bold, current.cardTitle, 450 * s), 20 * s, FONT_BOLD,
                            0xFFFFFFFF, sx + 24 * s, top + 16 * s);
            float y {top + 54 * s};
            for (auto& line : current.card) {
                const unsigned int color {line.good ? 0x7FE0A8FF : TEXT};
                GamePages::icon(trans, line.icon, sx + 24 * s, y + 3 * s, 22 * s, color);
                GamePages::text(trans, fitText(Font::get(18 * s, FONT_REG), line.text, 410 * s), 18 * s,
                                FONT_REG, color, sx + 59 * s, y);
                GamePages::text(trans, fitText(Font::get(16 * s, FONT_REG), line.about, 425 * s), 16 * s,
                                FONT_REG, DIM, sx + 59 * s, y + 26 * s);
                y += 62 * s;
            }
            sy = top + height - 128 * s; // the title below it
        }
        else if (mSideImage) {
            mSideIcon->setColorShift(0xFFFFFFFF);
            mSideIcon->setPosition(sx + (200 * s - mSideIcon->getSize().x) / 2,
                                   sy + (134 * s - mSideIcon->getSize().y) / 2);
            mSideIcon->render(trans);
        }
        else {
            roundRect(trans, sx, sy, 200 * s, 134 * s, GRAD_A, GRAD_B, true, 18 * s);
            mSideIcon->setColorShift(0xFFFFFFFF);
            mSideIcon->setPosition(sx + 64 * s, sy + 31 * s);
            mSideIcon->render(trans);
        }
        mSideTitle->setPosition(sx, sy + 158 * s);
        mSideTitle->render(trans);
        mSideText->setPosition(sx, sy + 206 * s);
        mSideText->render(trans);
        mSideItems->setPosition(sx + 4 * s, sy + 220 * s + mSideText->getSize().y);
        mSideItems->render(trans);
        bars(sx, sy + 230 * s + mSideText->getSize().y, 480 * s);
    }
    else {
        mSideText->setPosition(56 * s, 150 * s);
        mSideText->render(trans);
    }
    // the window draws the help bar before the top screen; this one covers it all, so again
    mWindow->renderHelpPromptsEarly();
}

std::vector<HelpPrompt> GuiTeknoArcade::getHelpPrompts()
{
    if (mMode == Mode::BUSY)
        return {HelpPrompt("b", _("stop"))};
    if (mMode == Mode::CAPTURE)
        return mRows[mCursor].type == "calibrate" ? std::vector<HelpPrompt> {HelpPrompt("b", _("cancel"))} :
                                                     std::vector<HelpPrompt> {};
    if (mMode == Mode::KEEP)
        return {HelpPrompt("a", _("keep")), HelpPrompt("b", _("discard"))};
    std::vector<HelpPrompt> prompts;
    if (!mRows.empty() && !mInSide && !mOnCards) {
        const std::string& type {mRows[mCursor].type};
        if (type == "choice")
            prompts.push_back(HelpPrompt("left/right", _("change")));
        else if (type != "info" && type != "header")
            prompts.push_back(HelpPrompt("a", type == "switch" ? _("change") : _("choose")));
    }
    else {
        prompts.push_back(HelpPrompt("a", _("choose")));
    }
    prompts.push_back(HelpPrompt("b", _("back")));
    if (sRoot)
        prompts.push_back(HelpPrompt("search", _("search")));
    return prompts;
}
