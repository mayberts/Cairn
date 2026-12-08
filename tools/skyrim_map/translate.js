// Replace the German outlined labels in UESP's SR-map-Skyrim DE.svg (Bart, CC BY-SA 2.5) with English
// text set in the same places: straight labels at their box, curved ones along their own guide path.
// Usage: node translate.js <source.svg> <out.svg> <fonts dir>   (see README.md here)
const { chromium } = require('playwright'); const fs = require('fs');
const NAMES = ["Falkreath","Riften","Windhelm","Whiterun","Markarth","Morthal","Solitude","Dawnstar","Winterhold",
 "Shor's Stone","Ivarstead","Helgen","Riverwood","Rorikstead","Karthwasten","Dragon Bridge",
 "Winterhold","The Pale","Eastmarch","The Rift","Falkreath Hold","Whiterun Hold","The Reach","Hjaalmarch","Haafingar",
 "Druadach Mountains","Jerall Mountains","Throat of the World","Velothi Mountains",
 "Lake Honrich","Treva","Lake Geir","Lake Ilinalta","White River","Lake Yorgrim","White River","Yorgrim River","Karth","Hjaal","Darkwater River",
 "Morrowind","High Rock","Hammerfell","Cyrodiil",
 "Dunmeth Pass","Hsaarik Head","Pale Pass","Sea of Ghosts"];
