from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from cutline.data import backstop_brief, catalog_version, get_direction, get_study
from cutline.domain.compiler import compile_study_plan, compose_study_pair, validate_design_md
from cutline.domain.models import (
    Brief,
    Finding,
    ResolvedPlan,
    Scene,
    SiteRecord,
)


def test_canonical_brief_validates_and_hash_ignores_revision():
    brief = backstop_brief()
    payload = brief.model_dump(mode="json")
    other = Brief.model_validate({**payload, "revision": 9})
    assert brief.normalized_hash() == other.normalized_hash()
    changed = Brief.model_validate({**payload, "headline": "Another headline"})
    assert changed.normalized_hash() != brief.normalized_hash()


@pytest.mark.parametrize(
    "href",
    ["javascript:alert(1)", "data:text/html,<script>", "http://example.com", "//example.com", "#", "/a/../b", "file:///etc/passwd"],
)
def test_primary_action_rejects_unsafe_destinations(href):
    payload = backstop_brief().model_dump(mode="json")
    payload["primary_action"]["href"] = href
    with pytest.raises(ValidationError):
        Brief.model_validate(payload)


@pytest.mark.parametrize("href", ["#example", "https://example.com/docs", "/pricing", "pricing", "docs/start"])
def test_primary_action_accepts_safe_destinations(href):
    payload = backstop_brief().model_dump(mode="json")
    payload["primary_action"]["href"] = href
    assert Brief.model_validate(payload).primary_action.href == href


def test_unknown_fields_rejected_and_namespaced_extensions_allowed():
    payload = backstop_brief().model_dump(mode="json")
    with pytest.raises(ValidationError):
        Brief.model_validate({**payload, "unexpected": 1})
    accepted = Brief.model_validate({**payload, "extensions": {"acme.decision": {"why": "x"}}})
    assert accepted.extensions["acme.decision"]["why"] == "x"
    with pytest.raises(ValidationError):
        Brief.model_validate({**payload, "extensions": {"notnamespaced": 1}})


def test_asset_path_traversal_rejected():
    payload = backstop_brief().model_dump(mode="json")
    payload["assets"] = [{"id": "hero-image", "kind": "image", "path": "../secrets.png"}]
    with pytest.raises(ValidationError):
        Brief.model_validate(payload)


def test_illustrative_story_requires_disclosure_and_distinct_states():
    payload = backstop_brief().model_dump(mode="json")
    payload["story"]["disclosure"] = None
    with pytest.raises(ValidationError):
        Brief.model_validate(payload)
    payload = backstop_brief().model_dump(mode="json")
    payload["story"]["after"] = payload["story"]["before"]
    with pytest.raises(ValidationError):
        Brief.model_validate(payload)


def test_audience_limit():
    payload = backstop_brief().model_dump(mode="json")
    payload["audience"] = [f"audience {index}" for index in range(21)]
    with pytest.raises(ValidationError):
        Brief.model_validate(payload)


def test_scene_rejects_track_past_duration_conflicting_writes_and_bad_samples():
    base = {
        "schema_version": "1.0",
        "id": "hero-limit",
        "section_id": "hero",
        "purpose": "limit",
        "trigger": {"kind": "enter"},
        "duration_ms": 1000,
        "tracks": [
            {"target": "trace", "property": "path_progress", "from": 0, "to": 1, "start_ms": 500, "duration_ms": 600}
        ],
        "reason": "Test the bounds.",
        "description": "A bounded scene.",
    }
    with pytest.raises(ValidationError):
        Scene.model_validate(base)
    conflicting = copy.deepcopy(base)
    conflicting["tracks"][0]["duration_ms"] = 100
    conflicting["tracks"].append({**conflicting["tracks"][0], "from": 1, "to": 0})
    with pytest.raises(ValidationError):
        Scene.model_validate(conflicting)
    bad_samples = copy.deepcopy(base)
    bad_samples["tracks"][0]["duration_ms"] = 100
    bad_samples["sample_ms"] = [500, 200]
    with pytest.raises(ValidationError):
        Scene.model_validate(bad_samples)
    with pytest.raises(ValidationError):
        Scene.model_validate({**base, "tracks": [{**base["tracks"][0], "to": float("nan")}]})


