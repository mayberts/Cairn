// Cairn web UI: a generic renderer over a game pack served by the API.
"use strict";

const $ = (sel) => document.querySelector(sel);

const state = {
  config: { editing: false },
  pack: null,
  categories: new Map(), // id -> category
  found: new Set(), // keys of done items
  mapId: null, // map currently shown
  view: "map", // "map" or "checklist"
  reveal: null, // furthest spoiler level id shown
  sources: {}, // item key -> sync source ("steam") for items a sync ticked
  notes: {}, // item key -> the player's own note
  steam: { available: false, last_sync: null },
  steamId: null,
  me: null, // signed-in player when sign-in is on
  summary: null,
  visible: new Set(), // category ids shown on the map
  variant: "",
  hideFound: false,
  editMode: false,
  moving: null, // marker key being relocated
  layers: new Map(), // marker key -> Leaflet layer
};

let map = null;
let baseLayer = null;
let markerLayer = null;
let hintEl = null;

// ---------- helpers ----------

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) {
    showSignIn();
    throw new Error("Please sign in.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch (_) { /* not JSON: a proxy's error page, say */ }
    throw new Error(detail || `the server answered ${res.status}`);
  }
  return res.status === 204 ? null : res.json();
}

function modeRef() {
  return `${state.pack.game.id}/${state.pack.id}`;
}

function modeUrl() {
  return `/api/games/${encodeURIComponent(state.pack.game.id)}/modes/${encodeURIComponent(state.pack.id)}`;
}

function markerUrl(marker) {
  return `${modeUrl()}/markers/${encodeURIComponent(marker.category)}/${encodeURIComponent(marker.id)}`;
}

function currentMap() {
  return state.pack.maps.find((m) => m.id === state.mapId) || null;
}

function storageKey() {
  return `cairn:${modeRef()}:view`;
}

function saveView() {
  try {
    localStorage.setItem(storageKey(), JSON.stringify({
      visible: [...state.visible], known: [...state.categories.keys()], variant: state.variant, hideFound: state.hideFound, mapId: state.mapId, view: state.view,
    }));
  } catch (_) { /* storage unavailable */ }
}

function loadView() {
  try {
    return JSON.parse(localStorage.getItem(storageKey()) || "null");
  } catch (_) {
    return null;
  }
}

function safeUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch (_) {
    return null;
  }
}

// ---------- map ----------

function setupMap() {
  const cfg = currentMap();
  if (map) {
    clearLocations();
    map.remove();
    map = null;
    baseLayer = null;
  }
  if (!cfg) return;
  map = L.map("map", {
    crs: L.CRS.Simple,
    minZoom: cfg.min_zoom,
    maxZoom: cfg.max_zoom,
    maxBounds: cfg.bounds,
    maxBoundsViscosity: 0.8,
    // A pinch stops at the zoom limits. Letting it overshoot and bounce back made phones ask for
    // tile zooms that don't exist, and the map went blank at the closest zoom.
    bounceAtZoomLimits: false,
    preferCanvas: true,
    attributionControl: true,
  }).setView(cfg.center, cfg.zoom);
  map.attributionControl.setPrefix(false);

  if (cfg.kind === "image") {
    // The image stays underneath any style: it shows while tiles load and where there are none.
    // Its own pane below the tile pane, so a style's tiles draw over it.
    map.createPane("image").style.zIndex = 150;
    L.imageOverlay(cfg.url, cfg.bounds, { attribution: cfg.attribution, pane: "image" }).addTo(map);
  }
  applyStyle();

  markerLayer = L.layerGroup().addTo(map);
  map.on("click", onMapClick);
  nearestControl().addTo(map);
  nearestVisited = new Set();
  map.on("dragstart", () => nearestVisited.clear());
  nearbyPanel = null;
  map.on("moveend", renderNearby);
  map.on("zoomend moveend", onMapMoved);
  if (nearbyOpen()) openNearby();
}

// ---------- Nearest unfound ----------

// Markers already jumped to since the map was last dragged: pressing again moves on to the next nearest.
let nearestVisited = new Set();

function canBeFound(marker) {
  const cat = state.categories.get(marker.category);
  return Boolean(cat && (cat.tracked || ownerOf(marker.category)));
}

function nearestUnfound() {
  const centre = map.getCenter();
  // Unfound collectables among the markers shown; with none of those shown (only landmarks,
  // such as trappers), the nearest landmark instead.
  const findable = state.pack.markers.some((m) => isShown(m) && canBeFound(m));
  let best = null;
  let bestDistance = Infinity;
  for (const marker of state.pack.markers) {
    if (!isShown(marker) || (findable && (!canBeFound(marker) || state.found.has(doneKey(marker))))) continue;
    if (nearestVisited.has(marker.key)) continue;
    const d = (marker.lat - centre.lat) ** 2 + (marker.lng - centre.lng) ** 2;
    if (d < bestDistance) { best = marker; bestDistance = d; }
  }
  return best;
}

function goToNearestUnfound() {
  if (!map) return;
  let marker = nearestUnfound();
  if (!marker && nearestVisited.size) {  // been round them all: start again from here
    nearestVisited.clear();
    marker = nearestUnfound();
  }
  if (!marker) {
    setHint("Nothing left to find among the markers shown.");
    const shown = hintEl;
    setTimeout(() => { if (hintEl === shown) setHint(null); }, 3000);
    return;
  }
  nearestVisited.add(marker.key);
  openMarker(marker);
}

function nearestControl() {
  const control = L.control({ position: "topleft" });
  control.onAdd = () => {
    const bar = L.DomUtil.create("div", "leaflet-bar nearest-control");
    const button = el("a", {
      href: "#", role: "button", title: "Nearest unfound marker to the middle of the map (press again for the next; with only landmarks shown, the nearest landmark)",
      "aria-label": "Nearest unfound marker",
      onclick: (e) => { e.preventDefault(); goToNearestUnfound(); },
    }, "⌖");
    const list = el("a", {
      href: "#", role: "button", title: "What's left near the middle of the map, of every kind",
      "aria-label": "What's left near here",
      onclick: (e) => { e.preventDefault(); if (nearbyPanel) closeNearby(); else openNearby(); },
    }, "☰");
    bar.append(button, list);
    L.DomEvent.disableClickPropagation(bar);
    return bar;
  };
  return control;
}

// ---------- What's left near here ----------

// The closest unfound markers to the middle of the map, in every tracked category (shown or
// not), so an area can be cleared before moving on. Follows the map as it moves.
const NEARBY_COUNT = 15;
let nearbyPanel = null;

function nearbyOpen() {
  try { return localStorage.getItem("cairn:nearby") === "1"; } catch (_) { return false; }
}

function openNearby() {
  if (!map || nearbyPanel) return;
  nearbyPanel = L.control({ position: "topright" });
  nearbyPanel.onAdd = () => {
    const box = L.DomUtil.create("div", "nearby-panel");
    L.DomEvent.disableClickPropagation(box);
    L.DomEvent.disableScrollPropagation(box);
    return box;
  };
  nearbyPanel.addTo(map);
  try { localStorage.setItem("cairn:nearby", "1"); } catch (_) { /* ignore */ }
  renderNearby();
}

function closeNearby() {
  if (nearbyPanel) nearbyPanel.remove();
  nearbyPanel = null;
  try { localStorage.removeItem("cairn:nearby"); } catch (_) { /* ignore */ }
}

// Map units to a distance people read, when the map says how many metres one unit is.
function nearbyDistance(units) {
  const scale = currentMap() && currentMap().metres_per_unit;
  if (!scale) return "";
  const m = units * scale;
  return m < 1000 ? `${Math.round(m / 10) * 10 || 10} m` : `${(m / 1000).toFixed(m < 10000 ? 1 : 0)} km`;
}

// Compass direction from the middle of the map (north is up; lat grows northwards).
function nearbyBearing(dLat, dLng) {
  const deg = (Math.atan2(dLng, dLat) * 180 / Math.PI + 360) % 360;
  return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(deg / 45) % 8];
}

function nearbyMarkers() {
  const centre = map.getCenter();
  const out = [];
  for (const marker of state.pack.markers) {
    if (marker.map !== state.mapId || !canBeFound(marker) || state.found.has(doneKey(marker))) continue;
    if (state.variant && marker.variant !== null && marker.variant !== state.variant) continue;
    const dLat = marker.lat - centre.lat, dLng = marker.lng - centre.lng;
    out.push({ marker, dLat, dLng, d: Math.hypot(dLat, dLng) });
  }
  out.sort((a, b) => a.d - b.d);
  return out.slice(0, NEARBY_COUNT);
}

function renderNearby() {
  if (!nearbyPanel || !map) return;
  const box = nearbyPanel.getContainer();
  const head = el("div", { class: "nearby-head" }, el("strong", {}, "Left near here"),
    el("button", { type: "button", class: "link", "aria-label": "Close", onclick: closeNearby }, "×"));
  const rows = nearbyMarkers();
  if (!rows.length) {
    box.replaceChildren(head, el("p", { class: "nearby-empty" }, "Nothing left to find on this map."));
    return;
  }
  box.replaceChildren(head, el("ol", {}, ...rows.map(({ marker, dLat, dLng, d }) => {
    const cat = state.categories.get(marker.category);
    const where = d < 1e-6 ? "here" : [nearbyDistance(d), nearbyBearing(dLat, dLng)].filter(Boolean).join(" ");
    // After the click is done: the list is redrawn, and Leaflet would take a click on a button no
    // longer in the panel for a click on the map, which closes the marker's popup.
    return el("li", {}, el("button", { type: "button", onclick: () => setTimeout(() => goToNearby(marker)) },
      el("span", { class: "dot", style: `background:${cat.colour}` }),
      el("span", { class: "nearby-name" }, marker.name,
        el("span", { class: "nearby-cat" }, cat.name + (state.visible.has(cat.id) ? "" : " (hidden)"))),
      el("span", { class: "nearby-where" }, where)));
  })));
}

function goToNearby(marker) {
  if (!state.visible.has(marker.category)) {  // show its category, as picking it from the list asks
    state.visible.add(marker.category);
    saveView();
    renderSidebar();
    renderMarkers();
  }
  openMarker(marker);
}

// ---------- game picker ----------

// The sidebar shows the current game's logo (a button that opens a list of every game, with
// this profile's progress) and, for a game with several modes, a tab per mode. This browser
// remembers the last mode used in each game and the last game, to come back to.
const LAST_REF_KEY = "cairn:last";
const lastModeKey = (gameId) => `cairn:last-mode:${gameId}`;

