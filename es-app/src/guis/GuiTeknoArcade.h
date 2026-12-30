//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiTeknoArcade.h
//
//  TeknoArcade's Settings as pages of this menu: the sections on the left, the chosen one's page
//  beside them. Pages with something to show next to their list (the arcade panel, a system's logo)
//  take the whole screen.
//  TeknoArcade describes each page (python -m teknoarcade settings-api, see its
//  settings_api.py) and keeps the settings; this draws them, edits them in place, captures
//  keys and pad inputs, and sends the changes back when the page closes.
//

#ifndef ES_APP_GUIS_GUI_TEKNOARCADE_H
#define ES_APP_GUIS_GUI_TEKNOARCADE_H

#include "GuiComponent.h"
#include "components/ImageComponent.h"
#include "components/TextComponent.h"

#include <rapidjson/document.h>

#include <atomic>
#include <map>
#include <memory>
#include <thread>

#include <SDL2/SDL_joystick.h>

class GuiTeknoArcade : public GuiComponent
{
public:
    // Open a page (id "" is the top Settings page) full screen, on top of what is shown.
    static void refresh(); // the page on top, if it is one of these: what it shows was changed elsewhere
    // and row: the one to highlight there, or the section to start with.
    static void open(const std::string& page, const std::string& row = "");
    // Every section's page, as TeknoArcade answered last; nullptr before the first time.
    static std::shared_ptr<rapidjson::Document> known();
    static std::shared_ptr<rapidjson::Document> fetch(); // asks (slow: not for the drawing thread)
    static void keep(const std::shared_ptr<rapidjson::Document>& reply);
    struct Change {
        std::string id;
        bool isSwitch;
        std::string value;
    };
    static void set(const std::string& page, const std::vector<Change>& changes);
    // the menu's own rows on a page, as TeknoArcade's are; and whether id is one
    static std::string ownRows(const std::string& page);
    static bool own(const std::string& id);
    // What a page says, for a screen of its own (GuiHowToPlay); false when TeknoArcade didn't answer.
    static bool ask(const std::string& page, rapidjson::Document& reply);
    static bool act(const std::string& page, const std::string& id, rapidjson::Document& reply); // press a row of it
    // The same without waiting: done turns true once the reply is in. json is what a request says after its
    // page: "", `"do":"install"` or `"set":{...}`.
    struct Asked {
        std::atomic<bool> done {false};
        bool ok {false};
        rapidjson::Document reply;
        std::string message() const; // what it says to the user, or that it didn't answer
    };
    static std::shared_ptr<Asked> askLater(const std::string& page, const std::string& json = "");
    static std::string quote(const std::string& text); // as JSON
    ~GuiTeknoArcade();

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;
    bool takesPointer() override
    {
        return mMode != Mode::CAPTURE || mRows[mCursor].type == "calibrate";
    }

private:
    struct Row {
        std::string id, type, label, help, icon, value, confirm, busy;
        std::string image, heading; // the side panel's picture (a file: a system's logo) and title
        bool on {false};
        bool pictures {false}; // a choice drawn as pictures of each
        float y {0.0f}, h {0.0f}; // in the list
        bool first {false}, last {false}; // of the box it is in
        std::vector<std::pair<std::string, std::string>> choices; // value, shown
        size_t choice {0};
        std::string startValue; // to send only what changed
        std::vector<std::pair<std::string, std::string>> steps; // wizard: panel id, prompt
        std::vector<std::string> items;
        std::map<std::string, std::string> panel; // panel id -> key label, for this row
        struct CardLine {
            std::string icon, text, about;
            bool good;
        };
        std::string cardTitle; // a card in the side icon's place: a game's copies
        std::vector<CardLine> card;
        int seconds {6};
        std::shared_ptr<TextComponent> labelText, valueText;
    };
    enum class Mode { LIST, CONFIRM, CAPTURE, KEEP, BUSY };

    struct Section {
        std::string id, label, icon, badge;
        unsigned int color;
        bool group; // starts a new group
    };
    struct Tile {
        std::string page, icon, value, label;
        unsigned int color;
    };
    struct Card {
        std::string title, name, state, icon;
    };

