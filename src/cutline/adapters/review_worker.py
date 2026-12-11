"""Isolated review worker. Invoked in a separate process by review_build."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import sys
import threading
import traceback
from datetime import UTC, datetime
from pathlib import Path

from cutline.adapters.review import (
    JOB_TIMEOUT_S,
    ReviewSpec,
    build_report,
    render_review_md,
    report_counts,
    review_html_file,
    review_url,
)
from cutline.application.projects import ProjectStore
from cutline.domain.models import Brief
from cutline.paths import atomic_write_text


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _status(job_dir: Path, payload: dict) -> None:
    atomic_write_text(job_dir / "status.json", json.dumps(payload, indent=2) + "\n")


def _spec_from_revision(store: ProjectStore, project_id: str, revision: int, viewports: list[int]) -> ReviewSpec:
    brief = Brief.model_validate_json(store.read(project_id, revision, "brief.json"))
    timeline = json.loads(store.read(project_id, revision, "timeline.json"))
    scenes = timeline.get("scenes") or []
    trace_start = trace_end = stop_start = stop_end = None
    duration = int(timeline.get("duration_ms") or 2000)
    if scenes:
        scene = scenes[0]
        duration = int(scene.get("duration_ms") or duration)
        for track in scene.get("tracks", []):
            if track.get("target") == "trace" and track.get("property") == "path_progress":
                trace_start, trace_end = int(track["start_ms"]), int(track["start_ms"] + track["duration_ms"])
            if track.get("target") == "stop" and track.get("property") in {"emphasis", "opacity"}:
                stop_start, stop_end = int(track["start_ms"]), int(track["start_ms"] + track["duration_ms"])
    preview = store.read(project_id, revision, "preview.html")
    plan_digest = hashlib.sha256(store.read(project_id, revision, "timeline.json")).hexdigest()
    if store.has_artifact(project_id, revision, "selection.json"):
        with contextlib.suppress(json.JSONDecodeError):
            plan_digest = json.loads(store.read(project_id, revision, "selection.json")).get("plan_hash") or plan_digest
    return ReviewSpec(
        target_id="local",
        widths=viewports,
        primary_action_label=brief.primary_action.label,
        disclosure_text=brief.story.disclosure,
        expected_trace_start_ms=trace_start if trace_start is not None else 180,
        expected_trace_end_ms=trace_end if trace_end is not None else 1080,
        expected_stop_start_ms=stop_start if stop_start is not None else 1080,
        expected_stop_end_ms=stop_end if stop_end is not None else 1260,
        expected_duration_ms=duration,
        expected_budget={"limit": 10, "costs": [3, 4, 5]} if b"budget-form" in preview else None,
        plan_digest=str(plan_digest),
        build_digest=hashlib.sha256(preview).hexdigest(),
        route="/",
    )


def run(job_dir: Path) -> int:
    request = json.loads((job_dir / "request.json").read_text(encoding="utf-8"))
    store = ProjectStore(base=Path(request["store_base"]))
    project_id = request["project_id"]
    revision = int(request["revision"])
    viewports = [int(width) for width in request.get("viewports", [390, 768, 1440])]
    expected_job_dir = store.project_dir(project_id) / "jobs" / request["job_id"]
    if job_dir.resolve() != expected_job_dir.resolve():
        raise SystemExit("job directory is outside the project store")
    started = _now()
    _status(job_dir, {"status": "running", "started_at": started, "updated_at": started, "progress": "building the review spec"})
    spec = _spec_from_revision(store, project_id, revision, viewports)
    evidence = job_dir / "evidence"
    evidence.mkdir(exist_ok=True)
    if request.get("allowed_origin"):
        url = request["allowed_origin"].rstrip("/") + request["routes"][0]
        _status(job_dir, {"status": "running", "started_at": started, "updated_at": _now(), "progress": f"reviewing {url}"})
        outcome = review_url(
            url,
            spec,
            evidence,
            allowed_origin=request["allowed_origin"],
            allowed_routes=request.get("allowed_routes", ["/"]),
            widths=viewports,
        )
    else:
        preview = store.project_dir(project_id) / "revisions" / str(revision) / "preview.html"
        _status(job_dir, {"status": "running", "started_at": started, "updated_at": _now(), "progress": "reviewing the local preview"})
        outcome = review_html_file(preview, spec, evidence, widths=viewports)
    report = build_report(
        job_id=request["job_id"],
        project_id=project_id,
        revision=revision,
        spec=spec,
        outcome=outcome,
    )
    atomic_write_text(job_dir / "report.json", report.model_dump_json(indent=2) + "\n")
    atomic_write_text(job_dir / "REVIEW.md", render_review_md(report))
    counts = report_counts(report)
    _status(
        job_dir,
        {
            "status": "complete",
            "started_at": started,
            "completed_at": _now(),
            "updated_at": _now(),
            "progress": "complete",
            "counts": counts,
            "review_status": report.status,
        },
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one bounded Cutline review job.")
    parser.add_argument("job_dir")
    args = parser.parse_args(argv)
    job_dir = Path(args.job_dir).expanduser().resolve()

    def watchdog() -> None:
        os._exit(124)

    timer = threading.Timer(JOB_TIMEOUT_S, watchdog)
    timer.daemon = True
    timer.start()
    try:
        return run(job_dir)
    except Exception as error:
        traceback.print_exc(file=sys.stderr)
        with contextlib.suppress(Exception):
            _status(job_dir, {"status": "failed", "error": str(error)[:500], "updated_at": _now()})
        return 1
    finally:
        timer.cancel()


if __name__ == "__main__":
    raise SystemExit(main())
