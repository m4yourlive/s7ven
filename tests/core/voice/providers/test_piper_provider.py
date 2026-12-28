
"""Tests for the local Piper TTS provider."""

import asyncio
import sys
from types import ModuleType

import pytest

from seven.core.voice.exceptions import (
    VoiceProviderUnavailableError,
)
from seven.core.voice.models import SpeechRequest
from seven.core.voice.providers.piper_provider import PiperTTSProvider


def make_piper_module(voice_class, config_class):
    module = ModuleType("piper_tts")
    module.PiperVoice = voice_class
    module.SynthesisConfig = config_class
    return module


def install_fake_piper(monkeypatch, voice_class):
    class FakeSynthesisConfig:
        def __init__(self, **kwargs):
            self.options = kwargs

    monkeypatch.setitem(
        sys.modules,
        "piper_tts",
        make_piper_module(voice_class, FakeSynthesisConfig),
    )


def test_synthesize_returns_wav_audio(tmp_path, monkeypatch):
    model_path = tmp_path / "voice.onnx"
    model_path.touch()

    class FakeVoice:
        @classmethod
        def load(cls, path):
            assert path == str(model_path)
            return cls()

        def synthesize_wav(self, text, wav_file, syn_config):
            assert text == "Hello world"
            assert syn_config.options["length_scale"] == 1.0

            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(22050)
            wav_file.writeframes(b"\x00\x00" * 100)

    install_fake_piper(monkeypatch, FakeVoice)

    provider = PiperTTSProvider(str(model_path))

    result = asyncio.run(
        provider.synthesize(SpeechRequest(text="Hello world"))
    )

    assert result.startswith(b"RIFF")
    assert result[8:12] == b"WAVE"


def test_synthesize_uses_request_speed(tmp_path, monkeypatch):
    model_path = tmp_path / "voice.onnx"
    model_path.touch()

    configs = []

    class FakeVoice:
        @classmethod
        def load(cls, path):
            return cls()

        def synthesize_wav(self, text, wav_file, syn_config):
            configs.append(syn_config.options)

            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(22050)
            wav_file.writeframes(b"\x00\x00")

    install_fake_piper(monkeypatch, FakeVoice)

    provider = PiperTTSProvider(
        str(model_path),
        length_scale=1.0,
    )

    asyncio.run(
        provider.synthesize(
            SpeechRequest(text="Hello", speed=2.0)
        )
    )

    assert configs[0]["length_scale"] == 0.5


def test_missing_model_raises_error(tmp_path, monkeypatch):
    model_path = tmp_path / "missing.onnx"

    class FakeVoice:
        @classmethod
        def load(cls, path):
            raise AssertionError("Voice should not load")

    install_fake_piper(monkeypatch, FakeVoice)

    provider = PiperTTSProvider(str(model_path))

    with pytest.raises(VoiceProviderUnavailableError):
        asyncio.run(
            provider.synthesize(SpeechRequest(text="Hello"))
        )


def test_missing_dependency_raises_error(tmp_path, monkeypatch):
    model_path = tmp_path / "voice.onnx"
    model_path.touch()

    monkeypatch.setitem(sys.modules, "piper_tts", None)

    provider = PiperTTSProvider(str(model_path))

    with pytest.raises(VoiceProviderUnavailableError):
        asyncio.run(
            provider.synthesize(SpeechRequest(text="Hello"))
        )


def test_closed_provider_rejects_synthesis(tmp_path):
    model_path = tmp_path / "voice.onnx"
    model_path.touch()

    provider = PiperTTSProvider(str(model_path))

    asyncio.run(provider.close())

    with pytest.raises(RuntimeError, match="closed"):
        asyncio.run(
            provider.synthesize(SpeechRequest(text="Hello"))
        )
