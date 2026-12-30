//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiGamePages.h
//
//  TeknoArcade's game screens (with its own theme, teknoarcade-es-de): the system tabs above the
//  game grid, copies of one game as one tile, a game's Details page and Search.
//

#ifndef ES_APP_GUIS_GUI_GAME_PAGES_H
#define ES_APP_GUIS_GUI_GAME_PAGES_H

#include "FileData.h"
#include "GuiComponent.h"
#include "Players.h"
#include "Sound.h"
#include "SystemData.h"
#include "components/ImageComponent.h"
#include "components/TextComponent.h"

#include <rapidjson/document.h>

#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace GamePages
{
    bool active(); // TeknoArcade's own theme is on
    std::string title(FileData* game); // the name without its (U) [!] tags
    std::string systemLabel(SystemData* system); // "NES", "PC Arcade"
    // The system's logo at most this large, nullptr for the few systems without one.
    std::shared_ptr<ImageComponent> systemLogo(SystemData* system, const glm::vec2& size);
    // The system's logo (or its name), developer and players on one line, around or from x.
    void renderFacts(const glm::mat4& trans, FileData* game, float x, float middle, bool centered);
    unsigned int tileColor(const std::string& name); // for a game without a cover

    std::vector<SystemData*> tabs();
    // nullptr is Home, the first tab
    SystemData* nextTab(SystemData* from, int dir);
    void openTab(SystemData* system); // from any tab, closing Home (GuiHome.cpp)
    void renderTabs(const glm::mat4& trans, SystemData* current, bool focused);

    // What the pages are drawn with; sizes and places in pixels
    std::shared_ptr<ImageComponent> brandLogo(float s, float width);
    void background(const glm::mat4& trans, const glm::vec2& size);
    void backArrow(const glm::mat4& trans);
    void applyTheme(const std::string& player); // the player's colors and picture, or everyone's (players/themes.json)
    void button(const glm::mat4& trans, const std::string& iconName, const std::string& label, float x,
                float y, float w, float h, bool chosen, const std::function<void()>& click,
                const std::function<void()>& hover);
    // which way this button moves; false when it doesn't
    bool direction(InputConfig* config, Input input, int& dx, int& dy);
    bool isSearch(InputConfig* config, Input input);
    void sound(NavigationSoundsID id);
    void header(const glm::mat4& trans, const std::string& crumb, const std::string& name);
    std::shared_ptr<ImageComponent> coverImage(FileData* game, float w, float h, float radius);
    void ring(const glm::mat4& trans, float x, float y, float w, float h, float s);
    void tile(const glm::mat4& trans, FileData* game, float x, float y, float w, float h, float s);
    void avatar(const glm::mat4& trans, const Players::Player& player, float x, float y, float size,
                bool chosen = false); // GuiHome.cpp
    void icon(const glm::mat4& trans, const std::string& name, float x, float y, float size,
              unsigned int color);
    // align: 0 starts at x, 0.5 is centered on it, 1 ends there; its width
    float text(const glm::mat4& trans, const std::string& value, float size, const std::string& font,
               unsigned int color, float x, float y, float align = 0.0f);
    void renderChips(const glm::mat4& trans, const std::vector<std::string>& chips, int chosen,
                     bool focused, float left, float right, float y,
                     const std::function<void(int)>& choose);

    void readHidden(); // the copies Library Check-Up left out of the lists, and the lists again if they changed
    std::vector<FileData*> allGames(); // of every system by name, copies of one game as one
    // Copies of a game (other regions, revisions) in its own system, itself included.
    std::vector<FileData*> versions(FileData* game);
    // A system's games as they are listed, with those in folders among them.
    std::vector<FileData*> openFolders(FileData* root);
    // One entry for each game: its favorite, else last played, else US, else first copy; counts per entry,
    // and the entry that stands for each copy left out.
    std::vector<FileData*> group(const std::vector<FileData*>& files,
                                 std::map<FileData*, int>& counts,
                                 std::map<FileData*, FileData*>& shownFor);
} // namespace GamePages

class GuiGameDetails : public GuiComponent
{
public:
    explicit GuiGameDetails(FileData* game);

    bool input(InputConfig* config, Input input) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Action { PLAY, HOWTO, SETTINGS, ADDONS, CONTROLS, FAVORITE, VERSION };
    struct Row {
        Action action;
        std::shared_ptr<TextComponent> label, value;
    };
    void setVersion(int dir);
    void refresh();
    void accept();

    float mScale;
    std::vector<FileData*> mVersions;
    size_t mVersion;
    std::vector<Row> mRows;
    int mCursor;
    std::shared_ptr<GuiComponent> mTitle; // its logo, or its name
    std::shared_ptr<TextComponent> mCoverName;
    std::vector<std::shared_ptr<TextComponent>> mStats;
    std::shared_ptr<ImageComponent> mBackdrop, mCover, mLogo;
};

// A game's buttons on the panel, before it starts (until the player switches that off for the game)
// and from its Details. TeknoArcade knows the buttons (its howto.py).
class GuiHowToPlay : public GuiComponent
{
public:
    static bool before(FileData* game); // true: it is on the screen, and starts the game
    static void open(FileData* game);

    bool input(InputConfig* config, Input input) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    GuiHowToPlay(FileData* game, const rapidjson::Document& reply);
    void accept();
    void toggle();

    float mScale;
    FileData* mGame;
    std::string mName;
    std::map<std::string, std::string> mPanel; // "stick", "b1"...: what it does
    std::vector<std::pair<std::string, std::string>> mKeys;
    std::vector<std::shared_ptr<TextComponent>> mTips;
    bool mBefore, mOnSwitch;
    std::shared_ptr<ImageComponent> mLogo;
};

class GuiGameSearch : public GuiComponent
{
public:
    GuiGameSearch();

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { KEYS, CHIPS, GAMES };
    struct Tile {
        FileData* game;
        std::shared_ptr<ImageComponent> cover;
        std::shared_ptr<TextComponent> name;
        std::shared_ptr<GuiComponent> system;
    };
    void type(const std::string& key);
    void erase();
    void find();
    void showPage();
    void move(int dx, int dy);
    void accept();

    float mScale;
    std::string mText;
    Zone mZone;
    int mKey, mChip, mGame, mFirst;
    std::vector<std::shared_ptr<TextComponent>> mKeyTexts;
    std::vector<std::string> mChips, mChipTexts; // system names, and as shown
    std::vector<FileData*> mAll, mFound;
    std::vector<Tile> mTiles;
    std::shared_ptr<TextComponent> mTitle, mTyped, mCount;
    std::shared_ptr<ImageComponent> mLogo;
    int mDx, mDy, mHeldTime; // the direction held, for repeat
};

#endif // ES_APP_GUIS_GUI_GAME_PAGES_H
