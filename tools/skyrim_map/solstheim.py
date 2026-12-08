"""Draw a schematic map of Solstheim (Skyrim's Dragonborn island) as an SVG.

Usage:
    python3 tools/skyrim_map/solstheim.py FONTS_DIR OUT.svg

No free map of Solstheim exists: UESP's are built from the game's own images, and Bart's parchment
map of Skyrim, which the main map uses, stops at the mainland. So this one is drawn from scratch,
in Bart's colours and lettering, from the directions on UESP's place pages ("Southeast of Raven Rock",
"North-northeast of Thirsk Mead Hall"). The coastline is invented: it is a sketch to hang pins on,
not a survey. Places are in the map's own units (3000 x 3000, y down), and tools/skyrim_pins.py
reads PLACES from here so its pins sit on the drawn places.
"""

from __future__ import annotations

import base64
import math
import random
import sys
from pathlib import Path

SIZE = 3000

# Map units (x right, y down). From UESP's place pages, which give each place's direction from
# its neighbours; the island's north is snow and pine, its south ash under Red Mountain.
PLACES = {
    "Raven Rock": (820, 2330),          # southwestern coast
    "Bloodskal Barrow": (900, 1980),    # north of Raven Rock
    "Kolbjorn Barrow": (1130, 2560),    # southeast of Raven Rock, northwest of Hrodulf's House
    "Fort Frostmoth": (1700, 2470),     # northeast of Hrodulf's House, south of Highpoint Tower
    "Tel Mithryn": (2250, 2300),        # east of Fort Frostmoth, southeastern Solstheim
    "Temple of Miraak": (1230, 1240),   # west of Thirsk Mead Hall
    "Thirsk Mead Hall": (1680, 1180),   # by Lake Fjalding, south-southwest of Skaal Village
    "Skaal Village": (2020, 760),       # north-northeast of Thirsk Mead Hall
    "White Ridge Barrow": (760, 960),   # southwest of Saering's Watch, near Castle Karstaag
    "Castle Karstaag": (880, 520),      # the northwest
    "Horker Island": (2620, 820),       # east of Skaal Village, off the coast
}
# Which places get a label, and how: (dx, dy) from the place, anchor, style.
LABELS = {
    "Raven Rock": (0, 95, "middle", "city"),
    "Skaal Village": (0, -60, "middle", "city"),
    "Tel Mithryn": (0, -50, "middle", "city"),
    "Thirsk Mead Hall": (0, 85, "middle", "place"),
    "Temple of Miraak": (0, 85, "middle", "place"),
    "White Ridge Barrow": (0, 85, "middle", "place"),
    "Castle Karstaag": (0, 80, "middle", "place"),
    "Kolbjorn Barrow": (45, 15, "start", "place"),
    "Fort Frostmoth": (0, -40, "middle", "place"),
    "Bloodskal Barrow": (60, 15, "start", "place"),
    "Horker Island": (0, -120, "middle", "place"),
}


def coast(seed: int, cx: float, cy: float, rx: float, ry: float, n: int, rough: float) -> list[tuple[float, float]]:
    """A closed, wobbly ring: an ellipse bent by a few slow waves, then roughened."""
    rnd = random.Random(seed)
    waves = [(k, rnd.uniform(0.03, 0.11) / (k ** 0.5), rnd.uniform(0, 2 * math.pi)) for k in range(2, 14)]
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        r = 1 + sum(a * math.sin(k * t + p) for k, a, p in waves)
        pts.append((cx + rx * r * math.cos(t), cy + ry * r * math.sin(t)))
    # Roughen by midpoint displacement: each pass halves the step and the wobble.
    amp = rough * (rx + ry) / 2
    for _ in range(2):
        nxt = []
        for a, b in zip(pts, pts[1:] + pts[:1]):
            nx, ny = b[1] - a[1], a[0] - b[0]
            ln = math.hypot(nx, ny) or 1
            off = rnd.uniform(-amp, amp)
            nxt += [a, ((a[0] + b[0]) / 2 + nx / ln * off, (a[1] + b[1]) / 2 + ny / ln * off)]
        pts, amp = nxt, amp / 2
    return pts


