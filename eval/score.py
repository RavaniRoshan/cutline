#!/usr/bin/env python3
"""Aggregate human evaluation scores.

Usage: python score.py --scores cutline-scores.csv --answer-key answer-key.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from cutline.domain.evaluation import load_scores, render_report, score_rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", required=True)
    parser.add_argument("--answer-key", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    rows, warnings = load_scores(Path(args.scores))
    key = json.loads(Path(args.answer_key).read_text(encoding="utf-8"))
    metrics = score_rows(rows, key)
    metrics["warnings"] = [*metrics.get("warnings", []), *warnings]
    report = render_report(metrics)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
