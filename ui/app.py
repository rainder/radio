"""Minimal radio UI backend: search via Radio Browser, manage favorites,
control MPD playback. Exposes a small JSON API consumed by static/app.js."""
from __future__ import annotations

import functools
import hashlib
import json
import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Lock
from urllib.parse import urljoin, urlparse

import requests
from flask import Flask, Response, abort, jsonify, request, send_from_directory
from mpd import MPDClient, ConnectionError as MPDConnectionError
from PIL import Image, ImageDraw

from popularity import DwellTracker, credit_play, sort_by_popularity

# --- Configuration ----------------------------------------------------------

MPD_HOST = os.environ.get("MPD_HOST", "mpd")
MPD_PORT = int(os.environ.get("MPD_PORT", "6600"))
MPD_TIMEOUT = float(os.environ.get("MPD_TIMEOUT", "5"))
FAVORITES_PATH = Path(os.environ.get("FAVORITES_PATH", "/data/favorites.json"))
FAVORITES_PATH.parent.mkdir(parents=True, exist_ok=True)

# Radio Browser is round-robin DNS; "all.api.radio-browser.info" returns any
# server. The "User-Agent" header is required by their politeness policy.
RB_BASE = "https://all.api.radio-browser.info"
RB_HEADERS = {"User-Agent": "radio-ui/1.0 (+local)"}
RB_TIMEOUT = 10

# python-mpd2's MPDClient is not thread-safe; serialize all access through a
# single lock and open a fresh connection per request. Cheap on a local docker
# bridge network and avoids stale-socket headaches with mpd's idle protocol.
_mpd_lock = Lock()


def mpd_call(fn):
    """Run fn(client) with a freshly opened MPD connection."""
    with _mpd_lock:
        client = MPDClient()
        client.timeout = MPD_TIMEOUT
        try:
            client.connect(MPD_HOST, MPD_PORT)
        except (OSError, MPDConnectionError) as e:
            raise RuntimeError(f"cannot reach MPD at {MPD_HOST}:{MPD_PORT}: {e}") from e
        try:
            return fn(client)
        finally:
            try:
                client.close()
            except Exception:
                pass
            try:
                client.disconnect()
            except Exception:
                pass


# --- Favorites persistence --------------------------------------------------

_favs_lock = Lock()
_dwell_tracker = DwellTracker()


def _credit_if_due(did: str, url: str, playing: bool) -> None:
    """Tracker observe + persist-on-credit. Safe to call on every state read."""
    if not did:
        return
    now = time.time()
    with _favs_lock:
        favs = _load_favorites_raw()
        index = {f["url"]: f for f in favs}
        credited = _dwell_tracker.observe(
            did, url=url or "", playing=playing, now=now,
            fav_for_url=index.get,
        )
        if credited:
            _save_favorites_unlocked(favs)


def _fill_defaults(fav: dict) -> dict:
    """Ensure popularity fields exist. Mutates and returns fav."""
    if "score" not in fav or not isinstance(fav.get("score"), (int, float)):
        fav["score"] = 0.0
    else:
        fav["score"] = float(fav["score"])
    if "last_played" not in fav or not isinstance(fav.get("last_played"), (int, float)):
        fav["last_played"] = 0
    else:
        fav["last_played"] = float(fav["last_played"])
    return fav


def _load_favorites_raw() -> list[dict]:
    """Disk -> list of fav dicts with defaults filled. No sort. No lock."""
    if not FAVORITES_PATH.exists():
        return []
    try:
        with FAVORITES_PATH.open() as f:
            data = json.load(f)
        favs = data.get("favorites", []) if isinstance(data, dict) else data
        return [_fill_defaults(f) for f in favs if isinstance(f, dict) and f.get("url")]
    except (OSError, json.JSONDecodeError):
        return []


def load_favorites() -> list[dict]:
    """Return the favorites list sorted by recency-weighted popularity."""
    with _favs_lock:
        favs = _load_favorites_raw()
    return sort_by_popularity(favs, now=time.time())


def _save_favorites_unlocked(favs: list[dict]) -> None:
    tmp = FAVORITES_PATH.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump({"favorites": favs}, f, indent=2, ensure_ascii=False)
    tmp.replace(FAVORITES_PATH)


def save_favorites(favs: list[dict]) -> None:
    with _favs_lock:
        _save_favorites_unlocked(favs)


# --- App --------------------------------------------------------------------

app = Flask(__name__, static_folder="static", static_url_path="/static")


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/favicon.ico")
def favicon():
    # Browsers ask for this on every page; redirect to the smallest PNG we
    # already generate for the PWA icons rather than returning 204.
    return Response(_render_icon(64), mimetype="image/png")


@app.route("/api/clientlog", methods=["POST"])
def api_clientlog():
    """Diagnostic sink for client-side events (audio errors, gesture failures)
    so we can see what's happening on a remote iPhone without devtools."""
    data = request.get_json(silent=True) or {}
    app.logger.warning("CLIENTLOG %s", data)
    return ("", 204)


# --- PWA icon generation -------------------------------------------------
# We render PNG icons on the fly with Pillow so the repo doesn't carry
# binary blobs. Sizes are cached in memory; LRU caps total residence at
# ~a megabyte for the largest sizes.