function remembered(key) {
  try { return localStorage.getItem(key); } catch (_) { return null; }
}

function remember(key, value) {
  try { localStorage.setItem(key, value); } catch (_) { /* storage unavailable */ }
}

function currentGame() {
  return (state.games || []).find((g) => g.id === state.pack.game.id);
}

function modeTitle() {
  const game = currentGame();
  return game && game.modes.length > 1 ? `${state.pack.game.name} – ${state.pack.name}` : state.pack.game.name;
}

function renderModeTabs() {
  const game = currentGame();
  const tabs = $("#mode-tabs");
  tabs.hidden = !game || game.modes.length < 2;
  if (tabs.hidden) { tabs.replaceChildren(); return; }
  tabs.replaceChildren(...game.modes.map((m) => el("button", {
    type: "button",
    "aria-pressed": String(m.id === state.pack.id),
    onclick: () => { if (m.id !== state.pack.id) loadPack(`${game.id}/${m.id}`); },
  }, m.name)));
}

function setupGamePicker(refs) {
  const button = $("#game-switch");
  const menu = $("#game-menu");
  const close = (focus = false) => {
    menu.hidden = true;
    button.setAttribute("aria-expanded", "false");
    if (focus) button.focus();
  };
  const open = async () => {
    renderGameMenu(null);
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    const first = menu.querySelector('[aria-current="true"]') || menu.querySelector("button");
    if (first) first.focus();
    try { if (!menu.hidden) renderGameMenu(await api("GET", "/api/overview"), true); } catch (_) { /* rows without progress */ }
  };
  button.addEventListener("click", () => (menu.hidden ? open() : close()));
  // Click elsewhere or Escape closes it; arrow keys move between games.
  document.addEventListener("click", (e) => { if (!menu.hidden && !e.target.closest(".game-switch-wrap")) close(); });
  menu.addEventListener("keydown", (e) => {
    const rows = [...menu.querySelectorAll("button")];
    const i = rows.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); close(true); }
    else if (e.key === "ArrowDown") { e.preventDefault(); rows[(i + 1) % rows.length].focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); rows[(i - 1 + rows.length) % rows.length].focus(); }
  });
  menu.pick = (game) => {
    close(true);
    const mode = remembered(lastModeKey(game.id));
    const ref = refs.includes(`${game.id}/${mode}`) ? `${game.id}/${mode}` : `${game.id}/${game.modes[0].id}`;
    if (ref !== modeRef()) loadPack(ref);
  };
}

// A row per game: its Steam header art, small (else its initials), its name and this profile's
// progress over all its modes.
function renderGameMenu(overview, keepFocus = false) {
  const menu = $("#game-menu");
  const focused = keepFocus && menu.contains(document.activeElement) ? document.activeElement.dataset.game : null;
  const current = state.pack && state.pack.game.id;
  const initials = (name) => el("span", { class: "game-thumb game-initials" },
    name.split(/\s+/).filter((w) => /^[A-Z0-9]/.test(w)).map((w) => w[0]).join("").slice(0, 3));
  menu.replaceChildren(...state.games.map((g) => {
    const thumb = g.steam_app_id ? el("img", {
      class: "game-thumb", alt: "", loading: "lazy", referrerpolicy: "no-referrer",
      src: `${STEAM_ART}/${encodeURIComponent(g.steam_app_id)}/header.jpg`,
      onerror: (e) => e.currentTarget.replaceWith(initials(g.name)),
    }) : initials(g.name);
    let done = 0, total = 0;
    for (const m of g.modes) {
      const p = overview && overview[`${g.id}/${m.id}`];
      if (p) { done += p.done; total += p.total; }
    }
    const pct = total ? Math.round((1000 * done) / total) / 10 : 0;
    return el("button", {
      type: "button", class: "game-row", "data-game": g.id, "aria-current": String(g.id === current),
      onclick: () => menu.pick(g),
    }, thumb,
      el("span", { class: "game-row-name" }, g.name),
      el("span", { class: "count" }, overview ? `${pct}%` : ""),
      el("div", { class: "bar" }, el("div", { style: `width:${pct}%` })));
  }));
  if (focused) { const row = menu.querySelector(`[data-game="${CSS.escape(focused)}"]`); if (row) row.focus(); }
}

// ---------- each game's look ----------

const THEME_VARS = ["bg", "panel", "panel_2", "border", "text", "muted", "accent", "on_accent"];
const STEAM_ART = "https://cdn.cloudflare.steamstatic.com/steam/apps";

// The game's colours (game.yaml theme:) and, for a game on Steam, its logo and banner,
// which the browser loads from Steam's CDN. A game without a theme keeps Cairn's colours.
function applyGameLook(game) {
  const root = document.documentElement.style;
  const theme = game.theme || {};
  for (const key of THEME_VARS) {
    const name = `--${key.replace("_", "-")}`;
    if (theme[key]) root.setProperty(name, theme[key]); else root.removeProperty(name);
  }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = theme.bg || "#16181c";

  const app = game.platforms && game.platforms.steam && game.platforms.steam.app_id;
  const logo = $("#game-logo");
  const name = $("#game-name");
  name.textContent = game.name;
  name.hidden = false;
  logo.hidden = true;
  if (app) {
    logo.onload = () => { logo.hidden = false; name.hidden = true; };
    logo.onerror = () => { logo.hidden = true; name.hidden = false; };
    logo.alt = game.name;
    logo.src = `${STEAM_ART}/${encodeURIComponent(app)}/logo.png`;
  } else {
    logo.removeAttribute("src");
  }
  if (app) root.setProperty("--hero", `url("${STEAM_ART}/${encodeURIComponent(app)}/library_hero.jpg")`);
  else root.removeProperty("--hero");
}

// ---------- map styles ----------

// A map can offer other looks (packs, or the server's own map-styles.yaml). On an image map a
// style is a tile pyramid over the image's pixels, drawn on top of the image.
// The choice is per game and map, so it holds across a game's modes.
function styleKey(cfg) {
  return `cairn:style:${state.pack.game.id}:${cfg.id}`;
}

function currentStyle(cfg) {
  const styles = cfg.styles || [];
  let id = null;
  try { id = localStorage.getItem(styleKey(cfg)); } catch (_) { /* storage unavailable */ }
  if (!id) return styles.find((s) => s.default) || null;
  return styles.find((s) => s.id === id) || null;
}

function applyStyle() {
  const cfg = currentMap();
  if (!map || !cfg) return;
  const style = currentStyle(cfg);
  if (baseLayer) map.removeLayer(baseLayer);
  baseLayer = null;
  if (cfg.kind === "image") {
    if (!style) return;
    baseLayer = L.tileLayer(style.url, {
      noWrap: true,
      keepBuffer: 4,
      bounds: cfg.bounds,
      minZoom: 0,  // zoomed further out, the image alone is as sharp
      minNativeZoom: 0,
      maxNativeZoom: style.max_zoom ?? cfg.max_zoom,
      attribution: style.attribution,
    });
    baseLayer.addTo(map);
    return;
  }
  baseLayer = L.tileLayer(style ? style.url : cfg.url, {
    noWrap: true,
    keepBuffer: 4,  // keep more tiles around the view, so short pans don't reload
    bounds: cfg.tile_bounds || undefined,
    // Never ask for tiles past the map's closest zoom: past it, scale those up.
    maxNativeZoom: (style && style.max_zoom) ?? cfg.max_zoom,
    attribution: style ? style.attribution : cfg.attribution,
  });
  baseLayer.addTo(map);
  baseLayer.bringToBack();
  $("#map").style.background = style && style.background ? style.background : "";
}

function renderStylePicker() {
  const cfg = currentMap();
  const styles = cfg ? cfg.styles || [] : [];
  $("#style-wrap").hidden = !styles.length || state.view !== "map";
  if (!styles.length) return;
  const sel = $("#style-select");
  // On an image map the first choice is the image alone.
  sel.replaceChildren(el("option", { value: "default" }, cfg.kind === "image" ? "Image" : "Default"), ...styles.map((s) => el("option", { value: s.id }, s.name)));
  const style = currentStyle(cfg);
  sel.value = style ? style.id : "default";
}

// A checklist can own a marker category: its pins are the checklist's items, so a pin is
// found when its item is done, and marking the pin found ticks the item. A pin is the entry of
// its id, or the one its item names (several pins can be one entry: a book's copies).
function ownerOf(categoryId) {
  return state.pack.checklists.find((l) => l.markers === categoryId) || null;
}

function doneKey(marker) {
  const owner = ownerOf(marker.category);
  return owner ? `check:${owner.id}/${marker.item || marker.id}` : marker.key;
}

function markerStyle(marker) {
  const cat = state.categories.get(marker.category);
  const found = state.found.has(doneKey(marker));
  return {
    radius: cat.tracked ? 6 : 5,
    color: found ? "#000" : "#111",
    weight: 1,
    fillColor: cat.colour,
    fillOpacity: found ? 0.25 : 0.95,
    opacity: found ? 0.4 : 1,
  };
}

// Zoomed in, markers are map pins with their category's icon, the point on the spot; further
// out they are dots, where pins would pile up. Pins are page elements, so only those near the
// view are made (syncMarkers); dots are drawn on one canvas, all of them.
const PIN_W = 26, PIN_H = 34, LANDMARK_PIN_W = 22, LANDMARK_PIN_H = 29;

function pinZoom() { return map.getMaxZoom() - 2; }

function pinIcon(marker) {
  const cat = state.categories.get(marker.category);
  const found = state.found.has(doneKey(marker));
  const [w, h] = cat.tracked ? [PIN_W, PIN_H] : [LANDMARK_PIN_W, LANDMARK_PIN_H];
  const art = (cat.icon && ICONS[cat.icon]) || ICON_DOT;
  const html = `<svg class="pin${found ? " found" : ""}" viewBox="0 0 32 42" aria-hidden="true">`
    + `<path d="M16 41C16 41 3 26 3 16a13 13 0 0 1 26 0c0 10-13 25-13 25z" fill="${cat.colour}" stroke="#111" stroke-width="1.5"/>`
    + `<g transform="translate(7 7) scale(.75)" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">${art}</g></svg>`;
  return L.divIcon({ className: "pin-icon", html, iconSize: [w, h], iconAnchor: [w / 2, h], popupAnchor: [0, -h + 2], tooltipAnchor: [0, -h] });
}

