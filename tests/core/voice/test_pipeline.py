
"""Tests for the voice interaction pipeline."""

from unittest.mock import AsyncMock

import pytest

from seven.core.voice.models import (
    AudioFormat,
    AudioInput,
    SpeechRequest,
    TranscriptionResult,
)
from seven.core.voice.pipeline import VoicePipeline


@pytest.fixture
def providers():
    stt = AsyncMock()
    tts = AsyncMock()

    stt.transcribe.return_value = TranscriptionResult(
        text="Hello S7VEN",
        language="en",
    )
    tts.synthesize.return_value = b"generated-audio"

    return stt, tts


@pytest.fixture
def pipeline(providers):
    stt, tts = providers
    return VoicePipeline(stt, tts)


@pytest.mark.asyncio
async def test_transcribe_audio(pipeline, providers):
    stt, _ = providers
    audio = AudioInput(
        data=b"audio-data",
        format=AudioFormat.WAV,
    )

    result = await pipeline.transcribe(audio)

    assert result.text == "Hello S7VEN"
    stt.transcribe.assert_awaited_once_with(audio)


@pytest.mark.asyncio
async def test_synthesize_speech(pipeline, providers):
    _, tts = providers
    request = SpeechRequest(text="Hello S7VEN")

    result = await pipeline.synthesize(request)

    assert result == b"generated-audio"
    tts.synthesize.assert_awaited_once_with(request)


@pytest.mark.asyncio
async def test_close_providers(pipeline, providers):
    stt, tts = providers

    await pipeline.close()

    stt.close.assert_awaited_once()
    tts.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_close_is_idempotent(pipeline, providers):
    stt, tts = providers

    await pipeline.close()
    await pipeline.close()

    stt.close.assert_awaited_once()
    tts.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_close_attempts_both_providers_when_stt_close_fails(providers):
    stt, tts = providers
    stt.close.side_effect = RuntimeError("STT close failed")
    pipeline = VoicePipeline(stt, tts)

    with pytest.raises(RuntimeError, match="STT close failed"):
        await pipeline.close()

    stt.close.assert_awaited_once()
    tts.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_close_retries_provider_that_failed(providers):
    stt, tts = providers
    stt.close.side_effect = [RuntimeError("Temporary failure"), None]
    pipeline = VoicePipeline(stt, tts)

    with pytest.raises(RuntimeError, match="Temporary failure"):
        await pipeline.close()

    await pipeline.close()

    assert stt.close.await_count == 2
    assert tts.close.await_count == 1


@pytest.mark.asyncio
async def test_transcribe_after_close_raises_error(pipeline):
    await pipeline.close()

    with pytest.raises(RuntimeError, match="Voice pipeline is closed"):
        await pipeline.transcribe(
            AudioInput(
                data=b"audio-data",
                format=AudioFormat.WAV,
            )
        )


@pytest.mark.asyncio
async def test_synthesize_after_close_raises_error(pipeline):
    await pipeline.close()

    with pytest.raises(RuntimeError, match="Voice pipeline is closed"):
        await pipeline.synthesize(SpeechRequest(text="Hello"))

@pytest.mark.asyncio
async def test_shared_provider_is_closed_only_once():
    provider = AsyncMock()
    pipeline = VoicePipeline(provider, provider)

    await pipeline.close()

    provider.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_transcribe_rejects_invalid_audio(pipeline):
    from seven.core.voice.exceptions import AudioInputError

    with pytest.raises(AudioInputError, match="Invalid audio input"):
        await pipeline.transcribe(b"invalid-audio")


@pytest.mark.asyncio
async def test_close_raises_exception_group_when_both_providers_fail(
    providers,
):
    stt, tts = providers
    stt.close.side_effect = RuntimeError("STT failed")
    tts.close.side_effect = RuntimeError("TTS failed")
    pipeline = VoicePipeline(stt, tts)

    with pytest.raises(ExceptionGroup) as exc_info:
        await pipeline.close()

    assert len(exc_info.value.exceptions) == 2
    stt.close.assert_awaited_once()
    tts.close.assert_awaited_once()