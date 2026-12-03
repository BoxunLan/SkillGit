"""Seeded client participation independent of observed performance."""

from __future__ import annotations

import math
import random


def participant_count(num_clients: int, participation_rate: float) -> int:
    if num_clients < 1:
        raise ValueError("num_clients must be positive")
    if not 0 < participation_rate <= 1:
        raise ValueError("participation_rate must be in (0, 1]")
    count = max(1, math.floor(num_clients * participation_rate))
    return min(num_clients, count)


def participants_for_round(
    client_ids: tuple[str, ...] | list[str],
    *,
    participation_rate: float,
    seed: int,
    round_index: int,
) -> tuple[str, ...]:
    """Reproduce the participation schedule from its seed and round index."""

    if round_index < 0:
        raise ValueError("round_index must be non-negative")
    if len(client_ids) != len(set(client_ids)):
        raise ValueError("client ids must be unique")
    ordered = list(client_ids)
    rng = random.Random(seed)
    for current_round in range(round_index + 1):
        rng.shuffle(ordered)
        if current_round == round_index:
            count = participant_count(len(ordered), participation_rate)
            return tuple(ordered[:count])
    raise AssertionError("unreachable")


def edit_budget(
    round_index: int,
    *,
    max_rounds: int,
    start: int,
    end: int,
) -> int:
    """Cosine edit schedule from ``start`` to ``end`` inclusive."""

    if max_rounds < 1 or round_index < 0 or start < end or end < 0:
        raise ValueError("invalid cosine edit-budget arguments")
    if max_rounds == 1:
        return start
    progress = min(round_index, max_rounds - 1) / (max_rounds - 1)
    value = end + (start - end) * (1 + math.cos(math.pi * progress)) / 2
    return max(end, min(start, int(round(value))))