function makeLayer(marker) {
  const at = [marker.lat, marker.lng];
  const layer = state.pinned
    ? L.marker(at, { icon: pinIcon(marker), riseOnHover: true, keyboard: false })
    : L.circleMarker(at, markerStyle(marker));
  layer.bindTooltip(marker.name, state.pinned ? { direction: "top" } : { direction: "top", offset: [0, -6] });
  layer.bindPopup(() => popupFor(marker), { maxWidth: 320 });
  layer.addTo(markerLayer);
  state.layers.set(marker.key, layer);
  return layer;
}

// The marker's layer, made if it is shown but not near the view yet.
function layerFor(marker) {
  return state.layers.get(marker.key) || (isShown(marker) ? makeLayer(marker) : null);
}

// Pins: add those near the view, drop those far from it (never one with its popup open).
function syncMarkers() {
  const near = state.pinned ? map.getBounds().pad(0.5) : null;
  const want = new Set();
  for (const marker of state.pack.markers) {
    if (!isShown(marker) || (near && !near.contains([marker.lat, marker.lng]))) continue;
    want.add(marker.key);
    if (!state.layers.has(marker.key)) makeLayer(marker);
  }
  for (const [key, layer] of state.layers) {
    if (!want.has(key) && !layer.isPopupOpen()) {
      markerLayer.removeLayer(layer);
      state.layers.delete(key);
    }
  }
}

function onMapMoved() {
  if (!map) return;
  if ((map.getZoom() >= pinZoom()) !== state.pinned) renderMarkers();  // crossed between dots and pins
  else if (state.pinned) syncMarkers();
}

// Go to a marker and open it.
function openMarker(marker) {
  map.closePopup();
  map.setView([marker.lat, marker.lng], Math.max(map.getZoom(), map.getMaxZoom() - 2));
  const layer = layerFor(marker);
  if (layer) layer.openPopup();
}

function isShown(marker) {
  if (marker.map !== state.mapId) return false;
  if (!state.visible.has(marker.category)) return false;
  if (state.variant && marker.variant !== null && marker.variant !== state.variant) return false;
  if (state.hideFound && state.found.has(doneKey(marker))) return false;
  return true;
}

function renderMarkers() {
  if (!map) return;
  // A popup open now (say, one just opened before the zoom crossed into pins) stays open.
  const open = [...state.layers].find(([, layer]) => layer.isPopupOpen());
  markerLayer.clearLayers();
  state.layers.clear();
  state.pinned = map.getZoom() >= pinZoom();
  syncMarkers();
  if (open) {
    const marker = state.pack.markers.find((m) => m.key === open[0]);
    const layer = marker && layerFor(marker);
    if (layer) layer.openPopup();
  }
  renderNearby();
}

function refreshMarker(marker) {
  const layer = state.layers.get(marker.key);
  if (!isShown(marker)) {
    if (layer) {
      markerLayer.removeLayer(layer);
      state.layers.delete(marker.key);
    }
    return;
  }
  if (layer && state.pinned) layer.setIcon(pinIcon(marker));
  else if (layer) layer.setStyle(markerStyle(marker));
  else renderMarkers();
}

function popupFor(marker) {
  const cat = state.categories.get(marker.category);
  const found = state.found.has(doneKey(marker));
  const variantLabel = state.pack.variant ? state.pack.variant.label : "Variant";
  const links = marker.links.map(safeUrl).filter(Boolean);

  const actions = el("div", { class: "actions" });
  if (cat.tracked || ownerOf(cat.id)) {
    actions.append(el("button", {
      type: "button",
      class: found ? "" : "primary",
      onclick: () => toggleFound(marker),
    }, found ? "Mark not found" : "Mark found"));
  }
  if (state.editMode) {
    actions.append(
      el("button", { type: "button", onclick: (e) => showEditForm(marker, e.target.closest(".popup")) }, "Edit"),
      el("button", { type: "button", onclick: () => startMove(marker) }, "Move"),
      el("button", { type: "button", class: "danger", onclick: () => deleteMarker(marker) }, "Delete"),
    );
  }

  return el("div", { class: "popup" },
    el("h3", {}, marker.name),
    el("div", { class: "meta" },
      cat.name,
      marker.variant !== null ? ` · ${variantLabel} ${marker.variant}` : "",
      found ? " · Found" : ""),
    marker.notes ? el("p", {}, marker.notes) : null,
    cat.description ? el("p", { class: "meta" }, cat.description) : null,
    links.length ? el("p", {}, links.map((u, i) =>
      el("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, links.length > 1 ? `Link ${i + 1} ` : "Video / link"))) : null,
    noteBox(doneKey(marker)),
    actions,
  );
}

// ---------- progress ----------

async function toggleFound(marker) {
  const key = doneKey(marker);
  const nowFound = !state.found.has(key);
  try {
    const r = await api("PUT", `${modeUrl()}/progress`, { item: key, done: nowFound });
    state.summary = r;
    if (r.reveal) state.reveal = r.reveal;
  } catch (err) {
    alert(`Could not save: ${err.message}`);
    return;
  }
  if (nowFound) state.found.add(key);
  else state.found.delete(key);
  applyNeeds();
  map.closePopup();
  refreshMarker(marker);
  renderProgress();
  renderNearby();
}

function renderProgress() {
  const s = state.summary;
  $("#overall-text").textContent = `${s.done} / ${s.total} done`;
  $("#overall-pct").textContent = `${s.percent}%`;
  $("#overall-bar").style.width = `${s.percent}%`;
  for (const [id, c] of Object.entries(s.categories)) {
    const row = document.querySelector(`.cat[data-id="${CSS.escape(id)}"]`);
    if (!row) continue;
    row.querySelector(".count").textContent = `${c.done} / ${c.total}`;
    row.querySelector(".bar > div").style.width = c.total ? `${(100 * c.done) / c.total}%` : "0";
    row.title = c.placed < c.total ? `${c.placed} of ${c.total} placed on the map` : "";
  }
  for (const [id, c] of Object.entries(s.checklists || {})) {
    const row = document.querySelector(`.cat[data-list="${CSS.escape(id)}"]`);
    if (!row) continue;
    row.querySelector(".count").textContent = `${c.done} / ${c.total}`;
    row.querySelector(".bar > div").style.width = c.total ? `${(100 * c.done) / c.total}%` : "0";
  }
}

// ---------- sidebar ----------

// Sidebar groups (Landmarks, Collectibles, …) fold away; which are folded is kept per mode.
function collapsedKey() {
  return `cairn:${modeRef()}:collapsed`;
}

function collapsedGroups() {
  try { return new Set(JSON.parse(localStorage.getItem(collapsedKey()) || "[]")); } catch (_) { return new Set(); }
}

// Appends a group's heading to the sidebar and returns the element its rows go in.
function sidebarGroup(nav, key, label = key) {
  const folded = collapsedGroups().has(key);
  const body = el("div", { class: "group-body", hidden: folded });
  const heading = el("h2", {},
    el("button", {
      type: "button", class: "group-toggle", "aria-expanded": String(!folded),
      onclick: (e) => {
        const set = collapsedGroups();
        const nowFolded = !body.hidden;
        body.hidden = nowFolded;
        e.currentTarget.setAttribute("aria-expanded", String(!nowFolded));
        if (nowFolded) set.add(key); else set.delete(key);
        try { localStorage.setItem(collapsedKey(), JSON.stringify([...set])); } catch (_) { /* storage unavailable */ }
      },
    }, el("span", { class: "chevron", "aria-hidden": "true" }, "▾"), label));
  nav.append(heading, body);
  return body;
}

function renderSidebar() {
  const nav = $("#categories");
  nav.replaceChildren();
  // One heading per group name, whether its rows are pin categories or checklists without pins
  // (Skyrim's Ingredients holds both); categories first, in pack order.
  const lists = state.pack.checklists;
  const plain = lists.filter((list) => !(list.markers && state.categories.has(list.markers)));
  const groups = new Map();
  for (const [group, row] of [...state.pack.categories.map((c) => [c.group, { cat: c }]),
                              ...plain.map((l) => [l.group, { list: l }])]) {
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(row);
  }
  for (const [group, rows] of groups) {
    const body = sidebarGroup(nav, group);
    for (const { cat, list } of rows) {
      if (list) {  // a checklist without pins: opens the list
        body.append(el("div", {
          class: "cat list",
          "data-list": list.id,
          role: "button",
          tabindex: "0",
          onclick: () => openChecklist(list.id),
          onkeydown: (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); openChecklist(list.id); } },
        },
          el("span", { class: "dot list-dot" }),
          el("span", {}, ""),
          el("span", {}, list.name),
          el("span", { class: "count" }, ""),
          el("div", { class: "bar" }, el("div")),
        ));
        continue;
      }
      const owner = ownerOf(cat.id);
      if (owner) {  // one row: the checklist's count, the category's pins
        body.append(el("div", {
          class: `cat${state.visible.has(cat.id) ? "" : " off"}`,
          "data-id": cat.id,
          "data-list": owner.id,
          role: "checkbox",
          tabindex: "0",
          "aria-checked": String(state.visible.has(cat.id)),
          title: "Show or hide the pins; the Checklist tab lists every step",
          onclick: () => toggleCategory(cat.id),
          onkeydown: (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggleCategory(cat.id); } },
        },
          el("span", { class: "dot", style: `background:${cat.colour}` }),
          el("span", {}, ""),
          el("span", {}, owner.name),
          el("span", { class: "count" }, ""),
          el("div", { class: "bar" }, el("div")),
        ));
        continue;
      }
      const row = el("div", {
        class: `cat${state.visible.has(cat.id) ? "" : " off"}`,
        "data-id": cat.id,
        role: "checkbox",
        tabindex: "0",
        "aria-checked": String(state.visible.has(cat.id)),
        onclick: () => toggleCategory(cat.id),
        onkeydown: (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggleCategory(cat.id); } },
      },
        el("span", { class: "dot", style: `background:${cat.colour}` }),
        el("span", {}, ""),
        el("span", {}, cat.name),
        el("span", { class: "count" }, cat.tracked ? "" : String(state.pack.markers.filter((m) => m.category === cat.id).length)),
        cat.tracked ? el("div", { class: "bar" }, el("div")) : null,
      );
      body.append(row);
    }
  }

  const maps = state.pack.maps;
  // History is always there; the map and checklist tabs only when the mode has them.
  const tabs = { map: maps.length > 0, checklist: lists.length > 0, history: true };
  $("#view-tabs").hidden = false;
  for (const b of document.querySelectorAll("#view-tabs button")) {
    b.hidden = !tabs[b.dataset.view];
    b.setAttribute("aria-pressed", String(b.dataset.view === state.view));
  }
  $("#map-controls").hidden = maps.length === 0 || state.view !== "map";
  $("#map-wrap").hidden = maps.length < 2 || state.view !== "map";
  renderStylePicker();
  $("#map-select").replaceChildren(...maps.map((m) => el("option", { value: m.id }, m.name)));
  if (state.mapId) $("#map-select").value = state.mapId;

  const variant = state.pack.variant;
  $("#variant-wrap").hidden = !variant || state.view !== "map";
  if (variant) {
    $("#variant-label").textContent = variant.label;
    const sel = $("#variant-select");
    sel.replaceChildren(el("option", { value: "" }, "All"), ...variant.values.map((v) => el("option", { value: v }, v)));
    sel.value = state.variant;
  }
  $("#hide-found").checked = state.hideFound;

  const spoilers = state.pack.spoilers;
  $("#spoiler-wrap").hidden = !spoilers || !lists.length;
  if (spoilers) {
    $("#spoiler-label").textContent = `Revealed up to (${spoilers.label.toLowerCase()})`;
    const sel = $("#spoiler-select");
    sel.replaceChildren(...spoilers.levels.map((lv) => el("option", { value: lv.id }, lv.name)));
    sel.value = state.reveal;
  }

  const sources = state.pack.sources || [];
  $("#sources").replaceChildren(...(sources.length ? ["Data: "] : []), ...sources.flatMap((s, i) => {
    const url = safeUrl(s.url);
    const name = `${s.name}${s.licence ? ` (${s.licence})` : ""}`;
    return [i ? "; " : "", url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, name) : name];
  }));
}