@functools.lru_cache(maxsize=16)
def _render_icon(size: int) -> bytes:
    img = Image.new("RGBA", (size, size), (21, 24, 29, 255))
    draw = ImageDraw.Draw(img)
    cx = cy = size / 2
    r = size * 0.38
    # Accent-coloured disc.
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(78, 175, 110, 255))
    # White play triangle, offset slightly right for visual balance.
    t = r * 0.55
    draw.polygon(
        [
            (cx - t * 0.32, cy - t),
            (cx + t * 0.95, cy),
            (cx - t * 0.32, cy + t),
        ],
        fill=(255, 255, 255, 255),
    )
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


_ICON_SIZES = {64, 152, 167, 180, 192, 256, 384, 512}


@app.route("/icon-<int:size>.png")
def app_icon(size: int):
    if size not in _ICON_SIZES:
        abort(404)
    return Response(_render_icon(size), mimetype="image/png")


@app.route("/manifest.webmanifest")
def manifest():
    return send_from_directory(
        "static", "manifest.webmanifest", mimetype="application/manifest+json"
    )


# --- Logo proxy / cache --------------------------------------------------
# Radio Browser's `favicon` field is often a tiny (16-64px) image that
# pixelates badly when scaled to the desktop card view. This endpoint
# fetches a *better* logo for a station -- by scraping the homepage for
# <link rel="apple-touch-icon"> and og:image, then falling back to the
# Radio Browser favicon and /favicon.ico -- and caches the chosen image to
# disk so subsequent loads are instant and offline-safe.

LOGO_CACHE_DIR = Path(os.environ.get("LOGO_CACHE_DIR", "/data/logos"))
LOGO_CACHE_DIR.mkdir(parents=True, exist_ok=True)

_LOGO_UA = "Mozilla/5.0 (compatible; radio-ui/1.0)"
_LOGO_HEADERS = {"User-Agent": _LOGO_UA, "Accept": "image/*,*/*"}

# Bump this if the resolution strategy changes, to invalidate older cache
# entries on next request rather than serving a known-worse logo.
_LOGO_CACHE_VERSION = "v7"

# If the station's own homepage gives us a square image at least this many
# pixels, we treat it as authoritative and skip TuneIn search entirely --
# TuneIn entries are user-submitted and can be outdated when a station has
# rebranded its current website.
_LOGO_HOMEPAGE_GOOD_ENOUGH_PIXELS = 150 * 150

# When a candidate yields a square image of at least this many pixels we
# stop trying further sources -- it's already big enough for a 200px card
# at 2x retina.
_LOGO_GOOD_ENOUGH_PIXELS = 256 * 256

# Aspect ratio (long side / short side) below which an image is considered
# "square enough" to be a logo. og:image is often 16:9 or 3:2 banner art
# that we don't want even when it's big.
_LOGO_MAX_ASPECT = 1.18


def _logo_cache_key(station_id: str, favicon: str, homepage: str, name: str = "") -> str:
    seed = "|".join([_LOGO_CACHE_VERSION, station_id or "", favicon or "", homepage or "", name or ""])
    return hashlib.sha1(seed.encode()).hexdigest()[:24]


# --- TuneIn logo upgrades ------------------------------------------------
# Radio Browser's `favicon` field for many stations is the small "q" variant
# of a TuneIn CDN logo. TuneIn serves three sizes from the same path:
#   ...sXXXXXq.png  ~60x60   (q = small square)
#   ...sXXXXXd.png  ~145x145 (d = default / medium)
#   ...sXXXXXg.png  ~300x300 (g = giant / large)
# For paths like /sXXXX/images/logoq.jpg, the same q/d/g convention applies.
# We try the larger variants first, then fall back.
_TUNEIN_HOST_LOGOS = re.compile(r"^(https?://cdn-radiotime-logos\.tunein\.com/s\d+)q(\.\w+)$", re.IGNORECASE)
_TUNEIN_HOST_PROFILES = re.compile(r"^(https?://cdn-profiles\.tunein\.com/s\d+/images/logo)q(\.\w+)$", re.IGNORECASE)


def _upgrade_tunein_url(url: str) -> list[str]:
    """If `url` is a small TuneIn logo, return larger-variant candidates."""
    if not url:
        return []
    m = _TUNEIN_HOST_LOGOS.match(url)
    if m:
        return [f"{m.group(1)}g{m.group(2)}", f"{m.group(1)}d{m.group(2)}"]
    m = _TUNEIN_HOST_PROFILES.match(url)
    if m:
        return [f"{m.group(1)}g{m.group(2)}", f"{m.group(1)}d{m.group(2)}"]
    return []


