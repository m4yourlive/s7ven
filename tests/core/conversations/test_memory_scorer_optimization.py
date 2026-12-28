
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from seven.core.conversations import (
    MemoryScorer,
)
from seven.core.conversations.memory_contracts import (
    MemoryScoringContext,
)


def make_memory(
    memory_id="memory-001",
    content="I am a software developer.",
    category="personal",
    importance=0.8,
    conversation_id="conversation-001",
    created_at=None,
):
    return SimpleNamespace(
        id=memory_id,
        content=content,
        category=category,
        importance=importance,
        conversation_id=conversation_id,
        created_at=created_at,
    )


def test_score_many_matches_individual_score_results():
    scorer = MemoryScorer()
    memories = [
        make_memory(memory_id="one"),
        make_memory(
            memory_id="two",
            content="I develop Python applications.",
            importance=0.6,
        ),
        make_memory(
            memory_id="three",
            content="I enjoy reading books.",
            importance=0.4,
        ),
    ]

    individual = [
        scorer.score("software developer", memory)
        for memory in memories
    ]
    batch = scorer.score_many("software developer", memories)

    assert batch == individual


def test_contextual_scoring_is_deterministic():
    scorer = MemoryScorer()
    reference_time = datetime(2026, 1, 1, tzinfo=timezone.utc)

    context = MemoryScoringContext(
        preferred_categories=("personal",),
        conversation_id="conversation-001",
        reference_time=reference_time,
    )

    memory = make_memory(
        created_at=reference_time - timedelta(days=10),
    )

    first = scorer.score("software developer", memory, context)
    second = scorer.score("software developer", memory, context)

    assert first == second


def test_contextual_scoring_preserves_metadata():
    scorer = MemoryScorer()
    reference_time = datetime(2026, 1, 1, tzinfo=timezone.utc)

    context = MemoryScoringContext(
        preferred_categories=("personal",),
        conversation_id="conversation-001",
        reference_time=reference_time,
    )

    memory = make_memory(
        created_at=reference_time - timedelta(days=10),
    )

    breakdown = scorer.explain(
        "software developer",
        memory,
        context,
    )

    assert 0.0 <= breakdown.lexical_score <= 1.0
    assert 0.0 <= breakdown.category_score <= 1.0
    assert 0.0 <= breakdown.conversation_score <= 1.0
    assert 0.0 <= breakdown.recency_score <= 1.0
    assert 0.0 <= breakdown.contextual_score <= 1.0
    assert 0.0 <= breakdown.combined_score <= 1.0


def test_recency_score_decreases_with_memory_age():
    scorer = MemoryScorer()
    reference_time = datetime(2026, 1, 1, tzinfo=timezone.utc)

    context = MemoryScoringContext(
        reference_time=reference_time,
    )

    recent = make_memory(
        memory_id="recent",
        created_at=reference_time - timedelta(days=1),
    )
    old = make_memory(
        memory_id="old",
        created_at=reference_time - timedelta(days=60),
    )

    recent_score = scorer.explain(
        "software developer",
        recent,
        context,
    )
    old_score = scorer.explain(
        "software developer",
        old,
        context,
    )

    assert recent_score.recency_score > old_score.recency_score


def test_cached_text_preparation_returns_identical_results():
    scorer = MemoryScorer()
    text = "Software Developer builds Python applications."

    first = scorer._prepare_text(text)
    second = scorer._prepare_text(text)

    assert first == second
    assert first[0] == "software developer builds python applications"
    assert isinstance(first[1], frozenset)


def test_ranking_with_limit_matches_full_ranking_prefix():
    scorer = MemoryScorer()

    memories = [
        make_memory(memory_id="one", importance=0.3),
        make_memory(
            memory_id="two",
            content="I build software products.",
            importance=0.7,
        ),
        make_memory(
            memory_id="three",
            content="I am a software developer.",
            importance=0.9,
        ),
        make_memory(
            memory_id="four",
            content="I enjoy gardening.",
            importance=0.2,
        ),
    ]

    full = scorer.rank("software developer", memories)
    limited = scorer.rank("software developer", memories, limit=2)

    assert limited == full[:2]
