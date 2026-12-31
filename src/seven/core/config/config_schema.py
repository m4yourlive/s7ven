
"""Application configuration schemas for S7VEN."""

from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
)
from urllib.parse import urlsplit

class StrictConfigModel(BaseModel):
    """Base model for Seven configuration."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
    )

class AppIdentityConfig(StrictConfigModel):
    name: str = "Seven"
    version: str = "0.2.0"
    environment: str = "development"

class RuntimeConfig(StrictConfigModel):
    debug: bool = True
    log_level: str = "DEBUG"
    auto_start: bool = False
    minimize_to_tray: bool = True

class StorageConfig(StrictConfigModel):
    data_directory: Path = Path("data")
    database_name: str = "seven.db"

class AIConfig(StrictConfigModel):
    """Configuration contract for local and cloud AI providers."""

    mode: Literal["api", "local"] = "api"

    # API provider configuration
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    api_key: SecretStr | None = None
    api_base_url: str | None = None

    # Local runtime configuration
    local_runtime: str = "ollama"
    local_model: str = "llama3.2"
    local_model_path: Path | None = None
    local_base_url: str | None = Field(
        default_factory=lambda data: (
            "http://localhost:8080"
            if data.get("local_runtime") == "llama.cpp"
            else "http://localhost:11434"
        )
    )
    local_request_timeout: float = Field(default=120.0, gt=0)

    # User preferences for assistant replies
    personality_preset: Literal["default", "focused", "friendly", "analytical"] = "default"
    assistant_name: str = Field(default="", max_length=40)
    response_style: Literal["adaptive", "concise", "detailed"] = "adaptive"
    custom_instructions: str = Field(default="", max_length=2000)

    @field_validator("assistant_name", "custom_instructions")
    @classmethod
    def normalize_personality_text(cls, value: str) -> str:
        return value.strip()

    # Shared generation configuration
    request_timeout: float = Field(default=60.0, gt=0)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    top_p: float = Field(default=1.0, gt=0.0, le=1.0)

    max_tokens: int | None = Field(default=None, gt=0)

    frequency_penalty: float = Field(
        default=0.0,
        ge=-2.0,
        le=2.0,
    )
    presence_penalty: float = Field(
        default=0.0,
        ge=-2.0,
        le=2.0,
    )

    stream_enabled: bool = True

    @field_validator("mode", mode="before")
    @classmethod
    def normalize_mode(cls, value: str) -> str:
        if not isinstance(value, str):
            return value

        return value.strip().lower()

    @field_validator("provider", "local_runtime")
    @classmethod
    def normalize_provider_identifier(cls, value: str) -> str:
        normalized = value.strip().lower()

        if not normalized:
            raise ValueError("Provider identifier cannot be empty.")

        return normalized

    @field_validator("model", "local_model")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Model identifier cannot be empty.")

        return normalized

    @field_validator("api_base_url", "local_base_url")
    @classmethod
    def validate_optional_url(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()

        if not normalized:
            raise ValueError("URL cannot be empty.")

        if any(character.isspace() for character in normalized):
            raise ValueError("URL cannot contain whitespace.")

        try:
            parsed = urlsplit(normalized)

            if parsed.scheme not in {"http", "https"}:
                raise ValueError("URL must use HTTP or HTTPS.")

            if not parsed.hostname:
                raise ValueError("URL must contain a valid hostname.")

            if parsed.username is not None or parsed.password is not None:
                raise ValueError("URL cannot contain credentials.")

            if parsed.query or parsed.fragment:
                raise ValueError(
                    "Base URL cannot contain a query or fragment."
                )

            if parsed.port is not None and parsed.port == 0:
                raise ValueError("URL port must be greater than zero.")

        except ValueError as exc:
            raise ValueError(f"Invalid base URL: {exc}") from exc

        return normalized

class VoiceConfig(StrictConfigModel):
    """Configure voice interaction behavior."""

    enabled: bool = True
    input_enabled: bool = True
    output_enabled: bool = True

    stt_provider: str = "faster_whisper"
    stt_model: str = "base"
    stt_device: str = "cpu"
    stt_compute_type: str = "int8"

    tts_provider: str = "piper"
    tts_model_path: str = (
        "data/voice/models/en_US-lessac-medium.onnx"
    )
    tts_length_scale: float = Field(default=1.0, gt=0)

    speech_rate: int = Field(default=175, ge=80, le=300)
    speech_voice: str = "alloy"

    wake_word_enabled: bool = False
    wake_word: str = "hey seven"

    vad_enabled: bool = True
    vad_threshold: float = Field(default=500.0, gt=0)
    silence_duration_ms: int = Field(default=600, ge=100, le=5000)

    max_audio_size_mb: int = Field(default=25, ge=1, le=100)

class AppConfig(StrictConfigModel):
    app: AppIdentityConfig = Field(
        default_factory=AppIdentityConfig,
    )
    runtime: RuntimeConfig = Field(
        default_factory=RuntimeConfig,
    )
    storage: StorageConfig = Field(
        default_factory=StorageConfig,
    )
    ai: AIConfig = Field(
        default_factory=AIConfig,
    )
    voice: VoiceConfig = Field(
        default_factory=VoiceConfig,
    )