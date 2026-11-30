// Cairn web UI: a generic renderer over a game pack served by the API.
"use strict";

const $ = (sel) => document.querySelector(sel);

const state = {
  config: { editing: false },
  pack: null,
  categories: new Map(), // id -> category
  found: new Set(), // keys of done items
  mapId: null, // map currently shown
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
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch (_) { /* not JSON */ }
    throw new Error(detail);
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
      visible: [...state.visible], variant: state.variant, hideFound: state.hideFound, mapId: state.mapId,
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
    map.remove();
    map = null;
  }
  $("#map").hidden = !cfg;
  $("#no-map").hidden = Boolean(cfg);
  if (!cfg) return;
  map = L.map("map", {
    crs: L.CRS.Simple,
    minZoom: cfg.min_zoom,
    maxZoom: cfg.max_zoom,
    maxBounds: cfg.bounds,
    maxBoundsViscosity: 0.8,
    preferCanvas: true,
    attributionControl: true,
  }).setView(cfg.center, cfg.zoom);
  map.attributionControl.setPrefix(false);

  if (cfg.kind === "tiles") {
    baseLayer = L.tileLayer(cfg.url, {
      noWrap: true,
      bounds: cfg.tile_bounds || undefined,
      attribution: cfg.attribution,
    });
  } else {
    baseLayer = L.imageOverlay(cfg.url, cfg.bounds, { attribution: cfg.attribution });
  }
  baseLayer.addTo(map);

  markerLayer = L.layerGroup().addTo(map);
  map.on("click", onMapClick);
}

function markerStyle(marker) {
  const cat = state.categories.get(marker.category);
  const found = state.found.has(marker.key);
  return {
    radius: cat.tracked ? 6 : 5,
    color: found ? "#000" : "#111",
    weight: 1,
    fillColor: cat.colour,
    fillOpacity: found ? 0.25 : 0.95,
    opacity: found ? 0.4 : 1,
  };
}

function isShown(marker) {
  if (marker.map !== state.mapId) return false;
  if (!state.visible.has(marker.category)) return false;
  if (state.variant && marker.variant !== null && marker.variant !== state.variant) return false;
  if (state.hideFound && state.found.has(marker.key)) return false;
  return true;
}

function renderMarkers() {
  if (!map) return;
  markerLayer.clearLayers();
  state.layers.clear();
  for (const marker of state.pack.markers) {
    if (!isShown(marker)) continue;
    const layer = L.circleMarker([marker.lat, marker.lng], markerStyle(marker));
    layer.bindTooltip(marker.name, { direction: "top", offset: [0, -6] });
    layer.bindPopup(() => popupFor(marker), { maxWidth: 320 });
    layer.addTo(markerLayer);
    state.layers.set(marker.key, layer);
  }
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
  if (layer) layer.setStyle(markerStyle(marker));
  else renderMarkers();
}