function toggleCategory(id) {
  if (state.visible.has(id)) state.visible.delete(id);
  else state.visible.add(id);
  const row = document.querySelector(`.cat[data-id="${CSS.escape(id)}"]`);
  row.classList.toggle("off", !state.visible.has(id));
  row.setAttribute("aria-checked", String(state.visible.has(id)));
  saveView();
  renderMarkers();
}

// ---------- editing ----------

function setHint(text) {
  if (hintEl) hintEl.remove();
  hintEl = null;
  if (text) {
    hintEl = el("div", { class: "map-hint" }, text);
    $("#map").append(hintEl);
  }
}

function onMapClick(e) {
  if (!state.editMode) return;
  if (state.moving) {
    finishMove(e.latlng);
    return;
  }
  const marker = { lat: e.latlng.lat, lng: e.latlng.lng };
  L.popup({ maxWidth: 320 })
    .setLatLng(e.latlng)
    .setContent(markerForm(marker, true))
    .openOn(map);
}

function markerForm(marker, isNew, container) {
  const cats = state.pack.categories;
  const variant = state.pack.variant;
  const lastCat = (() => { try { return localStorage.getItem(`cairn:${modeRef()}:lastcat`); } catch (_) { return null; } })();
  const error = el("div", { class: "error" });

  const form = el("form", {},
    isNew ? el("label", {}, "Category",
      el("select", { name: "category" }, cats.map((c) => el("option", { value: c.id, selected: c.id === lastCat }, `${c.group} – ${c.name}`)))) : null,
    el("label", {}, "Name", el("input", { name: "name", required: true, maxlength: "200", value: marker.name || "" })),
    el("label", {}, "Notes", el("textarea", { name: "notes", rows: "3", maxlength: "4000" }, marker.notes || "")),
    el("label", {}, "Links (one per line)", el("textarea", { name: "links", rows: "2" }, (marker.links || []).join("\n"))),
    variant ? el("label", {}, variant.label,
      el("select", { name: "variant" },
        el("option", { value: "" }, "None"),
        variant.values.map((v) => el("option", { value: v, selected: v === (marker.variant ?? state.variant) }, v)))) : null,
    el("div", { class: "meta" }, `Position ${marker.lat.toFixed(4)}, ${marker.lng.toFixed(4)}`),
    error,
    el("div", { class: "actions" },
      el("button", { type: "submit", class: "primary" }, isNew ? "Add marker" : "Save"),
      el("button", { type: "button", onclick: () => map.closePopup() }, "Cancel")),
  );

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    const body = {
      name: fd.get("name").trim(),
      notes: fd.get("notes").trim(),
      links: fd.get("links").split("\n").map((s) => s.trim()).filter(Boolean),
      variant: variant ? (fd.get("variant") || null) : null,
    };
    try {
      if (isNew) {
        body.category = fd.get("category");
        body.map = state.mapId;
        body.lat = marker.lat;
        body.lng = marker.lng;
        try { localStorage.setItem(`cairn:${modeRef()}:lastcat`, body.category); } catch (_) { /* ignore */ }
        const created = await api("POST", `${modeUrl()}/markers`, body);
        state.pack.markers.push(created);
        state.visible.add(created.category);
      } else {
        const updated = await api("PATCH", markerUrl(marker), body);
        Object.assign(marker, updated);
      }
    } catch (err) {
      error.textContent = err.message;
      return;
    }
    map.closePopup();
    await reloadProgress();
    renderSidebar();
    renderProgress();
    renderMarkers();
  });

  if (container) {
    container.replaceChildren(form);
    return container;
  }
  return el("div", { class: "popup" }, form);
}

function showEditForm(marker, container) {
  markerForm(marker, false, container);
}

function startMove(marker) {
  state.moving = marker;
  map.closePopup();
  setHint(`Click the new position for "${marker.name}" (Esc to cancel)`);
}

async function finishMove(latlng) {
  const marker = state.moving;
  state.moving = null;
  setHint(null);
  try {
    const updated = await api("PATCH", markerUrl(marker), { lat: latlng.lat, lng: latlng.lng });
    Object.assign(marker, updated);
  } catch (err) {
    alert(`Could not move: ${err.message}`);
    return;
  }
  renderMarkers();
}

async function deleteMarker(marker) {
  if (!confirm(`Delete "${marker.name}" from the pack?`)) return;
  try {
    await api("DELETE", markerUrl(marker));
  } catch (err) {
    alert(`Could not delete: ${err.message}`);
    return;
  }
  state.pack.markers = state.pack.markers.filter((m) => m.key !== marker.key);
  map.closePopup();
  await reloadProgress();
  renderSidebar();
  renderProgress();
  renderMarkers();
}

// ---------- checklists ----------

function levelIndex(id) {
  if (!id || !state.pack.spoilers) return -1;
  return state.pack.spoilers.levels.findIndex((lv) => lv.id === id);
}

function levelName(id) {
  const lv = state.pack.spoilers && state.pack.spoilers.levels.find((l) => l.id === id);
  return lv ? lv.name : id;
}

// An item or section is hidden when its spoiler level is past the reveal level.
function isHidden(spoiler) {
  return spoiler !== null && levelIndex(spoiler) > levelIndex(state.reveal);
}

function setView(view) {
  state.view = view;
  saveView();
  applyView();
  renderSidebar();
  renderProgress();
}

function applyView() {
  const hasMaps = state.pack.maps.length > 0;
  const hasLists = state.pack.checklists.length > 0;
  if (state.view === "checklist" && !hasLists) state.view = "map";
  if (state.view === "map" && !hasMaps && hasLists) state.view = "checklist";
  const showList = state.view === "checklist";
  const showHistory = state.view === "history";
  $("#checklist").hidden = !showList;
  $("#history").hidden = !showHistory;
  $("#map").hidden = showList || showHistory || !hasMaps;
  $("#no-map").hidden = showList || showHistory || hasMaps;
  if (!showList && !showHistory && map) map.invalidateSize();
  if (showList) renderChecklists();
  if (showHistory) renderHistory();
}

// The sidebar toggle: on a narrow screen it slides the sidebar over the map; on a wide one it
// collapses the sidebar so the map or checklist gets the whole window, and that is remembered.
function setupSidebarToggle() {
  const button = $("#sidebar-toggle");
  const narrow = window.matchMedia("(max-width: 700px)");
  const key = "cairn:sidebar-collapsed";
  const update = () => {
    const open = narrow.matches
      ? document.body.classList.contains("sidebar-open")
      : !document.body.classList.contains("sidebar-collapsed");
    button.setAttribute("aria-expanded", String(open));
    button.title = open ? "Hide the sidebar" : "Show the sidebar";
    $("#sidebar-hide").setAttribute("aria-expanded", String(open));
    if (map) setTimeout(() => map.invalidateSize(), 0);
  };
  try { document.body.classList.toggle("sidebar-collapsed", localStorage.getItem(key) === "1"); } catch (_) { /* ignore */ }
  const toggle = () => {
    if (narrow.matches) {
      document.body.classList.toggle("sidebar-open");
    } else {
      const collapsed = document.body.classList.toggle("sidebar-collapsed");
      try { localStorage.setItem(key, collapsed ? "1" : "0"); } catch (_) { /* ignore */ }
    }
    update();
  };
  button.addEventListener("click", toggle);
  $("#sidebar-hide").addEventListener("click", () => { toggle(); button.focus(); });
  narrow.addEventListener("change", update);
  update();
}

function openChecklist(id, itemKey = null) {
  if (state.view !== "checklist") setView("checklist");
  let target = document.getElementById(`list-${id}`);
  const row = itemKey && target && target.querySelector(`[data-item="${CSS.escape(itemKey)}"]`);
  if (row) {
    const section = row.closest("details");
    if (section) section.open = true;
    row.classList.remove("flash");
    void row.offsetWidth;  // restart the highlight
    row.classList.add("flash");
    target = row;
  }
  if (target) target.scrollIntoView({ block: row ? "center" : "start" });
  document.body.classList.remove("sidebar-open");
}

// ---------- where to find an entry ----------

let locationLayer = null;
let locationBanner = null;

function clearLocations() {
  if (locationLayer && map) map.removeLayer(locationLayer);
  locationLayer = null;
  if (locationBanner) locationBanner.remove();
  locationBanner = null;
}

