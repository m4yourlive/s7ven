
"""Local Piper text-to-speech provider."""

from __future__ import annotations

import asyncio
import io
import threading
import wave
from pathlib import Path
from typing import Any

from seven.core.voice.exceptions import (
    SpeechSynthesisError,
    VoiceProviderUnavailableError,
)
from seven.core.voice.interfaces.provider import TextToSpeechProvider
from seven.core.voice.models import SpeechRequest


class PiperTTSProvider(TextToSpeechProvider):
    """Provide local speech synthesis using Piper."""

    def __init__(
        self,
        model_path: str,
        length_scale: float = 1.0,
    ) -> None:
        self._model_path = Path(model_path)
        self._length_scale = length_scale
        self._voice: Any | None = None
        self._lock = threading.Lock()
        self._closed = False

    def _get_voice(self) -> Any:
        """Load the Piper voice lazily."""
        if self._closed:
            raise RuntimeError("Piper provider is closed.")

        if self._voice is not None:
            return self._voice

        if not self._model_path.is_file():
            raise VoiceProviderUnavailableError(
                f"Piper model not found: {self._model_path}"
            )

        try:
            from piper_tts import PiperVoice

            self._voice = PiperVoice.load(str(self._model_path))
        except ImportError as exc:
            raise VoiceProviderUnavailableError(
                "Piper TTS is not installed."
            ) from exc
        except Exception as exc:
            raise VoiceProviderUnavailableError(
                "Failed to load Piper voice model."
            ) from exc

        return self._voice

    def _synthesize_sync(self, request: SpeechRequest) -> bytes:
        """Run synchronous speech synthesis."""
        with self._lock:
            voice = self._get_voice()

            try:
                from piper_tts import SynthesisConfig

                config = SynthesisConfig(
                    length_scale=self._length_scale / request.speed,
                )

                output = io.BytesIO()

                with wave.open(output, "wb") as wav_file:
                    voice.synthesize_wav(
                        request.text,
                        wav_file,
                        syn_config=config,
                    )

                audio = output.getvalue()

                if not audio:
                    raise SpeechSynthesisError(
                        "Piper produced empty audio."
                    )

                return audio

            except SpeechSynthesisError:
                raise
            except Exception as exc:
                raise SpeechSynthesisError(
                    "Piper speech synthesis failed."
                ) from exc

    async def synthesize(self, request: SpeechRequest) -> bytes:
        """Synthesize speech asynchronously."""
        if self._closed:
            raise RuntimeError("Piper provider is closed.")

        return await asyncio.to_thread(
            self._synthesize_sync,
            request,
        )

    async def close(self) -> None:
        """Release the loaded voice model."""

        def release() -> None:
            with self._lock:
                self._closed = True
                self._voice = None

        await asyncio.to_thread(release)
