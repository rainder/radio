"use strict";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// --- Diagnostic sink (temporary) ----------------------------------------
const clog = (event, extra = {}) => {
  try {
    fetch("/api/clientlog", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event, ts: Date.now(), ...extra }),
      keepalive: true,
    }).catch(() => {});
  } catch {}
};
window.addEventListener("error", (e) => clog("window-error", { msg: e.message, src: e.filename, ln: e.lineno }));
window.addEventListener("unhandledrejection", (e) => clog("unhandled-rejection", { reason: String(e.reason?.message || e.reason) }));

// --- Icon library --------------------------------------------------------

const icons = {
  play:        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>',
  pause:       '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg>',
  prev:        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polygon points="19 20 9 12 19 4 19 20" fill="currentColor"/><line x1="5" y1="19" x2="5" y2="5"/></svg>',
  next:        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polygon points="5 4 15 12 5 20 5 4" fill="currentColor"/><line x1="19" y1="5" x2="19" y2="19"/></svg>',
  starFilled:  '<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
  starOutline: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
  volMute:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>',
  volLow:      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>',
  volHigh:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>',
  radio:       '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/></svg>',
  sparkles:    '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2 13.4 9.5 20 11 13.4 12.5 12 20 10.6 12.5 4 11 10.6 9.5Z"/><path d="M19 14 19.6 16 22 17 19.6 17.6 19 20 18.4 17.6 16 17 18.4 16Z"/><path d="M5 3 5.6 5 8 6 5.6 6.6 5 9 4.4 6.6 2 6 4.4 5Z"/></svg>',
  shuffle:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polyline points="16 3 21 3 21 8"/><line x1="4" y1="20" x2="21" y2="3"/><polyline points="21 16 21 21 16 21"/><line x1="15" y1="15" x2="21" y2="21"/><line x1="4" y1="4" x2="9" y2="9"/></svg>',
  speaker:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><rect x="5" y="3" width="14" height="18" rx="2"/><circle cx="12" cy="14" r="3"/><line x1="10.5" y1="7" x2="13.5" y2="7"/></svg>',
  phone:       '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><rect x="6" y="2" width="12" height="20" rx="2.5"/><line x1="11" y1="18" x2="13" y2="18"/></svg>',
  chevron:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg>',
  pencil:      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
  search:      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>',
};

// Treat literal "null"/"undefined"/empty strings as missing values. Some
// stations in Radio Browser's data have these in place of real URLs, which
// would otherwise produce broken <img src="null"> -> origin/null requests.
const clean = (s) => {
  if (!s || typeof s !== "string") return "";
  const t = s.trim();
  if (!t) return "";
  const lower = t.toLowerCase();
  return (lower === "null" || lower === "undefined" || lower === "none") ? "" : t;
};

const populateIconSlots = (root = document) => {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    const name = el.dataset.icon;
    if (icons[name]) el.innerHTML = icons[name];
  });
};

// Server's /api/logo endpoint already walks the apple-touch-icon /
// og:image / favicon / homepage-favicon chain and caches the result, so
// the client only needs one fallback: SVG.
window.iconFallback = (img) => {
  if (!img || !img.parentElement) return;
  img.outerHTML = `<span class="icon-slot">${icons.radio}</span>`;
};

// Resolve the per-station logo to our cached / normalized image. Returns
// "" if there's nothing the server could try.
const logoUrl = (s) => {
  if (!s) return "";
  const favicon = clean(s.favicon);
  const homepage = clean(s.homepage);
  const name = clean(s.name);
  // Name alone is enough -- the server can hit TuneIn search for a logo.
  if (!favicon && !homepage && !name) return "";
  const params = new URLSearchParams();
  if (s.id) params.set("id", String(s.id));
  if (favicon) params.set("favicon", favicon);
  if (homepage) params.set("homepage", homepage);
  if (name) params.set("name", name);
  if (s.country) params.set("country", s.country);
  return `/api/logo?${params}`;
};

// --- Device identity -----------------------------------------------------

const ensureSessionId = () => {
  try {
    let id = localStorage.getItem("radio.session_id");
    if (!id) {
      id = "dev-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
      localStorage.setItem("radio.session_id", id);
    }
    return id;
  } catch { return "dev-anon-" + Date.now(); }
};

const detectDefaultName = () => {
  const ua = navigator.userAgent || "";
  if (/iPhone/.test(ua)) return "iPhone";
  if (/iPad/.test(ua)) return "iPad";
  if (/Android.*Mobile/.test(ua)) return "Android phone";
  if (/Android/.test(ua)) return "Android";
  if (/Macintosh/.test(ua)) return "Mac";
  if (/Windows/.test(ua)) return "Windows";
  if (/Linux/.test(ua)) return "Linux";
  return "Browser";
};

