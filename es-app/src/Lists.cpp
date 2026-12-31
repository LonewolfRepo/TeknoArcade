//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  Lists.cpp
//
//  A player's lists, how far they are in a game, and the Library's filter (see Lists.h).
//

#include "Lists.h"

#include "FileData.h"
#include "Players.h"
#include "SystemData.h"
#include "guis/GuiGamePages.h"
#include "utils/FileSystemUtil.h"
#include "utils/LocalizationUtil.h"
#include "utils/StringUtil.h"

#include <rapidjson/document.h>

#include <algorithm>
#include <fstream>
#include <map>
#include <sstream>

namespace
{
    const std::vector<std::string> STATUS_IDS {"", "want", "playing", "finished"};

    std::vector<Lists::List> sLists;
    std::map<std::string, int> sStatus;
    std::string sShown;
    std::string sChosen[Lists::FIELDS];
    bool sKeep {false}; // the file was read: it may be written
    int sVersion {1};

    // the guest's are gone with them, as their favorites are
    bool guest() { return Players::current().id.empty() && !Players::all().empty(); }

    std::string fileName()
    {
        return "lists-" + (Players::all().empty() ? std::string {"everyone"} : Players::current().id);
    }

    void changed()
    {
        ++sVersion;
        if (!sKeep || guest())
            return;
        rapidjson::Document doc;
        doc.SetObject();
        auto& alloc = doc.GetAllocator();
        auto str = [&alloc](const std::string& s) {
            return rapidjson::Value {s.c_str(), static_cast<rapidjson::SizeType>(s.size()), alloc};
        };
        rapidjson::Value lists {rapidjson::kArrayType}, status {rapidjson::kObjectType};
        for (const auto& list : sLists) {
            rapidjson::Value one {rapidjson::kObjectType}, games {rapidjson::kArrayType};
            for (const auto& key : list.games)
                games.PushBack(str(key), alloc);
            one.AddMember("id", str(list.id), alloc);
            one.AddMember("name", str(list.name), alloc);
            one.AddMember("games", games, alloc);
            lists.PushBack(one, alloc);
        }
        for (const auto& [key, value] : sStatus)
            status.AddMember(str(key), str(STATUS_IDS[value]), alloc);
        doc.AddMember("lists", lists, alloc);
        doc.AddMember("status", status, alloc);
        Players::writeFile(fileName(), doc);
    }

    std::string field(FileData* game, const char* key)
    {
        const std::string value {game->getSourceFileData()->metadata.get(key)};
        return value == "unknown" ? "" : value;
    }

    std::vector<std::string> genres(FileData* game)
    {
        std::vector<std::string> out;
        for (const std::string& part : Utils::String::delimitedStringToVector(
                 Utils::String::replace(field(game, "genre"), "/", ","), ","))
            if (const std::string tag {Utils::String::trim(part)}; !tag.empty())
                out.push_back(tag);
        return out;
    }

    int year(FileData* game) // 0 without one
    {
        const int value {std::atoi(field(game, "releasedate").substr(0, 4).c_str())};
        return value > 1970 ? value : 0;
    }

    int players(FileData* game) // the most at once: "1-4"
    {
        const std::string value {field(game, "players")};
        const size_t dash {value.find_last_of("-, ")};
        return std::atoi(value.substr(dash == std::string::npos ? 0 : dash + 1).c_str());
    }

    // "steam" for a game that Steam has (stores.py's .pcgame)
    std::string store(FileData* game)
    {
        static std::map<std::string, std::string> known;
        const std::string path {game->getSourceFileData()->getPath()};
        if (!Utils::String::endsWith(path, ".pcgame"))
            return "";
        const auto it = known.find(path);
        if (it != known.cend())
            return it->second;
#if defined(_WIN64)
        std::ifstream file {Utils::String::stringToWideString(path), std::ios::binary};
#else
        std::ifstream file {path, std::ios::binary};
#endif
        std::stringstream text;
        text << file.rdbuf();
        rapidjson::Document doc;
        doc.Parse(text.str().c_str());
        return known[path] = !doc.HasParseError() && doc.IsObject() && doc.HasMember("store") &&
                                     doc["store"].IsString() ?
                                 doc["store"].GetString() :
                                 "";
    }

