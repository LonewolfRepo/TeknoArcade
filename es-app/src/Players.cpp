//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  Players.cpp
//
//  The people who play (see Players.h).
//

#include "Players.h"

#include "CollectionSystemsManager.h"
#include "FileData.h"
#include "FileFilterIndex.h"
#include "Lists.h"
#include "Log.h"
#include "Settings.h"
#include "SystemData.h"
#include "guis/GuiGamePages.h"
#include "utils/FileSystemUtil.h"
#include "utils/StringUtil.h"
#include "utils/TimeUtil.h"
#include "views/ViewController.h"

#include <rapidjson/document.h>
#include <rapidjson/prettywriter.h>
#include <rapidjson/stringbuffer.h>

#include <SDL2/SDL_stdinc.h>

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <sstream>

namespace
{
    // what a player keeps of each game, with the value a game has before anyone plays it
    const std::pair<const char*, const char*> KEPT[] {
        {"favorite", "false"}, {"playcount", "0"}, {"playtime", "0"}, {"lastplayed", "0"}};
    const std::vector<std::string> PICTURES {"alien", "robot",   "ninja", "cat",    "dog",   "ghost",
                                             "rocket", "crown", "penguin", "owl", "turtle", "wizard"};
    // from free games, their artists are in resources/graphics/teknoarcade/PlayerPictures.md; the first ones are SuperTuxKart's
    const std::vector<std::string> CHARACTERS {
        "adiumy",     "amanda",        "emule",     "gavroche", "gnu",         "kiki",
        "konqi",      "nolok",         "pidgin",    "puffy",    "pepper",      "sara",
        "suzanne",    "tux",           "wilber",    "xue",      "assassin",    "royal warrior",
        "arch mage",  "red mage",      "duelist",   "general",  "necromancer", "dwarf lord",
        "elf archer", "drake",         "skeleton",  "orc",      "merman",      "troll"};
    const int FROM_KART {16};

    bool has(const std::vector<std::string>& names, const std::string& name)
    {
        return std::find(names.cbegin(), names.cend(), name) != names.cend();
    }

    std::vector<Players::Player> sPlayers;
    std::string sCurrent; // "" is the guest
    bool sAsk {true};
    bool sReady {false}; // the games in the menu are the current player's: they may be saved
    int sVersion {0};

    std::filesystem::path fileOf(const std::string& name)
    {
        const std::string path {Utils::FileSystem::getAppDataDirectory() + "/players/" + name +
                                ".json"};
#if defined(_WIN64)
        return Utils::String::stringToWideString(path);
#else
        return path;
#endif
    }

    // {} for a file that isn't there; false for one that can't be read
    bool read(const std::string& name, rapidjson::Document& doc)
    {
        doc.SetObject();
        const auto path = fileOf(name);
        std::error_code error;
        if (!std::filesystem::exists(path, error) && !error)
            return true;
        std::ifstream file {path, std::ios::binary};
        std::stringstream text;
        text << file.rdbuf();
        doc.Parse(text.str().c_str());
        if (!file || doc.HasParseError() || !doc.IsObject()) {
            LOG(LogError) << "Players: can't read players/" << name << ".json";
            doc.SetObject();
            return false;
        }
        return true;
    }

    // Written beside the old file first, so that a power cut leaves one of the two whole.
    void write(const std::string& name, const rapidjson::Document& doc)
    {
        rapidjson::StringBuffer buffer;
        rapidjson::PrettyWriter<rapidjson::StringBuffer> writer {buffer};
        writer.SetIndent(' ', 1);
        doc.Accept(writer);
        const auto path = fileOf(name);
        auto fresh = path;
        fresh += ".new";
        std::error_code error;
        std::filesystem::create_directories(path.parent_path(), error);
        {
            std::ofstream file {fresh, std::ios::binary};
            file << buffer.GetString();
            file.close();
            if (!file) {
                LOG(LogError) << "Players: can't write players/" << name << ".json";
                return;
            }
        }
        std::filesystem::rename(fresh, path, error);
        if (error)
            LOG(LogError) << "Players: can't write players/" << name << ".json: " << error.message();
    }

    std::string text(const rapidjson::Value& object, const char* key)
    {
        return object.IsObject() && object.HasMember(key) && object[key].IsString() ?
                   object[key].GetString() :
                   "";
    }

    void writePlayers()
    {
        rapidjson::Document doc;
        doc.SetObject();
        auto& alloc = doc.GetAllocator();
        auto str = [&alloc](const std::string& s) {
            return rapidjson::Value {s.c_str(), static_cast<rapidjson::SizeType>(s.size()), alloc};
        };
        doc.AddMember("current", str(sCurrent), alloc);
        doc.AddMember("ask", sAsk, alloc);
        rapidjson::Value players {rapidjson::kArrayType};
        for (const auto& player : sPlayers) {
            rapidjson::Value p {rapidjson::kObjectType};
            p.AddMember("id", str(player.id), alloc);
            p.AddMember("name", str(player.name), alloc);
            p.AddMember("picture", str(player.picture), alloc);
            p.AddMember("own_saves", player.ownSaves, alloc);
            if (player.picture == Players::OWN)
                p.AddMember("file", str(player.file), alloc);
            if (!player.about.empty())
                p.AddMember("about", str(player.about), alloc);
            players.PushBack(p, alloc);
        }
        doc.AddMember("players", players, alloc);
        write("players", doc);
    }

