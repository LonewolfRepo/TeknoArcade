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
    static GuiComponent* page() { return sHome; } // nullptr when it is closed
    static bool close(); // it and what lies over it; false when it wasn't open
    static void gameStarts();
    static void gameEnded();
    static void favoritesChanged(); // their row is read again

    GuiHome();
    ~GuiHome();
    bool input(InputConfig* config, Input input) override;
    void render(const glm::mat4& parentTrans) override;
    void update(int deltaTime) override;
    bool allowsScreensaver() override { return true; }
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { TABS, HERO, ROW };
    struct Row {
        std::string title, system; // View All opens this one's list; "" for none
        std::vector<FileData*> games;
        std::map<int, GameCover> covers; // of the games seen so far
        int at {0}, first {0}; // the highlighted game (View All comes after the last) and the first in view
        float scroll {0.0f}; // where the row is, in games, on its way to first
    };
    void load(); // again whenever players or games changed
    void loadFavorites();
    void showHero(FileData* game); // the highlighted game, at the top
    void loadPicture();
    void move(int dx, int dy);
    void chooseInRow(int game);
    void accept();
    void openHomeTab();
    int buttons() const { return mHero ? 4 : 1; }
    void renderHero(const glm::mat4& trans);
    void renderRow(const glm::mat4& trans, int r);
    bool onViewAll() const { return mZone == Zone::ROW && mRows[mRow].at == static_cast<int>(mRows[mRow].games.size()); }
    void viewAll(); // closes this
    FileData* chosen() const;

    static inline GuiHome* sHome {nullptr};
    static inline bool sReturn {false}; // the game was started from here

    float mScale;
    int mVersion;
    Zone mZone;
    int mTab, mButton, mRow; // the bar's item (GamePages::Nav), the hero's button and the row highlighted
    FileData* mHero; // nullptr without any games
    std::string mName, mFacts, mStars, mAbout;
    std::shared_ptr<ImageComponent> mPicture, mBefore; // the hero's, and the one it fades in over
    std::shared_ptr<ImageComponent> mGlow, mGlowBefore; // the same, blurred behind the page
    bool mBlend {false}; // the picture fades into the background; else it is a card
    int mWait {0}; // until its picture is read: not for games only passed by
    float mFade {1.0f};
    std::vector<Row> mRows; // the games played last, then the favorites if there are any
    bool mFavoritesOld {false};
    float mDown {0.0f}; // how far the rows have moved up for the favorites, 0..1
    float mGrow {0.0f}; // how far the highlighted cover has grown, 0..1
    int mHeld, mHeldTime; // left or right held down in the row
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
    bool canEdit() const { return !mPlaces[mCursor].player.id.empty(); } // not the guest or Add Player

    float mScale;
    int mVersion;
    std::vector<Place> mPlaces;
    int mCursor;
    bool mOnEdit; // on the pencil of the player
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