def smooth_path(pts: list[tuple[float, float]]) -> str:
    """A closed Catmull-Rom curve through the points, as SVG cubic Beziers."""
    n = len(pts)
    d = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d.append(f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}")
    return " ".join(d) + "Z"


def inside(pt: tuple[float, float], poly: list[tuple[float, float]]) -> bool:
    x, y = pt
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def mountain(x: float, y: float, w: float, h: float) -> str:
    """One peak in Bart's manner: a brown ridge line with hatching down its right flank."""
    left, top, right = (x - w / 2, y), (x, y - h), (x + w / 2, y)
    out = [f'<path d="M{left[0]:.0f},{left[1]:.0f} Q{x - w / 5:.0f},{y - h * 0.7:.0f} {top[0]:.0f},{top[1]:.0f} '
           f'Q{x + w / 5:.0f},{y - h * 0.6:.0f} {right[0]:.0f},{right[1]:.0f}" class="ridge"/>']
    for i in range(1, 6):
        f = i / 6
        sx, sy = x + w / 2 * f * 0.9, y - h * (1 - f) * 0.95
        out.append(f'<path d="M{sx:.0f},{sy:.0f} l{-w * 0.08:.0f},{h * 0.28:.0f}" class="hatch"/>')
    return "".join(out)


def tree(x: float, y: float, s: float) -> str:
    return (f'<path d="M{x:.0f},{y - s:.0f} L{x - s * 0.45:.0f},{y:.0f} L{x + s * 0.45:.0f},{y:.0f}Z" class="pine"/>'
            f'<path d="M{x:.0f},{y:.0f} v{s * 0.25:.0f}" class="trunk"/>')


def font(path: Path) -> str:
    return "data:font/woff2;base64," + base64.b64encode(path.read_bytes()).decode()


def build(fonts: Path) -> str:
    island = coast(seed=10, cx=1530, cy=1520, rx=1180, ry=1230, n=48, rough=0.05)
    horker = coast(seed=3, cx=2650, cy=800, rx=120, ry=85, n=10, rough=0.08)
    for name, pt in PLACES.items():
        poly = horker if name == "Horker Island" else island
        if not inside(pt, poly):
            raise SystemExit(f"{name} {pt} is off the coast; move it or reshape the island")
    rnd = random.Random(11)
    boxes = []  # rough label boxes, so trees and peaks stay off the lettering
    for name, (dx, dy, anchor, kind) in LABELS.items():
        x, y = PLACES[name]
        w = len(name) * (36 if kind == "city" else 24)
        x0 = x + dx - {"middle": w / 2, "start": 0, "end": w}[anchor]
        boxes.append((x0, y + dy - 60, x0 + w, y + dy + 10))

    def scatter(count, box, south, glyph):
        out = []
        x0, y0, x1, y1 = box
        while len(out) < count:
            x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
            near = any(math.dist((x, y), p) < 200 for p in PLACES.values()) or any(
                bx0 - 60 < x < bx1 + 60 and by0 - 40 < y < by1 + 140 for bx0, by0, bx1, by1 in boxes)
            if inside((x, y - 80), island) and inside((x, y + 40), island) and not near and ((y > 1700) == south):
                out.append(glyph(x, y))
        return out

    peaks = scatter(16, (500, 1750, 2600, 2650), True, lambda x, y: mountain(x, y, rnd.uniform(130, 210), rnd.uniform(70, 120)))
    pines = scatter(70, (400, 350, 2700, 1650), False, lambda x, y: tree(x, y, rnd.uniform(38, 55)))
    label_svg = []
    for name, (dx, dy, anchor, kind) in LABELS.items():
        x, y = PLACES[name]
        label_svg.append(f'<text x="{x + dx}" y="{y + dy}" text-anchor="{anchor}" class="{kind}">{name}</text>')
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="{14 if LABELS.get(n, (0, 0, 0, ""))[3] == "city" else 10}" class="dot"/>'
                   for n, (x, y) in PLACES.items() if n in LABELS and n != "Horker Island")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" viewBox="0 0 {SIZE} {SIZE}">
