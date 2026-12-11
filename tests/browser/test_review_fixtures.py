from __future__ import annotations

from pathlib import Path

import pytest

from cutline.adapters.review import ReviewSpec, build_report, report_counts, review_html_file
from cutline.domain.models import FindingStatus

pytestmark = pytest.mark.browser

PAIRS = {
    "delayed-cta": "ACTION.READY",
    "crossed-boundary": "STATE.TRUTH",
    "wrong-stop-time": "MOTION.TIMING",
    "missing-reduced": "MOTION.REDUCE",
    "overflow": "LAYOUT.OVERFLOW",
    "dead-link": "CONTENT.HIERARCHY",
    "inaccessible-tabs": "ACCESS.KEYBOARD",
}


@pytest.fixture(scope="module")
def spec() -> ReviewSpec:
    return ReviewSpec(widths=[390], primary_action_label="Read the example", disclosure_text="Illustrative example.")


@pytest.mark.parametrize("name,rule", PAIRS.items())
def test_seeded_defect_is_found_and_repair_passes(name: str, rule: str, spec: ReviewSpec, tmp_path: Path):
    broken = review_html_file(
        Path("tests/fixtures/review") / f"{name}-broken.html", spec, tmp_path / f"{name}-broken-evidence"
    )
    fixed = review_html_file(
        Path("tests/fixtures/review") / f"{name}-fixed.html", spec, tmp_path / f"{name}-fixed-evidence"
    )
    broken_rows = [finding for finding in broken.findings if finding.rule == rule]
    fixed_rows = [finding for finding in fixed.findings if finding.rule == rule]
    assert any(finding.status == FindingStatus.fail for finding in broken_rows), broken_rows
    assert fixed_rows, f"no {rule} finding on the repaired page"
    assert all(finding.status != FindingStatus.fail for finding in fixed_rows), fixed_rows
    assert any(finding.status == FindingStatus.pass_ for finding in fixed_rows), fixed_rows
    unexpected = [finding for finding in fixed.findings if finding.status == FindingStatus.fail]
    assert unexpected == [], [(finding.rule, finding.observed) for finding in unexpected]


def test_missing_measurements_stay_unknown(spec: ReviewSpec, tmp_path: Path):
    outcome = review_html_file(Path("tests/fixtures/review/delayed-cta-fixed.html"), spec, tmp_path)
    unknowns = {finding.rule for finding in outcome.findings if finding.status == FindingStatus.unknown}
    assert "VISUAL.DRIFT" in unknowns
    assert "MOTION.TIMING" in unknowns
    report = build_report(
        job_id="job-test-123456",
        project_id="fixture-project",
        revision=1,
        spec=spec,
        outcome=outcome,
        user_agent="HeadlessChrome/test",
    )
    assert report.status == "partial"
    counts = report_counts(report)
    assert counts["unknown"] >= 2
    assert counts["fail"] == 0


def test_evidence_is_written_for_a_failure(spec: ReviewSpec, tmp_path: Path):
    evidence = tmp_path / "evidence"
    outcome = review_html_file(Path("tests/fixtures/review/delayed-cta-broken.html"), spec, evidence)
    failing = [finding for finding in outcome.findings if finding.status == FindingStatus.fail]
    assert failing
    names = [name for finding in failing for name in finding.evidence]
    assert names
    assert all((evidence / name).exists() for name in names)
    assert sum((evidence / name).stat().st_size for name in names) < 25 * 1024 * 1024
