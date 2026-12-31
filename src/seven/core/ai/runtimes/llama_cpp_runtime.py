"""Local runtime for llama-server's OpenAI-compatible chat API."""

from seven.core.ai.interfaces.local_runtime import LocalModelRuntime
from seven.core.ai.providers.openai_compatible_provider import OpenAICompatibleProvider
from seven.core.config.config_schema import AIConfig


class LlamaCppRuntime(OpenAICompatibleProvider, LocalModelRuntime):
    """Run chat requests against an already running llama-server."""

    def __init__(self, config: AIConfig) -> None:
        endpoint = (config.local_base_url or "http://localhost:8080").rstrip("/")
        if not endpoint.endswith("/v1"):
            endpoint += "/v1"

        super().__init__(
            # The SDK requires a nonempty token for keyless local servers.
            api_key="local",
            provider_name="llama.cpp",
            base_url=endpoint,
            model=config.local_model,
            timeout=config.local_request_timeout,
        )

    @property
    def runtime_name(self) -> str:
        return self.name