const ensureDeviceName = () => {
  try {
    let n = localStorage.getItem("radio.device_name");
    if (!n) {
      n = detectDefaultName();
      localStorage.setItem("radio.device_name", n);
    }
    return n;
  } catch { return detectDefaultName(); }
};

// --- State ---------------------------------------------------------------

const state = {
  myId: ensureSessionId(),
  myName: ensureDeviceName(),
  destinations: [],     // [{id, name, kind, station, volume, playing, alive}, ...]
  selectedDestId: null, // which destination's view/controls are shown
  favorites: [],
  searchResults: [],
  shuffle: false,
  audioPrimed: false,   // has audio.play() succeeded at least once this session
  // Pending local writes that the next poll must not clobber. Each entry
  // expires PENDING_TTL_MS ms after it was written, by which time the
  // server-side change should be reflected in the poll response.
  pending: {},          // { "<destId>.<field>": { value, ts } }
  // Current track title (ICY StreamTitle) per stream URL, polled
  // separately from /api/destinations so it doesn't slow that endpoint.
  nowPlaying: {},       // { url: "Artist - Song" }
};
const PENDING_TTL_MS = 4000;

// Read selected dest from localStorage, default to own session.
try { state.selectedDestId = localStorage.getItem("radio.selected_dest") || state.myId; }
catch { state.selectedDestId = state.myId; }

clog("app-loaded", { id: state.myId, name: state.myName, ua: navigator.userAgent.slice(0, 60) });

// --- API wrappers --------------------------------------------------------

