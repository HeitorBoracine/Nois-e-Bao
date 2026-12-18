"""Unit tests for the scoring engine's signal processing."""

import numpy as np

from pikaraoke.lib.scoring_engine import SAMPLE_RATE, YinPitchDetector, bandpass_whole_song


def _tone(hz: float, seconds: float = 2.0) -> np.ndarray:
    t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return np.sin(2 * np.pi * hz * t)


def test_bandpass_whole_song_removes_hum_and_keeps_the_voice():
    """Low-frequency hum is dropped, so the detector still finds the sung note."""
    signal = _tone(440.0) + 0.8 * _tone(50.0)

    filtered = bandpass_whole_song(signal)

    result = YinPitchDetector(threshold=0.2).detect(filtered[16000:17024])
    assert abs(result.pitch_hz - 440.0) < 5.0


def test_bandpass_whole_song_keeps_the_length():
    signal = _tone(300.0, seconds=1.5)

    assert len(bandpass_whole_song(signal)) == len(signal)


def test_paused_song_neither_scores_nor_shows_cards():
    from pikaraoke.lib.scoring_engine import LiveScoringEngine

    cards = []
    engine = LiveScoringEngine(emit_fn=lambda event, payload: cards.append((event, payload)))
    engine.start_song("p1")
    engine._song_started_at -= 10  # past the intro warmup
    sounding = {"on": False}
    engine.is_song_sounding = lambda: sounding["on"]

    for _ in range(30):
        engine.ingest_pitch_sample(pitch_hz=220.0, confidence=0.9, rms=0.2, source="browser_mic")
        engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    assert engine._total_voiced_frames == 0
    assert engine._singers == {}

    engine._baseline_rms = 0.0  # a constant-level test voice would otherwise be its own baseline
    engine._rms_history.clear()
    sounding["on"] = True
    engine.ingest_pitch_sample(pitch_hz=220.0, confidence=0.9, rms=0.2, source="browser_mic")
    engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    assert engine._total_voiced_frames == 1
    assert "a" in engine._singers


def test_score_climbs_from_zero_instead_of_opening_mid_scale():
    from pikaraoke.lib.scoring_engine import LiveScoringEngine

    engine = LiveScoringEngine()
    engine.start_song("p1")
    engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    first = engine._singers_cards_locked(__import__("time").monotonic())[0]
    assert first["score"] <= 2 and first["live"] <= 15

    for _ in range(400):
        engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    later = engine._singers_cards_locked(__import__("time").monotonic())[0]
    assert later["score"] > first["score"] + 30


def test_only_singers_with_five_seconds_of_singing_are_scored():
    from pikaraoke.lib.scoring_engine import LiveScoringEngine

    engine = LiveScoringEngine()
    engine.start_song("p1")
    engine.track_singer("quit", "Caio", pitch_hz=220.0, confidence=0.9, rms=0.2)
    engine.track_singer("stayed", "Duda", pitch_hz=220.0, confidence=0.9, rms=0.2)
    engine._singers["stayed"]["sung_s"] = 5.0
    engine._singers["quit"]["sung_s"] = 4.9

    done = engine.finalize_singers(lambda _id: (None, 0), lambda _id: (0, 0))
    assert [s["name"] for s in done] == ["Duda"]


def test_stopping_the_mic_clears_the_card_but_keeps_the_record():
    from pikaraoke.lib.scoring_engine import LiveScoringEngine
    import time

    cards = []
    engine = LiveScoringEngine(emit_fn=lambda event, payload: cards.append(payload))
    engine.start_song("p1")
    engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    engine._singers["a"]["sung_s"] = 8.0

    engine.stop_singer("a")

    assert cards[-1] == []
    assert engine._singers["a"]["note"] == "--"
    assert len(engine.finalize_singers(lambda _id: (None, 0), lambda _id: (0, 0))) == 1


def test_a_new_song_starts_every_singer_from_scratch():
    from pikaraoke.lib.scoring_engine import LiveScoringEngine

    engine = LiveScoringEngine()
    engine.start_song("p1")
    for _ in range(50):
        engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    engine.start_song("p2")
    assert engine.finalize_singers(lambda _id: (None, 0), lambda _id: (0, 0)) == []


def test_a_silent_phone_keeps_its_card_paused_until_it_is_gone():
    import time

    from pikaraoke.lib.scoring_engine import LiveScoringEngine

    engine = LiveScoringEngine()
    engine.start_song("p1")
    engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    seen = engine._singers["a"]["seen"]

    live = engine._singers_cards_locked(seen)[0]
    assert live["paused"] is False

    locked = engine._singers_cards_locked(seen + engine.SINGER_STALE_S + 1)[0]
    assert locked["paused"] is True and locked["singing"] is False

    assert engine._singers_cards_locked(seen + engine.SINGER_GONE_S + 1) == []


def test_a_late_frame_does_not_bring_back_a_card_after_the_mic_stopped():
    from pikaraoke.lib.scoring_engine import LiveScoringEngine

    engine = LiveScoringEngine()
    engine.start_song("p1")
    engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)
    engine.stop_singer("a")

    # A frame already in flight when the phone said "mic off".
    engine.track_singer("a", "Ana", pitch_hz=220.0, confidence=0.9, rms=0.2)

    assert engine._singers_cards_locked(__import__("time").monotonic()) == []


def test_live_score_drops_to_zero_when_nobody_sings():
    from pikaraoke.lib.scoring_engine import LiveScoringEngine

    engine = LiveScoringEngine()
    engine.start_song("p1")
    engine._song_started_at -= 10  # past the intro warmup
    for _ in range(10):
        engine._baseline_rms = 0.0
        engine._rms_history.clear()
        sung = engine.ingest_pitch_sample(
            pitch_hz=220.0, confidence=0.9, rms=0.2, source="browser_mic"
        )
    assert sung["live_score"] > 0

    for _ in range(20):
        quiet = engine.ingest_pitch_sample(
            pitch_hz=0.0, confidence=0.0, rms=0.001, source="browser_mic"
        )

    assert quiet["live_score"] == 0