def _search_tunein(name: str, country: str = "") -> list[str]:
    """Hit TuneIn's OPML search endpoint by station name. Returns a list of
    candidate logo URLs (each already upgraded to its largest variant where
    applicable)."""
    if not name:
        return []
    try:
        r = requests.get(
            "https://opml.radiotime.com/Search.ashx",
            params={"query": name, "render": "json"},
            timeout=3,
            headers={"User-Agent": _LOGO_UA, "Accept": "application/json,text/xml,*/*"},
        )
        if r.status_code != 200:
            return []
        try:
            data = r.json()
        except (ValueError, TypeError):
            return []
    except requests.RequestException:
        return []

    name_lower = name.lower()
    country_lower = (country or "").lower()
    out: list[tuple[int, str]] = []
    for item in (data.get("body") or [])[:8]:
        if item.get("type") != "audio":
            continue
        img = item.get("image")
        if not img:
            continue
        # Score by text match so the *right* station floats up. TuneIn
        # search will happily return a Mexican station for "Val 202" if we
        # don't filter.
        score = 0
        item_text = (item.get("text") or "").lower()
        item_subtext = (item.get("subtext") or "").lower()
        if item_text == name_lower:
            score += 10
        elif name_lower in item_text:
            score += 5
        if country_lower and country_lower in item_subtext:
            score += 3
        out.append((score, img))

    out.sort(key=lambda c: c[0], reverse=True)
    candidates: list[str] = []
    for _, img in out[:3]:
        candidates.extend(_upgrade_tunein_url(img))
        candidates.append(img)
    return candidates


def _logo_cache_paths(key: str) -> tuple[Path, Path]:
    return LOGO_CACHE_DIR / key, LOGO_CACHE_DIR / f"{key}.mime"


def _read_cached_logo(key: str):
    """Return (bytes, mime). Special: a 0-byte cached file means "tried
    and found nothing" -- the caller serves a 404 fast without re-running
    the candidate chain."""
    data_path, mime_path = _logo_cache_paths(key)
    if not data_path.exists():
        return None, None
    try:
        size = data_path.stat().st_size
    except OSError:
        return None, None
    if size == 0:
        return b"", "none"
    mime = "image/png"
    try:
        if mime_path.exists():
            mime = mime_path.read_text().strip() or "image/png"
    except OSError:
        pass
    try:
        return data_path.read_bytes(), mime
    except OSError:
        return None, None


def _write_cached_negative(key: str) -> None:
    data_path, _ = _logo_cache_paths(key)
    try:
        data_path.write_bytes(b"")
    except OSError:
        pass


def _write_cached_logo(key: str, data: bytes, mime: str) -> None:
    data_path, mime_path = _logo_cache_paths(key)
    try:
        tmp = data_path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(data_path)
        mime_path.write_text(mime)
    except OSError as e:
        app.logger.warning("logo cache write failed: %s", e)


def _find_homepage_logos(homepage_url: str) -> list[str]:
    """Parse homepage HTML for icon links, ordered roughly largest first."""
    try:
        r = requests.get(homepage_url, timeout=3, allow_redirects=True,
                         headers={"User-Agent": _LOGO_UA, "Accept": "text/html,*/*"})
        if r.status_code != 200:
            return []
        html = r.text[:200_000]
    except requests.RequestException:
        return []

    base = r.url
    found: list[tuple[int, str]] = []

    for m in re.finditer(r"<link\b([^>]*)>", html, re.IGNORECASE):
        attrs = m.group(1)
        if not re.search(r'rel\s*=\s*["\'][^"\']*icon[^"\']*["\']', attrs, re.IGNORECASE):
            continue
        href_m = re.search(r'href\s*=\s*["\']([^"\']+)["\']', attrs, re.IGNORECASE)
        if not href_m:
            continue
        href = href_m.group(1).strip()
        size = 0
        sizes_m = re.search(r'sizes\s*=\s*["\']([^"\']+)["\']', attrs, re.IGNORECASE)
        if sizes_m:
            try: size = int(sizes_m.group(1).split("x")[0])
            except ValueError: size = 0
        # Apple touch icons are typically 180x180 even when no sizes attr.
        if "apple" in attrs.lower() and size == 0:
            size = 180
        found.append((size, urljoin(base, href)))

    for pat in (
        r'<meta\s+(?:property|name)\s*=\s*["\']og:image(?::secure_url)?["\']\s+content\s*=\s*["\']([^"\']+)["\']',
        r'<meta\s+(?:property|name)\s*=\s*["\']twitter:image["\']\s+content\s*=\s*["\']([^"\']+)["\']',
    ):
        m = re.search(pat, html, re.IGNORECASE)
        if m:
            found.append((300, urljoin(base, m.group(1))))

    found.sort(key=lambda c: c[0], reverse=True)
    return [u for _, u in found]


def _fetch_image_bytes(url: str):
    try:
        r = requests.get(url, timeout=2.5, allow_redirects=True, headers=_LOGO_HEADERS)
    except requests.RequestException:
        return None, None
    if r.status_code != 200:
        return None, None
    ct = (r.headers.get("content-type") or "").lower().split(";")[0].strip()
    # Some servers send the .ico with octet-stream; accept it.
    if not (ct.startswith("image/") or ct == "application/octet-stream"):
        return None, None
    if len(r.content) < 200:  # 1x1 transparent placeholders
        return None, None
    return r.content, ct or "image/png"


