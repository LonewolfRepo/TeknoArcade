from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
import sys
font = TTFont(sys.argv[1]); gs = font.getGlyphSet(); cmap = font.getBestCmap(); upm = font["head"].unitsPerEm

def word(text, x, y, size, track=0.04):
    pen = SVGPathPen(gs); s = size / upm
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, y)))
        x += gs[g].width * s + size * track
    return pen.getCommands(), x

def width(text, size, track=0.04):
    return sum(gs[cmap[ord(c)]].width * size / upm + size * track for c in text) - size * track

# wordmark beside an emblem; viewBox 1600x400
W, H = 1230, 400
size = 150
tek_w, arc_w = width("TEKNO", size), width("ARCADE", size)
x0 = 420
tek, _ = word("TEKNO", x0, 190, size)
arc, _ = word("ARCADE", x0, 350, size)

emblem = '''
  <g transform="translate(200 200)">
    <circle r="170" fill="none" stroke="url(#ring)" stroke-width="16"/>
    <circle r="148" fill="#12121c"/>
    <path d="M-95 92 h190 a22 22 0 0 0 22 -22 v-6 a22 22 0 0 0 -22 -22 h-190 a22 22 0 0 0 -22 22 v6 a22 22 0 0 0 22 22z" fill="#2a2a3d"/>
    <rect x="-11" y="-40" width="22" height="88" rx="8" fill="#c9cbe0"/>
    <circle cy="-62" r="50" fill="url(#ball)"/>
    <ellipse cx="-16" cy="-80" rx="16" ry="10" fill="#fff" opacity=".45"/>
    <circle cx="70" cy="66" r="15" fill="#00e5ff"/>
    <circle cx="-70" cy="66" r="15" fill="#ffd400"/>
  </g>'''

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <defs>
    <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#00e5ff"/><stop offset="1" stop-color="#ff2bd6"/></linearGradient>
    <radialGradient id="ball" cx=".38" cy=".32" r=".75">
      <stop offset="0" stop-color="#ff7a59"/><stop offset=".55" stop-color="#ff2b6a"/><stop offset="1" stop-color="#b0005a"/></radialGradient>
    <linearGradient id="word" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#00e5ff"/><stop offset="1" stop-color="#ff2bd6"/></linearGradient>
  </defs>{emblem}
  <path d="{tek}" fill="#ffffff"/>
  <path d="{arc}" fill="url(#word)"/>
</svg>'''
open(sys.argv[2], "w").write(svg)
# emblem only (square icon)
open(sys.argv[3], "w").write(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" width="512" height="512">
  <defs>{svg.split("<defs>")[1].split("</defs>")[0]}</defs>{emblem}
</svg>''')
print(x0 + max(tek_w, arc_w))