<defs>
<style>
@font-face {{ font-family: Almendra; src: url({font(fonts / "almendra.woff2")}); }}
@font-face {{ font-family: Almendra; font-weight: bold; src: url({font(fonts / "almendra-bold.woff2")}); }}
@font-face {{ font-family: Fondamento; font-style: italic; src: url({font(fonts / "fondamento-italic.woff2")}); }}
.land {{ fill: #e3d6bb; stroke: #111; stroke-width: 9; stroke-linejoin: round; }}
.ridge {{ fill: none; stroke: #7a4f2c; stroke-width: 7; stroke-linecap: round; }}
.hatch, .trunk {{ fill: none; stroke: #7a4f2c; stroke-width: 4; stroke-linecap: round; }}
.pine {{ fill: #8b7a55; opacity: 0.55; }}
.lake {{ fill: #5f5a54; }}
.dot {{ fill: #8b1e24; stroke: #e3d6bb; stroke-width: 4; }}
.city {{ font: bold 64px Almendra; fill: #8b1e24; }}
.place {{ font: 46px Almendra; fill: #1d1a16; }}
.region {{ font: italic 120px Fondamento; fill: #6b4a1f; letter-spacing: 18px; opacity: 0.85; }}
.sea {{ font: italic 86px Fondamento; fill: #6b5a3f; letter-spacing: 26px; opacity: 0.8; }}
.title {{ font: italic 150px Fondamento; fill: #4a3518; letter-spacing: 24px; }}
</style>
<filter id="mottle" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.004" numOctaves="4" seed="5"/>
  <feColorMatrix values="0 0 0 0 0.75  0 0 0 0 0.65  0 0 0 0 0.49  0 0 0 1.6 -0.55"/>
</filter>
<filter id="ashnoise" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.02" numOctaves="2" seed="9"/>
  <feColorMatrix values="0 0 0 0 0.42  0 0 0 0 0.40  0 0 0 0 0.38  0 0 0 2.2 -0.9"/>
</filter>
<clipPath id="isle"><path d="{smooth_path(island)}"/></clipPath>
<linearGradient id="ashfade" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0.5" stop-color="#fff" stop-opacity="0"/><stop offset="0.66" stop-color="#fff" stop-opacity="1"/>
</linearGradient>
<mask id="south"><rect width="{SIZE}" height="{SIZE}" fill="url(#ashfade)"/></mask>
</defs>
<rect width="{SIZE}" height="{SIZE}" fill="#d0ba8f"/>
<rect width="{SIZE}" height="{SIZE}" filter="url(#mottle)"/>
<path d="{smooth_path(island)}" class="land"/>
<path d="{smooth_path(horker)}" class="land"/>
<g clip-path="url(#isle)" mask="url(#south)">
  <rect width="{SIZE}" height="{SIZE}" fill="#b9ad98" opacity="0.55"/>
  <rect width="{SIZE}" height="{SIZE}" filter="url(#ashnoise)"/>
</g>
<path d="{smooth_path(island)}" fill="none" stroke="#111" stroke-width="9"/>
<ellipse cx="1660" cy="1030" rx="130" ry="70" transform="rotate(-12 1660 1030)" class="lake"/>
{''.join(pines)}
{''.join(peaks)}
{dots}
{''.join(label_svg)}
<text x="1500" y="210" text-anchor="middle" class="title">Solstheim</text>
<text x="160" y="1500" text-anchor="middle" class="sea" transform="rotate(-90 160 1500)">Sea of Ghosts</text>
</svg>
'''


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    Path(argv[1]).write_text(build(Path(argv[0])), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