const json = async (url, opts) => {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let detail;
    try { detail = (await r.json()).error; } catch { detail = r.statusText; }
    throw new Error(detail || `HTTP ${r.status}`);
  }
  return r.json();
};
const post = (url, body) =>
  json(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const del = (url) => json(url, { method: "DELETE" });

const api = {
  search: (q) => json(`/api/search?q=${encodeURIComponent(q)}`),
  listFavorites: () => json("/api/favorites"),
  addFavorite: (s) => post("/api/favorites", s),
  removeFavorite: (id) => del(`/api/favorites/${encodeURIComponent(id)}`),
  destinations: () => json("/api/destinations"),
  heartbeat: (body) => post("/api/destinations/heartbeat", body),
  destPlay: (did, station) => post(`/api/destinations/${encodeURIComponent(did)}/play`, { station }),
  destToggle: (did) => post(`/api/destinations/${encodeURIComponent(did)}/toggle`),
  destVolume: (did, level) => post(`/api/destinations/${encodeURIComponent(did)}/volume`, { level }),
  destNext: (did) => post(`/api/destinations/${encodeURIComponent(did)}/next`),
  destPrev: (did) => post(`/api/destinations/${encodeURIComponent(did)}/prev`),
  destRandom: (did) => post(`/api/destinations/${encodeURIComponent(did)}/random`),
  destDiscover: (did) => post(`/api/destinations/${encodeURIComponent(did)}/discover`),
  nowPlaying: (url) => json(`/api/now-playing?url=${encodeURIComponent(url)}`),
};

// --- Helpers -------------------------------------------------------------

const escapeHtml = (s) => {
  if (s == null) return "";
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
};

const metaLine = (s) => {
  const parts = [];
  if (s.country) parts.push(s.country);
  if (s.codec) parts.push(s.codec);
  if (s.bitrate) parts.push(`${s.bitrate} kbps`);
  if (s.tag) parts.push(s.tag);
  return parts.join(" · ");
};

const homepageFaviconUrl = (homepage) => {
  try { const u = new URL(homepage); return `${u.protocol}//${u.host}/favicon.ico`; }
  catch { return ""; }
};

const stationIconHtml = (s) => {
  const url = logoUrl(s);
  if (!url) return `<span class="icon-slot">${icons.radio}</span>`;
  return `<img src="${escapeHtml(url)}" alt="" loading="lazy" onerror="iconFallback(this)">`;
};

const extractHost = (url) => { try { return new URL(url).hostname; } catch { return url; } };

// Find current destination
const selectedDest = () => state.destinations.find((d) => d.id === state.selectedDestId) || null;
const myDest = () => state.destinations.find((d) => d.id === state.myId) || null;

// --- Station list rendering ---------------------------------------------

const renderStations = (container, stations, mode) => {
  if (!stations.length) {
    container.innerHTML = mode === "search"
      ? '<div class="empty">No matches. Try a different query.</div>'
      : '<div class="empty">No favorites yet. Star a station from search to add it here.</div>';
    return;
  }
  const sel = selectedDest();
  const playingUrl = sel?.playing ? (sel.station?.url || "") : "";
  const favUrls = new Set(state.favorites.map((f) => f.url));
  container.innerHTML = stations.map((s) => {
    const starred = mode === "favorites" || favUrls.has(s.url);
    const playing = playingUrl && playingUrl === s.url;
    // Favorites cards intentionally have no unstar button -- too easy to
    // tap by accident on the larger desktop cards. To remove a favorite,
    // go to Search and tap its (filled) star there.
    const actions = mode === "favorites"
      ? ""
      : `<div class="station-actions"><button class="fav-btn ${starred ? "starred" : ""}" data-action="fav" title="${starred ? "Unfavorite" : "Add to favorites"}" aria-label="${starred ? "Unfavorite" : "Favorite"}"><span class="icon-slot">${starred ? icons.starFilled : icons.starOutline}</span></button></div>`;
    return `
      <div class="station ${playing ? "playing" : ""}" data-url="${escapeHtml(s.url)}" data-id="${escapeHtml(s.id || s.url)}">
        <div class="station-icon">${stationIconHtml(s)}</div>
        <div class="station-info">
          <div class="station-name">${escapeHtml(s.name || "(unnamed)")}</div>
          <div class="station-meta">${escapeHtml(metaLine(s))}</div>
        </div>
        ${actions}
      </div>`;
  }).join("");
};

const renderFavorites = () => {
  renderStations($("#favorites-list"), state.favorites, "favorites");
  $("#fav-count").textContent = state.favorites.length || "";
};
const renderSearch = () => renderStations($("#search-results"), state.searchResults, "search");

const updatePlayingHint = () => {
  const sel = selectedDest();
  const playingUrl = sel?.playing ? (sel.station?.url || "") : "";
  document.querySelectorAll(".station.playing").forEach((el) => {
    if (el.dataset.url !== playingUrl) el.classList.remove("playing");
  });
  if (playingUrl) {
    document.querySelectorAll(".station").forEach((el) => {
      if (el.dataset.url === playingUrl && !el.classList.contains("playing")) {
        el.classList.add("playing");
      }
    });
  }
};

const updateStarButton = (stationEl, starred) => {
  const btn = stationEl.querySelector(".fav-btn");
  if (!btn) return;
  btn.classList.toggle("starred", starred);
  btn.title = starred ? "Unfavorite" : "Add to favorites";
  const slot = btn.querySelector(".icon-slot");
  if (slot) slot.innerHTML = starred ? icons.starFilled : icons.starOutline;
};

const updateFavCount = () => { $("#fav-count").textContent = state.favorites.length || ""; };

// --- Destination dropdown -----------------------------------------------

const renderDestDropdown = () => {
  const root = $("#dest-menu");
  if (!root) return;
  root.innerHTML = state.destinations.map((d) => {
    const isMe = d.id === state.myId;
    const selected = d.id === state.selectedDestId;
    const subtitle = d.station?.name || (d.playing ? "Playing" : "Idle");
    const icon = d.kind === "host" ? icons.speaker : icons.phone;
    return `
      <button class="dest-item ${selected ? "selected" : ""}" data-dest-id="${escapeHtml(d.id)}" role="option">
        <span class="dest-icon icon-slot">${icon}</span>
        <span class="dest-text">
          <span class="dest-name">${escapeHtml(d.name || "Browser")}${isMe ? " <span class='dest-self'>(this device)</span>" : ""}</span>
          <span class="dest-sub">${escapeHtml(subtitle)}</span>
        </span>
        <span class="dest-state">${d.playing ? "▶" : ""}</span>
      </button>`;
  }).join("");
};

const renderDestButton = () => {
  const sel = selectedDest();
  const btn = $("#dest-btn");
  if (!btn || !sel) return;
  const isHost = sel.kind === "host";
  btn.querySelector(".dest-btn-icon").innerHTML = isHost ? icons.speaker : icons.phone;
  btn.querySelector(".dest-btn-name").textContent = sel.name + (sel.id === state.myId ? "  · this device" : "");
};

// --- Player rendering ---------------------------------------------------

const renderPlayer = () => {
  const sel = selectedDest();
  const playSlot = $("#play-btn .icon-slot");
  const titleEl = $("#now-title");
  const metaEl = $("#now-meta");
  const imgEl = $("#now-icon-img");
  const fbSlot = $("#now-icon-fallback");
  const slider = $("#vol-slider");
  const volVal = $("#vol-val");

  if (!sel) {
    if (playSlot) playSlot.innerHTML = icons.play;
    titleEl.textContent = "No destination";
    metaEl.textContent = "";
    if (imgEl) imgEl.hidden = true;
    if (fbSlot) fbSlot.hidden = false;
    return;
  }

  const playing = !!sel.playing;
  if (playSlot) playSlot.innerHTML = playing ? icons.pause : icons.play;

  const station = sel.station;
  if (station && station.url) {
    const trackTitle = state.nowPlaying[station.url];
    if (trackTitle) {
      // Live track takes the top line; the station name becomes the
      // subtitle so the user knows which radio it's from.
      titleEl.textContent = trackTitle;
      metaEl.textContent = station.name || extractHost(station.url);
    } else {
      titleEl.textContent = station.name || extractHost(station.url);
      metaEl.textContent = metaLine(station);
    }
  } else {
    titleEl.textContent = playing ? "Playing" : "Idle";
    metaEl.textContent = "";
  }

  // Icon: cached /api/logo (apple-touch-icon → favicon chain) → radio svg.
  // Show the img immediately when we have a URL; only hide it on a load
  // error. Waiting for `onload` to flip hidden was fragile -- the same src
  // on subsequent renderPlayer passes wouldn't refire `onload` so the
  // element stayed hidden forever.
  const url = logoUrl(station);
  if (imgEl && fbSlot) {
    if (url) {
      if (imgEl.src !== url) imgEl.src = url;
      imgEl.hidden = false;
      fbSlot.hidden = true;
      imgEl.onerror = () => { imgEl.hidden = true; fbSlot.hidden = false; };
    } else {
      imgEl.hidden = true;
      fbSlot.hidden = false;
    }
  }

  // Volume slider
  if (typeof sel.volume === "number" && sel.volume >= 0 && !slider.matches(":active")) {
    slider.value = sel.volume;
    volVal.textContent = sel.volume;
    setVolumeIcon(sel.volume);
    document.querySelector(".volume").classList.add("ready");
  }

  updatePlayingHint();
};

const setVolumeIcon = (vol) => {
  const slot = $("#vol-icon .icon-slot");
  if (!slot) return;
  const key = vol === 0 ? "volMute" : vol < 50 ? "volLow" : "volHigh";
  slot.innerHTML = icons[key];
};

// --- Audio element: plays only when this device's destination is the
//     selected source AND owns it (we are the source of truth).

// Live streams don't tolerate pause/resume — the element keeps buffering while
// "paused" and resume replays stale audio. So pause == fully release the src,
// and resume always reconnects from the live edge.
const stopStream = (audio) => {
  if (!audio.paused) audio.pause();
  if (audio.src) {
    audio.removeAttribute("src");
    audio.load();
  }
};

const applyLocalAudio = (myD) => {
  const audio = $("#phone-audio");
  if (!audio) return;
  if (!myD) { stopStream(audio); return; }
  const wantUrl = myD.station?.url || "";
  const shouldPlay = myD.playing && wantUrl;

  if (!shouldPlay) {
    stopStream(audio);
    return;
  }

  const sameSrc = audio.src && audio.src.split("?")[0] === wantUrl.split("?")[0];
  if (!sameSrc) {
    audio.src = wantUrl;
    audio.load();
    // Set the metadata + duration=0 BEFORE audio.play() so iOS picks the
    // prev/next UI right away. Doing it after play() is too late on some
    // iOS versions and the lock screen sticks with skip-10s.
    updateMediaSession();
  }
  if (audio.paused) {
    const p = audio.play();
    if (p && p.then) {
      p.then(() => {
        state.audioPrimed = true;
        clog("audio-play-ok");
        installMediaSession();   // re-assert handlers; iOS sometimes resets them on play
        updateMediaSession();
      })
       .catch((err) => clog("audio-play-fail", { name: err.name, message: err.message, primed: state.audioPrimed }));
    }
  }
  if (typeof myD.volume === "number") audio.volume = Math.max(0, Math.min(1, myD.volume / 100));
};

// --- Server sync ---------------------------------------------------------

const heartbeat = async (overrides = {}) => {
  // Heartbeat is for liveness + identity only. State (volume, playing,
  // station) is owned by the server and changed exclusively through the
  // dest API endpoints. Letting heartbeat report local <audio> state was
  // racy -- audio.volume defaults to 1.0, so heartbeats would silently
  // reset the user's volume back to 100 every 5 seconds.
  const payload = { id: state.myId, name: state.myName, ...overrides };
  try { await api.heartbeat(payload); }
  catch (err) { console.error("heartbeat failed:", err); }
};

const refreshDestinations = async () => {
  try {
    const r = await api.destinations();
    const incoming = r.destinations || [];
    // Re-apply any pending local writes that haven't aged out yet, so a
    // user drag doesn't get clobbered by a poll that ran before the
    // server saw the change.
    const now = Date.now();
    for (const d of incoming) {
      for (const field of ["volume", "playing", "station"]) {
        const key = d.id + "." + field;
        const p = state.pending[key];
        if (!p) continue;
        if (now - p.ts > PENDING_TTL_MS) { delete state.pending[key]; continue; }
        d[field] = p.value;
      }
    }
    state.destinations = incoming;
    renderDestDropdown();
    renderDestButton();
    renderPlayer();
    applyLocalAudio(myDest());
    updateMediaSession();
  } catch (err) { console.error("destinations refresh failed:", err); }
};

async function refreshFavorites() {
  try { state.favorites = await api.listFavorites(); renderFavorites(); }
  catch (err) { console.error("favorites refresh failed:", err); }
}

// --- Player controls (apply to selected destination) ---------------------

const playStationOnSelected = (s) => {
  const sel = selectedDest();
  if (!sel) return;
  // Optimistic local update so the UI doesn't lag the poll.
  sel.playing = true; sel.station = s;
  renderPlayer();
  applyLocalAudio(myDest());
  api.destPlay(sel.id, s).catch((err) => clog("dest-play-fail", { message: err.message }));
};

$("#play-btn").addEventListener("click", async () => {
  const sel = selectedDest();
  if (!sel) return;
  // Optimistic toggle
  sel.playing = !sel.playing;
  renderPlayer();
  applyLocalAudio(myDest());
  try { await api.destToggle(sel.id); refreshDestinations(); }
  catch (err) { clog("toggle-fail", { message: err.message }); }
});

// Scroll the now-playing favorite into view. Switches to the Favorites
// tab first if necessary, since cards in an inactive tab-panel are
// display:none and scrollIntoView is a no-op on them.
const scrollToPlayingFav = () => {
  const sel = selectedDest();
  const url = sel?.station?.url;
  if (!url) return;
  const favTab = document.querySelector('.tab[data-tab="favorites"]');
  if (favTab && !favTab.classList.contains("active")) favTab.click();
  requestAnimationFrame(() => {
    const safe = (window.CSS && CSS.escape) ? CSS.escape(url) : url.replace(/"/g, '\\"');
    const card = document.querySelector(`#favorites-list .station[data-url="${safe}"]`);
    if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
  });
};

$("#next-btn").addEventListener("click", async () => {
  const sel = selectedDest();
  if (!sel) return;
  try {
    if (state.shuffle) await api.destRandom(sel.id);
    else await api.destNext(sel.id);
    await refreshDestinations();
    scrollToPlayingFav();
  } catch (err) { alert(err.message); }
});

$("#prev-btn").addEventListener("click", async () => {
  const sel = selectedDest();
  if (!sel) return;
  try {
    await api.destPrev(sel.id);
    await refreshDestinations();
    scrollToPlayingFav();
  } catch (err) { alert(err.message); }
});

$("#discover-btn").addEventListener("click", async () => {
  const sel = selectedDest();
  if (!sel) return;
  try { await api.destDiscover(sel.id); refreshDestinations(); }
  catch (err) { alert(err.message); }
});

// Volume slider -- update live on `input` (every pixel of drag), not just
// on `change` (release). Optimistic local state plus a "pending" guard so
// the periodic poll doesn't snap the slider back to the server's stale
// value between drag and the server confirming the new one.
let volTimer = null;
const onVolSlider = (e) => {
  const v = parseInt(e.target.value, 10);
  $("#vol-val").textContent = v;
  setVolumeIcon(v);
  const sel = selectedDest();
  if (!sel) return;
  // Optimistic in-memory update + mark as a pending local write.
  sel.volume = v;
  state.pending[sel.id + ".volume"] = { value: v, ts: Date.now() };
  // Mirror to the local <audio> element immediately if this device owns
  // the destination -- the next applyLocalAudio() pass uses the same
  // server value, so we must update locally before that fires.
  if (sel.id === state.myId) {
    const a = $("#phone-audio");
    if (a) a.volume = Math.max(0, Math.min(1, v / 100));
  }
  // Debounced server send -- still throttled so we don't flood MPD with
  // dozens of setvol calls during a drag.
  clearTimeout(volTimer);
  volTimer = setTimeout(() => api.destVolume(sel.id, v).catch(console.error), 100);
};
$("#vol-slider").addEventListener("input", onVolSlider);
$("#vol-slider").addEventListener("change", onVolSlider);
$("#vol-icon").addEventListener("click", async () => {
  const slider = $("#vol-slider");
  const current = parseInt(slider.value, 10);
  const target = current === 0 ? (state.lastVolume || 50) : 0;
  if (current !== 0) state.lastVolume = current;
  slider.value = target;
  $("#vol-val").textContent = target;
  setVolumeIcon(target);
  const sel = selectedDest();
  if (sel) try { await api.destVolume(sel.id, target); } catch (err) { console.error(err); }
});

// Shuffle
const applyShuffle = (on) => {
  state.shuffle = !!on;
  try { localStorage.setItem("radio.shuffle", state.shuffle ? "1" : "0"); } catch {}
  const btn = $("#shuffle-btn");
  btn.setAttribute("aria-pressed", state.shuffle ? "true" : "false");
  btn.title = state.shuffle ? "Shuffle on — next plays a random favorite (X)" : "Shuffle favorites (X)";
};
try { applyShuffle(localStorage.getItem("radio.shuffle") === "1"); } catch {}
$("#shuffle-btn").addEventListener("click", () => applyShuffle(!state.shuffle));

// --- Tabs ----------------------------------------------------------------

$$(".tab").forEach((t) => {
  t.addEventListener("click", () => {
    $$(".tab").forEach((x) => x.classList.remove("active"));
    $$(".tab-panel").forEach((x) => x.classList.remove("active"));
    t.classList.add("active");
    $("#" + t.dataset.tab).classList.add("active");
  });
});

// --- Search --------------------------------------------------------------

let searchTimer = null, searchSeq = 0;
$("#search-input").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  const q = e.target.value.trim();
  if (!q) {
    state.searchResults = [];
    $("#search-results").innerHTML = '<div class="empty">Start typing to search Radio Browser (~50k stations).</div>';
    return;
  }
  $("#search-results").innerHTML = '<div class="loading">Searching</div>';
  const seq = ++searchSeq;
  searchTimer = setTimeout(async () => {
    try {
      const results = await api.search(q);
      if (seq !== searchSeq) return;
      state.searchResults = Array.isArray(results) ? results : [];
      renderSearch();
    } catch (err) {
      if (seq !== searchSeq) return;
      $("#search-results").innerHTML = `<div class="empty">Search failed: ${escapeHtml(err.message)}</div>`;
    }
  }, 350);
});

