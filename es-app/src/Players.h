//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  Players.h
//
//  The people who play: each has their own favorites, play time and last played games. What the
//  menu shows (its gamelist.xml files) is always the current player's; players/<id>.json in the
//  app data folder keeps each player's own, and players/players.json their names and pictures
//  (TeknoArcade's Settings pages change those, see its players.py). Without players nothing changes.
//

#ifndef ES_APP_PLAYERS_H
#define ES_APP_PLAYERS_H

#include <rapidjson/document.h>

#include <string>
#include <vector>

class FileData;

namespace Players
{
    struct Player {
        std::string id, name, picture; // id "": the guest
        bool ownSaves {false};
        std::string file; // the image, when picture is OWN
        std::string about; // a line for their profile
    };
    const size_t MAX {8};
    const std::string OWN {"own"}; // the picture is an image on this computer

    const std::vector<std::string>& pictures(bool characters); // the characters, or the symbols
    std::string characterImage(const std::string& picture); // "" when it isn't a character
    std::string characterGame(const std::string& picture); // the free game a character is from

    std::string gameKey(FileData* game); // "nes/Contra (USA).nes", its name in the files kept here

    void start(); // at the start, and when the games were read again
    void reload(); // Settings may have changed players.json
    void save(); // the current player's favorites and play time, whenever a game's data changes

    const std::vector<Player>& all();
    const Player& guest();
    const Player& current(); // the guest without players
    bool ask(); // ask who's playing when TeknoArcade starts
    int version(); // another number when what screens show about players or games must be read again

    bool choose(const std::string& id); // false: their file can't be read, nothing changed
    std::string add(const std::string& name);
    void setPicture(const std::string& id, const std::string& picture, const std::string& file);
    // a file of theirs in players/: {} for one that isn't there, false for one that can't be read
    bool readFile(const std::string& name, rapidjson::Document& doc);
    void writeFile(const std::string& name, const rapidjson::Document& doc);
    void played(long long seconds); // the current player's history, by month
    long long playTime(const Player& player); // in seconds
    unsigned int color(const Player& player);
} // namespace Players

#endif // ES_APP_PLAYERS_H
