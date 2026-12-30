//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiTeknoArcade.h
//
//  TeknoArcade's Settings as full-screen pages of this menu: the list on the left, what the
//  highlighted row does on the right (or the arcade panel, for keys), the path on top.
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
    static void open(const std::string& page);
    // What a page says, for a screen of its own (GuiHowToPlay); false when TeknoArcade didn't answer.
    static bool ask(const std::string& page, rapidjson::Document& reply);
    static bool act(const std::string& page, const std::string& id, rapidjson::Document& reply); // press a row of it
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
        std::shared_ptr<ImageComponent> iconImage;
    };
    enum class Mode { LIST, CONFIRM, CAPTURE, KEEP, BUSY };

    GuiTeknoArcade(const std::string& page);
    void load(const rapidjson::Value& reply);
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

    float mScale;
    std::string mPage;
    std::vector<Row> mRows;
    int mCursor;
    int mFirst;
    Mode mMode;

    std::shared_ptr<TextComponent> mTitle, mCrumb, mSideTitle, mSideText, mSideItems, mNote;
    std::shared_ptr<ImageComponent> mLogo, mSideIcon;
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
