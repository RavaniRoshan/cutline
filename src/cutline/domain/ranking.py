"""Deterministic lexical ranking with an explanation for every job.

Scores are internal ordering signals, never a probability of good taste.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from cutline.domain.models import Purpose, ReferenceRecord, SectionRole
from cutline.domain.vocabulary import QueryIntent, tokens

WEIGHTS = {
    "visitor_question": 0.24,
    "story_purpose": 0.18,
    "section_role": 0.16,
    "visual_fit": 0.12,
    "audience": 0.10,
    "available_assets": 0.08,
    "interaction_fit": 0.07,
    "evidence_quality": 0.05,
}

CONFIDENCE_FLOOR = 0.40
RETURN_FLOOR = 0.20


@dataclass(slots=True)
class RankedReference:
    record: ReferenceRecord
    score: float
    features: dict[str, float]
    job: str
    positive_match: str
    adaptation: str
    reject_alternative: str
    confidence: str = "normal"
    debug: dict[str, object] = field(default_factory=dict)


def _jaccard(left: Iterable[str], right: Iterable[str]) -> float:
    a, b = set(left), set(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _overlap(query: set[str], values: Iterable[str]) -> float:
    if not query:
        return 0.0
    haystack = set()
    for value in values:
        haystack |= tokens(str(value))
    if not haystack:
        return 0.0
    return len(query & haystack) / len(query)


def _record_facets(record: ReferenceRecord) -> dict[str, set[str]]:
    return {
        "audience": set(record.audience),
        "section": {record.section.value},
        "purpose": {purpose.value for purpose in record.purpose},
        "composition": set(record.composition),
        "medium": set(record.art),
        "feeling": set(record.feeling),
        "interaction": {record.motion.trigger},
        "language": {record.language},
    }


def evidence_quality(record: ReferenceRecord) -> float:
    basis = set(record.evidence) or {record.motion.evidence}
    score = 0.0
    if {"observed_event", "measured"} & {item.value for item in basis}:
        score = 1.0
    elif "observed_dom" in {item.value for item in basis}:
        score = 0.8
    elif "sampled_frames" in {item.value for item in basis}:
        score = 0.7
    elif "authored" in {item.value for item in basis}:
        score = 0.5
    elif "inferred" in {item.value for item in basis}:
        score = 0.4
    if record.rights.media in {"original", "permitted"}:
        score = min(1.0, score + 0.1)
    if record.confidence < 0.5:
        score *= record.confidence
    return score


def base_score(
    intent: QueryIntent,
    record: ReferenceRecord,
    *,
    purpose: Purpose | None = None,
    section: SectionRole | None = None,
    audience: set[str] | None = None,
    language: str = "en",
) -> tuple[float, dict[str, float]]:
    facets = _record_facets(record)
    query_tokens = intent.tokens
    features: dict[str, float] = {}
    features["visitor_question"] = max(
        _overlap(query_tokens, [record.question, record.lesson, record.mechanism]),
        0.5 * _overlap(query_tokens, [record.takeaway or "", record.avoid_when]),
    )
    effective_purpose = purpose or (Purpose(next(iter(intent.purposes))) if intent.purposes else None)
    if effective_purpose is not None:
        features["story_purpose"] = 1.0 if effective_purpose.value in facets["purpose"] else 0.0
    effective_section = section or (SectionRole(next(iter(intent.sections))) if intent.sections else None)
    if effective_section is not None:
        features["section_role"] = 1.0 if effective_section.value in facets["section"] else 0.0
    visual_parts: list[float] = []
    if intent.facets.get("composition"):
        visual_parts.append(_jaccard(intent.facets["composition"], facets["composition"]))
    if intent.facets.get("medium"):
        visual_parts.append(_jaccard(intent.facets["medium"], facets["medium"]))
    if intent.facets.get("feeling"):
        direction_feeling = set(record.extensions.get("cutline.direction-feeling", []))
        visual_parts.append(_jaccard(intent.facets["feeling"], facets["feeling"] | direction_feeling))
    if visual_parts:
        features["visual_fit"] = sum(visual_parts) / len(visual_parts)
    query_audience = set(intent.facets.get("audience", set())) | (audience or set())
    if query_audience:
        features["audience"] = _jaccard(query_audience, facets["audience"])
    if intent.facets.get("medium"):
        features["available_assets"] = 1.0 if record.rights.media in {"original", "permitted"} else 0.0
    interaction_terms = intent.facets.get("interaction", set()) | intent.constraints
    if interaction_terms:
        features["interaction_fit"] = _overlap(interaction_terms, [record.motion.trigger, record.accessibility, record.mobile])
    features["evidence_quality"] = evidence_quality(record)

    weighted = 0.0
    total = 0.0
    for name, value in features.items():
        weight = WEIGHTS.get(name)
        if weight is None:
            continue
        weighted += weight * value
        total += weight
    score = weighted / total if total else 0.0
    if intent.exclusions:
        text = " ".join(
            [record.section.value, *record.feeling, *record.art, *record.composition, record.mechanism]
        ).lower()
        for excluded in intent.exclusions:
            if excluded in text:
                score *= 0.35
    return max(0.0, min(1.0, score)), features


def similarity(left: ReferenceRecord, right: ReferenceRecord) -> float:
    composition = _jaccard(left.composition, right.composition)
    medium = _jaccard(left.art, right.art)
    same_domain = 0.0
    if left.source.url and right.source.url:
        from urllib.parse import urlparse

        same_domain = 1.0 if urlparse(left.source.url).hostname == urlparse(right.source.url).hostname else 0.0
    elif left.site_id == right.site_id:
        same_domain = 1.0
    return 0.5 * composition + 0.3 * medium + 0.2 * same_domain


def _dedupe_key(record: ReferenceRecord) -> tuple[str, str]:
    canonical = record.source.url or f"original:{record.site_id}"
    signature = "|".join(sorted(record.composition)) + "/" + record.section.value
    return canonical, signature


def rank_references(
    intent: QueryIntent,
    records: Iterable[ReferenceRecord],
    *,
    purpose: Purpose | None = None,
    section: SectionRole | None = None,
    limit: int = 4,
    debug: bool = False,
    language: str = "en",
) -> tuple[list[RankedReference], list[str]]:
    """Hard-filter, score, deduplicate and greedily select complementary jobs."""
    warnings: list[str] = []
    candidates: list[tuple[float, ReferenceRecord, dict[str, float]]] = []
    seen_keys: set[tuple[str, str]] = set()
    for record in records:
        if not record.active or record.review.state.value == "removed":
            continue
        if "inspect" not in record.rights.permitted_uses and record.rights.metadata != "original":
            continue
        key = _dedupe_key(record)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        score, features = base_score(intent, record, purpose=purpose, section=section, language=language)
        candidates.append((score, record, features))
    candidates.sort(key=lambda row: (-row[0], row[1].id))

    selected: list[RankedReference] = []
    remaining = candidates[:80]
    while remaining and len(selected) < limit:
        best: tuple[float, ReferenceRecord, dict[str, float]] | None = None
        best_score = -1.0
        for score, record, features in remaining:
            max_similarity = max((similarity(record, picked.record) for picked in selected), default=0.0)
            selection_score = 0.8 * score - 0.2 * max_similarity
            if selection_score > best_score or (selection_score == best_score and best is not None and record.id < best[1].id):
                best = (score, record, features)
                best_score = selection_score
        if best is None or best[0] < RETURN_FLOOR:
            break
        remaining.remove(best)
        score, record, features = best
        confidence = "low" if score < CONFIDENCE_FLOOR else "normal"
        job = assign_job(record, len(selected))
        selected.append(
            RankedReference(
                record=record,
                score=round(score, 6),
                features=features,
                job=job,
                positive_match=positive_match(record, features),
                adaptation=adaptation(record),
                reject_alternative=reject_alternative(record, remaining),
                confidence=confidence,
                debug={"features": features} if debug else {},
            )
        )
    if selected and all(item.confidence == "low" for item in selected):
        warnings.append("Low confidence: no record passed the 0.40 similarity floor. Original local recipes are offered instead.")
    if language != "en":
        warnings.append(f"No records in '{language}' were matched; English records are returned unchanged. No silent translation was performed.")
    if not selected:
        warnings.append("No suitable external match. Use an original local recipe and state the confidence limitation.")
    return selected, warnings


def assign_job(record: ReferenceRecord, index: int) -> str:
    jobs = {
        SectionRole.hero: "Hero hierarchy",
        SectionRole.walkthrough: "Explanation",
        SectionRole.feature: "Feature behavior",
        SectionRole.proof: "Supporting evidence",
        SectionRole.gallery: "Art direction",
        SectionRole.comparison: "Comparison structure",
        SectionRole.use_case: "Use-case framing",
        SectionRole.navigation: "Navigation model",
        SectionRole.pricing: "Pricing clarity",
        SectionRole.faq: "Objection handling",
        SectionRole.cta: "Conversion focus",
        SectionRole.footer: "Closing navigation",
        SectionRole.documentation: "Documentation rhythm",
    }
    job = jobs.get(record.section, "Composition reference")
    return job if index == 0 else f"{job} (alternative {index + 1})"


def positive_match(record: ReferenceRecord, features: dict[str, float]) -> str:
    strongest = max(features.items(), key=lambda item: (item[1], item[0]))[0] if features else "lesson"
    readable = strongest.replace("_", " ")
    return f"Strongest on {readable}: {record.lesson}"


def adaptation(record: ReferenceRecord) -> str:
    return (
        f"Transfer the principle only: {record.lesson} "
        f"Adapt it to the brief's own content, states and brand. Do not import {record.art[0] if record.art else 'its styling'} or its copy."
    )


def reject_alternative(record: ReferenceRecord, remaining: list[tuple[float, ReferenceRecord, dict[str, float]]]) -> str:
    for _, other, _ in remaining[:4]:
        if other.section == record.section and other.id != record.id:
            return (
                f"A tempting alternative is {other.id}: it also covers {other.section.value}, "
                f"but {other.avoid_when}"
            )
    return f"Keep this only when its limitation does not apply: {record.avoid_when}"
