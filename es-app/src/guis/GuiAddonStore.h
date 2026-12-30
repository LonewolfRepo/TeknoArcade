//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiAddonStore.h
//
//  The patches and themes of the installed addons, or of one, as tiles by kind.
//  TeknoArcade reads the addons' lists and installs (page addons/store of its settings-api).
//

#ifndef ES_APP_GUIS_GUI_ADDON_STORE_H
#define ES_APP_GUIS_GUI_ADDON_STORE_H

#include "GuiComponent.h"
#include "components/ImageComponent.h"

#include <rapidjson/document.h>

#include <atomic>
#include <memory>
#include <string>
#include <thread>
#include <vector>

class GuiAddonStore : public GuiComponent
{
public:
    // every installed addon's, from the themes on, or only those of one addon: its key and name
    explicit GuiAddonStore(bool themes, const std::string& source = "", const std::string& name = "");
    ~GuiAddonStore();

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Zone { CHIPS, GRID, BUTTONS };
    struct Item {
        std::string key, name, tab, group, state, about;
        std::vector<unsigned int> theme; // background, surface, accent, accent_end; empty for other addons
    };
    void load();
    void filter();
    void search();
    void accept();
    void install();
    void openPage(const std::string& page);
    const Item* chosen() const;
    int buttons() const { return mSource.empty() ? 2 : 1; } // Your Addons is already under this one
    void renderTile(const glm::mat4& trans, const Item& item, float x, float y, float w, float h);

    float mScale;
    std::string mSource, mName;
    Zone mZone;
    int mChip, mCursor, mButton;
    std::vector<std::string> mChips; // the last is the search, while there is one
    std::string mSearch, mMessage;
    std::vector<Item> mAll;
    std::vector<int> mShown; // of mAll
    int mStores;
    bool mStale; // a page over this one may have changed something
    std::thread mThread;
    bool mBusy;
    std::atomic<bool> mFinished;
    bool mOk;
    rapidjson::Document mReply;
    std::shared_ptr<ImageComponent> mLogo;
};

#endif // ES_APP_GUIS_GUI_ADDON_STORE_H
