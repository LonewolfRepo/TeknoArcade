//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiMore.h
//
//  More about a game: the lists of related games its addons give, trailers and screenshots; and first what it is, for
//  a game the user doesn't have. TeknoArcade tells it (its titles.py). Titles is what Discover shares with it.
//

#ifndef ES_APP_GUIS_GUI_MORE_H
#define ES_APP_GUIS_GUI_MORE_H

#include "FileData.h"
#include "GuiComponent.h"
#include "components/ImageComponent.h"
#include "guis/GuiTeknoArcade.h"

#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

namespace Titles
{
    struct Picture {
        std::string url, file; // where it comes from and is kept; no url for one of the user's own
    };
    struct Title {
        std::string system, label, logo, name, key, year, players, rating, maker, about;
        std::vector<std::string> genres;
        Picture cover;
        FileData* own {nullptr}; // the user's copy
    };

    // The user's games by system and name; every arcade system is one.
    class Library
    {
    public:
        void read(const rapidjson::Value& arcade); // the arcade systems' names
        FileData* find(const std::string& system, const std::string& key) const;

    private:
        std::set<std::string> mArcade;
        std::map<std::string, FileData*> mGames;
    };

    // Pictures by file and size; the missing ones are downloaded in the background, some at a time.
    class Pictures
    {
    public:
        // nullptr while there is none; it fills the box, or fits in it (whole)
        std::shared_ptr<ImageComponent> get(const Picture& picture, float w, float h, float radius, bool whole = false);
        void update();

    private:
        std::map<std::string, std::shared_ptr<ImageComponent>> mImages;
        std::map<std::string, int> mState; // of a file that isn't there: 0 asked for, 1 look again, 2 there is none
        std::vector<Picture> mWanted, mAsking;
        std::shared_ptr<GuiTeknoArcade::Asked> mAsked;
    };

    std::string text(const rapidjson::Value& from, const char* field);
    Picture picture(const rapidjson::Value& from, const char* field);
    Title title(const rapidjson::Value& from, const Library& library);
    void open(const Title& title); // its game screen, or More for one the user doesn't have
    // the cover or a tile with the name, with the rating and a check mark for one the user has
    void render(const glm::mat4& trans, Pictures& pictures, const Title& title, float x, float y, float w, float h,
                bool badges = true);
    float chips(const glm::mat4& trans, const std::vector<std::string>& words, float x, float y, float w); // its height
    // system, year, players and rating from x on
    void facts(const glm::mat4& trans, const Title& title, float x, float middle, float width);
} // namespace Titles

class GuiMore : public GuiComponent
{
public:
    explicit GuiMore(FileData* game);
    explicit GuiMore(const Titles::Title& title);

    bool input(InputConfig* config, Input input) override;
    void update(int deltaTime) override;
    void render(const glm::mat4& parentTrans) override;
    std::vector<HelpPrompt> getHelpPrompts() override;

private:
    enum class Tab { ABOUT, RELATED, TRAILERS, SHOTS };
    struct Row {
        std::string name, from;
        std::vector<Titles::Title> games;
        int here; // this game's place in an order, -1 for other lists
        int at, first;
    };
    struct Video {
        std::string name, from, url; // no url: the video of the user's copy
        Titles::Picture picture;
    };
    void start();
    void take(const rapidjson::Value& reply);
    int count() const; // of what the tab shows
    void setTab(int tab);
    void accept();
    void renderAbout(const glm::mat4& trans);
    void renderRows(const glm::mat4& trans);
    void renderPictures(const glm::mat4& trans);
    void renderEmpty(const glm::mat4& trans, const std::string& title, const std::string& about);
    const Titles::Title* game() const; // the highlighted one, nullptr on Get More Lists

    float mScale;
    Titles::Title mTitle;
    std::shared_ptr<GuiComponent> mName; // its logo, or its name
    std::shared_ptr<ImageComponent> mBackdrop;
    std::vector<Tab> mTabs;
    int mTab;
    bool mInside; // below the tabs
    int mRow, mAt, mFirst; // the row of games; the picture and the first line of pictures shown
    bool mWhole; // a screenshot as large as the screen
    std::vector<Row> mRows;
    std::vector<Video> mVideos;
    std::vector<Titles::Picture> mShots;
    std::string mNote;
    int mSources; // how many addons were asked
    Titles::Library mLibrary;
    Titles::Pictures mPictures;
    std::shared_ptr<GuiTeknoArcade::Asked> mAsked;
};

#endif // ES_APP_GUIS_GUI_MORE_H
