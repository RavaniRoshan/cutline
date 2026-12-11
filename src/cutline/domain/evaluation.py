"""Pure evaluation aggregation.

Scores are human judgments supplied in a CSV. Nothing here invents a rating,
and an empty score file produces an explicit no-scores result.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from pathlib import Path
from typing import Any

JUDGMENTS = {"relevant", "partial", "irrelevant"}
COLUMNS = ["query_id", "reviewer", "label", "judgment", "rationale", "constraint_violation"]


def parse_scores(text: str) -> tuple[list[dict[str, str]], list[str]]:
    reader = csv.DictReader(io.StringIO(text))
    warnings: list[str] = []
    rows: list[dict[str, str]] = []
    for index, row in enumerate(reader, start=2):
        normalized = {key: (value or "").strip() for key, value in row.items() if key}
        if not normalized.get("query_id"):
            continue
        if normalized.get("judgment", "") not in JUDGMENTS:
            warnings.append(f"row {index}: unknown judgment '{normalized.get('judgment', '')}' was ignored")
            continue
        if normalized.get("constraint_violation", "") not in {"", "yes", "no", "unknown"}:
            warnings.append(f"row {index}: constraint_violation must be yes, no or unknown")
            normalized["constraint_violation"] = "unknown"
        rows.append(normalized)
    return rows, warnings


def load_scores(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    if not path.exists():
        return [], [f"no score file at {path.name}"]
    return parse_scores(path.read_text(encoding="utf-8"))


def score_rows(
    rows: list[dict[str, str]],
    answer_key: dict[str, dict[str, Any]],
    *,
    expected_per_query: int = 4,
) -> dict[str, Any]:
    if not rows:
        return {
            "status": "no scores",
            "queries": len(answer_key),
            "reviews": 0,
            "relevant_at_4": {},
            "coverage": {"queries_with_a_relevant_result": 0, "queries": len(answer_key), "ratio": 0.0},
            "domain_diversity": {"mean_distinct_domains": 0.0, "queries_measured": 0},
            "hard_constraint_violations": {"yes": 0, "no": 0, "unknown": 0},
            "queries_with_fewer_than_two_useful": [],
            "missing_results": {"expected": expected_per_query * len(answer_key), "scored": 0, "missing": expected_per_query * len(answer_key)},
            "disagreements": [],
            "warnings": ["No human scores were supplied. Nothing was inferred."],
        }
    by_result: dict[tuple[str, str], set[str]] = defaultdict(set)
    reviewers: set[str] = set()
    violations = {"yes": 0, "no": 0, "unknown": 0}
    for row in rows:
        key = (row["query_id"], row["label"])
        by_result[key].add(row["judgment"])
        reviewers.add(row.get("reviewer", ""))
        violation = row.get("constraint_violation", "")
        if violation in violations:
            violations[violation] += 1
    queries = sorted(answer_key)
    relevant_counts: dict[str, int] = {}
    helpful_counts: dict[str, int] = {}
    domains: list[int] = []
    disagreements: list[dict[str, Any]] = []
    scored_labels = 0
    for query_id in queries:
        key = answer_key.get(query_id, {})
        relevant = 0
        helpful = 0
        domain_set: set[str] = set()
        for label, entry in key.items():
            judgments = by_result.get((query_id, label), set())
            if not judgments:
                continue
            scored_labels += 1
            if "relevant" in judgments:
                relevant += 1
                domain = str(entry.get("domain", "unknown")) if isinstance(entry, dict) else "unknown"
                domain_set.add(domain)
            if "relevant" in judgments or "partial" in judgments:
                helpful += 1
            if len(judgments) > 1:
                disagreements.append({"query_id": query_id, "label": label, "judgments": sorted(judgments)})
        relevant_counts[query_id] = relevant
        helpful_counts[query_id] = helpful
        if key:
            domains.append(len(domain_set))
    covered = sum(1 for count in relevant_counts.values() if count > 0)
    return {
        "status": "scored",
        "queries": len(queries),
        "reviews": len(rows),
        "reviewers": sorted(name for name in reviewers if name),
        "relevant_at_4": relevant_counts,
        "coverage": {"queries_with_a_relevant_result": covered, "queries": len(queries), "ratio": covered / len(queries) if queries else 0.0},
        "domain_diversity": {"mean_distinct_domains": sum(domains) / len(domains) if domains else 0.0, "queries_measured": len(domains)},
        "hard_constraint_violations": violations,
        "queries_with_fewer_than_two_useful": [query for query, count in helpful_counts.items() if count < 2],
        "missing_results": {
            "expected": expected_per_query * len(queries),
            "scored": scored_labels,
            "missing": max(0, expected_per_query * len(queries) - scored_labels),
        },
        "disagreements": disagreements,
        "warnings": [],
    }


def render_report(metrics: dict[str, Any], *, generated_at: str = "", automated: dict[str, int] | None = None) -> str:
    relevant = sum(metrics.get("relevant_at_4", {}).values()) if metrics.get("relevant_at_4") else 0
    coverage = metrics.get("coverage", {})
    diversity = metrics.get("domain_diversity", {})
    violations = metrics.get("hard_constraint_violations", {})
    lines = [
        "# Evaluation report",
        "",
        f"Generated: {generated_at or 'not recorded'}",
        "",
        "## Reference quality",
        "",
        f"Status: **{'NOT RUN' if metrics.get('status') == 'no scores' else 'PARTIAL (human scores supplied)'}**",
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Queries | {metrics.get('queries', 0)} |",
        f"| Reviews | {metrics.get('reviews', 0)} |",
        f"| Relevant results (sum) | {relevant} |",
        f"| Queries with at least one relevant result | {coverage.get('queries_with_a_relevant_result', 0)} / {coverage.get('queries', 0)} |",
        f"| Mean distinct domains among relevant results | {diversity.get('mean_distinct_domains', 0.0):.2f} |",
        f"| Hard constraint violations (yes / no / unknown) | {violations.get('yes', 0)} / {violations.get('no', 0)} / {violations.get('unknown', 0)} |",
        f"| Queries with fewer than two useful results | {len(metrics.get('queries_with_fewer_than_two_useful', []))} |",
        f"| Missing results in the denominator | {metrics.get('missing_results', {}).get('missing', 0)} |",
        f"| Reviewer disagreements | {len(metrics.get('disagreements', []))} |",
        "",
    ]
    if automated is not None:
        lines.extend(
            [
                "### Automated retrieval summary",
                "",
                "This is not a relevance judgment.",
                "",
                f"- Prompts: {automated.get('prompts', 0)}",
                f"- Queries with at least one result: {automated.get('queries_with_results', 0)}",
                f"- Queries with fewer than two results: {automated.get('queries_with_fewer_than_two', 0)}",
                f"- Total results returned: {automated.get('results', 0)}",
                "",
            ]
        )
    lines.extend(
        [
            "## Controlled page comparison",
            "",
            "Status: **NOT RUN**. No model runs or reviewer ratings were recorded in this build.",
            "The harness is in `eval/comparison/`. Do not represent it as a completed experiment.",
            "",
            "## Human questions still open",
            "",
            "- Can a non-designer choose a direction using ordinary language?",
            "- Does the chosen direction survive implementation with the same behavior?",
            "- Are the two studies materially different without reading the labels?",
            "- Do any motion choices prevent reading or access?",
            "",
            "## Limits",
            "",
            "Two independent reviewers are required for the reference-quality claim. A small exploratory comparison is not general proof. Missing reviews stay missing in every denominator.",
            "",
        ]
    )
    if metrics.get("warnings"):
        lines.extend(["## Warnings", "", *[f"- {warning}" for warning in metrics["warnings"]], ""])
    return "\n".join(lines)
