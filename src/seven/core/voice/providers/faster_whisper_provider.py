
"""Local Faster-Whisper speech-to-text provider."""

from __future__ import annotations

import asyncio
import io
import threading
from typing import Any

from seven.core.voice.exceptions import (
    TranscriptionError,
    VoiceProviderUnavailableError,
)
from seven.core.voice.interfaces.provider import SpeechToTextProvider
from seven.core.voice.models import AudioInput, TranscriptionResult


class FasterWhisperSTTProvider(SpeechToTextProvider):
    """Provide local speech transcription using Faster-Whisper."""

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type

        self._model: Any | None = None
        self._lock = threading.Lock()
        self._closed = False

    def _get_model(self) -> Any:
        """Load the Whisper model lazily."""
        if self._closed:
            raise RuntimeError("Faster-Whisper provider is closed.")

        if self._model is not None:
            return self._model

        try:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self._model_size,
                device=self._device,
                compute_type=self._compute_type,
            )
        except ImportError as exc:
            raise VoiceProviderUnavailableError(
                "Faster-Whisper is not installed."
            ) from exc
        except Exception as exc:
            raise VoiceProviderUnavailableError(
                "Failed to initialize Faster-Whisper model."
            ) from exc

        return self._model

    def _transcribe_sync(
        self,
        audio: AudioInput,
    ) -> TranscriptionResult:
        """Run synchronous transcription."""
        with self._lock:
            model = self._get_model()

            try:
                audio_stream = io.BytesIO(audio.data)

                segments, info = model.transcribe(
                    audio_stream,
                    beam_size=5,
                )

                text = " ".join(
                    segment.text.strip()
                    for segment in segments
                    if segment.text.strip()
                ).strip()

                if not text:
                    raise TranscriptionError(
                        "No speech could be recognized."
                    )

                return TranscriptionResult(
                    text=text,
                    language=info.language,
                )

            except TranscriptionError:
                raise
            except Exception as exc:
                raise TranscriptionError(
                    "Faster-Whisper transcription failed."
                ) from exc

    async def transcribe(
        self,
        audio: AudioInput,
    ) -> TranscriptionResult:
        """Transcribe audio asynchronously."""
        if self._closed:
            raise RuntimeError("Faster-Whisper provider is closed.")

        return await asyncio.to_thread(
            self._transcribe_sync,
            audio,
        )

    async def close(self) -> None:
        """Release the loaded model."""
        def release() -> None:
            with self._lock:
                self._closed = True
                self._model = None

        await asyncio.to_thread(release)
