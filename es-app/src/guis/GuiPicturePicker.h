//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiPicturePicker.h
//
//  Choose A Picture for a player: free game characters, symbols, the covers of their own games and
//  the images in their My Pictures folder (the mockup Satish approved).
//

#ifndef ES_APP_GUIS_GUI_PICTURE_PICKER_H
#define ES_APP_GUIS_GUI_PICTURE_PICKER_H

#include "GuiComponent.h"
#include "Players.h"
#include "components/ImageComponent.h"

#include <map>
#include <memory>
#include <string>
#include <vector>

// The player's picture in a circle of their color.
void playerPicture(const glm::mat4& trans, const Players::Player& player, unsigned int color, float x,
                   float y, float size);

class GuiPicturePicker : public GuiComponent
{
public:
    explicit GuiPicturePicker(const Players::Player& player);

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum Tab { CHARACTERS, SYMBOLS, GAMES, IMAGES };
    struct Choice {
        std::string picture, file, name, from; // as in Players::Player, and what is shown of it
    };
    void showTab(int tab);
    void move(int dx, int dy);
    void accept();

    float mScale;
    Players::Player mPlayer; // as they were
    std::string mFolder;
    int mTab;
    bool mOnTabs;
    std::vector<Choice> mChoices;
    int mCursor, mFirst; // the first one in view
    std::map<int, std::shared_ptr<ImageComponent>> mImages; // of the choices in view
    std::shared_ptr<ImageComponent> mLogo;
    int mDx, mDy, mHeldTime; // the direction held, for repeat
};

#endif // ES_APP_GUIS_GUI_PICTURE_PICKER_H