    bool passes(FileData* game)
    {
        using namespace Lists;
        for (int i {GENRE}; i < FIELDS; ++i) {
            const std::string& want {sChosen[i]};
            if (want.empty())
                continue;
            bool ok {false};
            if (i == GENRE) {
                const auto has = genres(game);
                ok = std::find(has.cbegin(), has.cend(), want) != has.cend();
            }
            else if (i == PLAYERS)
                ok = want == "1" ? players(game) == 1 : players(game) >= std::atoi(want.c_str());
            else if (i == YEAR)
                ok = year(game) / 10 * 10 == std::atoi(want.c_str());
            else if (i == RATING) // in tenths of a star
                ok = game->getSourceFileData()->metadata.getFloat("rating") * 50.0f + 0.5f >=
                     std::atoi(want.c_str());
            else if (i == HOW_FAR)
                ok = status(game) == std::atoi(want.c_str());
            else
                ok = store(game) == want;
            if (!ok)
                return false;
        }
        return true;
    }

    std::string clean(const std::string& typed)
    {
        std::string name {Utils::String::trim(typed)};
        while (Utils::String::unicodeLength(name) > 24) {
            while ((name.back() & 0xC0) == 0x80)
                name.pop_back(); // the rest of a letter of several bytes
            name.pop_back();
        }
        return name;
    }
} // namespace

namespace Lists
{
    void start()
    {
        static std::string was {"?"};
        const std::string name {fileName()};
        if (name == was)
            return;
        const bool same {(was == "lists-everyone" && Players::all().size() == 1) || name == "lists-everyone"};
        const bool first {was == "?"};
        was = name;
        sShown.clear();
        if (same && !first && sKeep) { // the first player takes over what the menu has, and the last one leaves it theirs
            changed();
            return;
        }
        sLists.clear();
        sStatus.clear();
        ++sVersion;
        rapidjson::Document doc;
        sKeep = !guest() && Players::readFile(name, doc);
        if (!sKeep)
            return;
        if (doc.HasMember("lists") && doc["lists"].IsArray())
            for (const auto& one : doc["lists"].GetArray())
                if (one.IsObject() && one.HasMember("id") && one["id"].IsString() && one.HasMember("name") &&
                    one["name"].IsString() && one.HasMember("games") && one["games"].IsArray()) {
                    List list {one["id"].GetString(), one["name"].GetString(), {}};
                    for (const auto& key : one["games"].GetArray())
                        if (key.IsString())
                            list.games.insert(key.GetString());
                    sLists.push_back(list);
                }
        if (doc.HasMember("status") && doc["status"].IsObject())
            for (const auto& game : doc["status"].GetObject())
                if (game.value.IsString()) {
                    const auto it = std::find(STATUS_IDS.cbegin() + 1, STATUS_IDS.cend(), game.value.GetString());
                    if (it != STATUS_IDS.cend())
                        sStatus[game.name.GetString()] = static_cast<int>(it - STATUS_IDS.cbegin());
                }
    }

    const std::vector<List>& all() { return sLists; }

    const List* find(const std::string& id)
    {
        for (const auto& list : sLists)
            if (list.id == id)
                return &list;
        return nullptr;
    }

    std::string add(const std::string& name)
    {
        if (clean(name).empty())
            return "";
        int number {1};
        while (find("l" + std::to_string(number)) != nullptr)
            ++number;
        sLists.push_back({"l" + std::to_string(number), clean(name), {}});
        const std::string id {sLists.back().id};
        changed();
        return id;
    }

    void rename(const std::string& id, const std::string& name)
    {
        for (auto& list : sLists)
            if (list.id == id && !clean(name).empty())
                list.name = clean(name);
        changed();
    }

    void remove(const std::string& id)
    {
        sLists.erase(std::remove_if(sLists.begin(), sLists.end(), [&id](const List& list) { return list.id == id; }),
                     sLists.end());
        if (sShown == id)
            sShown.clear();
        changed();
    }

    bool has(const List& list, FileData* game) { return list.games.count(Players::gameKey(game)) > 0; }

    void put(const std::string& id, const std::vector<FileData*>& games, bool in)
    {
        for (auto& list : sLists)
            if (list.id == id)
                for (FileData* game : games)
                    for (FileData* copy : GamePages::versions(game)) {
                        if (in)
                            list.games.insert(Players::gameKey(copy));
                        else
                            list.games.erase(Players::gameKey(copy));
                    }
        changed();
    }

    int status(FileData* game)
    {
        if (sStatus.empty())
            return NOT_SET;
        const auto it = sStatus.find(Players::gameKey(game));
        return it == sStatus.cend() ? static_cast<int>(NOT_SET) : it->second;
    }