def test_selection_requires_matching_plan_hash():
    brief = backstop_brief()
    study = get_study("s01-request-budget")
    candidate = study.candidates[0]
    direction = get_direction(candidate.direction_id)
    plan = compile_study_plan(brief, study, candidate, direction, catalog_version=catalog_version(), revision=1)
    payload = plan.model_dump(mode="python")
    payload["selection"]["plan_hash"] = "f" * 64
    with pytest.raises(ValidationError):
        ResolvedPlan.model_validate(payload)


def test_plan_rejects_orphan_scene():
    brief = backstop_brief()
    study = get_study("s01-request-budget")
    candidate = study.candidates[0]
    direction = get_direction(candidate.direction_id)
    plan = compile_study_plan(brief, study, candidate, direction, catalog_version=catalog_version(), revision=1)
    payload = plan.model_dump(mode="python")
    payload["scenes"][0]["section_id"] = "missing-section"
    payload["selection"]["plan_hash"] = "0" * 64
    with pytest.raises(ValidationError):
        ResolvedPlan.model_validate(payload)


def test_finding_fail_requires_fix():
    with pytest.raises(ValidationError):
        Finding(
            rule="ACTION.READY",
            status="fail",
            expected="Available",
            observed="Blocked",
            basis="observed_event",
        )


def test_site_rejects_page_from_another_site():
    with pytest.raises(ValidationError):
        SiteRecord(
            id="example-site",
            name="Example",
            canonical_url="https://example.com",
            source_kind="live_link",
            pages=[{"id": "page-1", "site_id": "other-site", "canonical_url": "https://example.com/a"}],
        )


def test_reference_fixture_is_valid_and_fixture_excluded(reference_fixture, catalog):
    assert reference_fixture.source.kind.value == "original_fixture"
    counts = catalog.counts()
    assert counts.total_reference_records == len(catalog.sections)
    assert "fixture-boundary-hero-v1" not in catalog.sections


def test_catalog_counts_are_separated_and_never_fabricated(catalog):
    counts = catalog.counts()
    assert counts.original_studies == 12
    assert counts.live_domains == 0
    assert counts.live_lessons == 0
    assert counts.offline_section_roles >= 7
    assert catalog.public_collection_gate()["status"] == "open"


def test_design_md_validator_rejects_broken_reference():
    text = "---\nname: Test\ncolors:\n  surface: \"#ffffff\"\n---\n\n## Overview\n\nUse {colors.missing}.\n"
    errors = validate_design_md(text)
    assert any("broken token reference" in error for error in errors)
    assert validate_design_md("no front matter") == ["DESIGN.md must start with YAML front matter"]


def test_design_md_preserves_unknown_sections():
    text = "---\nname: Test\n---\n\n## Overview\n\nUse {name}.\n\n## Custom Notes\n\nKeep this user-authored section.\n"
    assert validate_design_md(text) == []


def test_composed_pair_is_deterministic_and_has_two_material_differences():
    brief = backstop_brief()
    study = get_study("s01-request-budget")
    first = compose_study_pair(brief, study, catalog_version=catalog_version(), revision=1)
    second = compose_study_pair(brief, study, catalog_version=catalog_version(), revision=1)
    assert first.plans[0].selection.plan_hash == second.plans[0].selection.plan_hash
    assert first.plans[0].selection.treatment_id != first.plans[1].selection.treatment_id
    assert first.plans[0].direction_id != first.plans[1].direction_id
    assert "data-cutline-id" in first.page.html
    assert first.design_validation == []


def test_twelve_studies_cover_all_purposes_and_six_directions():
    from cutline.data import load_directions, load_studies
    from cutline.domain.color import resolve_tokens

    studies = load_studies().values()
    assert len(list(studies)) == 12
    purposes = {study.purpose for study in studies}
    assert purposes == set(__import__("cutline.domain.models", fromlist=["Purpose"]).Purpose)
    directions = {candidate.direction_id for study in studies for candidate in study.candidates}
    assert len(directions) == 6
    for purpose in purposes:
        treatments = {
            candidate.treatment_id
            for study in studies
            if study.purpose == purpose
            for candidate in study.candidates
        }
        assert len(treatments) >= 2, purpose
    surfaces = [resolve_tokens(direction).values["surface"] for direction in load_directions().values()]
    assert len(set(surfaces)) == 6
    assert any(surface.lower() in {"#101414", "#4822bc"} for surface in surfaces)
    assert any(surface.lower() in {"#faf6e9", "#f2efe8", "#f7f8f6", "#f5eee3"} for surface in surfaces)