    GuiTeknoArcade(const std::string& page);
    void load(const rapidjson::Value& reply);
    void start(const std::shared_ptr<rapidjson::Document>& reply, const std::string& section); // the first page, with the sections
    void readSections();
    void showSection(int i);
    void leaveSection();
    void moveSide(int dir);
    void toSide(bool on);
    void pickSection(int i); // from any page above
    void place(); // where each row is drawn
    void keepInView();
    static std::string current(const Row& row); // as it would be sent
    void showCard(int i);
    int sectionOf(const std::string& page) const;
    void renderSide(const glm::mat4& trans, const std::string& page);
    void renderList(const glm::mat4& trans, float x, float w, float top, float bottom);
    void renderTop(const glm::mat4& trans, float x, float w, float y); // tiles, cards, preview
    void renderPictures(const glm::mat4& trans, Row& row, float x, float y, float w);
    void renderGame(const glm::mat4& trans, const std::string& shape, float x, float y, float w, float h);
    bool side() const { return sRoot != nullptr && !mFull; }
    void reload();
    void sendChanges();
    void showValue(Row& row);
    void showSide();
    void accept();
    void change(int dir);
    void move(int dir);
    void point(int i); // the mouse or a finger on a row
    void doAction(const std::string& id, const std::string& valueJson, const std::string& busy);
    void startCapture(bool pads);
    void captured(const std::string& json); // "" when skipped, by a timeout
    void endCapture();
    std::string currentStepPanel() const;
    void updateCalibration(int deltaTime); // a "calibrate" row: axes held at each step, live bars
    void calibrated(const std::string& json); // "" when a step is skipped

    static GuiTeknoArcade* sRoot; // the first page, while Settings are open
    std::vector<Section> mSections;
    int mSection {1}; // 0 is Search
    bool mInSide {false};
    std::thread mAsk; // every section's page again, after something changed
    std::atomic<bool> mAnswered {false};
    std::shared_ptr<rapidjson::Document> mAnswer, mShown;
    std::vector<Tile> mTiles;
    std::vector<Card> mCards; // who plays with what
    int mCard {0}, mCardLit {-1}, mCardTime {0};
    bool mOnCards {false}, mPreview {false}, mFull {false};
    std::string mAbout;
    float mTop {0.0f}, mScroll {0.0f}, mScrollTo {0.0f}, mRoom {0.0f};
    std::shared_ptr<ImageComponent> mGame; // a game's picture, for the preview
    std::string mGameName;

    float mScale;
    std::string mPage;
    std::vector<Row> mRows;
    int mCursor;
    Mode mMode;

    std::string mTitle, mCrumb;
    std::shared_ptr<TextComponent> mSideTitle, mSideText, mSideItems, mNote;
    std::shared_ptr<ImageComponent> mSideIcon;
    bool mSideImage {false}; // the side tile shows a picture file (a system logo), not an icon
    std::string mMessage;
    std::map<std::string, std::string> mPanel; // panel id -> key label, for the drawn panel
    std::map<std::string, std::string> mPagePanel;
    std::map<std::string, std::shared_ptr<TextComponent>> mPanelText;

    // capture (a key row, or the steps of a controller setup)
    struct Pad {
        SDL_Joystick* js;
        std::vector<unsigned char> buttons, hats;
        std::vector<int> axes;
    };
    std::vector<Pad> mPads;
    bool mCapturePads;
    int mLeft;
    size_t mStep;
    std::vector<std::pair<std::string, std::string>> mGot; // panel id, value json
    std::vector<std::vector<int>> mRest; // a calibration's resting axes, per device
    std::vector<std::pair<std::string, float>> mBars; // live: an axis's name, 0..1
    int mBarPad {-1};
    int mHoldPad {-1}, mHoldAxis {-1}, mHoldValue {0}, mHoldTime {0};

    // a long action on another thread
    std::thread mThread;
    std::atomic<bool> mFinished;
    bool mStopped {false};
    std::shared_ptr<rapidjson::Document> mReply;
    std::shared_ptr<bool> mOk;

    int mHeld; // -1 up, 1 down, 0 none: held for repeat
    int mHeldTime;
};

#endif // ES_APP_GUIS_GUI_TEKNOARCADE_H