function popupFor(marker) {
  const cat = state.categories.get(marker.category);
  const found = state.found.has(marker.key);
  const variantLabel = state.pack.variant ? state.pack.variant.label : "Variant";
  const links = marker.links.map(safeUrl).filter(Boolean);

  const actions = el("div", { class: "actions" });
  if (cat.tracked) {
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
    links.length ? el("p", {}, links.map((u, i) =>
      el("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, links.length > 1 ? `Link ${i + 1} ` : "Video / link"))) : null,
    actions,
  );
}

// ---------- progress ----------

async function toggleFound(marker) {
  const nowFound = !state.found.has(marker.key);
  try {
    state.summary = await api("PUT", `${modeUrl()}/progress`, { item: marker.key, done: nowFound });
  } catch (err) {
    alert(`Could not save: ${err.message}`);
    return;
  }
  if (nowFound) state.found.add(marker.key);
  else state.found.delete(marker.key);
  map.closePopup();
  refreshMarker(marker);
  renderProgress();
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
}

// ---------- sidebar ----------

function renderSidebar() {
  const nav = $("#categories");
  nav.replaceChildren();
  const groups = new Map();
  for (const cat of state.pack.categories) {
    if (!groups.has(cat.group)) groups.set(cat.group, []);
    groups.get(cat.group).push(cat);
  }
  for (const [group, cats] of groups) {
    nav.append(el("h2", {}, group));
    for (const cat of cats) {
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
      nav.append(row);
    }
  }

  const maps = state.pack.maps;
  $("#map-controls").hidden = maps.length === 0;
  $("#map-wrap").hidden = maps.length < 2;
  $("#map-select").replaceChildren(...maps.map((m) => el("option", { value: m.id }, m.name)));
  if (state.mapId) $("#map-select").value = state.mapId;

  const variant = state.pack.variant;
  $("#variant-wrap").hidden = !variant;
  if (variant) {
    $("#variant-label").textContent = variant.label;
    const sel = $("#variant-select");
    sel.replaceChildren(el("option", { value: "" }, "All"), ...variant.values.map((v) => el("option", { value: v }, v)));
    sel.value = state.variant;
  }
  $("#hide-found").checked = state.hideFound;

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

// ---------- loading ----------

async function reloadProgress() {
  const p = await api("GET", `${modeUrl()}/progress`);
  state.found = new Set(p.done);
  state.summary = p.summary;
}

async function loadPack(ref) {
  const [gameId, modeId] = ref.split("/");
  state.pack = await api("GET", `/api/games/${encodeURIComponent(gameId)}/modes/${encodeURIComponent(modeId)}`);
  state.categories = new Map(state.pack.categories.map((c) => [c.id, c]));
  const view = loadView();
  const known = new Set(state.categories.keys());
  state.visible = view ? new Set(view.visible.filter((c) => known.has(c))) : new Set(known);
  state.variant = view && state.pack.variant && state.pack.variant.values.includes(view.variant) ? view.variant : "";
  state.hideFound = Boolean(view && view.hideFound);
  const mapIds = state.pack.maps.map((m) => m.id);
  state.mapId = view && mapIds.includes(view.mapId) ? view.mapId : (mapIds[0] || null);
  state.moving = null;
  setHint(null);
  await reloadProgress();
  setupMap();
  renderSidebar();
  renderProgress();
  renderMarkers();
  if (location.hash !== `#${ref}`) history.replaceState(null, "", `#${ref}`);
}

async function init() {
  state.config = await api("GET", "/api/config");
  const games = await api("GET", "/api/games");
  const refs = games.flatMap((g) => g.modes.map((m) => `${g.id}/${m.id}`));
  const sel = $("#pack-select");
  // One option per mode, grouped by game. A game with one mode shows just its name.
  sel.replaceChildren(...games.map((g) => g.modes.length === 1
    ? el("option", { value: `${g.id}/${g.modes[0].id}` }, g.name)
    : el("optgroup", { label: g.name }, g.modes.map((m) => el("option", { value: `${g.id}/${m.id}` }, `${g.name} – ${m.name}`)))));
  if (!refs.length) {
    $("#overall-text").textContent = "No games installed";
    return;
  }
  const fromHash = decodeURIComponent(location.hash.slice(1));
  const start = refs.includes(fromHash) ? fromHash : refs[0];
  sel.value = start;
  sel.addEventListener("change", () => loadPack(sel.value));

  $("#map-select").addEventListener("change", (e) => {
    state.mapId = e.target.value;
    state.moving = null;
    setHint(null);
    saveView();
    setupMap();
    renderMarkers();
  });
  $("#variant-select").addEventListener("change", (e) => { state.variant = e.target.value; saveView(); renderMarkers(); });
  $("#hide-found").addEventListener("change", (e) => { state.hideFound = e.target.checked; saveView(); renderMarkers(); });
  $("#show-all").addEventListener("click", () => { state.visible = new Set(state.categories.keys()); saveView(); renderSidebar(); renderProgress(); renderMarkers(); });
  $("#show-none").addEventListener("click", () => { state.visible = new Set(); saveView(); renderSidebar(); renderProgress(); renderMarkers(); });
  $("#reset").addEventListener("click", async () => {
    if (!confirm(`Reset all progress for ${sel.selectedOptions[0].textContent}?`)) return;
    state.summary = await api("DELETE", `${modeUrl()}/progress`);
    state.found = new Set();
    renderProgress();
    renderMarkers();
  });
  $("#edit-wrap").hidden = !state.config.editing;
  $("#edit-mode").addEventListener("change", (e) => {
    state.editMode = e.target.checked;
    state.moving = null;
    setHint(null);
    if (map) map.closePopup();
    $("#map").classList.toggle("editing", state.editMode);
  });
  $("#sidebar-toggle").addEventListener("click", () => document.body.classList.toggle("sidebar-open"));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state.moving) { state.moving = null; setHint(null); }
  });
  window.addEventListener("hashchange", () => {
    const ref = decodeURIComponent(location.hash.slice(1));
    if (ref && ref !== modeRef() && refs.includes(ref)) { sel.value = ref; loadPack(ref); }
  });

  await loadPack(start);
}

init().catch((err) => {
  $("#overall-text").textContent = `Failed to load: ${err.message}`;
});
