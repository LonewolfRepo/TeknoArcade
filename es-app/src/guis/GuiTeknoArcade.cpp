//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiTeknoArcade.cpp
//
//  TeknoArcade's Settings pages drawn as this menu's own lists (see GuiTeknoArcade.h).
//

#if defined(_WIN64)
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

#include "guis/GuiTeknoArcade.h"

#include "Log.h"
#include "Settings.h"
#include "Window.h"
#include "components/OptionListComponent.h"
#include "components/SwitchComponent.h"
#include "components/TextComponent.h"
#include "guis/GuiMsgBox.h"
#include "guis/GuiTextEditKeyboardPopup.h"
#include "utils/FileSystemUtil.h"
#include "utils/PlatformUtil.h"
#include "utils/StringUtil.h"

#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>

#include <SDL2/SDL.h>

#include <atomic>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <sstream>
#include <thread>

namespace
{
    std::string jsonQuote(const std::string& s)
    {
        rapidjson::StringBuffer buffer;
        rapidjson::Writer<rapidjson::StringBuffer> writer {buffer};
        writer.String(s.c_str(), static_cast<rapidjson::SizeType>(s.size()));
        return buffer.GetString();
    }

    std::string str(const rapidjson::Value& obj, const char* key)
    {
        return obj.IsObject() && obj.HasMember(key) && obj[key].IsString() ? obj[key].GetString() :
                                                                               "";
    }

    // Runs TeknoArcade with these arguments, hidden, and waits for it.
    bool runTeknoArcade(const std::string& args)
    {
        const std::string command {Settings::getInstance()->getString("TeknoArcadeCommand") +
                                   " " + args};
        LOG(LogDebug) << "TeknoArcade: " << command;
#if defined(_WIN64)
        std::wstring wide {Utils::String::stringToWideString(command)};
        STARTUPINFOW si {};
        si.cb = sizeof(si);
        PROCESS_INFORMATION pi {};
        if (!CreateProcessW(nullptr, wide.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW,
                            nullptr, nullptr, &si, &pi))
            return false;
        WaitForSingleObject(pi.hProcess, INFINITE);
        DWORD code {1};
        GetExitCodeProcess(pi.hProcess, &code);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return code == 0;
#else
        return std::system(command.c_str()) == 0;
#endif
    }

    // One request to TeknoArcade's settings-api; false (and a logged error) when it fails.
    bool call(const std::string& request, rapidjson::Document& reply)
    {
        const std::string dir {Utils::FileSystem::getAppDataDirectory()};
        const std::string in {dir + "/teknoarcade-request.json"};
        const std::string out {dir + "/teknoarcade-reply.json"};
        Utils::FileSystem::removeFile(out);
        {
#if defined(_WIN64)
            std::ofstream file {Utils::String::stringToWideString(in), std::ios::binary};
#else
            std::ofstream file {in, std::ios::binary};
#endif
            file << request;
        }
        if (!runTeknoArcade("settings-api \"" + in + "\" \"" + out + "\"")) {
            LOG(LogError) << "TeknoArcade settings-api failed for " << request;
            return false;
        }
#if defined(_WIN64)
        std::ifstream file {Utils::String::stringToWideString(out), std::ios::binary};
#else
        std::ifstream file {out, std::ios::binary};
#endif
        std::stringstream text;
        text << file.rdbuf();
        reply.Parse(text.str().c_str());
        if (reply.HasParseError() || !reply.IsObject()) {
            LOG(LogError) << "TeknoArcade settings-api: no reply for " << request;
            return false;
        }
        return true;
    }

    std::string messageOf(const rapidjson::Value& reply)
    {
        std::string text;
        if (reply.IsObject() && reply.HasMember("message") && reply["message"].IsArray())
            for (auto& line : reply["message"].GetArray())
                if (line.IsString())
                    text += (text.empty() ? "" : "\n") + Utils::String::toUpper(line.GetString());
        return text;
    }

