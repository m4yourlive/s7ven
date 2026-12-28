"""Tests for energy-based voice activity detection."""

import struct
from math import inf, nan

import pytest

from seven.core.voice.detection import EnergyVoiceActivityDetector
from seven.core.voice.models import PCMFrame


@pytest.fixture
def detector():
    return EnergyVoiceActivityDetector(threshold=500.0)


def create_frame(amplitude: int) -> PCMFrame:
    samples = [amplitude] * 480
    data = struct.pack("<480h", *samples)

    return PCMFrame(
        data=data,
        sample_rate=48000,
        duration_ms=10,
    )


def test_detects_speech(detector):
    assert detector.is_speech(create_frame(1000)) is True


def test_detects_silence(detector):
    assert detector.is_speech(create_frame(100)) is False


def test_rejects_invalid_threshold():
    with pytest.raises(ValueError, match="Threshold must be positive"):
        EnergyVoiceActivityDetector(threshold=0)


@pytest.mark.parametrize("threshold", [nan, inf, -inf])
def test_rejects_non_finite_threshold(threshold):
    with pytest.raises(ValueError, match="Threshold must be positive"):
        EnergyVoiceActivityDetector(threshold=threshold)


def test_rejects_non_numeric_threshold():
    with pytest.raises(TypeError, match="Threshold must be a number"):
        EnergyVoiceActivityDetector(threshold="500")


def test_rejects_non_pcm_frame(detector):
    with pytest.raises(TypeError, match="PCMFrame"):
        detector.is_speech(b"not a frame")


def test_reset_does_not_raise(detector):
    detector.reset()