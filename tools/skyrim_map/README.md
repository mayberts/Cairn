# Skyrim map build

Builds `packs/skyrim/assets/maps/skyrim.webp` and the tiles in `packs/skyrim/assets/maps/skyrim/`
from UESP's `File:SR-map-Skyrim DE.svg` (by Bart, CC BY-SA 2.5): the German labels are swapped for
English text set in the same places, then the map is rendered with Chromium (Playwright) and cut
into 256 px WebP tiles. The output is shared under CC BY-SA 2.5, like the source.

The SVG's labels are outlined lettering in its `Text` group. `translate.js` lists them in document
order (`NAMES` gives the English for each), removes the letters and sets English text: straight
labels at their box, curved ones along the guide path each label was set on.

Fonts (SIL Open Font License, from Google Fonts), into one folder:

- Almendra regular and bold (cities and villages):
  `https://fonts.gstatic.com/s/almendra/v28/H4ckBXKAlMnTn0CskxY9yL4.woff2` as `almendra.woff2`,
  `https://fonts.gstatic.com/s/almendra/v28/H4cjBXKAlMnTn0Cskx6G7au_oqM.woff2` as `almendra-bold.woff2`
- Fondamento italic (regions, rivers, mountains, countries):
  `https://fonts.gstatic.com/s/fondamento/v22/4UaFrEJGsxNmFTPDnkaJ96_Z5btx.woff2` as `fondamento-italic.woff2`

`images.uesp.net` answers scripts with a challenge, so download the SVG in a browser
(https://en.uesp.net/wiki/File:SR-map-Skyrim_DE.svg). Then, with Node and Playwright:

```bash
node tools/skyrim_map/translate.js "$PWD/SR-map-Skyrim_DE.svg" "$PWD/skyrim-en.svg" "$PWD/fonts"
node tools/skyrim_map/render.js "$PWD/skyrim-en.svg" /tmp/sky1 1
node tools/skyrim_map/render.js "$PWD/skyrim-en.svg" /tmp/sky2 2
python3 tools/skyrim_map/tile.py /tmp/sky1 packs/skyrim/assets/maps/skyrim 0 7413 5245
python3 tools/skyrim_map/tile.py /tmp/sky2 packs/skyrim/assets/maps/skyrim 1 14826 10489
```

The base image is the zoom 0 render at half size (3707×2623, WebP quality 82).

## Solstheim

Bart's map stops at the mainland, so `solstheim.py` draws Solstheim from scratch (see its
docstring), with the same fonts:

```bash
python3 tools/skyrim_map/solstheim.py "$PWD/fonts" "$PWD/solstheim.svg"
node tools/skyrim_map/render.js "$PWD/solstheim.svg" /tmp/sol1 1 3000 3000
node tools/skyrim_map/render.js "$PWD/solstheim.svg" /tmp/sol2 2 3000 3000
python3 tools/skyrim_map/tile.py /tmp/sol1 packs/skyrim/assets/maps/solstheim 0 3000 3000
python3 tools/skyrim_map/tile.py /tmp/sol2 packs/skyrim/assets/maps/solstheim 1 6000 6000
uv run python tools/skyrim_pins.py packs
```

The base image is the zoom 0 render at half size (1500×1500, WebP quality 82).