    void showError()
    {
        Window::getInstance()->pushGui(
            new GuiMsgBox(_("TEKNOARCADE DID NOT ANSWER. SEE ES_LOG.TXT FOR THE COMMAND.")));
    }

    // "Please wait" while work runs on another thread; then done() on this one.
    class BusyBox : public GuiMsgBox
    {
    public:
        BusyBox(const std::string& text,
                std::function<void()> work,
                std::function<void()> done)
            : GuiMsgBox {text, _("PLEASE WAIT"), nullptr, "", nullptr, "", nullptr, "",
                         nullptr, nullptr, true, false}
            , mDone {std::move(done)}
            , mFinished {false}
        {
            mThread = std::thread([this, work = std::move(work)] {
                work();
                mFinished = true;
            });
        }
        ~BusyBox()
        {
            if (mThread.joinable())
                mThread.join();
        }
        bool input(InputConfig*, Input) override { return true; }
        void update(int deltaTime) override
        {
            GuiMsgBox::update(deltaTime);
            if (!mFinished)
                return;
            auto done = mDone;
            delete this;
            done();
        }

    private:
        std::function<void()> mDone;
        std::atomic<bool> mFinished;
        std::thread mThread;
    };

    // What was pressed: a key (SDL name, lower case) or a pad input in pygame's terms.
    struct Captured {
        enum Kind { KEY, PAD, SKIPPED, CANCELLED } kind;
        std::string key, guid, name, raw;
        std::string json() const
        {
            if (kind == KEY)
                return jsonQuote(key);
            return "{\"guid\":" + jsonQuote(guid) + ",\"name\":" + jsonQuote(name) +
                   ",\"raw\":" + jsonQuote(raw) + "}";
        }
    };

    // Waits for one key, or (pads) one button, hat or stick move on any joystick. Pads are read
    // straight from SDL's joysticks, so panels and encoders the menu itself doesn't map count too.
    class CaptureBox : public GuiMsgBox
    {
    public:
        CaptureBox(const std::string& prompt,
                   int seconds,
                   bool pads,
                   std::function<void(const Captured&)> done)
            : GuiMsgBox {prompt, _("ESC: CANCEL"), nullptr, "", nullptr, "", nullptr, "",
                         nullptr, nullptr, true, false}
            , mPrompt {prompt}
            , mDone {std::move(done)}
            , mLeft {seconds * 1000}
            , mShown {-1}
        {
            if (pads) {
                for (int i {0}; i < SDL_NumJoysticks(); ++i) {
                    SDL_Joystick* js {SDL_JoystickOpen(i)};
                    if (!js)
                        continue;
                    Pad pad {js, {}, {}, {}};
                    for (int b {0}; b < SDL_JoystickNumButtons(js); ++b)
                        pad.buttons.push_back(SDL_JoystickGetButton(js, b));
                    for (int h {0}; h < SDL_JoystickNumHats(js); ++h)
                        pad.hats.push_back(SDL_JoystickGetHat(js, h));
                    for (int a {0}; a < SDL_JoystickNumAxes(js); ++a)
                        pad.axes.push_back(SDL_JoystickGetAxis(js, a));
                    mPads.push_back(pad);
                }
            }
            showCountdown();
        }
        ~CaptureBox()
        {
            for (auto& pad : mPads)
                SDL_JoystickClose(pad.js);
        }

        bool input(InputConfig*, Input input) override
        {
            if (input.type == TYPE_KEY && input.value != 0) {
                if (input.id == SDLK_ESCAPE)
                    finish({Captured::CANCELLED});
                else
                    finish({Captured::KEY,
                            Utils::String::toLower(SDL_GetKeyName(static_cast<SDL_Keycode>(input.id)))});
            }
            return true; // pads are read in update(); nothing reaches the menu below
        }

