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


def test_multiroute_review_and_visual_baseline_lifecycle(service):
    import http.server
    import json
    import threading

    brief, selected = _selected_project(service)
    preview_bytes = service.store.read(brief.project_id, selected["revision"], "preview.html")
    pricing_bytes = preview_bytes.replace(b"Backstop", b"Backstop Pricing", 1)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                body = preview_bytes
            elif self.path == "/pricing":
                body = pricing_bytes
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def _poll_until_done(job_id: str) -> dict:
        deadline = time.time() + 120
        status = None
        while time.time() < deadline:
            time.sleep(0.6)
            status = review_project(service, project_id=brief.project_id, mode="status", job_id=job_id)
            if status.get("status") not in {"queued", "running"}:
                break
        assert status is not None
        return status

    try:
        origin = f"http://127.0.0.1:{port}"
        service.store.configure_target(brief.project_id, "localapp", origin, ["/", "/pricing"])

        # 1. First multi-route review: findings for BOTH routes, VISUAL.DRIFT is unknown
        job1 = review_project(
            service,
            project_id=brief.project_id,
            target_id="localapp",
            routes=["/", "/pricing"],
            viewports=[1440],
        )
        status1 = _poll_until_done(job1["job_id"])
        assert status1["status"] in {"complete", "partial"}
        routes_seen = {
            row["scope"]["route"]
            for rows in status1["findings_by_rule"].values()
            for row in rows
        }
        assert {"/", "/pricing"} <= routes_seen
        drift1 = status1["findings_by_rule"]["VISUAL.DRIFT"]
        assert len(drift1) == 2
        assert all(row["status"] == "unknown" for row in drift1)

        # 2. Approve baselines from job1
        approved = review_project(
            service,
            project_id=brief.project_id,
            mode="approve_baseline",
            job_id=job1["job_id"],
        )
        assert approved["approved_count"] == 2
        assert len(service.store.list_baselines(brief.project_id)) == 2

        # 3. Second review against same build -> VISUAL.DRIFT passes on both routes!
        job2 = review_project(
            service,
            project_id=brief.project_id,
            target_id="localapp",
            routes=["/", "/pricing"],
            viewports=[1440],
        )
        status2 = _poll_until_done(job2["job_id"])
        drift2 = status2["findings_by_rule"]["VISUAL.DRIFT"]
        assert len(drift2) == 2
        assert all(row["status"] == "pass" for row in drift2), drift2

        # 4. Mutate baseline platform metadata -> VISUAL.DRIFT must report unknown (never fabricate pass)
        index_path = service.store.project_dir(brief.project_id) / "baselines" / "baselines.json"
        meta = json.loads(index_path.read_text(encoding="utf-8"))
        for entry in meta["baselines"].values():
            entry["platform"] = "DifferentOS-99.0"
        index_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

        job3 = review_project(
            service,
            project_id=brief.project_id,
            target_id="localapp",
            routes=["/"],
            viewports=[1440],
        )
        status3 = _poll_until_done(job3["job_id"])
        drift3 = status3["findings_by_rule"]["VISUAL.DRIFT"]
        assert len(drift3) == 1
        assert drift3[0]["status"] == "unknown"
        assert "different platform" in drift3[0]["observed"].lower()
    finally:
        server.shutdown()
        server.server_close()
