//  SPDX-License-Identifier: MIT
//
//  TeknoArcade
//  TeknoArcadeStyle.h
//
//  The look TeknoArcade's own pages share: colors, fonts, round boxes.
//

#ifndef ES_APP_GUIS_TEKNOARCADE_STYLE_H
#define ES_APP_GUIS_TEKNOARCADE_STYLE_H

#include "renderers/Renderer.h"
#include "resources/Font.h"

#include <memory>
#include <string>

namespace TeknoArcadeStyle
{
    // The look (in 1280x720 units, scaled to the screen): the mockup Satish approved.
    inline const unsigned int TEXT {0xE8E6F2FF}, DIM {0xA9A6BDFF}, SOFT {0xCFCBE3FF}, ICON {0xB9B4D6FF};
    inline const unsigned int GRAD_A {0x1877C4FF}, GRAD_B {0x8E44D8FF};
    inline const std::string FONT_REG {":/fonts/teknoarcade/Inter-Regular.otf"};
    inline const std::string FONT_BOLD {":/fonts/teknoarcade/Inter-Bold.otf"};
    inline const std::string FONT_BLACK {":/fonts/teknoarcade/Inter-ExtraBold.otf"};

    // A rect with round corners: the shader rounds around (0, 0), so it is drawn from there.
    inline void roundRect(const glm::mat4& trans, float x, float y, float w, float h, unsigned int color,
                   unsigned int colorEnd, bool horizontal, float radius)
    {
        Renderer* renderer {Renderer::getInstance()};
        renderer->setMatrix(glm::translate(trans, glm::round(glm::vec3 {x, y, 0.0f})));
        renderer->drawRect(0.0f, 0.0f, w, h, color, colorEnd, horizontal, 1.0f, 1.0f,
                           Renderer::BlendFactor::SRC_ALPHA,
                           Renderer::BlendFactor::ONE_MINUS_SRC_ALPHA, radius);
    }
    // text that fits width: a long one (a folder path) gives up its middle to "…"
    // shortcut: cuts bytes, so a non-ASCII letter at the cut can show garbled; use Utils::String cursors if seen
    inline std::string fitText(const std::shared_ptr<Font>& font, const std::string& full, float width)
    {
        std::string text {full};
        for (size_t cut {1}; font->sizeText(text).x > width && cut < full.size(); ++cut) {
            const size_t keep {(full.size() - cut) / 2};
            text = full.substr(0, keep) + "\xE2\x80\xA6" + full.substr(keep + cut);
        }
        return text;
    }
    // the same for a sentence or a name: it gives up its end
    inline std::string cutText(const std::shared_ptr<Font>& font, const std::string& full, float width)
    {
        std::string text {full};
        for (size_t keep {full.size()}; keep > 0 && font->sizeText(text).x > width;) {
            while (--keep > 0 && (full[keep] & 0xC0) == 0x80)
                ; // whole letters only
            text = full.substr(0, full.find_last_not_of(" ", keep ? keep - 1 : 0) + 1) + "\xE2\x80\xA6";
        }
        return text;
    }
} // namespace TeknoArcadeStyle

#endif // ES_APP_GUIS_TEKNOARCADE_STYLE_H
