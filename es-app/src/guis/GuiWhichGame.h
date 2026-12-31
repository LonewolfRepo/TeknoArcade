//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiWhichGame.h
//
//  Which Game Is It?: games that weren't found by their file's name. The user chooses the right one, its
//  system, or that it isn't a game. TeknoArcade knows them and asks IGDB (its match.py).
//

#ifndef ES_APP_GUIS_GUI_WHICH_GAME_H
#define ES_APP_GUIS_GUI_WHICH_GAME_H

#include "GuiComponent.h"
#include "guis/GuiMore.h"
#include "guis/GuiTeknoArcade.h"

#include <memory>
#include <string>
#include <utility>
#include <vector>

class GuiWhichGame : public GuiComponent
{
public:
    GuiWhichGame();

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { GAMES, FOUND, ACTIONS, SYSTEMS };
    enum class Job { READ, SEARCH, CHOOSE, SYSTEM, HIDE };
    struct Game {
        std::string id, system, label, file, path, size, search;
        std::vector<std::pair<std::string, std::string>> systems; // id and name
    };
    struct Found {
        int id;
        Titles::Title title;
    };
    void ask(Job job, const std::string& value = "");
    void pick(int game);
    void look(const std::string& words);
    void type();
    void accept();
    void answered();
    void done(const std::string& message); // with the game in question: off the list
    void renderGames(const glm::mat4& trans);
    void renderFound(const glm::mat4& trans);
    void renderSystems(const glm::mat4& trans);

    float mScale;
    std::vector<Game> mGames;
    std::vector<Found> mFound;
    int mKnown, mGame, mFirst, mPick, mAction, mSystem;
    Zone mZone;
    Job mJob;
    int mLookIn; // milliseconds until the highlighted game is looked for
    std::string mSearched, mMessage;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked;
    Titles::Pictures mPictures;
};

#endif // ES_APP_GUIS_GUI_WHICH_GAME_H