// Draws the spots a checklist entry can be found (its checklist's locations file) on the map.
async function showLocations(list, item) {
  let data;
  try {
    data = await api("GET", `${modeUrl()}/locations/${encodeURIComponent(list.id)}/${encodeURIComponent(item.id)}`);
  } catch (err) {
    alert(`Couldn't load where to find ${item.name}: ${err.message}`);
    return;
  }
  if (state.view !== "map") setView("map");
  if (data.map && data.map !== state.mapId) {
    $("#map-select").value = data.map;
    $("#map-select").dispatchEvent(new Event("change"));
  }
  document.body.classList.remove("sidebar-open");
  clearLocations();
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#c8a45a";
  locationLayer = L.layerGroup(data.points.map((p) => L.circleMarker(p, {
    // White with an accent ring, so they don't pass for the map's own collectable markers.
    radius: 4, weight: 2, color: accent, opacity: 0.9, fillColor: "#fff", fillOpacity: 0.85, interactive: false,
  }))).addTo(map);
  if (data.points.length) map.fitBounds(L.latLngBounds(data.points), { padding: [40, 40], maxZoom: map.getMaxZoom() - 2 });
  locationBanner = el("div", { class: "map-hint where-banner" },
    el("span", {}, `${item.name}: ${data.points.length} ${data.points.length === 1 ? "spot" : "spots"} where it can turn up`),
    el("button", { type: "button", onclick: clearLocations }, "Clear"));
  $("#map").append(locationBanner);
}

// ---------- the player's own notes ----------

// Shows a note under an entry or in a marker popup, with a link to add or edit it.
function noteBox(key) {
  const box = el("div", { class: "my-note" });
  const show = () => {
    const text = state.notes[key];
    box.replaceChildren(
      text ? el("p", { class: "note-text" }, text) : "",
      el("button", { type: "button", class: "link note-edit", onclick: edit }, text ? "Edit note" : "Add a note"));
  };
  const edit = () => {
    const area = el("textarea", { rows: 3, maxlength: 2000, "aria-label": "Your note", placeholder: "Came back at night, need a better bow…" });
    area.value = state.notes[key] || "";
    const status = el("span", { class: "hint" });
    const save = async () => {
      status.textContent = "Saving…";
      try {
        const r = await api("PUT", `${modeUrl()}/notes`, { item: key, text: area.value });
        if (r.text) state.notes[key] = r.text; else delete state.notes[key];
        show();
      } catch (err) {
        status.textContent = `Not saved: ${err.message}`;
      }
    };
    area.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) save();
      if (e.key === "Escape") { e.stopPropagation(); show(); }
    });
    box.replaceChildren(area, el("div", { class: "note-actions" },
      el("button", { type: "button", class: "primary", onclick: save }, "Save"),
      el("button", { type: "button", onclick: show }, "Cancel"), status));
    area.focus();
  };
  show();
  return box;
}

// ---------- install as an app ----------

function setupInstall() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => { /* not over HTTPS, or blocked: the page works anyway */ });
  }
  // Chrome and Edge offer their own prompt; keep it for the button. (Safari: Share > Add to Home Screen.)
  let prompt = null;
  const button = $("#install");
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); prompt = e; button.hidden = false; });
  window.addEventListener("appinstalled", () => { button.hidden = true; prompt = null; });
  button.addEventListener("click", async () => {
    if (!prompt) return;
    prompt.prompt();
    await prompt.userChoice;
    prompt = null;
    button.hidden = true;
  });
}

// ---------- search ----------

// Everything in the mode that can be looked up by name: checklist entries and markers.
function searchIndex() {
  const out = [];
  for (const l of state.pack.checklists) {
    for (const s of l.sections) {
      if (isHidden(s.spoiler)) continue;
      for (const i of s.items) {
        if (isHidden(i.spoiler) || (i.secret && !state.found.has(i.key))) continue;
        out.push({ name: i.name, where: `${l.name} · ${s.name}`, key: i.key, open: () => openChecklist(l.id, i.key) });
      }
    }
  }
  const maps = new Map(state.pack.maps.map((m) => [m.id, m.name]));
  for (const m of state.pack.markers) {
    if (ownerOf(m.category)) continue;  // its checklist entry is listed already
    const cat = state.categories.get(m.category);
    const where = (cat ? cat.name : m.category) + (maps.size > 1 ? ` · ${maps.get(m.map) || m.map}` : "");
    out.push({ name: m.name, where, key: m.key, open: () => showMarker(m) });
  }
  return out;
}

function fold(text) {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function setupSearch() {
  const input = $("#search");
  const list = $("#search-results");
  let results = [];
  const close = () => { list.hidden = true; list.replaceChildren(); input.setAttribute("aria-expanded", "false"); };
  const choose = (r) => { input.value = ""; close(); r.open(); };
  const run = () => {
    const words = fold(input.value).split(/\s+/).filter(Boolean);
    if (!words.length || !state.pack) { close(); return; }
    results = [];
    for (const r of searchIndex()) {
      const note = state.notes[r.key] || "";
      const name = fold(r.name);
      const hay = `${name} ${fold(r.where)} ${fold(note)}`;
      if (!words.every((w) => hay.includes(w))) continue;
      // Names that start with the query first, then names that contain it, then other matches.
      const rank = name.startsWith(words.join(" ")) ? 0 : words.every((w) => name.includes(w)) ? 1 : 2;
      results.push({ ...r, rank, note });
    }
    results.sort((a, b) => a.rank - b.rank || a.name.localeCompare(b.name));
    const shown = results.slice(0, 40);
    list.replaceChildren(...(shown.length ? shown.map((r, i) => el("li", { role: "option", id: `search-${i}` },
      el("button", { type: "button", onclick: () => choose(r) },
        el("span", { class: "result-name" }, r.name, state.found.has(r.key) ? el("span", { class: "result-done" }, " ✓") : ""),
        el("span", { class: "result-where" }, r.where),
        r.note && r.rank === 2 ? el("span", { class: "result-where" }, `Note: ${r.note}`) : ""))) : [el("li", { class: "hint" }, "Nothing found")]),
      ...(results.length > shown.length ? [el("li", { class: "hint" }, `${results.length - shown.length} more: keep typing to narrow it down`)] : []));
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };
  input.addEventListener("input", run);
  input.addEventListener("focus", run);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && results.length) { e.preventDefault(); choose(results[0]); }
    if (e.key === "Escape") { input.value = ""; close(); input.blur(); }
    if (e.key === "ArrowDown") { const first = list.querySelector("button"); if (first) { e.preventDefault(); first.focus(); } }
  });
  list.addEventListener("keydown", (e) => {
    const buttons = [...list.querySelectorAll("button")];
    const i = buttons.indexOf(document.activeElement);
    if (e.key === "ArrowDown" && i < buttons.length - 1) { e.preventDefault(); buttons[i + 1].focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); (i > 0 ? buttons[i - 1] : input).focus(); }
    if (e.key === "Escape") { input.focus(); close(); }
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) close(); });
  // "/" jumps to the search box, as on many sites, unless you're typing somewhere.
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) { e.preventDefault(); input.focus(); }
  });
}

async function setReveal(levelId) {
  try {
    const r = await api("PUT", `${modeUrl()}/settings`, { reveal: levelId });
    state.reveal = r.reveal;
  } catch (err) {
    alert(`Could not save: ${err.message}`);
    return;
  }
  $("#spoiler-select").value = state.reveal;
  renderChecklists();
}

async function toggleItem(item, done) {
  try {
    const r = await api("PUT", `${modeUrl()}/progress`, { item: item.key, done });
    state.summary = r;
    state.reveal = r.reveal;
  } catch (err) {
    alert(`Could not save: ${err.message}`);
    renderChecklists();
    return;
  }
  if (done) state.found.add(item.key);
  else state.found.delete(item.key);
  applyNeeds();
  delete state.sources[item.key];
  if (map) renderMarkers();  // pins of a category this checklist owns
  if (state.pack.spoilers) $("#spoiler-select").value = state.reveal;
  renderProgress();
  renderChecklists();
}

// Entries with needs ("any 50 animals") are done while enough of what they count is,
// or when ticked by hand; the server's summary says which, after every change.
function applyNeeds() {
  for (const [key, n] of Object.entries(state.summary.needs || {})) {
    if (n.ticked || n.have >= n.want) state.found.add(key);
    else state.found.delete(key);
  }
}

