//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiGetGame.h
//
//  The game screen of a game the user doesn't have: what it is, a download from the addons that offer one, the folder
//  for the user's own copy, and More. TeknoArcade downloads and checks (its titles.py); then the game is in the library
//  and its own screen with Play opens.
//

#ifndef ES_APP_GUIS_GUI_GET_GAME_H
#define ES_APP_GUIS_GUI_GET_GAME_H

#include "guis/GuiMore.h"

class GuiGetGame : public GuiComponent
{
public:
    explicit GuiGetGame(const Titles::Title& title);
    // The lists are read again, which closes every page, the asking one too (so these are copies); then the
    // new game's own screen opens.
    static void openNew(const std::string system, const std::string path);

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Action { GET, COPY, LOOK, MORE };
    struct Offer {
        std::string key, name, from, size;
    };
    std::vector<Action> actions() const; // the large button, a round one if there is one, More
    void accept();
    void get(int offer);
    void ask(Action job, const std::string& json);
    void renderChooser(const glm::mat4& trans);

    float mScale;
    Titles::Title mTitle;
    std::vector<Offer> mOffers;
    int mCursor, mPick;
    bool mChoosing; // which download
    bool mPlaced; // the folder was opened: the user's copy may be in it now
    std::string mMessage;
    Action mJob; // what mDoing is
    Titles::Pictures mPictures;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked, mDoing;
};

#endif // ES_APP_GUIS_GUI_GET_GAME_H