    void readPlayers()
    {
        rapidjson::Document doc;
        if (!read("players", doc))
            return; // keep who we know
        sPlayers.clear();
        if (doc.HasMember("players") && doc["players"].IsArray())
            for (const auto& p : doc["players"].GetArray()) {
                const std::string id {text(p, "id")};
                if (id.size() < 2 || id[0] != 'p' ||
                    id.find_first_not_of("0123456789", 1) != std::string::npos)
                    continue; // an id names a file
                std::string picture {text(p, "picture")};
                const std::string file {picture == Players::OWN ? text(p, "file") : ""};
                if (!has(PICTURES, picture) && !has(CHARACTERS, picture) && file.empty())
                    picture = PICTURES.front();
                sPlayers.push_back({id, text(p, "name"), picture,
                                    p.HasMember("own_saves") && p["own_saves"].IsBool() &&
                                        p["own_saves"].GetBool(),
                                    file, text(p, "about")});
            }
        sCurrent = text(doc, "current");
        sAsk = !doc.HasMember("ask") || !doc["ask"].IsBool() || doc["ask"].GetBool();
    }

    bool known(const std::string& id)
    {
        return std::any_of(sPlayers.cbegin(), sPlayers.cend(),
                           [&id](const Players::Player& p) { return p.id == id; });
    }

    // every game of the systems on disk, with the name a player's file has for it
    template <typename T> void eachGame(const T& run)
    {
        for (SystemData* system : SystemData::sSystemVector) {
            if (system->isCollection() || !system->isGameSystem() || system->getName() == "teknoarcade")
                continue;
            for (FileData* game : system->getRootFolder()->getFilesRecursive(GAME))
                run(system, game, Players::gameKey(game));
        }
    }

    // Show this player's favorites and play time ("" is the guest: none).
    bool apply(const std::string& id)
    {
        rapidjson::Document doc;
        doc.SetObject();
        if (!id.empty() && !read(id, doc))
            return false;
        std::vector<FileData*> changed;
        std::vector<SystemData*> systems;
        eachGame([&](SystemData* system, FileData* game, const std::string& key) {
            const auto kept = doc.FindMember(key.c_str());
            bool differs {false};
            std::string values[4];
            for (int i {0}; i < 4; ++i) {
                values[i] = kept == doc.MemberEnd() ? "" : text(kept->value, KEPT[i].first);
                if (values[i].empty())
                    values[i] = KEPT[i].second;
                differs = differs || game->metadata.get(KEPT[i].first) != values[i];
            }
            if (!differs)
                return;
            system->getIndex()->removeFromIndex(game);
            for (int i {0}; i < 4; ++i)
                game->metadata.set(KEPT[i].first, values[i]);
            system->getIndex()->addToIndex(game);
            changed.push_back(game);
            if (systems.empty() || systems.back() != system)
                systems.push_back(system);
        });
        // shortcut: the collections update game by game, slow past some hundreds of played games
        for (FileData* game : changed)
            CollectionSystemsManager::getInstance()->refreshCollectionSystems(game);
        for (SystemData* system : systems) {
            ViewController::getInstance()->onFileChanged(system->getRootFolder(), true);
            if (Settings::getInstance()->getString("SaveGamelistsMode") == "always")
                system->writeMetaData();
        }
        LOG(LogInfo) << "Players: now \"" << id << "\", " << changed.size() << " games changed";
        return true;
    }

    // After any change: what games started from here are told, and the screens' cue to look again.
    void changed()
    {
        const Players::Player& player {Players::current()};
        SDL_setenv("TEKNOARCADE_PLAYER", player.ownSaves ? player.id.c_str() : "", 1);
        SDL_setenv("TEKNOARCADE_WHO", player.id.c_str(), 1); // whose achievements a game wins
        GamePages::applyTheme(sCurrent);
        Lists::start();
        ++sVersion;
    }
} // namespace

namespace Players
{
    std::string gameKey(FileData* game)
    {
        SystemData* system {game->getSourceFileData()->getSystem()};
        std::string path {Utils::FileSystem::createRelativePath(game->getPath(),
                                                                system->getStartPath(), false)};
        if (Utils::String::startsWith(path, "./"))
            path = path.substr(2);
        return system->getName() + "/" + path;
    }

    void start()
    {
        readPlayers();
        if (!known(sCurrent))
            sCurrent.clear();
        sReady = !sPlayers.empty() && apply(sCurrent);
        changed();
    }

    void reload()
    {
        const std::vector<Player> before {sPlayers};
        const std::string was {sCurrent};
        readPlayers();
        sCurrent = was;
        if (sPlayers.empty()) {
            // the last player is gone: the menu keeps what they had
            if (!before.empty() && was.empty())
                apply(before.back().id);
            sCurrent.clear();
            sReady = false;
        }
        else if (!was.empty() && !known(was)) {
            sCurrent.clear();
            writePlayers();
            apply("");
        }
        changed();
    }