        void update(int deltaTime) override
        {
            GuiMsgBox::update(deltaTime);
            for (auto& pad : mPads) {
                std::string raw;
                for (size_t b {0}; b < pad.buttons.size() && raw.empty(); ++b) {
                    const Uint8 now {SDL_JoystickGetButton(pad.js, static_cast<int>(b))};
                    if (now && !pad.buttons[b])
                        raw = "b" + std::to_string(b);
                    pad.buttons[b] = now;
                }
                for (size_t h {0}; h < pad.hats.size() && raw.empty(); ++h) {
                    const Uint8 now {SDL_JoystickGetHat(pad.js, static_cast<int>(h))};
                    if (now && now != pad.hats[h]) {
                        // one direction: up 1, right 2, down 4, left 8 (as pygame's capture)
                        const int bit {now & SDL_HAT_UP     ? 1 :
                                       now & SDL_HAT_DOWN   ? 4 :
                                       now & SDL_HAT_RIGHT  ? 2 :
                                                              8};
                        raw = "h" + std::to_string(h) + "." + std::to_string(bit);
                    }
                    pad.hats[h] = now;
                }
                for (size_t a {0}; a < pad.axes.size() && raw.empty(); ++a) {
                    const int now {SDL_JoystickGetAxis(pad.js, static_cast<int>(a))};
                    const int limit {static_cast<int>(32767 * 0.6)};
                    // a move past 60% from rest (triggers rest at one end, not the middle)
                    if (std::abs(now - pad.axes[a]) > limit && std::abs(now) > limit)
                        raw = (now < 0 ? "-a" : "+a") + std::to_string(a);
                }
                if (!raw.empty()) {
                    char guid[64];
                    SDL_JoystickGetGUIDString(SDL_JoystickGetGUID(pad.js), guid, sizeof(guid));
                    const char* name {SDL_JoystickName(pad.js)};
                    finish({Captured::PAD, "", guid, name ? name : "", raw});
                    return;
                }
            }
            mLeft -= deltaTime;
            if (mLeft <= 0) {
                finish({Captured::SKIPPED});
                return;
            }
            showCountdown();
        }

    private:
        struct Pad {
            SDL_Joystick* js;
            std::vector<Uint8> buttons;
            std::vector<Uint8> hats;
            std::vector<int> axes;
        };

        void showCountdown()
        {
            const int seconds {(mLeft + 999) / 1000};
            if (seconds == mShown)
                return;
            mShown = seconds;
            changeText(mPrompt + "\n\n" + std::to_string(seconds) + "...");
        }
        void finish(const Captured& result)
        {
            auto done = mDone;
            delete this;
            done(result);
        }

        std::string mPrompt;
        std::function<void(const Captured&)> mDone;
        std::vector<Pad> mPads;
        int mLeft;
        int mShown;
    };
} // namespace

void GuiTeknoArcade::open(const std::string& page, int cursor)
{
    rapidjson::Document reply;
    if (!call("{\"page\":" + jsonQuote(page) + "}", reply)) {
        showError();
        return;
    }
    Window::getInstance()->pushGui(new GuiTeknoArcade(page, reply, cursor));
    const std::string message {messageOf(reply)};
    if (!message.empty())
        Window::getInstance()->pushGui(new GuiMsgBox(message));
}

GuiTeknoArcade::GuiTeknoArcade(const std::string& page, const rapidjson::Value& reply, int cursor)
    : GuiSettings {Utils::String::toUpper(str(reply, "title"))}
    , mPage {page}
{
    if (reply.HasMember("rows") && reply["rows"].IsArray())
        addRows(reply["rows"], cursor);
}

