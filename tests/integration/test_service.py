from __future__ import annotations

from cutline.data import backstop_brief


def test_one_sentence_with_no_urls_composes_two_studies(service):
    result = service.compose_studies(
        "A precise API budget tool for backend engineers that stops requests at a limit.",
        mode="guided",
        direction_ids=["signal", "plate"],
    )
    assert result["revision"] == 1
    assert result["project_id"].startswith("draft-")
    assert len(result["candidates"]) == 2
    assert result["candidates"][0]["direction_id"] != result["candidates"][1]["direction_id"]


def test_remote_provider_disabled_keeps_local_results(service):
    outcome = service.search_references("budget limiter", providers=["local", "onepagelove"])
    assert outcome.results
    assert any("not configured" in warning for warning in outcome.warnings)
    assert outcome.providers == ["local"]


def test_autonomous_mode_records_recommendation(service):
    brief = backstop_brief()
    result = service.compose_studies(brief, mode="autonomous", direction_ids=["signal", "plate"])
    assert result["recommended_candidate_id"]
    stored = service.store.read_json(brief.project_id, result["revision"], "recommendation.json")
    assert stored["recommended_candidate_id"] == result["recommended_candidate_id"]
