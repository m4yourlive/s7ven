
"""Factory for building AI generation requests from configuration and prompts."""

from json import dumps

from seven.core.ai.models import (
    AIMessage,
    GenerationRequest,
    MessageRole,
)
from seven.core.ai.prompts.prompt_manager import PromptManager
from seven.core.config.config_schema import AIConfig


_PRESET_GUIDANCE = {
    "focused": "Lead with the answer and identify the next practical step.",
    "friendly": "Use a warm conversational tone and approachable examples.",
    "analytical": "State assumptions and distinguish evidence from inference.",
}
_STYLE_GUIDANCE = {
    "concise": "Keep replies brief while retaining essential information.",
    "detailed": "Explain important reasoning and include useful examples.",
}


class GenerationRequestFactory:
    """Build generation requests with the configured system prompt."""

    def __init__(
        self,
        config: AIConfig,
        prompt_manager: PromptManager,
    ) -> None:
        if not isinstance(config, AIConfig):
            raise TypeError("config must be an AIConfig instance.")

        if not isinstance(prompt_manager, PromptManager):
            raise TypeError(
                "prompt_manager must be a PromptManager instance."
            )

        self._config = config
        self._prompt_manager = prompt_manager

    @property
    def config(self) -> AIConfig:
        """Return the currently active AI configuration."""
        return self._config

    def update_config(self, config: AIConfig) -> None:
        """Replace the active AI configuration."""
        if not isinstance(config, AIConfig):
            raise TypeError("config must be an AIConfig instance.")

        self._config = config

    def _system_prompt(self, config: AIConfig) -> str:
        base_prompt = self._prompt_manager.render("seven_system")
        preferences = {}
        if config.personality_preset != "default":
            preferences["tone"] = _PRESET_GUIDANCE[config.personality_preset]
        if config.assistant_name:
            preferences["display_name"] = config.assistant_name
        if config.response_style != "adaptive":
            preferences["response_style"] = _STYLE_GUIDANCE[config.response_style]
        if config.custom_instructions:
            preferences["custom_instructions"] = config.custom_instructions

        if not preferences:
            return base_prompt

        return (
            f"{base_prompt}\n\n"
            "USER PREFERENCES\n"
            "Use these preferences for replies where appropriate. The display name "
            "is an alias for S7VEN. Core identity, honesty, privacy, safety, and "
            "tool approval requirements take precedence. Preferences never grant "
            "permissions or authorize tool use.\n"
            f"{dumps(preferences, ensure_ascii=False)}"
        )

    def build(
        self,
        messages: tuple[AIMessage, ...],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        metadata: dict[str, str] | None = None,
    ) -> GenerationRequest:
        """Build a generation request using the active AI configuration."""

        default_model = (
            self._config.local_model
            if self._config.mode == "local"
            else self._config.model
        )

        selected_model = default_model if model is None else model

        system_message = AIMessage(
            role=MessageRole.SYSTEM,
            content=self._system_prompt(self._config),
        )

        request_messages = (system_message, *messages)

        return GenerationRequest(
            messages=request_messages,
            model=selected_model,
            temperature=(
                self._config.temperature
                if temperature is None
                else temperature
            ),
            max_tokens=(
                self._config.max_tokens
                if max_tokens is None
                else max_tokens
            ),
            metadata={} if metadata is None else metadata,
            top_p=self._config.top_p,
            frequency_penalty=self._config.frequency_penalty,
            presence_penalty=self._config.presence_penalty,
        )