void GuiTeknoArcade::addRows(const rapidjson::Value& rows, int cursor)
{
    const std::shared_ptr<Font> font {Font::get(FONT_SIZE_MEDIUM)};
    // Each switch, choice and text gives "id":value when it changed; sent when the page closes.
    auto changes = std::make_shared<std::vector<std::function<std::string()>>>();
    int index {0};

    for (auto& r : rows.GetArray()) {
        const std::string id {str(r, "id")};
        const std::string type {str(r, "type")};
        const std::string label {Utils::String::toUpper(str(r, "label"))};
        const bool here {index++ == cursor};

        if (type == "switch") {
            const bool state {r.HasMember("value") && r["value"].IsBool() && r["value"].GetBool()};
            auto sw = std::make_shared<SwitchComponent>(state);
            getMenu().addWithLabel(label, sw, here);
            changes->push_back([sw, id, state] {
                return sw->getState() == state ? "" :
                                                 jsonQuote(id) + (sw->getState() ? ":true" : ":false");
            });
        }
        else if (type == "choice") {
            const std::string value {str(r, "value")};
            auto list = std::make_shared<OptionListComponent<std::string>>(label);
            if (r.HasMember("choices") && r["choices"].IsArray())
                for (auto& c : r["choices"].GetArray())
                    if (c.IsArray() && c.Size() == 2 && c[0].IsString() && c[1].IsString())
                        list->add(Utils::String::toUpper(c[1].GetString()), c[0].GetString(),
                                  value == c[0].GetString());
            if (list->getSelectedObjects().empty())
                list->selectEntry(0);
            getMenu().addWithLabel(label, list, here);
            changes->push_back([list, id, value] {
                const std::string now {list->getSelected()};
                return now == value ? "" : jsonQuote(id) + ":" + jsonQuote(now);
            });
        }
        else if (type == "text") {
            const std::string value {str(r, "value")};
            auto ed = std::make_shared<TextComponent>("", font, mMenuColorPrimary, ALIGN_RIGHT);
            addEditableTextComponent(label, ed, value);
            ed->setSize(0.0f, ed->getFont()->getHeight());
            changes->push_back([ed, id, value] {
                return ed->getValue() == value ? "" : jsonQuote(id) + ":" + jsonQuote(ed->getValue());
            });
        }
        else {
            ComponentListRow row;
            row.addElement(std::make_shared<TextComponent>(label, font, mMenuColorPrimary), true);
            std::string right {type == "key" ? str(r, "value") : type == "info" ? str(r, "help") : ""};
            if (!right.empty())
                row.addElement(std::make_shared<TextComponent>(Utils::String::toUpper(right),
                                                               Font::get(FONT_SIZE_MEDIUM, FONT_PATH_LIGHT),
                                                               mMenuColorPrimary, ALIGN_RIGHT),
                               false);
            if (type == "page" || type == "run")
                row.addElement(getMenu().makeArrow(), false);

            const std::string confirm {str(r, "confirm")};
            const std::string busy {str(r, "busy")};
            const int seconds {r.HasMember("seconds") && r["seconds"].IsInt() ? r["seconds"].GetInt() : 6};
            if (type == "page") {
                row.makeAcceptInputHandler([id] { GuiTeknoArcade::open(id); });
            }
            else if (type == "action") {
                row.makeAcceptInputHandler([this, id, confirm, busy] {
                    if (confirm.empty()) {
                        doAction(id, "null", busy);
                        return;
                    }
                    mWindow->pushGui(new GuiMsgBox(Utils::String::toUpper(confirm), _("YES"),
                                                   [this, id, busy] { doAction(id, "null", busy); },
                                                   _("NO"), nullptr));
                });
            }
            else if (type == "key") {
                row.makeAcceptInputHandler([this, id, label, seconds] {
                    mWindow->pushGui(new CaptureBox(
                        _("PRESS THE NEW KEY FOR") + " " + label, seconds, false,
                        [this, id](const Captured& c) {
                            if (c.kind == Captured::KEY)
                                doAction(id, c.json(), "");
                        }));
                });
            }
            else if (type == "wizard") {
                // The steps are copied: the reply they came from is gone when the row is chosen.
                auto steps = std::make_shared<std::vector<std::pair<std::string, std::string>>>();
                if (r.HasMember("steps") && r["steps"].IsArray())
                    for (auto& s : r["steps"].GetArray())
                        if (s.IsArray() && s.Size() == 2 && s[0].IsString() && s[1].IsString())
                            steps->push_back({s[0].GetString(), s[1].GetString()});
                row.makeAcceptInputHandler([this, id, steps, seconds, label] {
                    auto got = std::make_shared<std::vector<std::pair<std::string, Captured>>>();
                    auto step = std::make_shared<std::function<void(size_t)>>();
                    *step = [this, id, steps, seconds, label, got, step](size_t i) {
                        if (i == steps->size()) {
                            std::string value;
                            for (auto& g : *got)
                                value += (value.empty() ? "" : ",") + jsonQuote(g.first) + ":" +
                                         g.second.json();
                            mWindow->pushGui(new GuiMsgBox(
                                label + ": " + std::to_string(got->size()) + " / " +
                                    std::to_string(steps->size()) + " " + _("SET. KEEP THIS?"),
                                _("KEEP"), [this, id, value] { doAction(id, "{" + value + "}", ""); },
                                _("DISCARD"), nullptr));
                            *step = nullptr; // breaks the cycle the lambda holds on itself
                            return;
                        }
                        mWindow->pushGui(new CaptureBox(
                            (*steps)[i].second + "\n" + _("NO SUCH BUTTON? WAIT, IT SKIPS."), seconds,
                            true, [steps, got, step, i](const Captured& c) {
                                if (c.kind == Captured::CANCELLED) {
                                    *step = nullptr;
                                    return;
                                }
                                if (c.kind != Captured::SKIPPED)
                                    got->push_back({(*steps)[i].first, c});
                                (*step)(i + 1);
                            }));
                    };
                    (*step)(0);
                });
            }
            else if (type == "run") {
                row.makeAcceptInputHandler([id] {
                    // An outside window (a calibration tool, the outputs viewer): run like a game.
                    const std::string command {
                        Settings::getInstance()->getString("TeknoArcadeCommand") +
                        " settings-api run " + id};
#if defined(_WIN64)
                    Utils::Platform::launchGameWindows(Utils::String::stringToWideString(command),
                                                       L"", false, true);
#else
                    Utils::Platform::launchGameUnix(command, "", false);
#endif
                });
            }
            getMenu().addRow(row, here);
        }
    }

    const std::string page {mPage};
    addSaveFunc([changes, page] {
        std::string set;
        for (auto& change : *changes) {
            const std::string c {change()};
            if (!c.empty())
                set += (set.empty() ? "" : ",") + c;
        }
        if (set.empty())
            return;
        rapidjson::Document reply;
        if (!call("{\"page\":" + jsonQuote(page) + ",\"set\":{" + set + "}}", reply))
            showError();
    });
}

