//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiDiscover.h
//
//  Discover: the games, menu themes and patches the installed addons tell about. TeknoArcade reads the lists, and
//  downloads and checks what is installed (its titles.py and addon_store.py).
//

#ifndef ES_APP_GUIS_GUI_DISCOVER_H
#define ES_APP_GUIS_GUI_DISCOVER_H

#include "guis/GuiMore.h"

class GuiDiscover : public GuiComponent
{
public:
    enum Type { GAMES, THEMES, PATCHES };
    struct Item { // a patch or a theme
        std::string key, name, tab, group, state, about, source, shop, author;
        std::vector<unsigned int> theme; // background, surface, accent, accent_end; empty for patches
    };
    static Item readItem(const rapidjson::Value& entry);
    // its picture is this high; the names below it are for the ones in a grid
    static void renderItem(const glm::mat4& trans, const Item& item, float x, float y, float w, float h, float picture, bool names);

    // source: the key of the addon to start with, or of one of its game lists
    explicit GuiDiscover(Type type, const std::string& source = "");

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { NAV, BAR, MENU, GRID, CARD };
    struct Filter { // a button in the bar that opens a list to choose from
        std::string name;
        std::vector<std::pair<std::string, std::string>> choices; // id and name
        int chosen;
        const std::string& id() const { return choices[chosen].first; }
    };
    void askGames(const std::string& list, const std::string& system);
    void askItems();
    void takeGames(const rapidjson::Value& reply);
    void takeItems(const rapidjson::Document& reply);
    void setType(Type type);
    void choose(int choice); // in the open menu
    void filter();
    void search();
    void accept();
    void press(int button); // on the card
    void install();
    int columns() const { return mType == GAMES ? 5 : 3; }
    int lines() const { return mType == GAMES ? 2 : 3; }
    int buttons() const;
    const Titles::Title* game() const { return mType == GAMES && !mShown.empty() ? &mGames[mShown[mCursor]] : nullptr; }
    const Item* item() const { return mType != GAMES && !mShown.empty() ? &mItems[mShown[mCursor]] : nullptr; }
    void renderBar(const glm::mat4& trans);
    void renderMenu(const glm::mat4& trans);
    void renderCard(const glm::mat4& trans);

    float mScale;
    Type mType;
    std::string mSource;
    Zone mZone;
    int mNav, mBar, mMenu, mCursor, mButton; // the place in each zone
    std::vector<Filter> mFilters[3];
    float mFilterX[3]; // where they were drawn
    std::vector<Titles::Title> mGames;
    std::vector<Item> mItems;
    std::set<std::string> mFollowing; // authors, in small letters
    std::vector<int> mShown; // of one of these
    std::string mSearch, mMessage, mNote;
    bool mStale; // a page over this one may have changed something
    int mAddons;
    Titles::Library mLibrary;
    Titles::Pictures mPictures;
    std::shared_ptr<GuiTeknoArcade::Asked> mAskedGames, mAskedItems, mInstalling;
};

#endif // ES_APP_GUIS_GUI_DISCOVER_H
