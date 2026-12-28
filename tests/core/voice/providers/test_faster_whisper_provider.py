
"""Tests for the local Faster-Whisper provider."""

import asyncio
import sys
from types import ModuleType, SimpleNamespace

import pytest

from seven.core.voice.exceptions import (
    TranscriptionError,
    VoiceProviderUnavailableError,
)
from seven.core.voice.providers.faster_whisper_provider import (
    FasterWhisperSTTProvider,
)


def make_whisper_module(model_class):
    module = ModuleType("faster_whisper")
    module.WhisperModel = model_class
    return module


def test_transcribe_returns_recognized_text(monkeypatch):
    class FakeModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, audio, beam_size):
            assert audio.read() == b"audio"
            assert beam_size == 5

            return (
                [
                    SimpleNamespace(text=" Hello"),
                    SimpleNamespace(text=" world "),
                ],
                SimpleNamespace(language="en"),
            )

    monkeypatch.setitem(
        sys.modules,
        "faster_whisper",
        make_whisper_module(FakeModel),
    )

    provider = FasterWhisperSTTProvider()
    audio = SimpleNamespace(data=b"audio")

    result = asyncio.run(provider.transcribe(audio))

    assert result.text == "Hello world"
    assert result.language == "en"


def test_model_is_loaded_only_once(monkeypatch):
    calls = []

    class FakeModel:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

        def transcribe(self, audio, beam_size):
            return (
                [SimpleNamespace(text="Test")],
                SimpleNamespace(language="en"),
            )

    monkeypatch.setitem(
        sys.modules,
        "faster_whisper",
        make_whisper_module(FakeModel),
    )

    provider = FasterWhisperSTTProvider()

    audio = SimpleNamespace(data=b"audio")

    asyncio.run(provider.transcribe(audio))
    asyncio.run(provider.transcribe(audio))

    assert len(calls) == 1


def test_transcribe_raises_when_no_speech(monkeypatch):
    class FakeModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, audio, beam_size):
            return (
                [],
                SimpleNamespace(language="en"),
            )

    monkeypatch.setitem(
        sys.modules,
        "faster_whisper",
        make_whisper_module(FakeModel),
    )

    provider = FasterWhisperSTTProvider()

    with pytest.raises(TranscriptionError):
        asyncio.run(
            provider.transcribe(SimpleNamespace(data=b"audio"))
        )


def test_transcribe_raises_when_dependency_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)

    provider = FasterWhisperSTTProvider()

    with pytest.raises(VoiceProviderUnavailableError):
        asyncio.run(
            provider.transcribe(SimpleNamespace(data=b"audio"))
        )


def test_closed_provider_rejects_transcription():
    provider = FasterWhisperSTTProvider()

    asyncio.run(provider.close())

    with pytest.raises(RuntimeError, match="closed"):
        asyncio.run(
            provider.transcribe(SimpleNamespace(data=b"audio"))
        )
