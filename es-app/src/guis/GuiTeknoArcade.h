//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  GuiTeknoArcade.h
//
//  TeknoArcade's Settings pages drawn as this menu's own lists. TeknoArcade describes each
//  page (python -m teknoarcade settings-api, see its settings_api.py) and keeps the settings;
//  this draws the rows, captures keys and pad inputs, and sends the changes back.
//

#ifndef ES_APP_GUIS_GUI_TEKNOARCADE_H
#define ES_APP_GUIS_GUI_TEKNOARCADE_H

#include "guis/GuiSettings.h"

#include <rapidjson/document.h>

class GuiTeknoArcade : public GuiSettings
{
public:
    // Open a page (id "" is the top Settings list) on top of the current menu.
    static void open(const std::string& page, int cursor = 0);

private:
    GuiTeknoArcade(const std::string& page, const rapidjson::Value& reply, int cursor);

    void addRows(const rapidjson::Value& rows, int cursor);
    void reload();
    // An action, a captured key or a finished controller setup, sent as {"do": id, "value": ...}.
    void doAction(const std::string& id, const std::string& valueJson, const std::string& busy);

    std::string mPage;
};

#endif // ES_APP_GUIS_GUI_TEKNOARCADE_H
