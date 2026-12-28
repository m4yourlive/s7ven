
"""Verify optimized memory fitting preserves original behavior."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from seven.core.conversations.memory_token_budget import (
    MemoryTokenBudgetManager,
)


def make_memories(contents: list[str]) -> list[SimpleNamespace]:
    """Create synthetic memory records."""
    return [
        SimpleNamespace(content=content, id=index)
        for index, content in enumerate(contents)
    ]


def reference_fit(
    manager: MemoryTokenBudgetManager,
    memories,
) -> tuple:
    """Reproduce the original incremental candidate-rendering algorithm."""
    if isinstance(memories, (str, bytes)):
        raise TypeError(
            "memories must be an iterable of memory objects."
        )

    selected = []

    for memory in memories:
        content = getattr(memory, "content", None)

        if not isinstance(content, str):
            raise TypeError(
                "Every memory must contain string content."
            )

        if not content.strip():
            continue

        candidate = (*selected, memory)
        rendered_context = manager.render_context(candidate)

        if manager.estimate_tokens(rendered_context) <= manager.max_tokens:
            selected.append(memory)

    return tuple(selected)


@pytest.mark.parametrize(
    ("contents", "max_tokens", "chars_per_token"),
    [
        (["alpha"], 100, 4),
        (["alpha", "beta", "gamma"], 100, 4),
        (["  alpha  ", "", "   ", "beta"], 100, 4),
        (["a" * 100, "small", "b" * 200, "last"], 30, 4),
        (["alpha", "beta", "gamma"], 20, 1),
        (["x" * 100, "valid"], 10, 4),
        (["one", "two", "three", "four"], 15, 3),
    ],
)
def test_optimized_fit_matches_original_selection(
    contents,
    max_tokens,
    chars_per_token,
):
    """Selected memories must match the original implementation."""
    manager = MemoryTokenBudgetManager(
        max_tokens=max_tokens,
        chars_per_token=chars_per_token,
    )
    memories = make_memories(contents)

    expected = reference_fit(manager, memories)
    actual = manager.fit_memories(memories)

    assert actual == expected
    assert all(
        actual_item is expected_item
        for actual_item, expected_item in zip(actual, expected)
    )


def test_optimized_fit_matches_original_context():
    """Rendered context must remain identical."""
    manager = MemoryTokenBudgetManager(
        max_tokens=100,
        chars_per_token=4,
    )
    memories = make_memories(
        ["First memory", "Second memory", "Third memory"]
    )

    expected = reference_fit(manager, memories)
    actual = manager.fit_memories(memories)

    assert manager.render_context(actual) == (
        manager.render_context(expected)
    )


def test_optimized_fit_supports_generators():
    """Memory generators must remain supported."""
    manager = MemoryTokenBudgetManager(max_tokens=100)

    memories = make_memories(["alpha", "beta", "gamma"])

    actual = manager.fit_memories(
        memory for memory in memories
    )
    expected = reference_fit(manager, memories)

    assert actual == expected


def test_optimized_fit_skips_oversized_memory_and_continues():
    """An oversized memory must not prevent later memories from fitting."""
    manager = MemoryTokenBudgetManager(
        max_tokens=15,
        chars_per_token=4,
    )
    memories = make_memories(
        ["small", "x" * 200, "another small"]
    )

    expected = reference_fit(manager, memories)
    actual = manager.fit_memories(memories)

    assert actual == expected


def test_optimized_fit_rejects_invalid_content():
    """Invalid memory content must still raise TypeError."""
    manager = MemoryTokenBudgetManager(max_tokens=100)
    memories = [
        SimpleNamespace(content="valid"),
        SimpleNamespace(content=None),
    ]

    with pytest.raises(TypeError):
        manager.fit_memories(memories)
