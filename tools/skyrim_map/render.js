// Render an SVG at `scale` pixels per SVG unit into CHUNK x CHUNK PNGs: out/<cx>_<cy>.png
// Usage: node render.js SRC OUT SCALE [WIDTH HEIGHT]; the size defaults to Bart's Skyrim map's.
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const [src, outDir, scale] = [process.argv[2], process.argv[3], +process.argv[4]];
  const CHUNK = 2048, VW = +(process.argv[5] || 7412.6), VH = +(process.argv[6] || 5244.095);
  const W = Math.ceil(VW * scale), H = Math.ceil(VH * scale);
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: CHUNK, height: CHUNK } });
  await p.goto('file://' + src); await p.evaluate(() => document.fonts.ready);
  for (let cy = 0; cy * CHUNK < H; cy++) for (let cx = 0; cx * CHUNK < W; cx++) {
    await p.evaluate(([x, y, w, h, s]) => { const v = document.documentElement;
      v.setAttribute('width', w); v.setAttribute('height', h);
      v.setAttribute('viewBox', `${x / s} ${y / s} ${w / s} ${h / s}`); }, [cx * CHUNK, cy * CHUNK, CHUNK, CHUNK, scale]);
    await p.waitForTimeout(50);
    await p.screenshot({ path: `${outDir}/${cx}_${cy}.png`, omitBackground: true });
  }
  console.log(JSON.stringify({ W, H })); await b.close();
})();
