//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiPatches.h
//
//  One game's patches: the ones it has, each with a switch, and the ones the installed addons offer
//  for it. TeknoArcade keeps them (page addons/game/<game> of its settings-api).
//

#ifndef ES_APP_GUIS_GUI_PATCHES_H
#define ES_APP_GUIS_GUI_PATCHES_H

#include "GuiComponent.h"
#include "guis/GuiTeknoArcade.h"

#include <memory>
#include <string>
#include <vector>

class GuiPatches : public GuiComponent
{
public:
    explicit GuiPatches(const std::string& page);

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    struct Option {
        std::string id, name, about;
        bool on, blocked;
    };
    struct Patch {
        std::string id, name, icon, state, key, line, author, by, about; // state: on, off, blocked, get or elsewhere
        bool update;
        std::vector<Option> options;
    };
    struct Row { // a heading (patch -1, no action), a patch or something to do
        int patch;
        std::string action, icon, label, about;
        float y, h;
    };
    enum class Job { NONE, LOAD, SAVE, INSTALL, REMOVE, ACTION };

    void load();
    void take(const rapidjson::Document& reply);
    void place();
    void move(int dir);
    void accept();
    void change(const std::string& page, const std::string& set);
    void start(Job job, const std::string& page, const std::string& json);
    void press(); // the card's button
    Patch* chosen();
    void openAuthor(); // of the highlighted patch
    std::string button(); // what the card's button does, "" without one

    float mScale;
    std::string mPage, mGame, mMessage;
    std::vector<Patch> mPatches;
    std::vector<Row> mRows;
    int mCursor, mCard; // the row, and the place in the card: its options, then the button; -1 for the list
    int mAddons;
    bool mSure; // Remove was pressed once
    bool mClose; // once what was changed is saved
    bool mStale; // a page over this one may have changed something
    float mScroll;
    Job mJob;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked;
    std::vector<std::pair<std::string, std::string>> mWaiting; // changes made meanwhile: page, set
};

#endif // ES_APP_GUIS_GUI_PATCHES_H