    void setStatus(FileData* game, int status)
    {
        for (FileData* copy : GamePages::versions(game)) {
            if (status == NOT_SET)
                sStatus.erase(Players::gameKey(copy));
            else
                sStatus[Players::gameKey(copy)] = status;
        }
        changed();
    }

    std::string statusName(int status)
    {
        return status == WANT     ? _("Want To Play") :
               status == PLAYING  ? _("Playing") :
               status == FINISHED ? _("Finished") :
                                    _("Not Set");
    }

    unsigned int statusColor(int status)
    {
        return status == WANT ? 0x9A6420FF : status == PLAYING ? 0x2FA56CFF : 0x1877C4FF;
    }

    int version() { return sVersion; }

    const std::string& shown() { return sShown; }

    void show(const std::string& id)
    {
        if (id == sShown)
            return;
        sShown = id;
        ++sVersion;
    }

    std::string fieldName(int field)
    {
        const std::string names[] {_("Sort By"), _("Genre"),   _("Players"), _("Year"),
                                   _("Rating"),  _("How Far"), _("Store")};
        return names[field];
    }

    std::vector<std::pair<std::string, std::string>> choices(int field)
    {
        if (field == SORT)
            return {{"", _("Name")},          {"played", _("Last Played")}, {"most", _("Most Played")},
                    {"rating", _("Rating")}, {"new", _("Newest")},         {"old", _("Oldest")}};
        std::vector<std::pair<std::string, std::string>> out {{"", _("Any")}};
        if (field == PLAYERS)
            out.insert(out.end(), {{"1", _("1 Player")}, {"2", _("2 Or More")}, {"3", _("3 Or More")}, {"4", _("4 Or More")}});
        else if (field == RATING)
            out.insert(out.end(), {{"30", _("3 Or More")}, {"40", _("4 Or More")}, {"45", _("4.5 Or More")}});
        else if (field == HOW_FAR)
            for (int status {NOT_SET}; status <= FINISHED; ++status)
                out.push_back({std::to_string(status), statusName(status)});
        else {
            std::set<std::string> found;
            for (FileData* game : GamePages::allGames()) {
                if (field == GENRE)
                    for (const std::string& genre : genres(game))
                        found.insert(genre);
                else if (field == YEAR && year(game) > 0)
                    found.insert(std::to_string(year(game) / 10 * 10));
                else if (field == STORE && !store(game).empty())
                    found.insert(store(game));
            }
            for (const std::string& value : found)
                out.push_back({value, field == YEAR     ? value + "s" :
                                      value == "steam" ? "Steam" :
                                      value == "gog"   ? "GOG" :
                                      value == "itch"  ? "itch.io" :
                                                         value});
        }
        return out;
    }

    const std::string& chosen(int field) { return sChosen[field]; }

    void choose(int field, const std::string& value)
    {
        sChosen[field] = value;
        ++sVersion;
    }

    void clear()
    {
        for (std::string& value : sChosen)
            value.clear();
        ++sVersion;
    }

    int filters()
    {
        int count {0};
        for (int i {GENRE}; i < FIELDS; ++i)
            count += !sChosen[i].empty();
        return count;
    }

    std::vector<FileData*> narrow(const std::vector<FileData*>& games, SystemData* system)
    {
        const List* list {system->getName() == "all" ? find(sShown) : nullptr};
        std::vector<FileData*> out;
        for (FileData* game : games)
            if (game->getType() != GAME ? list == nullptr && filters() == 0 :
                                          (list == nullptr || has(*list, game)) && passes(game))
                out.push_back(game);
        const std::string& sort {sChosen[SORT]};
        if (sort.empty())
            return out;
        // the highest first; a game without a year goes last either way
        std::map<FileData*, double> worth;
        for (FileData* game : out) {
            const auto& data = game->getSourceFileData()->metadata;
            worth[game] = sort == "played" ? std::atof(Utils::String::replace(data.get("lastplayed"), "T", "").c_str()) :
                          sort == "most"   ? std::atof(data.get("playtime").c_str()) * 1e4 + std::atof(data.get("playcount").c_str()) :
                          sort == "rating" ? data.getFloat("rating") :
                          sort == "new"    ? year(game) :
                          year(game) > 0   ? -year(game) :
                                             -10000;
        }
        std::stable_sort(out.begin(), out.end(), [&worth](FileData* a, FileData* b) { return worth[a] > worth[b]; });
        return out;
    }
} // namespace Lists
