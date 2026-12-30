//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAddons.h
//
//  The Addons tab: the official and community addons (lists of patches and themes at a web address), to
//  install, and the installed ones. TeknoArcade reads them (page addons/sources of its settings-api).
//

#ifndef ES_APP_GUIS_GUI_ADDONS_H
#define ES_APP_GUIS_GUI_ADDONS_H

#include "GuiComponent.h"
#include "guis/GuiTeknoArcade.h"

#include <memory>
#include <string>
#include <utility>
#include <vector>

class GuiAddons : public GuiComponent
{
public:
    GuiAddons();

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { NAV, BAR, LIST, CARD };
    enum class Job { NONE, LOAD, LISTS, INSTALL, REMOVE };
    struct Source {
        std::string key, url, tab, name, version, author, about;
        bool installed, asksKey; // the user's own key, for IGDB
        std::vector<std::pair<std::string, int>> gives; // what and how many, -1 when that isn't known yet
    };
    void take(const rapidjson::Document& reply);
    void filter();
    void start(Job job, const std::string& page, const std::string& json);
    void setTab(int tab);
    void nextGives();
    void addByAddress();
    void press(int button); // on the card
    void openAuthor(); // of the highlighted one
    bool hasAuthor() const { return chosen() != nullptr && chosen()->installed && !chosen()->author.empty() && chosen()->key != "igdb"; }
    void askKey();
    void acceptBar();
    std::string icon(const Source& source) const;
    std::string givesLine(const Source& source) const;
    const Source* chosen() const { return mShown.empty() ? nullptr : &mAll[mShown[mCursor]]; }

    static inline std::shared_ptr<GuiTeknoArcade::Asked> sLast; // shown at once the next time

    float mScale;
    Zone mZone;
    int mNav, mBar, mCursor, mFirst, mButton; // the places in each zone; mBar: the tabs, Gives, Add By Address
    int mTab, mGives; // 0 official, 1 community, 2 installed; 0 anything
    std::vector<Source> mAll;
    std::vector<int> mShown; // of mAll
    std::string mMessage;
    std::string mClientId; // of an IGDB key, until its secret is asked for
    bool mSure; // Remove was pressed once
    Job mJob;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked;
};

#endif // ES_APP_GUIS_GUI_ADDONS_H
