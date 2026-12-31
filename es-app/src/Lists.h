//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  Lists.h
//
//  The current player's own lists of games and how far they are in each (players/lists-<id>.json in the
//  app data folder), and what the Library shows: a list, sorted and filtered.
//

#ifndef ES_APP_LISTS_H
#define ES_APP_LISTS_H

#include <set>
#include <string>
#include <utility>
#include <vector>

class FileData;
class SystemData;

namespace Lists
{
    enum Status { NOT_SET, WANT, PLAYING, FINISHED };
    struct List {
        std::string id, name;
        std::set<std::string> games; // Players::gameKey, of every copy
    };

    void start(); // the current player's are read: at the start and when another one plays
    const std::vector<List>& all();
    const List* find(const std::string& id);
    std::string add(const std::string& name); // its id
    void rename(const std::string& id, const std::string& name);
    void remove(const std::string& id);
    bool has(const List& list, FileData* game);
    void put(const std::string& id, const std::vector<FileData*>& games, bool in); // with their copies

    int status(FileData* game);
    void setStatus(FileData* game, int status);
    std::string statusName(int status);
    unsigned int statusColor(int status);

    int version(); // another number when the Library must be made again

    // ---- What the Library shows ----

    const std::string& shown(); // the list, "" for none
    void show(const std::string& id);

    enum Field { SORT, GENRE, PLAYERS, YEAR, RATING, HOW_FAR, STORE, FIELDS };
    std::string fieldName(int field);
    // the values a field can have with the games there are, the first one is no filter; value and name
    std::vector<std::pair<std::string, std::string>> choices(int field);
    const std::string& chosen(int field); // "" for the first one
    void choose(int field, const std::string& value);
    void clear();
    int filters(); // how many are on
    // a system's games as they are to be shown
    std::vector<FileData*> narrow(const std::vector<FileData*>& games, SystemData* system);
} // namespace Lists

#endif // ES_APP_LISTS_H