(async () => {
  const [src, out, fontDir] = process.argv.slice(2);
  const font = f => fs.readFileSync(`${fontDir}/${f}`).toString('base64');
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://' + src);
  const n = await p.evaluate(async ([NAMES, alm, almb, fond]) => {
    const NS = 'http://www.w3.org/2000/svg', svg = document.documentElement;
    const style = document.createElementNS(NS, 'style');
    style.textContent = `@font-face{font-family:'Almendra';src:url(data:font/woff2;base64,${alm}) format('woff2')}
@font-face{font-family:'Almendra';font-weight:bold;src:url(data:font/woff2;base64,${almb}) format('woff2')}
@font-face{font-family:'Fondamento';font-style:italic;src:url(data:font/woff2;base64,${fond}) format('woff2')}`;
    svg.insertBefore(style, svg.firstChild);
    await document.fonts.load("60px 'Almendra'"); await document.fonts.load("bold 60px 'Almendra'"); await document.fonts.load("italic 60px 'Fondamento'");
    const T = document.getElementById('Text');
    const labels = [];
    for (const g of [...T.children]) for (const c of (g.id ? [...g.children] : [g])) labels.push([g.id, c]);
    if (labels.length !== NAMES.length) throw new Error(`labels ${labels.length}`);
    const layer = document.createElementNS(NS, 'g'); layer.id = 'Text_EN';
    labels.forEach(([grp, c], k) => {
      const paths = [...c.querySelectorAll('path')].concat(c.tagName === 'path' ? [c] : []);
      const guide = paths.find(x => x.getAttribute('fill') === 'none');
      const letters = paths.filter(x => x !== guide);
      const colour = getComputedStyle(letters[0]).fill;
      const boxes = letters.map(l => l.getBBox());
      const h = Math.max(...boxes.map(bb => bb.height));
      const city = grp === 'Locations_1_' || grp === 'Villages';
      const t = document.createElementNS(NS, 'text');
      t.setAttribute('fill', colour);
      t.setAttribute('font-family', city ? 'Almendra' : 'Fondamento');
      if (!city) t.setAttribute('font-style', 'italic');
      if (grp === 'Locations_1_') t.setAttribute('font-weight', 'bold');
      let fs = h / (city ? 0.68 : 0.8);
      t.setAttribute('font-size', fs.toFixed(1));
      if (!guide) {
        const bb = c.getBBox();
        const bottoms = boxes.map(bb => bb.y + bb.height).sort((a, b) => a - b);
        t.setAttribute('x', (bb.x + bb.width / 2).toFixed(1));
        t.setAttribute('y', bottoms[Math.floor(bottoms.length / 2)].toFixed(1));
        t.setAttribute('text-anchor', 'middle');
        t.textContent = NAMES[k];
        layer.appendChild(t);
        return;
      }
      // Where the letters sit along the guide: project the first and last onto it.
      const L = guide.getTotalLength(), pts = [];
      for (let i = 0; i <= 600; i++) { const q = guide.getPointAtLength(L * i / 600); pts.push([q.x, q.y, L * i / 600]); }
      const along = bb => { const cx = bb.x + bb.width / 2, cy = bb.y + bb.height / 2; let best = pts[0], d = 1e18;
        for (const q of pts) { const e = (q[0] - cx) ** 2 + (q[1] - cy) ** 2; if (e < d) { d = e; best = q; } } return best[2]; };
      const s = boxes.map(along); const s0 = Math.min(...s), s1 = Math.max(...s);
      const span = s1 - s0 + (boxes[0].width + boxes[boxes.length - 1].width) / 2;
      const id = `en-guide-${k}`; guide.id = id;
      // Extend the guide straight off both ends, so a longer English name can't fall off it.
      const E = 3000, d = guide.getAttribute('d').trim();
      if (!/^M/.test(d) || /[zZ]/.test(d)) throw new Error(`guide ${k}: unexpected path ${d.slice(0, 20)}`);
      const a0 = guide.getPointAtLength(0), a1 = guide.getPointAtLength(Math.min(5, L));
      const b0 = guide.getPointAtLength(L), b1 = guide.getPointAtLength(Math.max(0, L - 5));
      const unit = (u, v) => { const dx = u.x - v.x, dy = u.y - v.y, n = Math.hypot(dx, dy) || 1; return [dx / n, dy / n]; };
      const [ux, uy] = unit(a0, a1), [vx, vy] = unit(b0, b1);
      guide.setAttribute('d', `M${(a0.x + ux * E).toFixed(2)},${(a0.y + uy * E).toFixed(2)}L${d.slice(1)}L${(b0.x + vx * E).toFixed(2)},${(b0.y + vy * E).toFixed(2)}`);
      const tp = document.createElementNS(NS, 'textPath');
      tp.setAttribute('href', `#${id}`); tp.setAttribute('startOffset', (E + (s0 + s1) / 2).toFixed(1));
      tp.setAttribute('text-anchor', 'middle'); tp.textContent = NAMES[k];
      t.appendChild(tp); layer.appendChild(t);
      // The text must stay on its guide: centred at mid, it has at most 2 * min(mid, L - mid).
      let mid = (s0 + s1) / 2;
      const room = () => 2 * Math.min(mid, L - mid) * 0.96;
      const spaced = grp === 'Countries' || NAMES[k] === 'Sea of Ghosts';
      let natural = t.getComputedTextLength();
      // A longer English name may slide along the guide to use the slack on either side.
      const fit = NAMES[k] === 'Yorgrim River' ? 0.8 : 1; // the Windhelm crest covers the end of this guide
      const want = Math.min(spaced ? span : Math.max(span, natural), L * 0.96);
      if (room() < want) { mid = Math.min(Math.max(mid, want / 2 / 0.96), L - want / 2 / 0.96); tp.setAttribute('startOffset', (E + mid).toFixed(1)); }
      const limit = Math.min(spaced ? span : span * 1.1 * fit, room());
      if (natural > limit) { fs *= limit / natural; t.setAttribute('font-size', fs.toFixed(1)); natural = limit; }
      if (fit < 1) { // start where the German started, and end well before the crest
        const len = natural * 0.7; fs *= 0.7; t.setAttribute('font-size', fs.toFixed(1));
        tp.setAttribute('startOffset', (E + mid - natural / 2 + len / 2).toFixed(1));
      }
      if (spaced && NAMES[k].length > 1) {
        const gaps = NAMES[k].length; // letter-spacing also follows the last letter
        t.setAttribute('letter-spacing', Math.max(0, (limit - natural) / gaps).toFixed(1));
      }
      // Keep the guides (they place the text); drop the German letters.
    });
    labels.forEach(([, c]) => {
      const paths = [...c.querySelectorAll('path')].concat(c.tagName === 'path' ? [c] : []);
      for (const x of paths) if (!x.id.startsWith('en-guide-')) x.remove();
    });
    for (const g of document.querySelectorAll('[id^="en-guide-"]')) { g.setAttribute('fill', 'none'); g.setAttribute('stroke', 'none'); }
    T.parentNode.insertBefore(layer, T.nextSibling);
    return labels.length;
  }, [NAMES, font('almendra.woff2'), font('almendra-bold.woff2'), font('fondamento-italic.woff2')]);
  const xml = await p.evaluate(() => new XMLSerializer().serializeToString(document.documentElement));
  fs.writeFileSync(out, '<?xml version="1.0" encoding="utf-8"?>\n' + xml);
  console.log(`replaced ${n} labels`); await b.close();
})();
