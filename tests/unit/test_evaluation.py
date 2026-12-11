from __future__ import annotations

import json
from pathlib import Path

from cutline.domain.evaluation import load_scores, parse_scores, score_rows
from cutline.eval_harness import prepare_eval

MOCK = Path(__file__).resolve().parents[1] / "fixtures" / "eval_mock_scores.csv"
KEY = {
    "01": {"A": {"id": "a", "domain": "a.example"}, "B": {"id": "b", "domain": "b.example"}, "C": {"id": "c", "domain": "c.example"}, "D": {"id": "d", "domain": "d.example"}},
    "02": {"A": {"id": "e", "domain": "a.example"}, "B": {"id": "f", "domain": "f.example"}, "C": {"id": "g", "domain": "g.example"}, "D": {"id": "h", "domain": "h.example"}},
}


def test_empty_scores_are_not_inferred():
    metrics = score_rows([], KEY)
    assert metrics["status"] == "no scores"
    assert metrics["reviews"] == 0
    assert metrics["coverage"]["ratio"] == 0
    assert metrics["missing_results"]["missing"] == 8
    assert metrics["warnings"]


def test_mock_scores_are_aggregated_honestly():
    rows, warnings = load_scores(MOCK)
    assert not warnings
    metrics = score_rows(rows, KEY)
    assert metrics["relevant_at_4"] == {"01": 1, "02": 0}
    assert metrics["coverage"] == {"queries_with_a_relevant_result": 1, "queries": 2, "ratio": 0.5}
    assert metrics["domain_diversity"]["mean_distinct_domains"] == 0.5
    assert metrics["hard_constraint_violations"]["yes"] == 1
    assert metrics["queries_with_fewer_than_two_useful"] == ["02"]
    assert metrics["missing_results"] == {"expected": 8, "scored": 4, "missing": 4}
    assert metrics["disagreements"] == []


def test_invalid_judgment_is_warned_and_ignored():
    rows, warnings = parse_scores("query_id,reviewer,label,judgment\n01,r1,A,great\n")
    assert rows == []
    assert warnings and "unknown judgment" in warnings[0]


def test_prepare_eval_creates_blank_honest_workspace(tmp_path: Path, service):
    out = tmp_path / "eval-out"
    result = prepare_eval(service, offline=True, out=out, generated_at="2026-12-11T00:00:00+00:00")
    assert result["human_reviews"] == 0
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["prompts"] == 20
    assert manifest["human_reviews"] == 0
    assert "no relevance judgment" in manifest["note"].lower()
    report = (out / "report.md").read_text()
    assert "NOT RUN" in report
    assert "no scores" not in report.lower() or "NOT RUN" in report
    viewer = (out / "viewer.html").read_text()
    assert "Make a budget limiter feel dependable." in viewer
    assert '"judgment"' not in viewer
    key = json.loads((out / "answer-key.json").read_text())
    assert set(key) == {f"{index:02d}" for index in range(1, 21)}
    sheet = (out / "scoring-sheet.csv").read_text()
    assert sheet.strip() == "query_id,reviewer,label,judgment,rationale,constraint_violation"
    assert (out / "score.py").exists()
    # The deterministic mock scores are a test fixture, never part of a real report.
    assert "r1" not in report
