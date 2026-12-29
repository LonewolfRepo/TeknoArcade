//  SPDX-License-Identifier: MIT
//
//  ES-DE Frontend
//  LocalizationUtil.h
//
//  Localization functions.
//  Provides support for translations using gettext/libintl.
//

#ifndef ES_CORE_UTILS_LOCALIZATION_UTIL_H
#define ES_CORE_UTILS_LOCALIZATION_UTIL_H

#include <libintl.h>
#include <string>
#include <vector>

// TeknoArcade: ES-DE writes its labels in upper case, caseLabel() makes them Every Word Capitalized.
#define _(STR) Utils::Localization::caseLabel(gettext(STR))
#define _n(STR1, STR2, NUM) Utils::Localization::caseLabel(ngettext(STR1, STR2, NUM))
#define _p(STR1, STR2)                                                                             \
    Utils::Localization::caseLabel(Utils::Localization::pgettextBuiltin(STR1, STR2))
#define _np(STR1, STR2, STR3, NUM)                                                                 \
    Utils::Localization::caseLabel(Utils::Localization::npgettextBuiltin(STR1, STR2, STR3, NUM))

namespace Utils
{
    namespace Localization
    {
        extern const std::vector<std::pair<std::string, std::string>> sSupportedLocales;
        extern std::string sCurrentLocale;
#if defined(_WIN64)
        extern unsigned long sLocaleID;
#endif
        extern float sMenuTitleScaleFactor;

        // An all upper case text as a label ("UI SETTINGS" to "UI Settings"), or as a sentence
        // when it is one. Any other text is returned as it is.
        std::string caseLabel(const std::string& text);
        // The first letter of every word in upper case, the rest as it is.
        std::string capitalizeWords(const std::string& text);

        const char* pgettextBuiltin(const char* msgctxt, const char* msgid);
        const char* npgettextBuiltin(const char* msgctxt,
                                     const char* msgid1,
                                     const char* msgid2,
                                     unsigned long int n);
        std::pair<std::string, std::string> getLocale();
        void setLocale();
#if defined(_WIN64)
        void setThreadLocale();
#endif

    } // namespace Localization

} // namespace Utils

#endif // ES_CORE_UTILS_LOCALIZATION_UTIL_H
