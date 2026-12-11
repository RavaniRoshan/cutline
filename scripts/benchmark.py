#!/usr/bin/env python3
"""Measure Cutline's performance budgets on this machine.

Synthetic records exist only inside this process and are never written into the
public catalogue. Results are lab data for the documented configuration.
"""

from __future__ import annotations

import json
import platform
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutline.adapters.catalog import CatalogData, CatalogIndex, search_catalog  # noqa: E402
from cutline.data import backstop_brief, catalog_version, get_study  # noqa: E402
from cutline.domain.compiler import compose_study_pair  # noqa: E402
from cutline.domain.models import ReferenceRecord  # noqa: E402
from cutline.domain.vocabulary import parse_query  # noqa: E402

SYNTHETIC_COUNT = 10_000
WARM_QUERIES = 100


def synthetic_records(base: ReferenceRecord) -> dict[str, ReferenceRecord]:
    payload = base.model_dump(mode="json")
    records: dict[str, ReferenceRecord] = {}
    words = ["budget", "boundary", "editorial", "workshop", "onboarding", "diff", "gallery", "chart", "privacy", "playful", "calm", "urgent"]
    for index in range(SYNTHETIC_COUNT):
        item = dict(payload)
        item["id"] = f"ref-synthetic-{index:05d}-v1"
        item["site_id"] = f"synthetic-site-{index % 400:03d}"
        item["page_id"] = f"synthetic-page-{index:05d}"
        item["source"] = {**payload["source"], "url": None, "kind": "original"}
        word = words[index % len(words)]
        item["question"] = f"How does a {word} example hold a state at the boundary {index}?"
        item["lesson"] = f"Keep the {word} result readable while the changed state is explained."
        item["mechanism"] = f"One {word} path advances and settles at a labeled boundary."
        item["composition"] = [payload["composition"][index % len(payload["composition"])]]
        item["feeling"] = [payload["feeling"][index % len(payload["feeling"])]]
        records[item["id"]] = ReferenceRecord.model_validate(item)
    return records


def p(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return ordered[index]


def main() -> int:
    from cutline.adapters.catalog import load_catalog

    real = load_catalog()
    base = real.sections["ref-s01-request-budget-v1"]
    started = time.perf_counter()
    records = synthetic_records(base)
    generation_s = time.perf_counter() - started
    synthetic = CatalogData({}, records, real.directions, real.recipes, real.licenses, real.studies, "synthetic-benchmark")
    temp_dir = Path(tempfile.mkdtemp(prefix="cutline-bench-"))
    index_path = temp_dir / "catalog.sqlite"
    started = time.perf_counter()
    built = CatalogIndex.build(synthetic, index_path)
    index_build_s = time.perf_counter() - started
    index = CatalogIndex(synthetic, index_path)
    prompts = [
        "Make a budget limiter feel dependable.",
        "Explain database replication to beginners.",
        "A photographer with five portraits.",
        "An accessible public service on slow phones.",
        "A playful app for learning a language.",
        "An observability platform, no neon.",
        "A finance calculator that must feel transparent.",
        "A design studio that hates animation.",
    ]
    queries = [prompts[index % len(prompts)] for index in range(WARM_QUERIES)]
    for query in queries[:5]:
        search_catalog(synthetic, parse_query(query), limit=4, index=index)
    timings: list[float] = []
    for query in queries:
        started = time.perf_counter()
        search_catalog(synthetic, parse_query(query), limit=4, index=index)
        timings.append((time.perf_counter() - started) * 1000)
    index.close()

    composition_runs: list[float] = []
    pair_bytes = 0
    for _ in range(3):
        started = time.perf_counter()
        pair = compose_study_pair(backstop_brief(), get_study("s01-request-budget"), catalog_version=catalog_version(), revision=1)
        composition_runs.append((time.perf_counter() - started) * 1000)
        pair_bytes = len(pair.page.html.encode())

    import gzip

    runtime = (ROOT / "src" / "cutline" / "assets" / "cutline-page.js").read_bytes()
    result = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu": _cpu(),
            "browser": "Chromium headless (Playwright cache)",
        },
        "search": {
            "records": SYNTHETIC_COUNT,
            "queries": WARM_QUERIES,
            "index_build_s": round(index_build_s, 3),
            "synthetic_generation_s": round(generation_s, 3),
            "p50_ms": round(p(timings, 0.50), 2),
            "p95_ms": round(p(timings, 0.95), 2),
            "max_ms": round(max(timings), 2),
            "budget_ms": 200,
            "pass": p(timings, 0.95) < 200,
            "fts5": built["fts5"],
        },
        "composition": {
            "runs_ms": [round(value, 2) for value in composition_runs],
            "median_ms": round(statistics.median(composition_runs), 2),
            "budget_ms": 1000,
            "pass": statistics.median(composition_runs) < 1000,
        },
        "sizes": {
            "two_study_html_bytes": pair_bytes,
            "two_study_budget_bytes": 2 * 1024 * 1024,
            "pass": pair_bytes <= 2 * 1024 * 1024,
            "page_runtime_gzip_bytes": len(gzip.compress(runtime, 9)),
            "page_runtime_budget_gzip_bytes": 40 * 1024,
            "page_runtime_pass": len(gzip.compress(runtime, 9)) <= 40 * 1024,
        },
        "notes": [
            "Synthetic records exist only in this process and are excluded from public catalogue counts.",
            "Timings are single-machine lab data, not universal performance.",
            "Browser frame timing is measured separately by tests/browser when a Chromium is installed.",
        ],
    }
    output = ROOT / "docs" / "performance.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    markdown = [
        "# Performance report",
        "",
        f"Generated {result['generated_at']} on {result['machine']['platform']} with Python {result['machine']['python']}.",
        f"CPU: {result['machine']['cpu']}. Browser: {result['machine']['browser']}.",
        "",
        "Synthetic records are isolated to the benchmark process and never enter the public catalogue.",
        "",
        "| Budget | Measured | Target | Result |",
        "|---|---|---|---|",
        f"| Local search p95 ({SYNTHETIC_COUNT} synthetic records, {WARM_QUERIES} warm queries) | {result['search']['p95_ms']} ms (p50 {result['search']['p50_ms']}, max {result['search']['max_ms']}) | < 200 ms | {'PASS' if result['search']['pass'] else 'FAIL'} |",
        f"| Deterministic two-study composition (median of 3) | {result['composition']['median_ms']} ms | < 1000 ms | {'PASS' if result['composition']['pass'] else 'FAIL'} |",
        f"| Two-study portable HTML | {result['sizes']['two_study_html_bytes']} bytes | <= 2 MiB | {'PASS' if result['sizes']['pass'] else 'FAIL'} |",
        f"| Page runtime gzip | {result['sizes']['page_runtime_gzip_bytes']} bytes | <= 40 KiB | {'PASS' if result['sizes']['page_runtime_pass'] else 'FAIL'} |",
        "",
        "Search used the SQLite FTS5 shortlist plus deterministic reranking." if result["search"]["fts5"] else "FTS5 was unavailable; the in-memory fallback was measured.",
        "",
        "Browser long tasks, dropped frames and idle-loop release are covered by the browser suite rather than this table.",
        "",
    ]
    (ROOT / "docs" / "performance.md").write_text("\n".join(markdown), encoding="utf-8")
    print(json.dumps({"search_p95_ms": result["search"]["p95_ms"], "composition_median_ms": result["composition"]["median_ms"], "pass": result["search"]["pass"] and result["composition"]["pass"]}, indent=2))
    return 0


def _cpu() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown CPU"


if __name__ == "__main__":
    raise SystemExit(main())
