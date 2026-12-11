from __future__ import annotations

import time

import pytest

from cutline.adapters.review import review_project
from cutline.data import backstop_brief
from cutline.domain.models import CutlineError

pytestmark = pytest.mark.browser


def _selected_project(service):
    brief = backstop_brief()
    composed = service.compose_studies(brief, direction_ids=["signal", "plate"])
    selected = service.select_direction(brief.project_id, composed["revision"], composed["candidates"][0]["candidate_id"])
    return brief, selected


def test_review_job_runs_and_reports(service):
    brief, selected = _selected_project(service)
    job = review_project(service, project_id=brief.project_id, target_id="demo", viewports=[390])
    assert job["status"] == "queued"
    with pytest.raises(CutlineError) as active:
        review_project(service, project_id=brief.project_id, target_id="demo", viewports=[390])
    assert active.value.code == "BUDGET_EXCEEDED"
    deadline = time.time() + 120
    status = None
    while time.time() < deadline:
        time.sleep(1)
        status = review_project(service, project_id=brief.project_id, mode="status", job_id=job["job_id"])
        if status.get("status") not in {"queued", "running"}:
            break
    assert status is not None
    assert status["status"] in {"complete", "partial"}
    assert status["counts"]["fail"] == 0, [
        (rule, row["observed"]) for rule, rows in status["findings_by_rule"].items() for row in rows if row["status"] == "fail"
    ]
    assert status["counts"]["unknown"] >= 1  # visual drift without an approved baseline
    assert status["revision"] == selected["revision"]


def test_review_rejects_unauthorized_target_and_route(service):
    brief, _ = _selected_project(service)
    with pytest.raises(CutlineError) as target:
        review_project(service, project_id=brief.project_id, target_id="unregistered", viewports=[390])
    assert target.value.code == "TARGET_DENIED"
    with pytest.raises(CutlineError) as route:
        review_project(service, project_id=brief.project_id, target_id="demo", routes=["/admin"], viewports=[390])
    assert route.value.code == "TARGET_DENIED"


def test_review_status_and_cancel_validation(service):
    brief, _ = _selected_project(service)
    with pytest.raises(CutlineError):
        review_project(service, project_id=brief.project_id, mode="status")
    job = review_project(service, project_id=brief.project_id, target_id="demo", viewports=[390, 768, 1440])
    cancelled = review_project(service, project_id=brief.project_id, mode="cancel", job_id=job["job_id"])
    assert cancelled["status"] == "cancelled"
