//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAchievements.h
//
//  A game's achievements, won and not yet, from RetroAchievements.org (TeknoArcade's achievements.py asks).
//

#ifndef ES_APP_GUIS_GUI_ACHIEVEMENTS_H
#define ES_APP_GUIS_GUI_ACHIEVEMENTS_H

#include "FileData.h"
#include "GuiComponent.h"
#include "components/ImageComponent.h"
#include "guis/GuiMore.h"
#include "guis/GuiTeknoArcade.h"

#include <memory>
#include <string>
#include <vector>

class GuiAchievements : public GuiComponent
{
public:
    // answer: romcheevos/'s, with "state": "ok"
    GuiAchievements(FileData* game, const std::shared_ptr<GuiTeknoArcade::Asked>& answer);

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override { mPictures.update(); }
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    struct Item {
        std::string name, about, won;
        int points;
        Titles::Picture picture;
    };
    void show(int which); // 0 all, 1 won, 2 not yet

    float mScale;
    std::string mName, mUser;
    std::vector<Item> mItems;
    std::vector<const Item*> mShown;
    int mWon, mPoints, mOf;
    int mWhich, mCursor, mFirst;
    std::shared_ptr<ImageComponent> mCover;
    Titles::Pictures mPictures;
};

#endif // ES_APP_GUIS_GUI_ACHIEVEMENTS_H
