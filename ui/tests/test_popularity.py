import math

from popularity import HALF_LIFE_DAYS, TAU, credit_play


def test_credit_play_first_time():
    fav = {"score": 0.0, "last_played": 0}
    credit_play(fav, now=1000.0)
    assert fav["score"] == 1.0
    assert fav["last_played"] == 1000.0


def test_credit_play_after_half_life_decays_then_adds_one():
    # A fav with score 1.0 played one half-life (30 days) ago should
    # decay to 0.5, then this credit adds 1.0 -> 1.5.
    t0 = 1000.0
    t1 = t0 + HALF_LIFE_DAYS * 86400
    fav = {"score": 1.0, "last_played": t0}
    credit_play(fav, now=t1)
    assert math.isclose(fav["score"], 1.5, rel_tol=1e-9)
    assert fav["last_played"] == t1


def test_credit_play_immediate_repeat():
    # Two credits at the same instant should be additive (no decay).
    fav = {"score": 2.0, "last_played": 1000.0}
    credit_play(fav, now=1000.0)
    assert math.isclose(fav["score"], 3.0, rel_tol=1e-9)
    assert fav["last_played"] == 1000.0


from popularity import effective_score, sort_by_popularity


def test_effective_score_never_played_is_zero():
    fav = {"score": 99.0, "last_played": 0}
    assert effective_score(fav, now=1_000_000.0) == 0.0


def test_effective_score_decays_with_time():
    fav = {"score": 1.0, "last_played": 1000.0}
    t1 = 1000.0 + HALF_LIFE_DAYS * 86400
    assert math.isclose(effective_score(fav, now=t1), 0.5, rel_tol=1e-9)


def test_sort_by_popularity_recent_play_outranks_old_same_raw_score():
    now = 1_000_000.0
    old = {"id": "old", "score": 1.0, "last_played": now - HALF_LIFE_DAYS * 86400}
    new = {"id": "new", "score": 1.0, "last_played": now}
    favs = [old, new]
    result = sort_by_popularity(favs, now=now)
    assert [f["id"] for f in result] == ["new", "old"]


def test_sort_by_popularity_never_played_bottom_in_insertion_order():
    now = 1000.0
    a = {"id": "a", "score": 0.0, "last_played": 0}
    b = {"id": "b", "score": 0.0, "last_played": 0}
    c = {"id": "c", "score": 1.0, "last_played": now}
    favs = [a, b, c]
    result = sort_by_popularity(favs, now=now)
    assert [f["id"] for f in result] == ["c", "a", "b"]


def test_sort_by_popularity_tiebreak_by_last_played():
    # Equal effective score -> more recent last_played wins.
    now = 2000.0
    older = {"id": "older", "score": 1.0, "last_played": 1000.0}
    newer = {"id": "newer", "score": 1.0, "last_played": 1500.0}
    # Decay them by the same delta so the effective scores stay equal:
    # both stored at different timestamps but with the same raw score is NOT
    # equal-effective, so adjust scores to make effective equal at `now`.
    decay_older = math.exp(-(now - older["last_played"]) / TAU)
    decay_newer = math.exp(-(now - newer["last_played"]) / TAU)
    # Pick scores so older["score"] * decay_older == newer["score"] * decay_newer.
    newer["score"] = decay_older / decay_newer  # then effective_score is identical
    favs = [older, newer]
    result = sort_by_popularity(favs, now=now)
    assert [f["id"] for f in result] == ["newer", "older"]


def test_sort_by_popularity_does_not_mutate_input():
    now = 1000.0
    favs = [
        {"id": "a", "score": 1.0, "last_played": 999.0},
        {"id": "b", "score": 2.0, "last_played": 999.0},
    ]
    sort_by_popularity(favs, now=now)
    assert [f["id"] for f in favs] == ["a", "b"]


from popularity import DWELL_SECONDS, DwellTracker


def _fav():
    return {"id": "x", "url": "http://example/stream", "score": 0.0, "last_played": 0}


def _lookup(fav):
    return lambda url: fav if url == fav["url"] else None


