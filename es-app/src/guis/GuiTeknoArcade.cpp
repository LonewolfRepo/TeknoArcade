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
#include "guis/GuiAddonStore.h"
#include "guis/GuiGamePages.h"
#include "guis/GuiDetectDevice.h"
#include "guis/GuiMsgBox.h"
#include "guis/GuiPicturePicker.h"
#include "guis/GuiScraperMulti.h"
#include "guis/GuiTextEditKeyboardPopup.h"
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
    bool runTeknoArcade(const std::string& args)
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
            child = pi.hProcess;
        }
        WaitForSingleObject(pi.hProcess, INFINITE);
        DWORD code {1};
        GetExitCodeProcess(pi.hProcess, &code);
        {
            std::lock_guard<std::mutex> lock {childMutex};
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
            child = pid;
        }
        int status {1};
        waitpid(pid, &status, 0);
        {
            std::lock_guard<std::mutex> lock {childMutex};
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
        const std::string dir {Utils::FileSystem::getAppDataDirectory()};
        const std::string in {dir + "/teknoarcade-request.json"};
        const std::string out {dir + "/teknoarcade-reply.json"};
        Utils::FileSystem::removeFile(out);
        {
#if defined(_WIN64)
            std::ofstream file {Utils::String::stringToWideString(in), std::ios::binary};
#else
            std::ofstream file {in, std::ios::binary};
#endif
            file << request;
        }
        if (!runTeknoArcade("settings-api \"" + in + "\" \"" + out + "\"")) {
            LOG(LogError) << "TeknoArcade settings-api failed for " << request;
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
            LOG(LogError) << "TeknoArcade settings-api: no reply for " << request;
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

    const int VISIBLE {9};

    std::string iconPath(const std::string& icon)
    {
        if (Utils::String::startsWith(icon, "avatar_")) { // a player's picture (GuiPicturePicker)
            const std::string character {Players::characterImage(icon.substr(7))};
            if (!character.empty())
                return character;
            if (icon.substr(7) == Players::OWN)
                return ":/graphics/teknoarcade/face.svg";
        }
        return ":/graphics/teknoarcade/" + (icon.empty() ? std::string {"settings"} : icon) + ".svg";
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

    bool isOwnRow(const std::string& id) { return Utils::String::startsWith(id, OWN_ROW); }

    std::string ownRows(const std::string& page)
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
                          std::vector<std::pair<std::string, std::string>> choices) {
            if (std::none_of(choices.cbegin(), choices.cend(),
                             [&](auto& c) { return c.first == value; }))
                choices.push_back({value, value}); // typed into the settings file: shown, not lost
            start(OWN_ROW + name, "choice", label, help, icon);
            json.Key("value");
            json.String(value.c_str());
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

    void saveOwnRow(const std::string& id, const std::string& value)
    {
        const std::string name {id.substr(OWN_ROW.size())};
        auto settings = Settings::getInstance();
        if (name == "DisplayClock" || name == "NavigationSounds" ||
            name == "ScraperUseAccountScreenScraper")
            settings->setBool(name, value == "true");
        else if (name == "ScreensaverType" || Utils::String::startsWith(name, "Scraper"))
            settings->setString(name, value);
        else
            settings->setInt(name, std::atoi(value.c_str()));
        settings->saveFile();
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

bool GuiTeknoArcade::ask(const std::string& page, rapidjson::Document& reply)
{
    return call("{\"page\":" + jsonQuote(page) + "}", reply);
}

bool GuiTeknoArcade::act(const std::string& page, const std::string& id, rapidjson::Document& reply)
{
    return call("{\"page\":" + jsonQuote(page) + ",\"do\":" + jsonQuote(id) + "}", reply);
}

void GuiTeknoArcade::open(const std::string& page)
{
    if ((page == "addons/store" || page == "addons/store/themes") && GamePages::active()) {
        Window::getInstance()->pushGui(new GuiAddonStore(page == "addons/store/themes"));
        return;
    }
    if (GamePages::active())
        for (const auto& player : Players::all())
            if (page == "players/" + player.id + "/picture") {
                Window::getInstance()->pushGui(new GuiPicturePicker(player));
                return;
            }
    rapidjson::Document reply;
    if (!ask(page, reply)) {
        Window::getInstance()->pushGui(
            new GuiMsgBox(_("TeknoArcade did not answer. See es_log.txt for the command."), _("OK"),
                          nullptr, _("QUIT"), [] { Utils::Platform::quitES(); }));
        return;
    }
    auto gui = new GuiTeknoArcade(page);
    gui->load(reply);
    Window::getInstance()->pushGui(gui);
}

void GuiTeknoArcade::refresh()
{
    if (auto top = dynamic_cast<GuiTeknoArcade*>(Window::getInstance()->peekGui()))
        top->reload();
}

GuiTeknoArcade::GuiTeknoArcade(const std::string& page)
    : mScale {Renderer::getScreenHeight() / 720.0f}
    , mPage {page}
    , mCursor {0}
    , mFirst {0}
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
    mCrumb = std::make_shared<TextComponent>("", Font::get(17 * s, FONT_REG), DIM);
    mCrumb->setPosition(96 * s, 34 * s);
    mTitle = std::make_shared<TextComponent>("", Font::get(46 * s, FONT_BLACK), 0xFFFFFFFF);
    mTitle->setPosition(96 * s, 52 * s);
    mLogo = std::make_shared<ImageComponent>();
    mLogo->setLinearInterpolation(true);
    mLogo->setImage(":/graphics/teknoarcade/logo.png");
    mLogo->setResize(0, 40 * s);
    mLogo->setPosition(mSize.x - 48 * s - mLogo->getSize().x, 44 * s);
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
    endCapture();
    if (Utils::String::startsWith(mPage, "players"))
        Players::reload();
    if (Utils::String::startsWith(mPage, "library/checkup"))
        GamePages::readHidden();
}

void GuiTeknoArcade::load(const rapidjson::Value& reply)
{
    const float s {mScale};
    mTitle->setText(str(reply, "title"));
    mCrumb->setText(str(reply, "crumb"));
    const std::string message {linesOf(reply)};
    if (!message.empty())
        mMessage = message;
    mPagePanel = panelOf(reply);

    mRows.clear();
    auto add = [&](const rapidjson::Value& r) {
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
            std::make_shared<TextComponent>(row.label, Font::get(22 * s, FONT_REG), TEXT);
        row.valueText = std::make_shared<TextComponent>("", Font::get(19 * s, FONT_REG), SOFT,
                                                        ALIGN_RIGHT);
        row.iconImage = std::make_shared<ImageComponent>();
        row.iconImage->setLinearInterpolation(true);
        row.iconImage->setImage(iconPath(row.icon));
        row.iconImage->setResize(28 * s, 28 * s);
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
    if (mPage.empty()) {
        rapidjson::Document last;
        last.Parse(R"([{"id": "quit", "type": "action", "label": "Quit TeknoArcade",
            "help": "Close the menu and go back to the desktop", "icon": "power",
            "confirm": "Quit TeknoArcade?"}])");
        for (auto& r : last.GetArray())
            add(r);
    }
    mCursor = std::clamp(mCursor, 0, std::max(0, static_cast<int>(mRows.size()) - 1));
    move(0);
}

void GuiTeknoArcade::showValue(Row& row)
{
    std::string text;
    if (row.type == "choice" && !row.choices.empty())
        text = "<  " + row.choices[row.choice].second + "  >";
    else if (row.type != "switch" && row.type != "choice" && row.type != "header")
        text = row.id == "menu:ScraperPasswordScreenScraper" && !row.value.empty() ? "••••••" :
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
}

void GuiTeknoArcade::move(int dir)
{
    if (mRows.empty()) {
        showSide();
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
    if (mCursor - 1 >= 0 && mCursor - 1 < mFirst && mRows[mCursor - 1].type == "header")
        mFirst = mCursor - 1; // keep a section's header in view above its first row
    if (mCursor < mFirst)
        mFirst = mCursor;
    if (mCursor >= mFirst + VISIBLE)
        mFirst = mCursor - VISIBLE + 1;
    if (dir != 0)
        mMessage.clear();
    showSide();
}

void GuiTeknoArcade::point(int i)
{
    if (i == mCursor || i >= static_cast<int>(mRows.size()))
        return;
    const int was {mCursor};
    mCursor = i;
    mMode = Mode::LIST; // away from a row that asked to press A again
    mMessage.clear();
    showValue(mRows[was]);
    showSide();
    updateHelpPrompts();
}

void GuiTeknoArcade::sendChanges()
{
    std::string set;
    for (auto& row : mRows) {
        if (isOwnRow(row.id))
            continue; // saved as it changes
        std::string now;
        if (row.type == "switch")
            now = row.on ? "true" : "false";
        else if (row.type == "choice" && !row.choices.empty())
            now = row.choices[row.choice].first;
        else if (row.type == "text")
            now = row.value;
        else
            continue;
        if (now == row.startValue)
            continue;
        set += (set.empty() ? "" : ",") + jsonQuote(row.id) + ":" +
               (row.type == "switch" ? now : jsonQuote(now));
        row.startValue = now;
    }
    if (set.empty())
        return;
    rapidjson::Document reply;
    if (!call("{\"page\":" + jsonQuote(mPage) + ",\"set\":{" + set + "}}", reply))
        LOG(LogError) << "TeknoArcade: the changes on page \"" << mPage << "\" were not saved";
}

void GuiTeknoArcade::reload()
{
    sendChanges();
    rapidjson::Document reply;
    if (call("{\"page\":" + jsonQuote(mPage) + "}", reply))
        load(reply);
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
                        if (isOwnRow(id))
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
    if (isOwnRow(row.id))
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
    sendChanges();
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
    if (config->isMappedTo("b", input)) {
        sendChanges();
        delete this;
        return true;
    }
    if (config->isMappedTo("a", input)) {
        accept();
        return true;
    }
    if (config->isMappedLike("up", input) || config->isMappedLike("down", input)) {
        mHeld = config->isMappedLike("up", input) ? -1 : 1;
        mHeldTime = 0;
        move(mHeld);
        return true;
    }
    if (config->isMappedLike("left", input) || config->isMappedLike("right", input)) {
        change(config->isMappedLike("left", input) ? -1 : 1);
        return true;
    }
    return GuiComponent::input(config, input);
}

void GuiTeknoArcade::update(int deltaTime)
{
    GuiComponent::update(deltaTime);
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

void GuiTeknoArcade::render(const glm::mat4& parentTrans)
{
    const float s {mScale};
    glm::mat4 trans {parentTrans * getTransform()};
    GamePages::background(trans, mSize);

    mCrumb->render(trans);
    mTitle->render(trans);
    mLogo->render(trans);
    GamePages::backArrow(trans);

    // the list
    const float x0 {40 * s}, w {640 * s}, rowH {56 * s};
    for (int i {mFirst}; i < static_cast<int>(mRows.size()) && i < mFirst + VISIBLE; ++i) {
        Row& row {mRows[i]};
        const float y {140 * s + (i - mFirst) * rowH};
        const bool sel {i == mCursor};
        Renderer::getInstance()->setMatrix(trans);
        if (row.type == "header") {
            row.labelText->setPosition(x0 + 18 * s, y + rowH - row.labelText->getSize().y - 8 * s);
            row.labelText->render(trans);
            continue;
        }
        if (mMode == Mode::LIST || mMode == Mode::CONFIRM)
            mWindow->addHit(
                trans, x0, y, w, rowH,
                [this, i] {
                    point(i);
                    accept();
                },
                [this, i] { point(i); });
        if (sel)
            roundRect(trans, x0, y, w, rowH, GRAD_A, GRAD_B, true, 12 * s);
        row.iconImage->setColorShift(
            sel || Utils::String::endsWith(iconPath(row.icon), ".png") ? 0xFFFFFFFF : ICON);
        row.iconImage->setPosition(x0 + 18 * s, y + 14 * s);
        row.iconImage->render(trans);
        row.labelText->setColor(sel ? 0xFFFFFFFF : TEXT);
        float right {x0 + w - 18 * s};
        {
            // a long label (a folder path) gives up its middle rather than run into the value
            float room {right - 34 * s - x0 - 62 * s};
            if (row.type == "switch")
                room -= 60 * s;
            else if (!row.valueText->getValue().empty())
                room -= row.valueText->getSize().x + 24 * s;
            const std::string text {fitText(row.labelText->getFont(), row.label, room)};
            if (text != row.labelText->getValue())
                row.labelText->setText(text);
        }
        row.labelText->setPosition(x0 + 62 * s, y + (rowH - row.labelText->getSize().y) / 2);
        row.labelText->render(trans);
        if (row.type == "page" || row.type == "run") {
            ImageComponent chevron;
            chevron.setImage(iconPath("chevron_right"));
            chevron.setResize(30 * s, 30 * s);
            chevron.setColorShift(sel ? 0xFFFFFFFF : 0x8C88A8FF);
            chevron.setPosition(right - 30 * s, y + 13 * s);
            chevron.render(trans);
            right -= 34 * s;
        }
        if (row.type == "switch") {
            Renderer::getInstance()->setMatrix(trans);
            const float sx {right - 50 * s}, sy {y + 14 * s};
            roundRect(trans, sx, sy, 50 * s, 28 * s, row.on ? 0x2BB673FF : 0x3A3750FF,
                                row.on ? 0x2BB673FF : 0x3A3750FF, false, 14 * s);
            const float kx {row.on ? sx + 26 * s : sx + 4 * s};
            roundRect(trans, kx, sy + 4 * s, 20 * s, 20 * s, row.on ? 0xFFFFFFFF : 0x8A86A3FF,
                                row.on ? 0xFFFFFFFF : 0x8A86A3FF, false, 10 * s);
        }
        else if (!row.valueText->getValue().empty()) {
            const bool pill {sel && mMode != Mode::LIST};
            const float vw {row.valueText->getSize().x};
            const float vx {right - vw - (pill ? 12 * s : 0)};
            if (pill) {
                Renderer::getInstance()->setMatrix(trans);
                roundRect(trans, vx - 12 * s, y + 10 * s, vw + 24 * s, rowH - 20 * s,
                                    0xFFFFFFFF, 0xFFFFFFFF, false, 8 * s);
            }
            row.valueText->setColor(pill ? 0x5B2FB0FF : sel ? 0xFFFFFFFF : SOFT);
            row.valueText->setPosition(vx, y + (rowH - row.valueText->getSize().y) / 2);
            row.valueText->render(trans);
        }
    }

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
        // a calibration: what each axis does right now, live
        float by {sy + 230 * s + mSideText->getSize().y};
        for (auto& [name, frac] : mBars) {
            TextComponent label {name, Font::get(16 * s, FONT_REG), SOFT};
            label.setPosition(sx, by);
            label.render(trans);
            by += 24 * s;
            Renderer::getInstance()->setMatrix(trans);
            roundRect(trans, sx, by, 480 * s, 14 * s, 0x2F2B42FF, 0x2F2B42FF, false, 7 * s);
            const float fw {std::max(14.0f * s, 480 * s * std::clamp(frac, 0.0f, 1.0f))};
            roundRect(trans, sx, by, fw, 14 * s, GRAD_A, GRAD_B, true, 7 * s);
            by += 30 * s;
        }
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
    std::vector<HelpPrompt> prompts {HelpPrompt("up/down", _("choose"))};
    if (!mRows.empty()) {
        const std::string& type {mRows[mCursor].type};
        if (type == "switch" || type == "choice")
            prompts.push_back(HelpPrompt("left/right", _("change")));
        if (type != "info" && type != "header")
            prompts.push_back(HelpPrompt("a", _("select")));
    }
    prompts.push_back(HelpPrompt("b", _("back")));
    return prompts;
}
