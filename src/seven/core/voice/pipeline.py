
"""Voice interaction pipeline."""

from seven.core.voice.exceptions import AudioInputError
from seven.core.voice.interfaces.provider import (
    SpeechToTextProvider,
    TextToSpeechProvider,
)
from seven.core.voice.models import (
    AudioInput,
    SpeechRequest,
    TranscriptionResult,
)


class VoicePipeline:
    """Coordinate speech transcription and synthesis."""

    def __init__(
        self,
        stt_provider: SpeechToTextProvider,
        tts_provider: TextToSpeechProvider,
    ) -> None:
        self._stt_provider = stt_provider
        self._tts_provider = tts_provider
        self._closed = False
        self._stt_closed = False
        self._tts_closed = stt_provider is tts_provider

    async def transcribe(
        self,
        audio: AudioInput,
    ) -> TranscriptionResult:
        """Transcribe captured audio into text."""
        self._ensure_open()

        if not isinstance(audio, AudioInput):
            raise AudioInputError("Invalid audio input.")

        return await self._stt_provider.transcribe(audio)

    async def synthesize(
        self,
        request: SpeechRequest,
    ) -> bytes:
        """Synthesize speech from text."""
        self._ensure_open()
        return await self._tts_provider.synthesize(request)

    async def close(self) -> None:
        """Release voice provider resources."""
        if self._stt_closed and self._tts_closed:
            return

        self._closed = True
        errors = []

        if not self._stt_closed:
            try:
                await self._stt_provider.close()
            except Exception as error:
                errors.append(error)
            else:
                self._stt_closed = True

        if not self._tts_closed:
            try:
                await self._tts_provider.close()
            except Exception as error:
                errors.append(error)
            else:
                self._tts_closed = True

        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ExceptionGroup(
                "One or more voice providers failed to close.",
                errors,
            )

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("Voice pipeline is closed.")
