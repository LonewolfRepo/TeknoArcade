//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiLists.h
//
//  My Lists, over a game's screen: how far the player is and which lists the game is in. And the
//  Library's Sort And Filter, in the place of the highlighted game's details.
//

#ifndef ES_APP_GUIS_GUI_LISTS_H
#define ES_APP_GUIS_GUI_LISTS_H

#include "FileData.h"
#include "GuiComponent.h"

#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

class GuiMyLists : public GuiComponent
{
public:
    // under: the screen it is on, which stays in view
    GuiMyLists(FileData* game, GuiComponent* under);

    bool input(InputConfig* config, Input input) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    int rows() const; // how far, Favorites, the lists, Make A New List
    void accept();
    void name(); // a new list, or the highlighted one again
    void count(); // each list's games

    float mScale;
    FileData* mGame;
    GuiComponent* mUnder;
    int mRow, mFirst;
    int mFavorites;
    std::map<std::string, int> mCounts;
};

class GuiLibraryFilter : public GuiComponent
{
public:
    GuiLibraryFilter();

    bool input(InputConfig* config, Input input) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    void change(int dir);
    void accept();
    void close();
    void refresh(); // the Library behind it
    size_t place(int row) const; // of its value among the choices

    float mScale;
    std::vector<int> mFields; // Lists::Field, without Store when there are no store games
    std::vector<std::vector<std::pair<std::string, std::string>>> mChoices;
    int mRow;
};

#endif // ES_APP_GUIS_GUI_LISTS_H