def _normalize_image(data: bytes, max_dim: int = 512):
    """Re-encode raw image bytes to a single normalized format and report
    the source dimensions. SVGs pass through unchanged. Returns
    (bytes, mime, (width, height))."""
    head = data.lstrip()[:64]
    if head.startswith(b"<svg") or head.startswith(b"<?xml"):
        # Treat SVGs as a large square so they pass both pixel-count and
        # aspect tests in the caller.
        return data, "image/svg+xml", (512, 512)
    try:
        img = Image.open(BytesIO(data))
        img.load()
        w, h = img.width, img.height
        # Convert palette / CMYK / etc. to RGBA so PNG output stays clean.
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA")
        if img.width > max_dim or img.height > max_dim:
            img.thumbnail((max_dim, max_dim), Image.LANCZOS)
        buf = BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "image/png", (w, h)
    except Exception:
        # PIL choked; treat as 1x1 so a real image elsewhere in the chain
        # will outrank this.
        return data, "image/png", (1, 1)


def _try_logo_candidates(urls: list[str], limit: int = 5,
                         best_sq=None, best_any=None):
    """Iterate URLs, fetch+decode each, and keep the best square and best
    non-square images seen so far. Caller can chain phases by passing the
    previous bests back in. Returns (best_sq, best_any) tuples of
    (bytes, mime, pixels) or None."""
    seen: set[str] = set()
    for url in urls:
        if not url or url in seen:
            continue
        seen.add(url)
        if len(seen) > limit:
            break
        data, _mime = _fetch_image_bytes(url)
        if not data:
            continue
        norm_data, norm_mime, (w, h) = _normalize_image(data)
        if w <= 0 or h <= 0:
            continue
        pixels = w * h
        aspect = max(w / h, h / w)
        if aspect <= _LOGO_MAX_ASPECT:
            if best_sq is None or pixels > best_sq[2]:
                best_sq = (norm_data, norm_mime, pixels)
            if best_sq[2] >= _LOGO_GOOD_ENOUGH_PIXELS:
                break
        else:
            if best_any is None or pixels > best_any[2]:
                best_any = (norm_data, norm_mime, pixels)
    return best_sq, best_any


@app.route("/api/logo")
def api_logo():
    station_id = (request.args.get("id") or "").strip()
    favicon = (request.args.get("favicon") or "").strip()
    homepage = (request.args.get("homepage") or "").strip()
    name = (request.args.get("name") or "").strip()
    country = (request.args.get("country") or "").strip()
    if not (station_id or favicon or homepage or name):
        abort(404)

    key = _logo_cache_key(station_id, favicon, homepage, name)
    cached, cached_mime = _read_cached_logo(key)
    if cached is not None:
        if cached_mime == "none":
            # Previously tried and found nothing -- fail fast so the gunicorn
            # thread pool doesn't get tied up rediscovering the same dead end.
            abort(404)
        return Response(cached, mimetype=cached_mime, headers={
            "Cache-Control": "public, max-age=2592000, immutable",
        })

    # Two-phase resolution:
    #
    # PHASE 1 -- authoritative sources:
    #   1A. If the Radio Browser favicon IS a TuneIn CDN URL, that's a
    #       confirmed station mapping. Upgrade q -> g/d for size and trust
    #       it (BBC Radio 1, RTV SLO, etc. all fall here).
    #   1B. Station's own homepage. apple-touch-icon and sized rel=icon
    #       point at the station's CURRENT branding. If they give a
    #       reasonable square logo we trust it over TuneIn *search*,
    #       because TuneIn search entries are user-submitted and can
    #       become stale after a station rebrands its website.
    #
    # PHASE 2 -- fallbacks (TuneIn search + original favicon + favicon.ico).
    # Only runs when phase 1 didn't expose a usable square logo.
    phase1: list[str] = []
    if favicon:
        phase1.extend(_upgrade_tunein_url(favicon))
    if homepage:
        phase1.extend(_find_homepage_logos(homepage))
        try:
            u = urlparse(homepage)
            base = f"{u.scheme}://{u.netloc}"
            for path in (
                "/apple-touch-icon-180x180.png",
                "/apple-touch-icon-152x152.png",
                "/apple-touch-icon.png",
                "/apple-touch-icon-precomposed.png",
            ):
                phase1.append(base + path)
        except Exception:
            pass

    best_sq, best_any = _try_logo_candidates(phase1, limit=6)

    homepage_good = best_sq is not None and best_sq[2] >= _LOGO_HOMEPAGE_GOOD_ENOUGH_PIXELS

    if not homepage_good:
        phase2: list[str] = []
        if favicon:
            phase2.append(favicon)
        if name:
            phase2.extend(_search_tunein(name, country))
        if homepage:
            try:
                u = urlparse(homepage)
                phase2.append(f"{u.scheme}://{u.netloc}/favicon.ico")
            except Exception:
                pass
        best_sq, best_any = _try_logo_candidates(
            phase2, limit=5, best_sq=best_sq, best_any=best_any,
        )

    chosen = best_sq or best_any
    if chosen:
        data, mime, _ = chosen
        _write_cached_logo(key, data, mime)
        return Response(data, mimetype=mime, headers={
            "Cache-Control": "public, max-age=2592000, immutable",
        })

    # Nothing worked -- record a negative entry so subsequent requests for
    # this station return 404 in microseconds instead of re-running the
    # whole candidate chain.
    _write_cached_negative(key)
    abort(404)


