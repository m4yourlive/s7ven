"""Tests for voice assistant orchestration."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from seven.core.ai.pipeline import AIResponsePipeline
from seven.core.voice.assistant import VoiceAssistant
from seven.core.voice.exceptions import AudioInputError
from seven.core.voice.models import (
    AudioFormat,
    AudioInput,
    TranscriptionResult,
    VoiceState,
)
from seven.core.voice.pipeline import VoicePipeline


@pytest.fixture
def assistant():
    voice_pipeline = AsyncMock(spec=VoicePipeline)
    ai_pipeline = AsyncMock(spec=AIResponsePipeline)

    return VoiceAssistant(
        voice_pipeline=voice_pipeline,
        ai_pipeline=ai_pipeline,
    ), voice_pipeline, ai_pipeline


@pytest.mark.asyncio
async def test_process_transcribes_and_generates_response(assistant):
    instance, voice_pipeline, ai_pipeline = assistant
    audio = AudioInput(
        data=b"audio-data",
        format=AudioFormat.WAV,
    )
    expected_response = object()

    voice_pipeline.transcribe.return_value = TranscriptionResult(
        text="Hello S7VEN"
    )
    ai_pipeline.generate.return_value = expected_response

    result = await instance.process(
        audio,
        conversation_id="conversation-123",
    )

    assert result is expected_response

    voice_pipeline.transcribe.assert_awaited_once_with(audio)
    ai_pipeline.generate.assert_awaited_once_with(
        "Hello S7VEN",
        conversation_id="conversation-123",
    )


@pytest.mark.asyncio
async def test_process_rejects_invalid_audio(assistant):
    instance, voice_pipeline, ai_pipeline = assistant

    with pytest.raises(AudioInputError):
        await instance.process(None)

    voice_pipeline.transcribe.assert_not_awaited()
    ai_pipeline.generate.assert_not_awaited()

@pytest.mark.asyncio
async def test_process_resets_state_after_completion(assistant):
    instance, voice_pipeline, ai_pipeline = assistant

    audio = AudioInput(
        data=b"audio-data",
        format=AudioFormat.WAV,
    )
    voice_pipeline.transcribe.return_value = TranscriptionResult(
        text="Hello S7VEN"
    )

    await instance.process(audio)

    assert instance._turn_manager.state == VoiceState.IDLE


@pytest.mark.asyncio
async def test_process_resets_state_after_failure(assistant):
    instance, voice_pipeline, ai_pipeline = assistant
    audio = AudioInput(
        data=b"audio-data",
        format=AudioFormat.WAV,
    )
    voice_pipeline.transcribe.side_effect = RuntimeError("Transcription failed")

    with pytest.raises(RuntimeError, match="Transcription failed"):
        await instance.process(audio)

    assert instance._turn_manager.state == VoiceState.IDLE

@pytest.mark.asyncio
async def test_process_can_be_interrupted_during_transcription(assistant):
    instance, voice_pipeline, ai_pipeline = assistant
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def transcribe(audio):
        started.set()

        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    voice_pipeline.transcribe.side_effect = transcribe

    task = asyncio.create_task(
        instance.process(
            AudioInput(
                data=b"audio",
                format=AudioFormat.WAV,
            )
        )
    )

    await started.wait()
    instance._turn_manager.interrupt()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert cancelled.is_set()
    ai_pipeline.generate.assert_not_awaited()
    assert instance._turn_manager.state == VoiceState.IDLE

@pytest.mark.asyncio
async def test_process_can_be_interrupted_during_generation(assistant):
    instance, voice_pipeline, ai_pipeline = assistant
    started = asyncio.Event()
    cancelled = asyncio.Event()

    voice_pipeline.transcribe.return_value = TranscriptionResult(
        text="Hello S7VEN"
    )

    async def generate(*args, **kwargs):
        started.set()

        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    ai_pipeline.generate.side_effect = generate

    task = asyncio.create_task(
        instance.process(
            AudioInput(
                data=b"audio",
                format=AudioFormat.WAV,
            )
        )
    )

    await started.wait()
    instance._turn_manager.interrupt()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert cancelled.is_set()
    assert instance._turn_manager.state == VoiceState.IDLE


@pytest.mark.asyncio
async def test_synthesize_response(assistant):
    instance, voice_pipeline, ai_pipeline = assistant

    from seven.core.ai.models import GenerationResponse

    response = GenerationResponse(
        content="Hello S7VEN",
        model="test-model",
        provider="test-provider",
    )
    voice_pipeline.synthesize.return_value = b"speech-audio"

    result = await instance.synthesize_response(response)

    assert result == b"speech-audio"
    voice_pipeline.synthesize.assert_awaited_once()


@pytest.mark.asyncio
async def test_synthesize_response_rejects_invalid_response(assistant):
    instance, voice_pipeline, ai_pipeline = assistant

    with pytest.raises(TypeError):
        await instance.synthesize_response("invalid")

    voice_pipeline.synthesize.assert_not_awaited()


@pytest.mark.asyncio
async def test_synthesis_after_interruption_starts_a_fresh_turn(assistant):
    instance, voice_pipeline, _ = assistant
    from seven.core.ai.models import GenerationResponse

    response = GenerationResponse(
        content="A fresh response",
        model="test-model",
        provider="test-provider",
    )
    instance.interrupt()
    voice_pipeline.synthesize.return_value = b"fresh-audio"

    result = await instance.synthesize_response(response)

    assert result == b"fresh-audio"
    assert instance.is_interrupted is False
    assert instance.state is VoiceState.IDLE
    voice_pipeline.synthesize.assert_awaited_once()

@pytest.mark.asyncio
async def test_synthesize_response_passes_voice_and_speed(assistant):
    from seven.core.ai.models import GenerationResponse
    from seven.core.voice.models import SpeechRequest

    instance, voice_pipeline, _ = assistant

    response = GenerationResponse(
        content="Hello S7VEN",
        model="test-model",
        provider="test-provider",
    )
    voice_pipeline.synthesize.return_value = b"speech-audio"

    await instance.synthesize_response(
        response,
        voice="test-voice",
        speed=1.25,
    )

    voice_pipeline.synthesize.assert_awaited_once_with(
        SpeechRequest(
            text="Hello S7VEN",
            voice="test-voice",
            speed=1.25,
        )
    )


@pytest.mark.asyncio
async def test_synthesis_can_be_interrupted(assistant):
    instance, voice_pipeline, _ = assistant
    from seven.core.ai.models import GenerationResponse

    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def synthesize(request):
        started.set()

        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    voice_pipeline.synthesize.side_effect = synthesize

    response = GenerationResponse(
        content="Hello S7VEN",
        model="test-model",
        provider="test-provider",
    )

    task = asyncio.create_task(
        instance.synthesize_response(response)
    )

    await started.wait()
    instance.interrupt()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert cancelled.is_set()
    assert instance.state is VoiceState.IDLE