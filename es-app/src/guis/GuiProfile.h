//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiProfile.h
//
//  A player's profile: how much they played, month by month, and the games they played most. Edit Profile
//  is their page in Settings.
//

#ifndef ES_APP_GUIS_GUI_PROFILE_H
#define ES_APP_GUIS_GUI_PROFILE_H

#include "FileData.h"
#include "GuiComponent.h"
#include "Players.h"
#include "components/ImageComponent.h"
#include "guis/GuiTeknoArcade.h"

#include <memory>
#include <string>
#include <utility>
#include <vector>

class GuiProfile : public GuiComponent
{
public:
    explicit GuiProfile(const std::string& player);

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    struct Shown {
        FileData* game;
        std::string hours;
        std::shared_ptr<ImageComponent> cover;
    };
    void read(); // again after Edit Profile
    void accept();

    float mScale;
    std::string mId;
    Players::Player mPlayer;
    int mVersion;
    std::vector<std::pair<std::string, std::string>> mFacts; // number and what it is
    std::vector<Shown> mShowcase;
    std::vector<long long> mMonths; // seconds in each month of this year
    int mYear;
    int mCursor; // 0 Edit Profile, then the showcase
    std::shared_ptr<ImageComponent> mBackdrop;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked;
};

#endif // ES_APP_GUIS_GUI_PROFILE_H
