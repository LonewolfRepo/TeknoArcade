//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAuthor.h
//
//  An author's page: the patches, themes and game lists of theirs in the installed addons, and Follow, which gathers
//  them on Discover. TeknoArcade tells it (its addons_pages.py).
//

#ifndef ES_APP_GUIS_GUI_AUTHOR_H
#define ES_APP_GUIS_GUI_AUTHOR_H

#include "guis/GuiDiscover.h"

class GuiAuthor : public GuiComponent
{
public:
    GuiAuthor(const std::string& name, const std::string& from); // from: what it was opened from, for the top line

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { FOLLOW, BAR, GRID };
    enum Tab { ALL, PATCHES, THEMES, LISTS, TABS };
    struct List {
        std::string key, name, shop;
        int count;
    };
    void ask();
    void take(const rapidjson::Value& reply);
    void filter();
    void follow();
    void accept();
    void openOther(int which); // a similar author
    const GuiDiscover::Item* item() const;

    float mScale;
    std::string mName, mFrom, mAbout, mShops, mMessage;
    bool mKnown, mFollowed, mStale;
    int mCounts[TABS];
    Zone mZone;
    int mTab, mBar, mCursor; // mBar: the tabs, then the similar authors
    std::vector<GuiDiscover::Item> mItems;
    std::vector<List> mLists;
    std::vector<int> mShown; // of mItems, then of mLists
    std::vector<std::string> mSimilar;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked, mSaving, mInstalling;
};

#endif // ES_APP_GUIS_GUI_AUTHOR_H