// --- Station card click delegation --------------------------------------

document.addEventListener("click", async (e) => {
  const actionBtn = e.target.closest("[data-action]");
  const stationEl = e.target.closest(".station");
  if (!stationEl) return;
  const url = stationEl.dataset.url;
  const id = stationEl.dataset.id;

  if (actionBtn) {
    e.stopPropagation();
    if (actionBtn.dataset.action === "fav") {
      const fav = state.favorites.find((f) => f.url === url);
      if (fav) {
        try {
          const r = await api.removeFavorite(fav.id);
          state.favorites = r.favorites || [];
          const favCard = document.querySelector(`#favorites-list .station[data-url="${CSS.escape(url)}"]`);
          if (favCard) favCard.remove();
          if (!state.favorites.length) {
            $("#favorites-list").innerHTML = '<div class="empty">No favorites yet. Star a station from search to add it here.</div>';
          }
          const searchCard = document.querySelector(`#search-results .station[data-url="${CSS.escape(url)}"]`);
          if (searchCard) updateStarButton(searchCard, false);
          updateFavCount();
        } catch (err) { console.error(err); }
      } else {
        const station = state.searchResults.find((s) => s.url === url);
        if (!station) return;
        try {
          const r = await api.addFavorite(station);
          if (r.favorites) state.favorites = r.favorites;
          updateStarButton(stationEl, true);
          renderFavorites();
        } catch (err) { console.error(err); }
      }
    }
    return;
  }

  // Plain station click = play on selected destination.
  const station = state.favorites.find((f) => f.url === url) || state.searchResults.find((s) => s.url === url);
  if (!station) return;

  // For iOS: prime the audio element synchronously in the click context
  // if the selected destination is THIS device. Subsequent programmatic
  // plays are allowed once primed.
  const sel = selectedDest();
  if (sel && sel.id === state.myId) {
    const audio = $("#phone-audio");
    audio.src = station.url;
    audio.load();
    const p = audio.play();
    if (p && p.then) p.then(() => { state.audioPrimed = true; }).catch((err) => clog("audio-prime-fail", { name: err.name }));
  }

  playStationOnSelected(station);
});