void GuiTeknoArcade::reload()
{
    const std::string page {mPage};
    const int cursor {getMenu().getList()->getCursorId()};
    delete this; // sends this page's changes first
    open(page, cursor);
}

void GuiTeknoArcade::doAction(const std::string& id,
                              const std::string& valueJson,
                              const std::string& busy)
{
    const std::string request {"{\"page\":" + jsonQuote(mPage) + ",\"do\":" + jsonQuote(id) +
                               ",\"value\":" + valueJson + "}"};
    auto reply = std::make_shared<rapidjson::Document>();
    auto ok = std::make_shared<bool>(false);
    auto after = [this, reply, ok] {
        if (!*ok) {
            showError();
            return;
        }
        const std::string message {messageOf(*reply)};
        const std::string back {str(*reply, "back")};
        if (!back.empty()) {
            // Close the pages under back (the folder browser), then show the one below fresh.
            Window* window {mWindow};
            GuiTeknoArcade* top;
            while ((top = dynamic_cast<GuiTeknoArcade*>(window->peekGui())) &&
                   Utils::String::startsWith(top->mPage, back))
                delete top;
            if ((top = dynamic_cast<GuiTeknoArcade*>(window->peekGui())))
                top->reload();
        }
        else {
            reload();
        }
        if (!message.empty())
            Window::getInstance()->pushGui(new GuiMsgBox(message));
    };
    if (busy.empty()) {
        *ok = call(request, *reply);
        after();
    }
    else {
        mWindow->pushGui(new BusyBox(Utils::String::toUpper(busy),
                                     [request, reply, ok] { *ok = call(request, *reply); }, after));
    }
}
