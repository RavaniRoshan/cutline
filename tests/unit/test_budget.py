from __future__ import annotations

import pytest

from cutline.domain.budget import parse_limit, simulate_budget


def test_default_example():
    result = simulate_budget(10, [3, 4, 5])
    assert [row["decision"] for row in result["rows"]] == ["admitted", "admitted", "blocked"]
    assert result["spent"] == 7
    assert result["remaining"] == 3
    assert result["admitted"] == 2
    assert result["blocked"] == 1


def test_equality_is_admitted():
    result = simulate_budget(12, [3, 4, 5])
    assert all(row["decision"] == "admitted" for row in result["rows"])
    assert result["spent"] == 12
    assert result["remaining"] == 0
    assert result["rows"][-1]["expression"] == "7 + 5 <= 12"


def test_insufficient_budget_is_blocked():
    result = simulate_budget(10, [3, 4, 5])
    assert result["rows"][-1]["expression"] == "7 + 5 > 10"


@pytest.mark.parametrize("limit", [0, -1, 100, 3.5, True, "10"])
def test_invalid_limits_rejected(limit):
    with pytest.raises(ValueError):
        simulate_budget(limit, [3, 4, 5])  # type: ignore[arg-type]


@pytest.mark.parametrize("costs", [[], [-1], [1.5], [1] * 9])
def test_invalid_costs_rejected(costs):
    with pytest.raises(ValueError):
        simulate_budget(10, costs)


@pytest.mark.parametrize("raw", ["", " ", "3.5", "-1", "+2", "1e2", "Infinity", "NaN", "0", "100", "１２"])
def test_parse_limit_rejects(raw):
    with pytest.raises(ValueError):
        parse_limit(raw)


@pytest.mark.parametrize("raw,expected", [("10", 10), (" 12 ", 12), ("99", 99), ("01", 1)])
def test_parse_limit_accepts(raw, expected):
    assert parse_limit(raw) == expected
