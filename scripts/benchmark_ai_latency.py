
"""Benchmark generation and streaming latency for OpenAI and Ollama."""

import asyncio
import os
import statistics
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from seven.core.ai.models import (
    AIMessage,
    GenerationRequest,
    MessageRole,
)
from seven.core.ai.providers.local_provider import LocalAIProvider
from seven.core.ai.providers.ollama_runtime import OllamaRuntime
from seven.core.ai.providers.openai_provider import OpenAIProvider
from seven.core.config.config_schema import AIConfig


PROMPT = (
    "Explain how an AI assistant processes a user request. "
    "Give a clear answer in approximately 100 words."
)

OPENAI_MODEL = "gpt-4o-mini"
OLLAMA_MODEL = "qwen3.5:4b"
OLLAMA_BASE_URL = "http://localhost:11434"

MAX_TOKENS = 128
WARMUP_RUNS = 1
MEASURED_RUNS = 10


@dataclass
class BenchmarkResult:
    name: str
    durations: list[float]
    failures: int = 0
    first_token_durations: list[float] | None = None
    output_characters: list[int] | None = None


def percentile(values: list[float], percent: float) -> float:
    ordered = sorted(values)
    index = round((len(ordered) - 1) * percent / 100)
    return ordered[index]


def print_result(result: BenchmarkResult) -> None:
    print(f"\n{result.name}")
    print("-" * 48)

    successful = len(result.durations)
    total = successful + result.failures

    print(f"Success rate : {successful}/{total}")
    print(f"Failures     : {result.failures}")

    if not result.durations:
        print("No successful measurements.")
        return

    print(f"Average      : {statistics.mean(result.durations):.2f} ms")
    print(f"Median       : {statistics.median(result.durations):.2f} ms")
    print(f"P95          : {percentile(result.durations, 95):.2f} ms")

    if result.first_token_durations:
        print(
            "Average TTFT : "
            f"{statistics.mean(result.first_token_durations):.2f} ms"
        )

    if result.output_characters:
        total_chars = sum(result.output_characters)
        total_seconds = sum(result.durations) / 1000

        if total_seconds > 0:
            print(
                "Output rate  : "
                f"{total_chars / total_seconds:.1f} characters/sec"
            )


def make_request(model: str) -> GenerationRequest:
    return GenerationRequest(
        messages=(
            AIMessage(
                role=MessageRole.USER,
                content=PROMPT,
            ),
        ),
        model=model,
        temperature=0.2,
        max_tokens=MAX_TOKENS,
        top_p=1.0,
    )


async def benchmark_generate(
    name: str,
    provider,
    model: str,
) -> BenchmarkResult:
    result = BenchmarkResult(name=name, durations=[])

    for index in range(WARMUP_RUNS + MEASURED_RUNS):
        started = time.perf_counter()

        try:
            await provider.generate(make_request(model))
            elapsed = (time.perf_counter() - started) * 1000

            if index >= WARMUP_RUNS:
                result.durations.append(elapsed)

        except Exception as exc:
            if index >= WARMUP_RUNS:
                result.failures += 1
                print(f"  Run {index}: {type(exc).__name__}: {exc}")

    return result


async def benchmark_stream(
    name: str,
    provider,
    model: str,
) -> BenchmarkResult:
    result = BenchmarkResult(
        name=name,
        durations=[],
        first_token_durations=[],
        output_characters=[],
    )

    for index in range(WARMUP_RUNS + MEASURED_RUNS):
        started = time.perf_counter()
        first_token_time = None
        output_length = 0

        try:
            stream: AsyncIterator[str] = provider.stream(
                make_request(model)
            )

            async for chunk in stream:
                if first_token_time is None:
                    first_token_time = time.perf_counter()

                output_length += len(chunk)

            finished = time.perf_counter()

            if index >= WARMUP_RUNS:
                if first_token_time is None:
                    raise RuntimeError("Stream returned no content.")

                result.durations.append(
                    (finished - started) * 1000
                )
                result.first_token_durations.append(
                    (first_token_time - started) * 1000
                )
                result.output_characters.append(output_length)

        except Exception as exc:
            if index >= WARMUP_RUNS:
                result.failures += 1
                print(f"  Run {index}: {type(exc).__name__}: {exc}")

    return result


async def main() -> None:
    api_key = (
        os.getenv("OPENAI_API_KEY")
        or os.getenv("SEVEN_AI__API_KEY")
    )

    if not api_key:
        raise RuntimeError(
            "Set OPENAI_API_KEY or SEVEN_AI__API_KEY before running."
        )

    ollama_config = AIConfig(
        mode="local",
        provider="ollama",
        model=OLLAMA_MODEL,
        local_runtime="ollama",
        local_model=OLLAMA_MODEL,
        local_base_url=OLLAMA_BASE_URL,
        local_request_timeout=120.0,
        request_timeout=60.0,
        temperature=0.2,
        max_tokens=MAX_TOKENS,
        top_p=1.0,
    )

    ollama_runtime = OllamaRuntime(config=ollama_config)
    ollama = LocalAIProvider(
        runtime=ollama_runtime,
        provider_name="ollama",
    )

    openai = OpenAIProvider(
        api_key=api_key,
        model=OPENAI_MODEL,
        timeout=60.0,
    )

    providers = [
        ("OpenAI", openai, OPENAI_MODEL),
        ("Ollama", ollama, OLLAMA_MODEL),
    ]

    try:
        for name, provider, model in providers:
            print(f"\n{'=' * 48}")
            print(f"{name}: {model}")
            print(f"{'=' * 48}")

            generate_result = await benchmark_generate(
                f"{name} - Generate",
                provider,
                model,
            )
            print_result(generate_result)

            stream_result = await benchmark_stream(
                f"{name} - Streaming",
                provider,
                model,
            )
            print_result(stream_result)

    finally:
        await openai.close()
        await ollama.close()


if __name__ == "__main__":
    asyncio.run(main())