// --- Destination menu ---------------------------------------------------

const toggleDestMenu = (open) => {
  const menu = $("#dest-menu");
  const btn = $("#dest-btn");
  if (!menu) return;
  const isOpen = menu.classList.contains("open");
  const shouldOpen = typeof open === "boolean" ? open : !isOpen;
  menu.classList.toggle("open", shouldOpen);
  btn.setAttribute("aria-expanded", shouldOpen ? "true" : "false");
};

$("#dest-btn").addEventListener("click", (e) => {
  e.stopPropagation();
  toggleDestMenu();
});

document.addEventListener("click", (e) => {
  // Close menu when clicking elsewhere.
  if (!e.target.closest("#dest-menu-wrap") && !e.target.closest("#dest-btn")) {
    toggleDestMenu(false);
  }
  // Selecting a destination.
  const item = e.target.closest(".dest-item");
  if (item) {
    e.stopPropagation();
    const id = item.dataset.destId;
    state.selectedDestId = id;
    try { localStorage.setItem("radio.selected_dest", id); } catch {}
    toggleDestMenu(false);
    renderDestDropdown();
    renderDestButton();
    renderPlayer();
    applyLocalAudio(myDest());
  }
});

// Rename own device.
$("#rename-btn").addEventListener("click", () => {
  const next = prompt("Name this device:", state.myName);
  if (next && next.trim()) {
    state.myName = next.trim().slice(0, 50);
    try { localStorage.setItem("radio.device_name", state.myName); } catch {}
    heartbeat();
    refreshDestinations();
  }
});

