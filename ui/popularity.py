"""Recency-weighted popularity scoring for favorites.

A favorite's `score` is the decayed play count *as of* `last_played`. Decay
is applied lazily — at the next play update or at sort time — so the on-disk
value never has to be rewritten just because time passed.

The math: with a half-life of HALF_LIFE_DAYS days, the score at time `now`
given a stored `(score, last_played)` is `score * exp(-(now - last_played)
/ TAU)` where TAU = HALF_LIFE_DAYS * 86400 / ln(2).
"""
from __future__ import annotations

import math

HALF_LIFE_DAYS = 30.0
TAU = HALF_LIFE_DAYS * 86400.0 / math.log(2)


def credit_play(fav: dict, now: float) -> None:
    """Apply decay up to `now`, then add 1.0 for the new play. Mutates `fav`."""
    last = fav.get("last_played") or 0
    score = fav.get("score") or 0.0
    if last:
        score *= math.exp(-(now - last) / TAU)
    fav["score"] = score + 1.0
    fav["last_played"] = now


def effective_score(fav: dict, now: float) -> float:
    """Decay the stored score forward to `now`. 0 for never-played."""
    last = fav.get("last_played") or 0
    if not last:
        return 0.0
    score = fav.get("score") or 0.0
    return score * math.exp(-(now - last) / TAU)


def sort_by_popularity(favs: list[dict], now: float) -> list[dict]:
    """Return a new list sorted by descending effective score, tie-broken by
    most-recently played. Never-played items keep their original relative
    order at the bottom (stable sort)."""
    indexed = list(enumerate(favs))
    indexed.sort(
        key=lambda item: (
            effective_score(item[1], now),
            item[1].get("last_played") or 0,
            -item[0],  # original index descending so stable-sort puts earlier first when all else equal
        ),
        reverse=True,
    )
    return [item[1] for item in indexed]


from threading import Lock
from typing import Callable, Optional

DWELL_SECONDS = 30.0


class DwellTracker:
    """Tracks per-destination tune-in time and credits a play once dwell
    crosses the threshold.

    Thread-safe; all state lives behind a single lock since per-observe
    work is O(1)."""

    def __init__(self) -> None:
        # did -> {"url": str, "started": float, "credited": bool}
        self._state: dict[str, dict] = {}
        self._lock = Lock()

    def observe(
        self,
        did: str,
        *,
        url: str,
        playing: bool,
        now: float,
        fav_for_url: Callable[[str], Optional[dict]],
    ) -> bool:
        """Update the tracker for `did` and return True iff this call credited a play.

        The caller is responsible for persisting the mutated favorite."""
        url = url or ""
        with self._lock:
            entry = self._state.get(did)
            # Station change (including from empty -> something, or anything -> empty)
            if entry is None or entry.get("url") != url:
                if not url:
                    self._state.pop(did, None)
                    return False
                self._state[did] = {"url": url, "started": now, "credited": False}
                return False
            # Same URL as before: maybe credit.
            if entry["credited"]:
                return False
            if not playing:
                return False
            if now - entry["started"] < DWELL_SECONDS:
                return False
            fav = fav_for_url(url)
            if fav is None:
                return False
            credit_play(fav, now)
            entry["credited"] = True
            return True

    def forget(self, did: str) -> None:
        with self._lock:
            self._state.pop(did, None)