def test_dwell_credits_after_threshold():
    fav = _fav()
    tracker = DwellTracker()

    # t=0: station starts, playing
    credited = tracker.observe("d1", url=fav["url"], playing=True, now=0.0, fav_for_url=_lookup(fav))
    assert credited is False
    assert fav["score"] == 0.0

    # t=10: still playing, under threshold
    credited = tracker.observe("d1", url=fav["url"], playing=True, now=10.0, fav_for_url=_lookup(fav))
    assert credited is False
    assert fav["score"] == 0.0

    # t=DWELL_SECONDS: threshold reached, credit fires
    credited = tracker.observe("d1", url=fav["url"], playing=True, now=DWELL_SECONDS, fav_for_url=_lookup(fav))
    assert credited is True
    assert fav["score"] == 1.0
    assert fav["last_played"] == DWELL_SECONDS

    # t=DWELL+60: still playing same URL, must NOT credit again
    credited = tracker.observe("d1", url=fav["url"], playing=True, now=DWELL_SECONDS + 60, fav_for_url=_lookup(fav))
    assert credited is False
    assert fav["score"] == 1.0


def test_dwell_resets_on_station_change():
    fav_a = {"id": "a", "url": "http://a", "score": 0.0, "last_played": 0}
    fav_b = {"id": "b", "url": "http://b", "score": 0.0, "last_played": 0}
    lookup = lambda url: {"http://a": fav_a, "http://b": fav_b}.get(url)

    tracker = DwellTracker()
    tracker.observe("d1", url="http://a", playing=True, now=0.0, fav_for_url=lookup)
    # Credit at t=30
    assert tracker.observe("d1", url="http://a", playing=True, now=DWELL_SECONDS, fav_for_url=lookup) is True
    # Station change at t=DWELL+5
    tracker.observe("d1", url="http://b", playing=True, now=DWELL_SECONDS + 5, fav_for_url=lookup)
    # Only 25s into the new station: no credit
    assert tracker.observe("d1", url="http://b", playing=True, now=DWELL_SECONDS + 5 + 25, fav_for_url=lookup) is False
    # 30s into the new station: credit
    assert tracker.observe("d1", url="http://b", playing=True, now=DWELL_SECONDS + 5 + DWELL_SECONDS, fav_for_url=lookup) is True


def test_dwell_paused_then_resumed_still_credits_by_wallclock():
    # The spec says dwell is wall-clock since the station was selected, and
    # we credit if the station is currently playing at the credit check.
    fav = _fav()
    tracker = DwellTracker()
    tracker.observe("d1", url=fav["url"], playing=True, now=0.0, fav_for_url=_lookup(fav))
    # Pause at t=5
    tracker.observe("d1", url=fav["url"], playing=False, now=5.0, fav_for_url=_lookup(fav))
    # Still paused at t=40 -- must NOT credit even though wall-clock is past 30
    credited = tracker.observe("d1", url=fav["url"], playing=False, now=40.0, fav_for_url=_lookup(fav))
    assert credited is False
    assert fav["score"] == 0.0
    # Resume at t=45 -- now playing AND wall-clock >= 30 AND not credited yet -> credit
    credited = tracker.observe("d1", url=fav["url"], playing=True, now=45.0, fav_for_url=_lookup(fav))
    assert credited is True
    assert fav["score"] == 1.0


def test_dwell_ignores_unknown_urls():
    tracker = DwellTracker()
    tracker.observe("d1", url="http://unknown", playing=True, now=0.0, fav_for_url=lambda url: None)
    credited = tracker.observe(
        "d1", url="http://unknown", playing=True, now=DWELL_SECONDS, fav_for_url=lambda url: None
    )
    assert credited is False


def test_dwell_handles_empty_url():
    # When a destination has no station selected (initial state), observe must not crash.
    tracker = DwellTracker()
    credited = tracker.observe("d1", url="", playing=False, now=0.0, fav_for_url=lambda url: None)
    assert credited is False


def test_dwell_per_destination_is_independent():
    fav = _fav()
    tracker = DwellTracker()
    tracker.observe("d1", url=fav["url"], playing=True, now=0.0, fav_for_url=_lookup(fav))
    # A different destination starts the same station 100s later.
    tracker.observe("d2", url=fav["url"], playing=True, now=100.0, fav_for_url=_lookup(fav))
    # d1 should credit at t=30
    assert tracker.observe("d1", url=fav["url"], playing=True, now=30.0, fav_for_url=_lookup(fav)) is True
    # d2 should credit at t=130 (independent dwell timer)
    assert tracker.observe("d2", url=fav["url"], playing=True, now=130.0, fav_for_url=_lookup(fav)) is True
    # After both credits, score is > 1 (some decay between credits)
    assert fav["score"] > 1.5