// --- Keyboard shortcuts -------------------------------------------------

document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
  if (e.key === " ") { e.preventDefault(); $("#play-btn").click(); }
  else if (e.key === "ArrowRight") { e.preventDefault(); $("#next-btn").click(); }
  else if (e.key === "ArrowLeft") { e.preventDefault(); $("#prev-btn").click(); }
  else if (e.key === "ArrowUp") {
    e.preventDefault();
    const v = Math.min(100, parseInt($("#vol-slider").value, 10) + 5);
    $("#vol-slider").value = v; $("#vol-val").textContent = v; setVolumeIcon(v);
    const sel = selectedDest();
    if (sel) api.destVolume(sel.id, v).catch(console.error);
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    const v = Math.max(0, parseInt($("#vol-slider").value, 10) - 5);
    $("#vol-slider").value = v; $("#vol-val").textContent = v; setVolumeIcon(v);
    const sel = selectedDest();
    if (sel) api.destVolume(sel.id, v).catch(console.error);
  } else if (e.key === "/" || e.key === "s") {
    e.preventDefault();
    const searchTab = document.querySelector('.tab[data-tab="search"]');
    if (searchTab && !searchTab.classList.contains("active")) searchTab.click();
    $("#search-input").focus();
  } else if (e.key === "m" || e.key === "M") {
    e.preventDefault(); $("#discover-btn").click();
  } else if (e.key === "x" || e.key === "X") {
    e.preventDefault(); $("#shuffle-btn").click();
  } else if (e.key === "d" || e.key === "D") {
    e.preventDefault(); toggleDestMenu();
  }
});