function renderChecklists() {
  const root = $("#checklist");
  const open = new Set([...root.querySelectorAll("details[open]")].map((d) => d.dataset.key));
  const firstRender = !root.childElementCount;
  const summary = state.summary.checklists || {};
  root.replaceChildren(...state.pack.checklists.map((list) => {
    const ls = summary[list.id] || { done: 0, total: 0, sections: {} };
    return el("section", { class: "list", id: `list-${list.id}` },
      el("h2", {}, list.name, el("span", { class: "count" }, `${ls.done} / ${ls.total}`)),
      list.sections.map((sec) => {
        const ss = ls.sections[sec.id] || { done: 0, total: 0 };
        const key = `${list.id}/${sec.id}`;
        if (isHidden(sec.spoiler)) {
          return el("div", { class: "section hidden-section" },
            el("span", {}, `${levelName(sec.spoiler)} · ${ss.total} ${ss.total === 1 ? "item" : "items"} hidden`),
            el("button", {
              type: "button",
              onclick: () => {
                if (confirm(`Reveal everything up to ${levelName(sec.spoiler)}? This may show story spoilers.`)) setReveal(sec.spoiler);
              },
            }, "Reveal"));
        }
        // Sections start open until finished; after that, keep what the user chose.
        const isOpen = firstRender ? ss.done < ss.total : open.has(key);
        return el("details", { class: "section", "data-key": key, open: isOpen },
          el("summary", {},
            el("span", { class: "section-name" }, sec.name),
            el("span", { class: "count" }, `${ss.done} / ${ss.total}`),
            el("div", { class: "bar" }, el("div", { style: `width:${ss.total ? (100 * ss.done) / ss.total : 0}%` }))),
          el("ul", {}, sec.items.map((item) => {
            if (isHidden(item.spoiler)) {
              return el("li", { class: "item hidden-item" }, `Hidden until ${levelName(item.spoiler)}`);
            }
            const done = state.found.has(item.key);
            const links = item.links.map(safeUrl).filter(Boolean);
            // Like a hidden achievement: keep name and notes back until done.
            const secret = item.secret && !done;
            const source = state.sources[item.key];
            const needs = (state.summary.needs || {})[item.key];
            const met = needs && needs.have >= needs.want;
            return el("li", { class: `item${done ? " done" : ""}${secret ? " secret" : ""}`, "data-item": item.key },
              el("label", { title: met ? `Done: ${needs.have} of the ${needs.want} needed` : null },
                el("input", { type: "checkbox", checked: done, disabled: met, onchange: (e) => toggleItem(item, e.target.checked) }),
                el("span", { class: "item-name" }, secret ? "Hidden achievement" : item.name),
                needs && needs.want > 1 ? el("span", { class: `badge needs${met ? " met" : ""}` }, `${Math.min(needs.have, needs.want)} / ${needs.want}`) : null,
                source ? el("span", { class: "badge", title: `Ticked by ${source} sync` }, source) : null),
              item.notes && !secret ? el("p", { class: "notes" }, item.notes) : null,
              links.length ? el("p", { class: "notes" }, links.map((u, i) =>
                el("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, `${new URL(u).hostname}${links.length > 1 ? ` (${i + 1})` : ""} `))) : null,
              secret || !(list.located || []).includes(item.id) || !state.pack.maps.length ? null
                : el("button", { type: "button", class: "link where-button", onclick: () => showLocations(list, item) },
                  "Show where to find it on the map"),
              secret ? null : noteBox(item.key));
          })));
      }));
  }));
}

// ---------- loading ----------

async function reloadProgress() {
  const p = await api("GET", `${modeUrl()}/progress`);
  state.found = new Set(p.done);
  state.summary = p.summary;
  state.reveal = p.reveal;
  state.sources = p.sources || {};
  state.notes = p.notes || {};
  state.steam = p.steam || { available: false, last_sync: null };
  state.save = p.save || { available: false, set_up: false, last_import: null };
}

// ---------- save file import ----------

function renderSave() {
  const panel = $("#save-panel");
  panel.hidden = !state.save.available;
  if (!state.save.available) return;
  const body = $("#save-body");
  const last = state.save.last_import;
  const status = el("p", { class: state.save.problem ? "hint error" : "hint", id: "save-status" },
    state.save.problem ? `Save import isn't set up yet: ${state.save.problem}`
      : last ? `Last import ${new Date(last.at).toLocaleString()}: ${last.found} done in the save, ${last.added} newly ticked.`
      : "Pick your save file to tick off what it shows as done. Nothing is ever unticked.");
  const file = el("input", { type: "file", hidden: true, "aria-label": "Save file", onchange: async (e) => {
    const chosen = e.target.files[0];
    e.target.value = "";
    if (chosen) await uploadSave(chosen);
  } });
  const browse = el("button", { type: "button", class: "primary", onclick: () => pickSave(file) }, "Upload save file…");
  const drive = state.config.onedrive && !state.save.problem ? el("div", { class: "onedrive", id: "onedrive-box" }) : "";
  body.replaceChildren(file, el("div", { class: "buttons" }, browse), status, (last && tickedList(last.ticked)) || "",
    state.save.problem ? "" : el("p", { class: "hint" }, "Or drop a save anywhere on the page."), drive);
  if (drive) renderOneDrive();
}

// Redraw everything an import can change.
async function refreshAfterImport() {
  await reloadProgress();
  if (state.pack.spoilers) $("#spoiler-select").value = state.reveal;
  renderSidebar();
  renderProgress();
  renderMarkers();
  if (state.view === "checklist") renderChecklists();
  if (state.view === "history") renderHistory();
  renderSave();
}

// ---------- OneDrive: fetch the save automatically (ADR 0005) ----------

// What the last OneDrive sign-in came back with (?onedrive=… after Microsoft returns), shown once.
let oneDriveNotice = null;
const ONEDRIVE_RESULTS = {
  connected: "Connected. Now pick the folder and file name.",
  declined: "The sign-in was cancelled, or permission wasn't given.",
  blocked: "Your organisation's sign-in rules (Conditional Access) blocked it. The server log (docker logs cairn) has Microsoft's error code.",
  tenant: "The Microsoft app only accepts its own organisation's accounts: set CAIRN_ONEDRIVE_TENANT to its Directory (tenant) ID and restart Cairn.",
  expired: "The sign-in took too long, or was finished in another browser. Connect again.",
  failed: "Connecting failed. The server log (docker logs cairn) has Microsoft's reason.",
};

async function renderOneDrive() {
  const box = $("#onedrive-box");
  if (!box) return;
  let status;
  try {
    status = await api("GET", "/api/onedrive");
  } catch (err) {
    box.replaceChildren(el("p", { class: "hint error" }, `OneDrive: ${err.message}`));
    return;
  }
  if (!status.enabled) { box.replaceChildren(); return; }
  const heading = el("h3", {}, "OneDrive");
  const accountError = status.account && status.account.error;
  const notice = oneDriveNotice;
  oneDriveNotice = null;
  const noticeLine = (text, error) => el("p", { class: error ? "hint error" : "hint", id: "onedrive-status" }, text);
  if (!status.connected) {
    const connect = el("button", { type: "button", onclick: () => {
      // To Microsoft's sign-in page and back; the server keeps what it needs to finish.
      location.href = `/auth/onedrive/login?back=${encodeURIComponent(modeRef())}`;
    } }, "Connect OneDrive");
    box.replaceChildren(heading,
      el("p", { class: "hint" }, "Connect the OneDrive your saves sync to, and Cairn fetches the save and imports it whenever it changes. Cairn only asks to read your files."),
      el("div", { class: "buttons" }, connect),
      notice ? noticeLine(ONEDRIVE_RESULTS[notice] || ONEDRIVE_RESULTS.failed, notice !== "connected")
        : noticeLine(accountError || "", Boolean(accountError)));
    return;
  }
  const link = state.save.onedrive;
  const folder = el("input", { type: "text", value: link ? link.folder : "", "aria-label": "OneDrive folder",
    placeholder: "Folder, e.g. Documents/Rockstar Games/…/Profiles/1234ABCD" });
  const name = el("input", { type: "text", value: link ? link.file : "", "aria-label": "Save file name",
    placeholder: "File, e.g. SRDR30015 (SRDR3* = newest)" });
  const line = el("p", { class: (link && link.error) || accountError ? "hint error" : "hint", id: "onedrive-status" },
    accountError ? accountError
      : notice === "connected" && !link ? ONEDRIVE_RESULTS.connected
      : !link ? "Pick the folder and file name to fetch."
      : link.error ? `Last check failed: ${link.error}`
      : link.checked_at ? `Checked ${new Date(link.checked_at).toLocaleString()}. Cairn checks every few minutes and imports the save when it changes.`
      : "Not checked yet: Cairn checks every few minutes, or check now.");
  const save = el("button", { type: "button", onclick: async () => {
    try {
      const r = await api("PUT", `${modeUrl()}/onedrive`, { folder: folder.value, file: name.value, tz: new Date().getTimezoneOffset() });
      state.save.onedrive = r.onedrive;
      renderOneDrive();
    } catch (err) {
      oneDriveProblem(err.message);
    }
  } }, link ? "Update" : "Save");
  const check = el("button", { type: "button", class: "primary", disabled: !link, onclick: async (e) => {
    e.target.disabled = true;
    line.className = "hint";
    line.textContent = "Fetching the save from OneDrive…";
    try {
      const r = await api("POST", `${modeUrl()}/sync/onedrive`);
      await refreshAfterImport();
      $("#save-status").textContent += r.added.length ? "" : " Nothing new.";
    } catch (err) {
      await reloadProgress();  // the failed check is recorded with its reason
      renderSave();
    }
  } }, "Check now");
  const disconnect = el("button", { type: "button", onclick: async () => {
    if (!confirm("Disconnect OneDrive? Cairn forgets the sign-in and the folders you picked.")) return;
    try {
      await api("DELETE", "/api/onedrive");
      state.save.onedrive = null;
      renderOneDrive();
    } catch (err) {
      oneDriveProblem(err.message);
    }
  } }, "Disconnect");
  box.replaceChildren(heading,
    el("p", { class: "hint" }, `Connected${status.account.name ? ` as ${status.account.name}` : ""}.`),
    el("div", { class: "steam-row" }, folder), el("div", { class: "steam-row" }, name, save),
    el("div", { class: "buttons" }, check, disconnect), line);
}

// Chrome and Edge's file picker reopens in the folder last used for the same id, so the
// game's save folder is one click away after the first upload; other browsers use the input.
async function pickSave(input) {
  if (!window.showOpenFilePicker) return input.click();
  let handle;
  try {
    [handle] = await window.showOpenFilePicker({ id: "cairn-save" });
  } catch (err) {
    if (err.name !== "AbortError") input.click();  // AbortError: the player cancelled
    return;
  }
  await uploadSave(await handle.getFile());
}

async function uploadSave(chosen) {
  const status = $("#save-status");
  status.textContent = "Reading the save…";
  try {
    const tz = new Date().getTimezoneOffset();
    const res = await fetch(`${modeUrl()}/sync/save?name=${encodeURIComponent(chosen.name)}&tz=${tz}`, {
      method: "POST", headers: { "Content-Type": "application/octet-stream", "X-Save-Name": chosen.name }, body: chosen,
    });
    if (res.status === 401) { showSignIn(); throw new Error("Please sign in."); }
    const r = await res.json();
    if (!res.ok) throw new Error(typeof r.detail === "string" ? r.detail : res.statusText);
    await refreshAfterImport();
    $("#save-status").textContent += r.added.length ? "" : " Nothing new.";
  } catch (err) {
    $("#save-status").textContent = `Import failed: ${err.message}`;
  }
}

// Dropping a file anywhere on the page imports it as a save, when this mode reads saves.
function savesDropped(e) {
  return state.save && state.save.available && !state.save.problem && e.dataTransfer && [...e.dataTransfer.types].includes("Files");
}
let dragDepth = 0;
document.addEventListener("dragenter", (e) => {
  if (!savesDropped(e)) return;
  dragDepth++;
  document.body.classList.add("dropping");
});
document.addEventListener("dragleave", () => {
  if (dragDepth && !--dragDepth) document.body.classList.remove("dropping");
});
document.addEventListener("dragover", (e) => {
  if (!savesDropped(e)) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = "copy";
});
document.addEventListener("drop", (e) => {
  dragDepth = 0;
  document.body.classList.remove("dropping");
  if (!savesDropped(e)) return;
  e.preventDefault();
  const chosen = e.dataTransfer.files[0];
  if (chosen) uploadSave(chosen);
});

// What a save import or Steam sync ticked: a list under its status line, by checklist or
// map category. A pin opens on the map; a checklist entry opens its list.
function tickedList(keys) {
  if (!keys || !keys.length) return null;
  const lists = new Map(state.pack.checklists.map((l) => [l.id, l]));
  const items = new Map();
  for (const l of state.pack.checklists) for (const s of l.sections) for (const i of s.items) items.set(i.key, [l, i]);
  const markers = new Map(state.pack.markers.map((m) => [m.key, m]));
  const groups = new Map();
  const add = (label, entry) => { if (!groups.has(label)) groups.set(label, []); groups.get(label).push(entry); };
  for (const key of keys) {
    if (items.has(key)) {
      const [list, item] = items.get(key);
      add(list.name, el("li", {}, el("button", { type: "button", class: "link", onclick: () => openChecklist(list.id) }, item.name)));
    } else if (markers.has(key)) {
      const m = markers.get(key);
      const cat = state.categories.get(m.category);
      add(cat ? cat.name : m.category, el("li", {}, el("button", { type: "button", class: "link", onclick: () => showMarker(m) }, m.name)));
    }
  }
  if (!groups.size) return null;
  return el("details", { class: "ticked" },
    el("summary", {}, `Show what was ticked (${keys.length})`),
    ...[...groups].map(([label, entries]) => el("div", {}, el("h3", {}, `${label} (${entries.length})`), el("ul", {}, entries))));
}

// ---------- history ----------

const SOURCE_NAMES = { user: "", steam: "Steam", save: "Save file" };

// What a done key is called and where it opens, or null when the pack no longer has it.
function describeKey(key) {
  for (const l of state.pack.checklists) {
    for (const s of l.sections) {
      const item = s.items.find((i) => i.key === key);
      if (item) {
        const hidden = isHidden(item.spoiler) || isHidden(s.spoiler);
        return { name: hidden ? "Hidden entry" : item.name, where: hidden ? l.name : `${l.name} · ${s.name}`,
                 open: () => openChecklist(l.id) };
      }
    }
  }
  const m = state.pack.markers.find((mk) => mk.key === key);
  if (!m) return null;
  const cat = state.categories.get(m.category);
  return { name: m.name, where: cat ? cat.name : m.category, open: () => showMarker(m) };
}

// ---------- progress over time ----------

const SVG_NS = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

// Which chart scopes a done key counts towards: its checklist, or its marker category.
function scopesOf(key) {
  const out = ["all"];
  if (key.startsWith("check:")) out.push(`list:${key.slice(6).split("/")[0]}`);
  else if (key.startsWith("marker:")) out.push(`cat:${key.slice(7).split("/")[0]}`);
  return out;
}

function historyScopes() {
  const s = state.summary || { done: 0, total: 0, checklists: {}, categories: {} };
  const scopes = [{ id: "all", name: "Everything", total: s.total }];
  for (const l of state.pack.checklists) scopes.push({ id: `list:${l.id}`, name: l.name, total: (s.checklists[l.id] || {}).total || 0 });
  for (const c of state.pack.categories) {
    if (c.tracked && !ownerOf(c.id)) scopes.push({ id: `cat:${c.id}`, name: c.name, total: (s.categories[c.id] || {}).total || 0 });
  }
  return scopes;
}

let chartScope = "all";

// A step line of how many entries were done over time, from the history's dates.
function progressChart(entries) {
  const scopes = historyScopes();
  if (!scopes.some((s) => s.id === chartScope)) chartScope = "all";
  const scope = scopes.find((s) => s.id === chartScope);
  const times = entries.filter((e) => scopesOf(e.item).includes(chartScope)).map((e) => Date.parse(e.at)).sort((a, b) => a - b);
  const select = el("select", { "aria-label": "Show progress for", onchange: (e) => {
    chartScope = e.target.value;
    $("#progress-chart").replaceWith(progressChart(entries));
  } }, scopes.map((s) => el("option", { value: s.id }, s.name)));
  select.value = chartScope;
  const head = el("div", { class: "chart-head" },
    el("h3", {}, `${times.length} of ${scope.total} done`), select);
  if (times.length < 2) {
    return el("div", { id: "progress-chart", class: "chart" }, head,
      el("p", { class: "hint" }, times.length ? "One entry done so far: the chart starts with the second." : "Nothing done here yet."));
  }
  // Points: (time, done count after it), one per distinct time.
  const pts = [];
  times.forEach((t, i) => { if (pts.length && pts[pts.length - 1].t === t) pts[pts.length - 1].n = i + 1; else pts.push({ t, n: i + 1 }); });
  const W = 720, H = 220, L = 44, R = 14, T = 12, B = 28;
  const t0 = pts[0].t, t1 = Math.max(Date.now(), pts[pts.length - 1].t + 3600e3);
  const nice = (v) => { const p = 10 ** Math.floor(Math.log10(v)); return [1, 2, 2.5, 5, 10].map((m) => m * p).find((x) => x >= v); };
  const yMax = nice(Math.max(pts[pts.length - 1].n, 4));
  const x = (t) => L + ((t - t0) / (t1 - t0)) * (W - L - R);
  const y = (n) => T + (1 - n / yMax) * (H - T - B);
  let d = `M${x(t0)},${y(0)}`;
  for (const p of pts) d += `H${x(p.t).toFixed(1)}V${y(p.n).toFixed(1)}`;
  d += `H${x(t1)}`;
  const grid = [];
  for (let i = 0; i <= 4; i++) {
    const n = (yMax / 4) * i;
    grid.push(svg("line", { x1: L, x2: W - R, y1: y(n), y2: y(n), class: i ? "grid" : "axis" }),
      svg("text", { x: L - 6, y: y(n) + 4, "text-anchor": "end", class: "tick" }, String(Math.round(n))));
  }
  const fmt = (t, opts) => new Date(t).toLocaleDateString(undefined, opts);
  const span = t1 - t0 > 300 * 86400e3 ? { year: "numeric", month: "short" } : { day: "numeric", month: "short" };
  const xTicks = [t0, (t0 + t1) / 2, t1].map((t, i) =>
    svg("text", { x: x(t), y: H - 8, "text-anchor": ["start", "middle", "end"][i], class: "tick" }, i === 2 ? "Now" : fmt(t, span)));
  const cross = svg("line", { y1: T, y2: H - B, class: "cross", visibility: "hidden" });
  const dot = svg("circle", { r: 4.5, class: "dot", visibility: "hidden" });
  const area = svg("path", { d: `${d}V${y(0)}Z`, class: "area" });
  const line = svg("path", { d, class: "line" });
  const hit = svg("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent" });
  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `${scope.name}: ${times.length} done, from ${fmt(t0, { day: "numeric", month: "short", year: "numeric" })} to now` },
    ...grid, area, line, ...xTicks, cross, dot, hit);
  const tip = el("div", { class: "chart-tip", hidden: true });
  const show = (clientX) => {
    const box = chart.getBoundingClientRect();
    const t = t0 + ((clientX - box.left) / box.width * W - L) / (W - L - R) * (t1 - t0);
    let i = pts.findIndex((p) => p.t > t) - 1;
    if (i === -2) i = pts.length - 1;
    if (i < 0) { hide(); return; }
    const p = pts[i];
    const added = p.n - (i ? pts[i - 1].n : 0);
    for (const [k, v] of [["x1", x(p.t)], ["x2", x(p.t)]]) cross.setAttribute(k, v);
    dot.setAttribute("cx", x(p.t)); dot.setAttribute("cy", y(p.n));
    cross.setAttribute("visibility", "visible"); dot.setAttribute("visibility", "visible");
    tip.textContent = `${new Date(p.t).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })}: ${p.n} done (+${added})`;
    tip.hidden = false;
    tip.style.left = `${(x(p.t) / W) * 100}%`;
    tip.style.top = `${(y(p.n) / H) * 100}%`;
  };
  const hide = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); };
  hit.addEventListener("pointermove", (e) => show(e.clientX));
  hit.addEventListener("pointerdown", (e) => show(e.clientX));
  hit.addEventListener("pointerleave", hide);
  return el("div", { id: "progress-chart", class: "chart" }, head, el("div", { class: "chart-plot" }, chart, tip));
}

