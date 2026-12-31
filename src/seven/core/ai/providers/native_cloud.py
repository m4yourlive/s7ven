"""Native text adapters for Gemini and xAI."""

import asyncio
import json
from collections.abc import AsyncIterator
from urllib.parse import quote

import httpx

from seven.core.ai import exceptions as errors
from seven.core.ai.interfaces import AIProvider
from seven.core.ai.models import (
    GenerationRequest,
    GenerationResponse,
    ProviderCapabilities,
)


class NativeCloudProvider(AIProvider):
    """Share HTTP lifecycle and error handling for native REST APIs."""

    capabilities = ProviderCapabilities(
        supports_frequency_penalty=False,
        supports_presence_penalty=False,
    )

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self._model = model
        self._closed = False
        self._client = httpx.AsyncClient(
            base_url=self.base_url, headers=self.auth_headers(api_key), timeout=timeout
        )

    async def _request(self, method: str, path: str, **kwargs):
        if self.is_closed:
            raise errors.AIProviderUnavailableError("Provider is closed.")
        attempts = 3 if method == "GET" else 1
        for attempt in range(attempts):
            try:
                response = await self._client.request(method, path, **kwargs)
            except httpx.TimeoutException:
                failure = errors.AIProviderTimeoutError("Provider request timed out.")
            except httpx.TransportError:
                failure = errors.AIProviderNetworkError("Provider connection failed.")
            else:
                status = response.status_code
                if response.is_success:
                    try:
                        payload = response.json()
                    except ValueError:
                        raise errors.AIResponseError("Invalid provider JSON.") from None
                    if not isinstance(payload, dict):
                        raise errors.AIResponseError("Invalid provider response.")
                    return payload
                if status in (401, 403):
                    raise errors.AIAuthenticationError("Provider rejected credentials.")
                if status == 429:
                    raise errors.AIRateLimitError("Provider rate limit reached.")
                if status < 500:
                    raise errors.AIRequestError(
                        f"Provider rejected request (HTTP {status})."
                    )
                failure = errors.AIProviderUnavailableError(
                    f"Provider returned HTTP {status}."
                )
            if attempt + 1 == attempts:
                raise failure from None
            await asyncio.sleep(0.1 * 2**attempt)

    async def validate_connection(self) -> None:
        """Verify credentials and the configured model without generating text."""
        payload = await self._request("GET", self.model_path(self._model))
        if not self.valid_model(payload):
            raise errors.AIResponseError("Provider did not return model metadata.")

    @staticmethod
    def _ensure_text_request(request: GenerationRequest) -> None:
        if request.tools or any(
            message.role.value == "tool" or message.tool_calls
            for message in request.messages
        ):
            raise errors.AIProviderCapabilityError(
                "This adapter supports text chat only."
            )

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        self._ensure_text_request(request)
        path, body = self.generation_input(request)
        payload = await self._request("POST", path, json=body)
        try:
            content = self.extract_text(payload)
            return GenerationResponse(
                content=content, model=request.model, provider=self.name
            )
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise errors.AIResponseError(
                "Provider returned no valid text response."
            ) from None

    async def stream(self, request: GenerationRequest) -> AsyncIterator[str]:
        if self.is_closed:
            raise errors.AIProviderUnavailableError("Provider is closed.")
        self._ensure_text_request(request)
        path, body = self.generation_input(request)
        path = self.streaming_path(path, body)
        try:
            async with self._client.stream("POST", path, json=body) as response:
                status = response.status_code
                if status in (401, 403):
                    raise errors.AIAuthenticationError("Provider rejected credentials.")
                if status == 429:
                    raise errors.AIRateLimitError("Provider rate limit reached.")
                if status >= 500:
                    raise errors.AIProviderUnavailableError(
                        f"Provider returned HTTP {status}."
                    )
                if not response.is_success:
                    raise errors.AIRequestError(
                        f"Provider rejected request (HTTP {status})."
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    text = self.stream_text(json.loads(data))
                    if text:
                        yield text
        except httpx.TimeoutException:
            raise errors.AIProviderTimeoutError("Provider stream timed out.") from None
        except httpx.TransportError:
            raise errors.AIProviderNetworkError("Provider connection failed.") from None
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise errors.AIResponseError("Invalid provider stream response.") from None

    async def close(self) -> None:
        if not self._closed:
            self._closed = True
            await self._client.aclose()


class GeminiProvider(NativeCloudProvider):
    name = "gemini"
    base_url = "https://generativelanguage.googleapis.com/v1beta/"

    @staticmethod
    def auth_headers(api_key):
        return {"x-goog-api-key": api_key}

    @staticmethod
    def model_path(model):
        return "models/" + quote(model.removeprefix("models/"), safe="")

    @staticmethod
    def valid_model(payload):
        return bool(payload.get("name"))

    def generation_input(self, request):
        options = {"temperature": request.temperature, "topP": request.top_p}
        if request.max_tokens is not None:
            options["maxOutputTokens"] = request.max_tokens
        contents, system = [], []
        for message in request.messages:
            part = {"text": message.content}
            if message.role.value == "system":
                system.append(part)
            else:
                role = "model" if message.role.value == "assistant" else "user"
                contents.append({"role": role, "parts": [part]})
        body = {"contents": contents, "generationConfig": options}
        if system:
            body["systemInstruction"] = {"parts": system}
        return self.model_path(request.model) + ":generateContent", body

    @staticmethod
    def extract_text(payload):
        parts = payload["candidates"][0]["content"]["parts"]
        return "".join(
            part.get("text", "") for part in parts if not part.get("thought")
        )

    @staticmethod
    def streaming_path(path, body):
        return path.replace(":generateContent", ":streamGenerateContent") + "?alt=sse"

    def stream_text(self, payload):
        if "error" in payload or payload.get("promptFeedback", {}).get("blockReason"):
            raise errors.AIResponseError("Gemini could not complete the stream.")
        candidates = payload.get("candidates", [])
        if not candidates or "content" not in candidates[0]:
            return ""
        return self.extract_text(payload)


class GrokProvider(NativeCloudProvider):
    name = "grok"
    base_url = "https://api.x.ai/v1/"

    @staticmethod
    def auth_headers(api_key):
        return {"Authorization": f"Bearer {api_key}"}

    @staticmethod
    def model_path(model):
        return "models/" + quote(model, safe="")

    @staticmethod
    def valid_model(payload):
        return bool(payload.get("id"))

    @staticmethod
    def generation_input(request):
        body = {
            "model": request.model,
            "input": [
                {"role": m.role.value, "content": m.content} for m in request.messages
            ],
            "store": False,
        }
        if request.max_tokens is not None:
            body["max_output_tokens"] = request.max_tokens
        return "responses", body

    @staticmethod
    def extract_text(payload):
        if payload.get("status") != "completed":
            raise ValueError("Incomplete response")
        return "".join(
            part["text"]
            for item in payload["output"]
            if item["type"] == "message"
            for part in item["content"]
            if part["type"] == "output_text"
        )

    capabilities = ProviderCapabilities(
        supports_temperature=False,
        supports_top_p=False,
        supports_frequency_penalty=False,
        supports_presence_penalty=False,
    )

    @staticmethod
    def streaming_path(path, body):
        body["stream"] = True
        return path

    @staticmethod
    def stream_text(payload):
        event = payload["type"]
        if event in {"error", "response.failed", "response.incomplete"}:
            raise errors.AIResponseError("xAI could not complete the stream.")
        return payload["delta"] if event == "response.output_text.delta" else ""


class XAIProvider(GrokProvider):
    name = "xai"