// --- Audio element event diagnostics -----------------------------------

(() => {
  const a = $("#phone-audio");
  if (!a) return;
  ["play", "playing", "pause", "stalled", "waiting", "error", "abort", "canplay", "loadstart", "ended"]
    .forEach((ev) => a.addEventListener(ev, () => {
      const detail = { paused: a.paused, readyState: a.readyState, networkState: a.networkState };
      if (ev === "error" && a.error) detail.error = { code: a.error.code, message: a.error.message };
      clog("audio-" + ev, detail);
    }));
  // Keep the MediaSession playback state synced so the lock-screen icon
  // shows play vs. pause correctly.
  a.addEventListener("play", () => { try { navigator.mediaSession.playbackState = "playing"; } catch {} });
  a.addEventListener("pause", () => { try { navigator.mediaSession.playbackState = "paused"; } catch {} });
  a.addEventListener("ended", () => { try { navigator.mediaSession.playbackState = "none"; } catch {} });
})();

// --- iOS / Android lock-screen media controls --------------------------
// The Media Session API surfaces play / pause / prev / next as native
// system controls (lock screen, Control Center, AirPods double-tap, etc.).
// Requires that audio.play() has succeeded once on this device for iOS to
// hook them up. After that, the system controls drive our local audio
// AND the server-side destination state.

const markMediaSessionLive = () => {
  // Tell iOS this is a live stream with no timeline. Without this, Safari
  // decides the lock-screen controls based on `audio.duration` -- and for
  // <audio> on a streaming MP3 it picks ±10 s seek. With duration=0 the
  // system surfaces the prev/next track controls instead.
  if (!("mediaSession" in navigator) || !navigator.mediaSession.setPositionState) return;
  try {
    navigator.mediaSession.setPositionState({ duration: 0, position: 0, playbackRate: 1 });
  } catch {}
};

