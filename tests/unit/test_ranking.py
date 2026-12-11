from __future__ import annotations

from cutline.domain.models import ReferenceRecord
from cutline.domain.ranking import base_score, rank_references
from cutline.domain.vocabulary import parse_query


def _records(catalog):
    return list(catalog.sections.values())


def test_expected_orders_for_representative_queries(catalog):
    expectations = {
        "developer tool that stops spending": "ref-s01-request-budget-v1",
        "Make a budget limiter feel dependable.": "ref-s01-request-budget-v1",
        "A photographer with five portraits.": "ref-s09-studio-work-v1",
    }
    for query, expected in expectations.items():
        results, _ = rank_references(parse_query(query), _records(catalog), limit=4)
        assert results[0].record.id == expected, (query, [r.record.id for r in results])


def test_no_confident_match_returns_no_weak_fillers(catalog):
    results, warnings = rank_references(parse_query("zzzz qqqq unrelated"), _records(catalog), limit=4)
    assert results == []
    assert any("No suitable" in warning for warning in warnings)


def test_language_fallback_warns_without_translating(catalog):
    results, warnings = rank_references(parse_query("budget limiter"), _records(catalog), limit=2, language="hi")
    assert results
    assert all(result.record.language == "en" for result in results)
    assert any("No records in 'hi'" in warning for warning in warnings)


def test_negation_penalizes_excluded_visual(catalog):
    source = catalog.sections["ref-s09-studio-work-v1"]
    payload = source.model_dump(mode="json")
    neon = ReferenceRecord.model_validate({**payload, "art": [*payload["art"], "neon"]})
    plain = ReferenceRecord.model_validate(payload)
    intent = parse_query("no neon studio index")
    assert "neon" in intent.exclusions
    assert "neon" not in intent.tokens
    neon_score, _ = base_score(intent, neon)
    plain_score, _ = base_score(intent, plain)
    assert neon_score < plain_score


def test_duplicate_source_signature_is_deduplicated(catalog):
    source = catalog.sections["ref-s09-studio-work-v1"]
    payload = source.model_dump(mode="json")
    duplicate = ReferenceRecord.model_validate({**payload, "id": "ref-duplicate-v1"})
    results, _ = rank_references(parse_query("studio index"), [source, duplicate], limit=4)
    assert len([row for row in results if row.record.site_id == source.site_id]) == 1


def test_ties_break_on_stable_id(catalog):
    source = catalog.sections["ref-s09-studio-work-v1"]
    payload = source.model_dump(mode="json")
    first = ReferenceRecord.model_validate(
        {**payload, "id": "ref-aaa-v1", "source": {**payload["source"], "url": "https://a.example.com", "kind": "live_link"}}
    )
    second = ReferenceRecord.model_validate(
        {**payload, "id": "ref-bbb-v1", "source": {**payload["source"], "url": "https://b.example.com", "kind": "live_link"}}
    )
    results, _ = rank_references(parse_query("studio index"), [second, first], limit=4)
    assert results[0].record.id == "ref-aaa-v1"


def test_absent_facets_are_omitted_and_weights_renormalize(catalog):
    record = catalog.sections["ref-s02-storage-capacity-v1"]
    intent = parse_query("calm")
    score, features = base_score(intent, record)
    assert "story_purpose" not in features
    assert "section_role" not in features
    assert features["visual_fit"] > 0
    assert score > 0.1


def test_each_result_has_a_role_and_contraindication(catalog):
    results, _ = rank_references(parse_query("editorial education"), _records(catalog), limit=4)
    for result in results:
        assert result.job
        assert result.record.avoid_when
        assert result.positive_match
        assert result.adaptation
        assert result.reject_alternative