# --- Search -----------------------------------------------------------------

# A single text box should match across station name, country, and tag/genre.
# Radio Browser's /search endpoint only matches within one field per request,
# so we fan out three concurrent requests and merge. Without this the user
# can't find "Lithuania", "jazz", or any country/genre by typing it.
_SEARCH_FIELDS = ("name", "country", "tag")
_PER_FIELD_LIMIT = 30
_MERGED_LIMIT = 50
_SEARCH_POOL = ThreadPoolExecutor(max_workers=len(_SEARCH_FIELDS))


def _search_field(field: str, q: str) -> list[dict]:
    try:
        r = requests.get(
            f"{RB_BASE}/json/stations/search",
            params={
                field: q,
                "limit": _PER_FIELD_LIMIT,
                "order": "votes",
                "reverse": "true",
                "hidebroken": "true",
            },
            headers=RB_HEADERS,
            timeout=RB_TIMEOUT,
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        app.logger.warning("radio-browser search field=%s failed: %s", field, e)
        return []


@app.route("/api/search")
def api_search():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify([])

    batches = list(_SEARCH_POOL.map(lambda f: _search_field(f, q), _SEARCH_FIELDS))

    seen: set[str] = set()
    merged: list[dict] = []
    for batch in batches:
        for s in batch:
            sid = s.get("stationuuid")
            url = s.get("url_resolved") or s.get("url")
            if sid and url and sid not in seen:
                seen.add(sid)
                merged.append(s)

    merged.sort(key=lambda s: int(s.get("votes") or 0), reverse=True)
    return jsonify([_trim(s) for s in merged[:_MERGED_LIMIT]])


def _trim(s: dict) -> dict:
    """Project a Radio Browser station to just the fields the UI uses."""
    tags = s.get("tags") or ""
    first_tag = tags.split(",")[0].strip() if tags else ""
    return {
        "id": s.get("stationuuid") or s.get("url_resolved") or s.get("url"),
        "name": s.get("name") or "(unnamed)",
        "url": s.get("url_resolved") or s.get("url"),
        "country": s.get("country") or s.get("countrycode") or "",
        "codec": (s.get("codec") or "").upper(),
        "bitrate": int(s.get("bitrate") or 0),
        "tag": first_tag,
        "favicon": s.get("favicon") or "",
        # Homepage doubles as a favicon source: about half of Radio Browser
        # stations have an empty `favicon` field but most have a homepage,
        # and most sites have a /favicon.ico. The UI uses this as a fallback.
        "homepage": s.get("homepage") or "",
        "votes": int(s.get("votes") or 0),
    }


# --- Favorites --------------------------------------------------------------


@app.route("/api/favorites", methods=["GET"])
def api_list_favorites():
    return jsonify(load_favorites())


@app.route("/api/favorites", methods=["POST"])
def api_add_favorite():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    name = (data.get("name") or "").strip()
    if not url or not name:
        return jsonify({"error": "name and url required"}), 400

    favs = load_favorites()
    if any(f["url"] == url for f in favs):
        return jsonify({"status": "already_present", "favorites": favs})

    favs.append(
        {
            "id": data.get("id") or url,
            "name": name,
            "url": url,
            "country": data.get("country") or "",
            "codec": (data.get("codec") or "").upper(),
            "bitrate": int(data.get("bitrate") or 0),
            "tag": data.get("tag") or "",
            "favicon": data.get("favicon") or "",
            "homepage": data.get("homepage") or "",
            "score": 0.0,
            "last_played": 0,
        }
    )
    save_favorites(favs)
    return jsonify({"status": "ok", "favorites": load_favorites()})


@app.route("/api/favorites/<path:fav_id>", methods=["DELETE"])
def api_remove_favorite(fav_id: str):
    favs = load_favorites()
    new = [f for f in favs if f.get("id") != fav_id and f.get("url") != fav_id]
    save_favorites(new)
    return jsonify({"status": "ok", "favorites": new})


# --- Health ----------------------------------------------------------------


# --- Now-playing (ICY/Shoutcast metadata) -------------------------------
# Most internet radio streams embed the current track title using the
# Shoutcast/ICY metadata convention: the server sends `Icy-MetaInt: N` in
# the response headers, then every N bytes of audio data is followed by a
# 1-byte length (in 16-byte units) and that many bytes of metadata, which
# contain `StreamTitle='Artist - Song';`. We open the stream with
# `Icy-MetaData: 1`, skip past one audio chunk, parse the metadata block,
# close the connection. Result is cached per-URL so multiple clients
# polling the same station don't each hit the broadcaster.

_now_playing_cache: dict[str, tuple[str | None, float]] = {}
_NOW_PLAYING_TTL = 8.0
_now_playing_lock = Lock()
_ICY_TITLE_RE = re.compile(r"StreamTitle='([^']*)'", re.IGNORECASE)


def _fetch_icy_title(url: str, timeout: float = 4.0) -> str | None:
    try:
        r = requests.get(
            url, stream=True, timeout=timeout, allow_redirects=True,
            headers={"Icy-MetaData": "1", "User-Agent": _LOGO_UA},
        )
    except requests.RequestException:
        return None
    try:
        if r.status_code not in (200, 206):
            return None
        metaint_raw = r.headers.get("icy-metaint") or r.headers.get("Icy-Metaint")
        if not metaint_raw:
            return None
        try:
            metaint = int(metaint_raw)
        except (TypeError, ValueError):
            return None
        if metaint <= 0 or metaint > 1_000_000:
            return None
        raw = r.raw
        # Skip one chunk of audio to land on the metadata block.
        remaining = metaint
        while remaining > 0:
            chunk = raw.read(min(remaining, 4096))
            if not chunk:
                return None
            remaining -= len(chunk)
        length_byte = raw.read(1)
        if not length_byte:
            return None
        meta_len = length_byte[0] * 16
        if meta_len == 0:
            return None
        meta_bytes = raw.read(meta_len)
        text = meta_bytes.decode("utf-8", errors="ignore")
        m = _ICY_TITLE_RE.search(text)
        if m:
            title = m.group(1).strip()
            return title or None
    finally:
        try: r.close()
        except Exception: pass
    return None


@app.route("/api/now-playing")
def api_now_playing():
    url = (request.args.get("url") or "").strip()
    if not url:
        return jsonify({"title": None})

    # Fast path: if MPD is currently playing this URL, MPD has already
    # decoded the ICY tags for us -- no need to make a second connection.
    try:
        def _mpd_title(c):
            cur = c.currentsong() or {}
            if cur.get("file") == url:
                return cur.get("Title")
            return None
        title = mpd_call(_mpd_title)
        if title:
            return jsonify({"title": title, "source": "mpd"})
    except RuntimeError:
        pass

    now = time.time()
    with _now_playing_lock:
        cached = _now_playing_cache.get(url)
        if cached and now - cached[1] < _NOW_PLAYING_TTL:
            return jsonify({"title": cached[0], "source": "cache"})

    title = _fetch_icy_title(url)
    with _now_playing_lock:
        _now_playing_cache[url] = (title, time.time())
    return jsonify({"title": title, "source": "icy"})


@app.route("/api/health")
def api_health():
    try:
        info = mpd_call(lambda c: c.mpd_version)
        return jsonify({"status": "ok", "mpd": info})
    except RuntimeError as e:
        return jsonify({"status": "error", "error": str(e)}), 502


# --- Destinations ---------------------------------------------------------
#
# A "destination" is a place audio plays. The "speakers" destination mirrors
# MPD's host PulseAudio output (the server owns its state). Every browser
# session registers itself as a "browser" destination via heartbeat and
# stays in the registry for DEST_TIMEOUT seconds after its last ping. The
# browser that owns a destination polls its state and plays the configured
# station in a local <audio> element; any UI can read or mutate any
# destination's state, so a phone can control what plays on another phone
# or on the speakers.

DEST_TIMEOUT = 90
DESTINATIONS_PATH = Path(os.environ.get("DESTINATIONS_PATH", "/data/destinations.json"))

_dests_lock = Lock()
_destinations: dict[str, dict] = {}


def _save_destinations_unlocked() -> None:
    """Persist the destinations registry to disk. Caller must hold the
    lock. Atomic via tmp+rename so a crashed write can't corrupt the file."""
    try:
        DESTINATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = DESTINATIONS_PATH.with_suffix(".tmp")
        with tmp.open("w") as f:
            json.dump({"destinations": list(_destinations.values())}, f, indent=2, ensure_ascii=False)
        tmp.replace(DESTINATIONS_PATH)
    except OSError as e:
        app.logger.warning("save_destinations failed: %s", e)


def _load_destinations() -> None:
    """Restore browser destinations on boot so their volume / last-played
    station persists across container restarts. Speakers state lives in
    MPD's state file and is loaded separately."""
    if not DESTINATIONS_PATH.exists():
        return
    try:
        with DESTINATIONS_PATH.open() as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        app.logger.warning("load_destinations failed: %s", e)
        return
    with _dests_lock:
        for d in data.get("destinations", []):
            if isinstance(d, dict) and d.get("id") and d.get("id") != "speakers":
                _destinations[d["id"]] = d
    app.logger.info("Loaded %d persisted destinations", len(_destinations))


_load_destinations()


_BAD_STRINGS = {"null", "undefined", "none", "(null)"}


def _clean_optional(val):
    """Treat literal 'null'/'undefined' strings from Radio Browser as empty
    so the UI doesn't render <img src='null'> and fetch /null."""
    if not isinstance(val, str):
        return val or ""
    s = val.strip()
    if not s or s.lower() in _BAD_STRINGS:
        return ""
    return s


def _enrich_station(s):
    """Normalise a partial station dict, filling missing fields from the
    favorites store when the URL matches."""
    if not s or not s.get("url"):
        return None
    favs = load_favorites()
    match = next((f for f in favs if f.get("url") == s.get("url")), None)
    base = match or {}
    return {
        "id":       _clean_optional(s.get("id"))       or _clean_optional(base.get("id"))       or s["url"],
        "name":     _clean_optional(s.get("name"))     or _clean_optional(base.get("name"))     or "",
        "url":      s["url"],
        "country":  _clean_optional(s.get("country"))  or _clean_optional(base.get("country"))  or "",
        "codec":    _clean_optional(s.get("codec"))    or _clean_optional(base.get("codec"))    or "",
        "bitrate":  s.get("bitrate")  if s.get("bitrate") is not None else base.get("bitrate", 0),
        "tag":      _clean_optional(s.get("tag"))      or _clean_optional(base.get("tag"))      or "",
        "favicon":  _clean_optional(s.get("favicon"))  or _clean_optional(base.get("favicon"))  or "",
        "homepage": _clean_optional(s.get("homepage")) or _clean_optional(base.get("homepage")) or "",
    }


def _speakers_state(c) -> dict:
    st = c.status()
    cur = c.currentsong() or {}
    station = None
    if cur.get("file"):
        station = _enrich_station({
            "url": cur.get("file"),
            "name": cur.get("Name") or cur.get("Title") or "",
        })
    try:
        volume = int(st.get("volume", 70))
    except (TypeError, ValueError):
        volume = 70
    playing = st.get("state") == "play"
    _credit_if_due("speakers", url=(station or {}).get("url", ""), playing=playing)
    return {
        "id": "speakers",
        "name": "Speakers",
        "kind": "host",
        "station": station,
        "volume": max(0, volume),
        "playing": playing,
        "alive": True,
    }


def _ensure_speakers_output_enabled(c) -> None:
    """The 'speakers' destination = MPD's PulseAudio output. State carries
    across restarts via mpd's state file, so if a user (or an earlier UI
    version) ever disabled that output, MPD will happily decode audio that
    never reaches the host. Re-enable it whenever we're about to play."""
    for o in c.outputs():
        if o.get("outputname") == "Speakers" and o.get("outputenabled") != "1":
            oid = o.get("outputid")
            if oid is not None:
                try:
                    c.enableoutput(oid)
                except Exception:
                    pass
            return


def _patch_speakers(c, *, play=None, station=None, volume=None):
    if station is not None or play is True:
        _ensure_speakers_output_enabled(c)
    if station is not None:
        c.stop()
        c.clear()
        if station.get("url"):
            c.add(station["url"])
            c.play()
    elif play is True:
        st = c.status()
        if st.get("state") == "pause":
            c.pause(0)
        elif st.get("state") == "stop" and int(st.get("playlistlength") or 0) > 0:
            c.play()
    elif play is False:
        st = c.status()
        if st.get("state") == "play":
            c.pause(1)
    if volume is not None:
        c.setvol(max(0, min(100, int(volume))))
    return _speakers_state(c)


def _patch_browser_dest(did, *, play=None, station=None, volume=None) -> dict | None:
    with _dests_lock:
        dest = _destinations.get(did)
        if not dest:
            return None
        if station is not None:
            dest["station"] = _enrich_station(station)
            dest["playing"] = True
        elif play is not None:
            dest["playing"] = bool(play)
        if volume is not None:
            try:
                dest["volume"] = max(0, min(100, int(volume)))
            except (TypeError, ValueError):
                pass
        # Bump last_seen so a remote-control update keeps the destination
        # alive even if the owning browser is briefly silent.
        dest["last_seen"] = time.time()
        _save_destinations_unlocked()
        snapshot = dict(dest)
    _credit_if_due(
        did,
        url=(snapshot.get("station") or {}).get("url", ""),
        playing=bool(snapshot.get("playing")),
    )
    return snapshot


@app.route("/api/destinations", methods=["GET"])
def api_destinations_list():
    now = time.time()
    try:
        speakers = mpd_call(_speakers_state)
    except RuntimeError as e:
        speakers = {
            "id": "speakers", "name": "Speakers", "kind": "host",
            "station": None, "volume": 0, "playing": False,
            "alive": False, "error": str(e),
        }
    out = [speakers]
    with _dests_lock:
        stale = []
        for did, dest in _destinations.items():
            if now - dest.get("last_seen", 0) < DEST_TIMEOUT:
                out.append({**dest, "alive": True})
            else:
                stale.append(did)
        for did in stale:
            _destinations.pop(did, None)
    return jsonify({"destinations": out, "now": now})


@app.route("/api/destinations/heartbeat", methods=["POST"])
def api_destinations_heartbeat():
    data = request.get_json(silent=True) or {}
    did = (data.get("id") or "").strip()
    if not did or did == "speakers":
        return jsonify({"error": "invalid destination id"}), 400
    name = (data.get("name") or "Browser")[:50]
    with _dests_lock:
        existing = _destinations.get(did)
        is_new = existing is None
        name_changed = bool(existing) and existing.get("name") != name
        dest = existing or {
            "id": did, "kind": "browser",
            "station": None, "volume": 80, "playing": False,
        }
        dest["name"] = name
        # Owner reports its actual local state; only update fields it sent.
        if "playing" in data:
            dest["playing"] = bool(data["playing"])
        if "station" in data:
            dest["station"] = _enrich_station(data["station"])
        if "volume" in data and data["volume"] is not None:
            try:
                dest["volume"] = max(0, min(100, int(data["volume"])))
            except (TypeError, ValueError):
                pass
        dest["last_seen"] = time.time()
        _destinations[did] = dest
        # Persist only when registering a new device or renaming -- routine
        # heartbeats just bump last_seen, which doesn't need to hit disk.
        if is_new or name_changed:
            _save_destinations_unlocked()
        snapshot = dict(dest)
    _credit_if_due(
        did,
        url=(snapshot.get("station") or {}).get("url", ""),
        playing=bool(snapshot.get("playing")),
    )
    return jsonify(snapshot)


def _walk_destination_favorites(did: str, direction: int):
    favs = load_favorites()
    if not favs:
        return jsonify({"error": "no favorites yet"}), 400
    if did == "speakers":
        try:
            sp = mpd_call(_speakers_state)
            current_url = (sp.get("station") or {}).get("url", "")
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 502
    else:
        with _dests_lock:
            dest = _destinations.get(did)
        if not dest:
            return jsonify({"error": "no such destination"}), 404
        current_url = (dest.get("station") or {}).get("url", "")
    idx = next((i for i, f in enumerate(favs) if f["url"] == current_url), -1)
    new_idx = (idx + direction) % len(favs) if idx != -1 else (0 if direction > 0 else len(favs) - 1)
    target = favs[new_idx]
    if did == "speakers":
        try:
            return jsonify(mpd_call(lambda c: _patch_speakers(c, station=target)))
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 502
    dest = _patch_browser_dest(did, station=target)
    if not dest:
        return jsonify({"error": "no such destination"}), 404
    return jsonify(dest)


@app.route("/api/destinations/<did>/play", methods=["POST"])
def api_dest_play(did: str):
    data = request.get_json(silent=True) or {}
    station = data.get("station")
    if did == "speakers":
        if not station:
            return jsonify({"error": "station required"}), 400
        try:
            return jsonify(mpd_call(lambda c: _patch_speakers(c, station=station)))
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 502
    dest = _patch_browser_dest(did, station=station)
    if not dest:
        return jsonify({"error": "no such destination"}), 404
    return jsonify(dest)


@app.route("/api/destinations/<did>/toggle", methods=["POST"])
def api_dest_toggle(did: str):
    if did == "speakers":
        def _do(c):
            st = c.status()
            new_play = st.get("state") != "play"
            return _patch_speakers(c, play=new_play)
        try:
            return jsonify(mpd_call(_do))
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 502
    with _dests_lock:
        dest = _destinations.get(did)
    if not dest:
        return jsonify({"error": "no such destination"}), 404
    new_play = not dest.get("playing", False)
    return jsonify(_patch_browser_dest(did, play=new_play))


@app.route("/api/destinations/<did>/volume", methods=["POST"])
def api_dest_volume(did: str):
    data = request.get_json(silent=True) or {}
    try:
        level = int(data.get("level"))
    except (TypeError, ValueError):
        return jsonify({"error": "level (0-100) required"}), 400
    if did == "speakers":
        try:
            return jsonify(mpd_call(lambda c: _patch_speakers(c, volume=level)))
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 502
    dest = _patch_browser_dest(did, volume=level)
    if not dest:
        return jsonify({"error": "no such destination"}), 404
    return jsonify(dest)


@app.route("/api/destinations/<did>/next", methods=["POST"])
def api_dest_next(did: str):
    return _walk_destination_favorites(did, 1)


@app.route("/api/destinations/<did>/prev", methods=["POST"])
def api_dest_prev(did: str):
    return _walk_destination_favorites(did, -1)


@app.route("/api/destinations/<did>/random", methods=["POST"])
def api_dest_random(did: str):
    favs = load_favorites()
    if not favs:
        return jsonify({"error": "no favorites yet"}), 400
    target = random.choice(favs)
    if did == "speakers":
        try:
            return jsonify(mpd_call(lambda c: _patch_speakers(c, station=target)))
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 502
    dest = _patch_browser_dest(did, station=target)
    if not dest:
        return jsonify({"error": "no such destination"}), 404
    return jsonify(dest)


@app.route("/api/destinations/<did>/discover", methods=["POST"])
def api_dest_discover(did: str):
    """Pick a random reasonably-good station from Radio Browser and assign
    it to the destination."""
    try:
        r = requests.get(
            f"{RB_BASE}/json/stations/search",
            params={"limit": 1, "order": "random", "hidebroken": "true", "bitrateMin": 64},
            headers=RB_HEADERS, timeout=RB_TIMEOUT,
        )
        r.raise_for_status()
        stations = r.json()
    except requests.RequestException as e:
        return jsonify({"error": f"radio-browser: {e}"}), 502
    if not stations:
        return jsonify({"error": "no station available"}), 404
    target = _trim(stations[0])
    if did == "speakers":
        try:
            return jsonify(mpd_call(lambda c: _patch_speakers(c, station=target)))
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 502
    dest = _patch_browser_dest(did, station=target)
    if not dest:
        return jsonify({"error": "no such destination"}), 404
    return jsonify(dest)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=False)