async function renderHistory() {
  const box = $("#history");
  const ref = modeRef();
  let data;
  try {
    data = await api("GET", `${modeUrl()}/history?limit=5000`);
  } catch (e) {
    box.replaceChildren(el("p", { class: "hint error" }, `Couldn't load the history: ${e.message}`));
    return;
  }
  if (modeRef() !== ref || state.view !== "history") return;  // switched away meanwhile
  const days = new Map();
  const LISTED = 500;
  for (const entry of data.entries.slice(0, LISTED)) {
    const info = describeKey(entry.item);
    if (!info) continue;
    const at = new Date(entry.at);
    const day = at.toLocaleDateString(undefined, { weekday: "long", year: "numeric", month: "long", day: "numeric" });
    if (!days.has(day)) days.set(day, []);
    const source = SOURCE_NAMES[entry.source] ?? entry.source;
    days.get(day).push(el("li", { class: "item" },
      el("span", { class: "time" }, at.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })),
      el("span", {}, el("button", { type: "button", class: "link", onclick: info.open }, info.name),
        el("span", { class: "where" }, info.where)),
      source ? el("span", { class: "source" }, source) : null));
  }
  const intro = el("p", { class: "hint" },
    data.total ? `When each of the ${data.total} done ${data.total === 1 ? "entry was" : "entries were"} ticked, newest first.`
      + (data.total > LISTED ? ` Showing the latest ${LISTED}.` : "")
      + " Unticking an entry removes it from here."
      : "Nothing ticked yet. Entries you tick, and those Steam or a save file tick, show up here with when.");
  box.replaceChildren(el("div", { class: "list" }, el("h2", {}, "History"), data.total ? progressChart(data.entries) : "", intro,
    ...[...days].map(([day, entries]) => el("section", { class: "day" },
      el("h3", {}, `${day} `, el("span", { class: "count" }, `(${entries.length})`)), el("ul", {}, entries)))));
}

function showMarker(marker) {
  if (state.view !== "map") setView("map");
  if (!state.visible.has(marker.category)) toggleCategory(marker.category);
  if (marker.map !== state.mapId) {
    $("#map-select").value = marker.map;
    $("#map-select").dispatchEvent(new Event("change"));
  }
  document.body.classList.remove("sidebar-open");
  setTimeout(() => openMarker(marker), 50);
}

// ---------- backup ----------