    void save()
    {
        if (!sReady || sCurrent.empty())
            return;
        rapidjson::Document doc;
        if (!read(sCurrent, doc))
            return;
        auto& alloc = doc.GetAllocator();
        // on top of what the file has: games on a disk that isn't connected now stay in it
        eachGame([&](SystemData*, FileData* game, const std::string& key) {
            rapidjson::Value kept {rapidjson::kObjectType};
            for (const auto& [name, none] : KEPT) {
                const std::string& value {game->metadata.get(name)};
                if (!value.empty() && value != none)
                    kept.AddMember(rapidjson::StringRef(name), rapidjson::Value {value.c_str(), alloc},
                                   alloc);
            }
            doc.RemoveMember(key.c_str());
            if (kept.MemberCount() > 0)
                doc.AddMember(rapidjson::Value {key.c_str(), alloc}, kept, alloc);
        });
        write(sCurrent, doc);
    }

    const std::vector<Player>& all() { return sPlayers; }

    const Player& guest()
    {
        static const Player player {"", "Guest", "guest"};
        return player;
    }

    const Player& current()
    {
        for (const auto& player : sPlayers)
            if (player.id == sCurrent)
                return player;
        return guest();
    }

    bool ask() { return sAsk && !sPlayers.empty(); }

    int version() { return sVersion; }

    bool choose(const std::string& id)
    {
        if (id == sCurrent)
            return true;
        rapidjson::Document check;
        if (!id.empty() && !read(id, check))
            return false;
        save();
        sCurrent = id;
        writePlayers(); // first: stopped halfway, the next start finishes it
        sReady = apply(id);
        changed();
        return true;
    }

    std::string add(const std::string& name)
    {
        int number {1};
        std::error_code error;
        while (known("p" + std::to_string(number)) ||
               std::filesystem::exists(fileOf("p" + std::to_string(number)), error))
            ++number; // never a removed player's file
        const std::string id {"p" + std::to_string(number)};
        const bool first {sPlayers.empty()};
        sPlayers.push_back({id, name, PICTURES[(number - 1) % PICTURES.size()]});
        if (first) { // what the menu has so far is theirs
            sCurrent = id;
            sReady = true;
            save();
        }
        writePlayers();
        changed();
        return id;
    }

    void setPicture(const std::string& id, const std::string& picture, const std::string& file)
    {
        reload(); // a Settings page may just have changed their name
        for (auto& player : sPlayers)
            if (player.id == id) {
                player.picture = picture;
                player.file = file;
            }
        writePlayers();
        changed();
    }

    const std::vector<std::string>& pictures(bool characters)
    {
        return characters ? CHARACTERS : PICTURES;
    }

    std::string characterImage(const std::string& picture)
    {
        return has(CHARACTERS, picture) ? ":/graphics/teknoarcade/avatar_" +
                                              Utils::String::replace(picture, " ", "_") + ".png" :
                                          "";
    }

    std::string characterGame(const std::string& picture)
    {
        return std::find(CHARACTERS.cbegin(), CHARACTERS.cend(), picture) - CHARACTERS.cbegin() <
                       FROM_KART ?
                   "SuperTuxKart" :
                   "Battle for Wesnoth";
    }

    bool readFile(const std::string& name, rapidjson::Document& doc) { return read(name, doc); }

    void writeFile(const std::string& name, const rapidjson::Document& doc) { write(name, doc); }

    void played(long long seconds)
    {
        rapidjson::Document doc;
        if (sCurrent.empty() || seconds <= 0 || !read("history-" + sCurrent, doc))
            return;
        // shortcut: a game played past midnight on a month's last day counts in the month it ended
        const std::string month {Utils::Time::timeToString(Utils::Time::now(), "%Y-%m")};
        auto& alloc = doc.GetAllocator();
        if (doc.HasMember(month.c_str()) && doc[month.c_str()].IsInt64())
            seconds += doc[month.c_str()].GetInt64();
        doc.RemoveMember(month.c_str());
        doc.AddMember(rapidjson::Value {month.c_str(), alloc}, rapidjson::Value {static_cast<int64_t>(seconds)}, alloc);
        write("history-" + sCurrent, doc);
    }

    long long playTime(const Player& player)
    {
        long long total {0};
        rapidjson::Document doc;
        if (player.id.empty() || !read(player.id, doc))
            return 0;
        for (const auto& game : doc.GetObject())
            total += std::atoll(text(game.value, "playtime").c_str());
        return total;
    }

    unsigned int color(const Player& player)
    {
        static const unsigned int colors[] {0x2FA866FF, 0x1877C4FF, 0xC4503FFF, 0x8A5A24FF,
                                            0x8E44D8FF, 0x1F8A8AFF, 0xB03A7AFF, 0x5B6B2EFF};
        return player.id.empty() ? 0x5A5575FF : colors[(std::atoi(player.id.c_str() + 1) - 1) % 8];
    }
} // namespace Players
