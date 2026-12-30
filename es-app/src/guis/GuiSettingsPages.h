//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiSettingsPages.h
//
//  What goes with TeknoArcade's Settings (GuiTeknoArcade): the parts its pages are drawn with,
//  Search, Quick Settings over any page, and the button test.
//

#ifndef ES_APP_GUIS_GUI_SETTINGS_PAGES_H
#define ES_APP_GUIS_GUI_SETTINGS_PAGES_H

#include "GuiComponent.h"

#include <rapidjson/document.h>

#include <atomic>
#include <memory>
#include <string>
#include <thread>
#include <vector>

// Sizes and places in 1280x720 units times s, the screen's scale.
namespace SettingsLook
{
    // on a chosen (white) row
    inline const unsigned int INK {0x14121CFF}, INK_SOFT {0x55516AFF}, CARD {0xFFFFFF14}, LINE {0xFFFFFF14};

    void sidebar(const glm::mat4& trans, float s); // its empty box
    void iconSquare(const glm::mat4& trans, const std::string& icon, unsigned int color, float x, float y,
                    float size);
    void toggle(const glm::mat4& trans, bool on, float x, float y, float s); // 52 x 32
    unsigned int color(const std::string& hex); // "3B82F6"
    float height(float size, const std::string& font); // of one line
} // namespace SettingsLook

class GuiSettingsSearch : public GuiComponent
{
public:
    GuiSettingsSearch();
    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    struct Found {
        std::string page, id, type, label, where, icon, color, text; // text: what is looked through
        bool on {false};
    };
    void type(const std::string& key);
    void erase();
    void find();
    void move(int dx, int dy);
    void accept();

    float mScale;
    std::string mText;
    std::vector<Found> mAll;
    std::vector<size_t> mFound; // in mAll
    bool mOnKeys {true};
    int mKey {0}, mCursor {0}, mFirst {0}, mDx {0}, mDy {0}, mHeldTime {0};
};

class GuiQuickSettings : public GuiComponent
{
public:
    GuiQuickSettings();
    ~GuiQuickSettings();
    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum Place { PLAYER, VOLUME, SCANLINES, CONTROLLERS, FPS, THEME, SETTINGS, QUIT };
    void read(); // from what TeknoArcade answered last
    void move(int dx, int dy);
    void accept();
    void change(int dir);
    void save();
    void leave(const std::string& page); // to a page of Settings

    float mScale;
    GuiComponent* mUnder; // the page this lies over
    int mPlace {VOLUME};
    int mVolume {100}, mVolumeWas {100};
    bool mKnown {false}, mScanlines {false}, mScanlinesWas {false}, mFps {false}, mFpsWas {false};
    std::string mTheme;
    std::thread mThread;
    std::atomic<bool> mAnswered {false};
    std::shared_ptr<rapidjson::Document> mReply;
};

// Every controller's buttons and sticks, lit while they are pressed.
class GuiButtonTest : public GuiComponent
{
public:
    GuiButtonTest();
    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override { return {}; } // every button is tested here

private:
    float mScale;
    std::string mKey; // the last key pressed on the keyboard
    bool mKeyDown {false};
    int mHeld {0}; // ms since the back button went down, 0 when it is up
    bool mBack {false};
};

#endif // ES_APP_GUIS_GUI_SETTINGS_PAGES_H