const updateMediaSession = () => {
  if (!("mediaSession" in navigator)) return;
  const me = myDest();
  const s = me?.station;
  if (!s || !s.url) {
    try {
      navigator.mediaSession.metadata = null;
      navigator.mediaSession.playbackState = "none";
    } catch {}
    return;
  }
  const subtitle = [s.country, s.tag].filter(Boolean).join(" · ") || "Live radio";
  const trackTitle = state.nowPlaying[s.url];
  // Absolute URL is required by MediaSession for system fetching.
  const logo = logoUrl(s);
  const artworkUrl = logo ? `${location.origin}${logo}` : "";
  const artwork = artworkUrl ? [
    { src: artworkUrl, sizes: "96x96",  type: "image/png" },
    { src: artworkUrl, sizes: "192x192", type: "image/png" },
    { src: artworkUrl, sizes: "512x512", type: "image/png" },
  ] : [];
  try {
    navigator.mediaSession.metadata = new MediaMetadata({
      // When we have ICY metadata, surface the track as the title and the
      // station as the artist -- matches how iOS shows music in Now Playing.
      title:  trackTitle || s.name || extractHost(s.url),
      artist: trackTitle ? (s.name || subtitle) : subtitle,
      album:  me.name || "Radio",
      artwork,
    });
  } catch {}
  markMediaSessionLive();
};

// iOS 17.5+ exposes navigator.audioSession.type. Setting it to "playback"
// tells the OS this tab is a media-playback app, which helps iOS pick our
// MediaSession for the lock-screen Now Playing widget instead of another
// installed PWA's (e.g. a PBX/VoIP one that may have last claimed it).
const claimAudioSession = () => {
  try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch {}
};

const installMediaSession = () => {
  if (!("mediaSession" in navigator)) return;
  claimAudioSession();
  const a = $("#phone-audio");
  try {
    navigator.mediaSession.setActionHandler("play", async () => {
      if (a && a.paused && a.src) a.play().catch(() => {});
      const me = myDest();
      if (me && !me.playing) {
        try { await api.destToggle(state.myId); refreshDestinations(); } catch {}
      }
    });
    navigator.mediaSession.setActionHandler("pause", async () => {
      if (a) stopStream(a);
      const me = myDest();
      if (me && me.playing) {
        try { await api.destToggle(state.myId); refreshDestinations(); } catch {}
      }
    });
    navigator.mediaSession.setActionHandler("previoustrack", async () => {
      try { await api.destPrev(state.myId); await refreshDestinations(); scrollToPlayingFav(); } catch {}
    });
    navigator.mediaSession.setActionHandler("nexttrack", async () => {
      try {
        if (state.shuffle) await api.destRandom(state.myId);
        else await api.destNext(state.myId);
        await refreshDestinations();
        scrollToPlayingFav();
      } catch {}
    });
    // stop = let go of the audio entirely (lock-screen X / earbud long-press).
    navigator.mediaSession.setActionHandler("stop", () => {
      if (a) stopStream(a);
      const me = myDest();
      if (me && me.playing) api.destToggle(state.myId).catch(() => {});
    });
    // iOS Safari's default for <audio> is to expose 10-second skip
    // buttons (seekbackward/seekforward). Setting those handlers to null
    // declares them unsupported, so iOS falls back to showing the
    // previoustrack/nexttrack buttons instead -- which is what we want
    // for radio (no rewind on a live stream).
    for (const a of ["seekbackward", "seekforward", "seekto"]) {
      try { navigator.mediaSession.setActionHandler(a, null); } catch {}
    }
  } catch (e) { clog("media-session-install-fail", { message: String(e) }); }
};

// --- Boot ----------------------------------------------------------------

// When the PWA returns to the foreground after being backgrounded, another
// app (or another PWA on this device) may have claimed the iOS Now Playing
// widget. Re-assert our handlers and metadata so the lock-screen shows our
// station + prev/next instead of routing the user to whichever PWA last
// played audio.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    claimAudioSession();
    installMediaSession();
    updateMediaSession();
  }
});

// Poll the ICY track title for the currently selected destination's
// station. Server caches per-URL for 8s so this is cheap. We poll every
// 12s + once on any selection change.
const refreshNowPlaying = async () => {
  const sel = selectedDest();
  const url = sel?.playing ? sel.station?.url : "";
  if (!url) return;
  try {
    const r = await api.nowPlaying(url);
    if (r && r.title) state.nowPlaying[url] = r.title;
    else delete state.nowPlaying[url];
    renderPlayer();
    updateMediaSession();
  } catch { /* ignore */ }
};

(async () => {
  populateIconSlots();
  claimAudioSession();
  installMediaSession();
  // Immediately render skeleton so the user sees something.
  renderDestButton();
  await refreshFavorites();
  await refreshDestinations();
  refreshNowPlaying();
  // Register this device with the server right away.
  heartbeat();
  setInterval(refreshDestinations, 2500);
  setInterval(() => heartbeat(), 5000);
  setInterval(refreshNowPlaying, 12000);
})();
