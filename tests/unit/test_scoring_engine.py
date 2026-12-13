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
