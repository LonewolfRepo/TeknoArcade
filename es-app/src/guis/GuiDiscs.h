//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiDiscs.h
//
//  Start With: the discs of a game that has more than one, before it starts. TeknoArcade knows the disc
//  it was stopped at (its discs.py).
//

#ifndef ES_APP_GUIS_GUI_DISCS_H
#define ES_APP_GUIS_GUI_DISCS_H

#include "FileData.h"
#include "GuiComponent.h"
#include "components/ImageComponent.h"
#include "guis/GuiTeknoArcade.h"

#include <memory>
#include <string>
#include <vector>

namespace Discs
{
    bool isDisc(FileData* game); // one disc of several, by its file's name
    std::string whole(FileData* game); // the file's name without the disc and the extension
} // namespace Discs

class GuiDiscs : public GuiComponent
{
public:
    static bool before(FileData* game); // true: it is on the screen, and starts the game

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    GuiDiscs(FileData* game);
    void accept();
    void start();

    struct Disc {
        std::string name, path;
    };
    float mScale;
    FileData* mGame;
    std::vector<Disc> mDiscs;
    int mStopped, mCursor;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked, mSetting;
    std::shared_ptr<ImageComponent> mBackdrop, mCover;
};

#endif // ES_APP_GUIS_GUI_DISCS_H