function setupBackup() {
  const status = $("#backup-status");
  const say = (text, error = false) => { status.hidden = !text; status.textContent = text; status.className = error ? "hint error" : "hint"; };
  // The server sends these as attachments, so navigating to them downloads the file and stays on the page.
  $("#backup-download").addEventListener("click", () => { say(""); window.location.href = "/api/backup"; });
  $("#export-csv").addEventListener("click", () => { say(""); window.location.href = `${modeUrl()}/export.csv`; });
  $("#backup-restore").addEventListener("click", () => $("#backup-file").click());
  $("#backup-file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    say("Restoring…");
    try {
      const res = await fetch("/api/backup", { method: "POST", headers: { "Content-Type": "application/json" }, body: file });
      if (res.status === 401) { showSignIn(); throw new Error("Please sign in."); }
      const r = await res.json();
      if (!res.ok) throw new Error(typeof r.detail === "string" ? r.detail : res.statusText);
      const n = r.added.done;
      say(n ? `Restored ${n} done ${n === 1 ? "entry" : "entries"} across your games (${r.in_file - n} were already done).`
        : `Nothing new: all ${r.in_file} done entries in the backup are already done here.`);
      await reloadProgress();
      renderSidebar();
      renderProgress();
      renderMarkers();
      if (state.view === "checklist") renderChecklists();
      if (state.view === "history") renderHistory();
    } catch (err) {
      say(`Restore failed: ${err.message}`, true);
    }
  });
}

// ---------- Steam sync ----------

function renderSteam() {
  const panel = $("#steam-panel");
  panel.hidden = !state.steam.available;
  if (!state.steam.available) return;
  const body = $("#steam-body");
  if (!state.config.steam) {
    body.replaceChildren(el("p", { class: "hint" },
      "Steam sync is not set up on the server. Set STEAM_API_KEY in its environment."));
    return;
  }
  const signedIn = state.config.auth === "steam";
  const last = state.steam.last_sync;
  const status = el("p", { class: "hint", id: "steam-status" },
    last ? `Last sync ${new Date(last.at).toLocaleString()}: ${last.unlocked} unlocked, ${last.added} newly ticked.` : "Not synced yet.");
  const input = el("input", { type: "text", inputmode: "numeric", placeholder: "SteamID64 (7656119…)", value: state.steamId || "", "aria-label": "SteamID64" });
  const save = el("button", { type: "button", onclick: async () => {
    try {
      const r = await api("PUT", "/api/profile", { steam_id: input.value.trim() || null });
      state.steamId = r.steam_id;
      renderSteam();
    } catch (err) {
      status.textContent = err.message;
    }
  } }, state.steamId ? "Update" : "Link");
  const sync = el("button", { type: "button", class: "primary", disabled: !state.steamId && !signedIn, onclick: async (e) => {
    e.target.disabled = true;
    status.textContent = "Syncing…";
    try {
      const r = await api("POST", `${modeUrl()}/sync/steam`);
      await reloadProgress();
      if (state.pack.spoilers) $("#spoiler-select").value = state.reveal;
      renderSidebar();
      renderProgress();
      renderMarkers();
      if (state.view === "checklist") renderChecklists();
      if (state.view === "history") renderHistory();
      renderSteam();
      $("#steam-status").textContent += r.added.length ? "" : " Nothing new.";
    } catch (err) {
      status.textContent = `Sync failed: ${err.message}`;
      e.target.disabled = false;
    }
  } }, "Sync now");
  body.replaceChildren(
    signedIn
      ? el("p", { class: "hint" }, `Syncing achievements for ${state.me ? state.me.name : "your account"}.`)
      : el("div", { class: "steam-row" }, input, save),
    el("div", { class: "buttons" }, sync), status, (last && tickedList(last.ticked)) || "");
}

async function loadPack(ref) {
  const [gameId, modeId] = ref.split("/");
  state.pack = await api("GET", `/api/games/${encodeURIComponent(gameId)}/modes/${encodeURIComponent(modeId)}`);
  applyGameLook(state.pack.game);
  state.categories = new Map(state.pack.categories.map((c) => [c.id, c]));
  const view = loadView();
  // Categories added to the pack since the view was saved get their default
  // visibility instead of looking hidden. (Views saved before "known" existed
  // treat every category they don't list as new.)
  const savedKnown = new Set(view && view.known ? view.known : view ? view.visible : []);
  state.visible = new Set(state.pack.categories
    .filter((c) => (view && savedKnown.has(c.id) ? view.visible.includes(c.id) : c.shown !== false))
    .map((c) => c.id));
  state.variant = view && state.pack.variant && state.pack.variant.values.includes(view.variant) ? view.variant : "";
  state.hideFound = Boolean(view && view.hideFound);
  const mapIds = state.pack.maps.map((m) => m.id);
  state.mapId = view && mapIds.includes(view.mapId) ? view.mapId : (mapIds[0] || null);
  state.view = view && ["checklist", "history"].includes(view.view) ? view.view : "map";
  $("#checklist").replaceChildren();
  $("#history").replaceChildren();
  state.moving = null;
  setHint(null);
  await reloadProgress();
  setupMap();
  applyView();
  renderSidebar();
  renderProgress();
  renderMarkers();
  renderSteam();
  renderSave();
  if (location.hash !== `#${ref}`) history.replaceState(null, "", `#${ref}`);
  remember(LAST_REF_KEY, ref);
  remember(lastModeKey(gameId), modeId);
  renderModeTabs();
}

// The server only ever sends a code; the text shown is fixed here.
const SIGNIN_ERRORS = {
  cancelled: "Sign-in was cancelled.",
  not_steam: "That sign-in response did not come from Steam.",
  state_mismatch: "That sign-in was started in a different browser or took too long. Please try again.",
  wrong_address: "Steam returned to a different address. The server's CAIRN_PUBLIC_URL may be wrong.",
  bad_account: "Steam did not return a valid account.",
  unsigned: "The sign-in response was incomplete. Please try again.",
  expired: "The sign-in response expired. Please try again.",
  replayed: "That sign-in response was already used. Please try again.",
  not_confirmed: "Steam did not confirm the sign-in.",
  unreachable: "Could not reach Steam to confirm the sign-in. Please try again later.",
  not_allowed: "This Steam account isn't on this Cairn's list of players. Ask the owner to add you.",
};

function showSignIn(code) {
  $("#signin").hidden = false;
  const box = $("#signin-error");
  box.hidden = !code;
  box.textContent = code ? (SIGNIN_ERRORS[code] || "Sign-in failed. Please try again.") : "";
}

function canEdit() {
  return state.config.editing && (state.config.auth !== "steam" || Boolean(state.me && state.me.admin));
}

async function init() {
  state.config = await api("GET", "/api/config");
  {
    const params = new URLSearchParams(location.search);
    if (params.has("onedrive")) {
      oneDriveNotice = params.get("onedrive");
      params.delete("onedrive");
      const rest = params.toString();
      history.replaceState(null, "", location.pathname + (rest ? `?${rest}` : "") + location.hash);
    }
  }
  if (state.config.auth === "steam") {
    const params = new URLSearchParams(location.search);
    const error = params.get("signin_error");
    if (error) history.replaceState(null, "", location.pathname + location.hash);
    state.me = await api("GET", "/auth/me");
    if (!state.me.signed_in) {
      showSignIn(error);
      return;
    }
    $("#me").hidden = false;
    $("#me-name").textContent = state.me.name;
    $("#me-avatar").src = state.me.avatar || "";
    $("#signout").addEventListener("click", async () => {
      await api("POST", "/auth/logout");
      location.reload();
    });
  }
  try {
    state.steamId = (await api("GET", "/api/profile")).steam_id;
  } catch (_) {
    state.steamId = null;
  }
  const games = await api("GET", "/api/games");
  state.games = games;
  const refs = games.flatMap((g) => g.modes.map((m) => `${g.id}/${m.id}`));
  if (!refs.length) {
    $("#overall-text").textContent = "No games installed";
    $("#game-switch").hidden = true;
    return;
  }
  // Start where the link says, else where this browser was last, else the first game.
  const fromHash = decodeURIComponent(location.hash.slice(1));
  const last = remembered(LAST_REF_KEY);
  const start = refs.includes(fromHash) ? fromHash : refs.includes(last) ? last : refs[0];
  setupGamePicker(refs);

  $("#map-select").addEventListener("change", (e) => {
    state.mapId = e.target.value;
    state.moving = null;
    setHint(null);
    saveView();
    setupMap();
    applyView();
    renderMarkers();
    renderStylePicker();
  });
  $("#style-select").addEventListener("change", (e) => {
    try { localStorage.setItem(styleKey(currentMap()), e.target.value); } catch (_) { /* storage unavailable */ }
    applyStyle();
  });
  $("#variant-select").addEventListener("change", (e) => { state.variant = e.target.value; saveView(); renderMarkers(); });
  $("#hide-found").addEventListener("change", (e) => { state.hideFound = e.target.checked; saveView(); renderMarkers(); });
  $("#show-all").addEventListener("click", () => { state.visible = new Set(state.categories.keys()); saveView(); renderSidebar(); renderProgress(); renderMarkers(); });
  $("#show-none").addEventListener("click", () => { state.visible = new Set(); saveView(); renderSidebar(); renderProgress(); renderMarkers(); });
  setupBackup();
  setupSearch();
  setupInstall();
  $("#reset").addEventListener("click", async () => {
    if (!confirm(`Reset all progress for ${modeTitle()}?`)) return;
    state.summary = await api("DELETE", `${modeUrl()}/progress`);
    state.reveal = state.summary.reveal;
    state.found = new Set();
    state.sources = {};
    renderSidebar();
    renderProgress();
    renderMarkers();
    if (state.view === "checklist") renderChecklists();
    if (state.view === "history") renderHistory();
  });
  $("#edit-wrap").hidden = !canEdit();
  for (const b of document.querySelectorAll("#view-tabs button")) {
    b.addEventListener("click", () => setView(b.dataset.view));
  }
  $("#spoiler-select").addEventListener("change", (e) => {
    const target = e.target.value;
    if (levelIndex(target) > levelIndex(state.reveal)
        && !confirm(`Reveal everything up to ${levelName(target)}? This may show story spoilers.`)) {
      e.target.value = state.reveal;
      return;
    }
    setReveal(target);
  });
  $("#edit-mode").addEventListener("change", (e) => {
    state.editMode = e.target.checked;
    state.moving = null;
    setHint(null);
    if (map) map.closePopup();
    $("#map").classList.toggle("editing", state.editMode);
  });
  setupSidebarToggle();
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state.moving) { state.moving = null; setHint(null); }
  });
  window.addEventListener("hashchange", () => {
    const ref = decodeURIComponent(location.hash.slice(1));
    if (ref && ref !== modeRef() && refs.includes(ref)) loadPack(ref);
  });

  await loadPack(start);
}

init().catch((err) => {
  $("#overall-text").textContent = `Failed to load: ${err.message}`;
});
