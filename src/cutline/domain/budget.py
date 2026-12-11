"""A tiny illustrative budget model shared by the page renderer and tests."""

from __future__ import annotations

import math
from typing import Any


def simulate_budget(limit: int, costs: list[int]) -> dict[str, Any]:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit must be an integer")
    if not 1 <= limit <= 99:
        raise ValueError("limit must be between 1 and 99")
    if not costs or len(costs) > 8 or any((not isinstance(c, int)) or c < 0 for c in costs):
        raise ValueError("costs must be a short list of nonnegative integers")
    spent = 0
    rows = []
    for number, cost in enumerate(costs, start=1):
        before = spent
        admitted = spent + cost <= limit
        if admitted:
            spent += cost
        rows.append(
            {
                "request": number,
                "cost": cost,
                "spent_before": before,
                "decision": "admitted" if admitted else "blocked",
                "spent_after": spent,
                "remaining": limit - spent,
                "expression": f"{before} + {cost} {'<=' if admitted else '>'} {limit}",
            }
        )
    return {
        "limit": limit,
        "costs": costs,
        "rows": rows,
        "spent": spent,
        "remaining": limit - spent,
        "admitted": sum(1 for row in rows if row["decision"] == "admitted"),
        "blocked": sum(1 for row in rows if row["decision"] == "blocked"),
    }


def parse_limit(raw: str) -> int:
    """Strict parsing for the browser and CLI: no fractions, negatives or infinity."""
    text = raw.strip()
    if not text:
        raise ValueError("Enter a whole-number limit.")
    if not text.isascii() or not text.isdigit():
        raise ValueError("Use whole units only: no fractions, negatives, signs or exponent notation.")
    value = int(text)
    if not math.isfinite(value):
        raise ValueError("The limit must be finite.")
    if not 1 <= value <= 99:
        raise ValueError("Use a limit between 1 and 99 units.")
    return value
