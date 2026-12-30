//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiHome.h
//
//  TeknoArcade's Home, the first of the tabs (continue playing, the last played games), and the
//  screens opened from it: Who's Playing?, Surprise Me and Two-Player Pick (the mockups Satish
//  approved). Home lies over the game lists, which stay as they were under it.
//

#ifndef ES_APP_GUIS_GUI_HOME_H
#define ES_APP_GUIS_GUI_HOME_H

#include "FileData.h"
#include "GuiComponent.h"
#include "Players.h"
#include "components/ImageComponent.h"

#include <map>
#include <memory>
#include <string>
#include <vector>

// A game's cover, or its colored tile with its name, at any size.
class GameCover
{
public:
    explicit GameCover(FileData* game);
    void render(const glm::mat4& trans, float x, float y, float width) const; // the height is 4/3 of it
    FileData* game;

private:
    std::shared_ptr<ImageComponent> mCover;
    std::shared_ptr<GuiComponent> mName, mSystem;
};

class GuiHome : public GuiComponent
{
public:
    static void open(); // nothing when it is already
    static bool close(); // it and what lies over it; false when it wasn't open
    static void gameStarts();
    static void gameEnded();

    GuiHome();
    ~GuiHome();
    bool input(InputConfig* config, Input input) override;
    void render(const glm::mat4& parentTrans) override;
    void update(int deltaTime) override;
    bool allowsScreensaver() override { return true; }
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { TABS, PLAYER, HERO, ROW };
    void load(); // again whenever players or games changed
    void move(int dx, int dy);
    void chooseInRow(int game);
    void accept();
    void openHomeTab();
    int buttons() const { return mHero ? 4 : 1; }
    void renderHero(const glm::mat4& trans);
    void renderNav(const glm::mat4& trans);
    void renderPlayer(const glm::mat4& trans);
    void renderRow(const glm::mat4& trans);
    FileData* chosen() const;

    static inline GuiHome* sHome {nullptr};
    static inline bool sReturn {false}; // the game was started from here

    float mScale;
    int mVersion;
    Zone mZone;
    int mTab {0}, mButton, mGame; // the tab, the hero's button and the row's game highlighted
    FileData* mHero; // nullptr without any games
    bool mPlayed; // the hero is the last one played, not just one to try
    std::string mName, mFacts;
    std::shared_ptr<ImageComponent> mPicture, mLogo;
    std::vector<FileData*> mRow;
    std::map<int, GameCover> mCovers; // of the row's games seen so far
    int mFirst; // the row's first game in view
    float mScroll; // where the row is, in games, on its way to mFirst
    float mGrow {0.0f}; // how far the highlighted cover has grown, 0..1
    int mHeld, mHeldTime; // left or right held down in the row
    std::string mRowTitle;
};

class GuiWhosPlaying : public GuiComponent
{
public:
    GuiWhosPlaying();
    bool input(InputConfig* config, Input input) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    struct Place {
        Players::Player player;
        bool add; // Add Player
        std::string note;
    };
    void load();
    void accept();
    void openPicture(); // choose the player's picture
    bool canEdit() const { return !mPlaces[mCursor].player.id.empty(); } // not the guest or Add Player

    float mScale;
    int mVersion;
    std::vector<Place> mPlaces;
    int mCursor;
    bool mOnPicture; // on Change Picture, below the player
    std::shared_ptr<ImageComponent> mLogo;
};

class GuiSurpriseMe : public GuiComponent
{
public:
    GuiSurpriseMe();
    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    void filter();
    void spin();
    void accept();
    bool spinning() const { return mTime < SPIN; }

    static const int SPIN {2400};
    float mScale;
    std::vector<FileData*> mAll, mGames;
    std::vector<std::string> mChips, mChipTexts;
    int mChip;
    bool mOnChips;
    int mButton; // 0 Play, 1 Spin Again
    std::vector<GameCover> mReel;
    int mFrom, mTo, mTime; // places on the reel
    std::string mName, mFacts;
    std::shared_ptr<ImageComponent> mLogo;
};

class GuiTwoPlayerPick : public GuiComponent
{
public:
    GuiTwoPlayerPick();
    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Step { FIRST, SECOND, READY, SPINNING, DONE };
    struct Side {
        Players::Player player;
        std::string name;
        unsigned int color;
        int game;
        std::shared_ptr<GameCover> cover;
    };
    void browse(int dx, int dy);
    void show(Side& side, int game);
    void setOther(size_t player);
    void accept();
    void back();

    static const int SPIN {3600};
    float mScale;
    std::vector<FileData*> mAll;
    Side mSides[2];
    size_t mOther; // the second player's place among the players
    Step mStep;
    int mWinner;
    float mAngle, mStart, mEnd; // the wheel's, in degrees
    int mTime;
    int mDx, mDy, mHeldTime; // the direction held, for repeat
    std::shared_ptr<ImageComponent> mWheel[2], mPointer, mLogo;
};

#endif // ES_APP_GUIS_GUI_HOME_H
