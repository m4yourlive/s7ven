
"""Decode audio payloads received from the frontend."""

import base64
import binascii

from seven.core.voice.exceptions import AudioInputError
from seven.core.voice.models import AudioFormat, AudioInput


class AudioDecoder:
    """Decode Base64 audio payloads into audio input objects."""

    def __init__(
        self,
        max_size: int = 25 * 1024 * 1024,
    ) -> None:
        if (
            isinstance(max_size, bool)
            or not isinstance(max_size, int)
            or max_size <= 0
        ):
            raise ValueError("Maximum audio size must be positive.")

        self._max_size = max_size

    def decode(
        self,
        payload: str,
        audio_format: AudioFormat,
        sample_rate: int = 24000,
    ) -> AudioInput:
        """Decode a Base64 audio payload."""
        if not isinstance(payload, str):
            raise AudioInputError("Audio payload must be a string.")

        if not isinstance(audio_format, AudioFormat):
            raise AudioInputError("Unsupported audio format.")

        # Reject oversized payloads before Base64 decoding allocates the
        # decoded buffer. The length bound allows for Base64 padding.
        maximum_encoded_size = 4 * ((self._max_size + 2) // 3)
        if len(payload) > maximum_encoded_size:
            raise AudioInputError(
                "Audio file exceeds maximum allowed size."
            )

        if len(payload) % 4 == 0 and payload:
            padding = len(payload) - len(payload.rstrip("="))
            estimated_size = (len(payload) // 4) * 3 - min(padding, 2)
            if estimated_size > self._max_size:
                raise AudioInputError(
                    "Audio file exceeds maximum allowed size."
                )

        try:
            encoded = payload.encode("ascii")
            data = base64.b64decode(encoded, validate=True)
        except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
            raise AudioInputError("Invalid Base64 audio payload.") from exc

        if not data:
            raise AudioInputError("Decoded audio data cannot be empty.")

        if len(data) > self._max_size:
            raise AudioInputError("Audio file exceeds maximum allowed size.")

        try:
            return AudioInput(
                data=data,
                format=audio_format,
                sample_rate=sample_rate,
            )
        except ValueError as exc:
            raise AudioInputError("Invalid audio input metadata.") from exc
