"""Honest construction of a brief from a short host summary."""

from __future__ import annotations

from cutline.application.projects import short_project_id
from cutline.domain.models import Brief, BriefConstraints
from cutline.domain.vocabulary import parse_query


def brief_from_summary(text: str, *, project_id: str | None = None) -> Brief:
    """Infer presentation choices only.

    A summary cannot establish a customer, price, benchmark or integration, so
    the brief keeps those absent and labels the before/after states as
    placeholders for the host to replace.
    """
    clean = " ".join(text.split()).strip()
    if not clean:
        raise ValueError("brief summary cannot be empty")
    if len(clean) > 4000:
        clean = clean[:4000]
    intent = parse_query(clean)
    purpose = next(iter(sorted(intent.purposes)), "static")
    headline = clean.split(". ")[0].strip().rstrip(".") or clean
    if len(headline) > 200:
        headline = headline[:197].rstrip() + "…"
    action_label = "Read the example"
    return Brief.model_validate(
        {
            "schema_version": "1.0",
            "project_id": project_id or short_project_id(clean),
            "revision": 1,
            "product": "Product",
            "summary": clean,
            "audience": ["visitors"],
            "visitor_doubt": "What does this product do, and can I trust the result?",
            "primary_action": {"label": action_label, "href": "#example"},
            "headline": headline,
            "desired_feeling": ["calm", "clear"],
            "avoid": ["hype", "invented proof"],
            "story": {
                "purpose": purpose,
                "before": "Before",
                "after": "After",
                "evidence_kind": "unknown",
                "disclosure": "Only a summary was supplied. The before and after states are placeholders the host must replace.",
            },
            "assets": [],
            "brand_locks": {},
            "constraints": BriefConstraints(
                language="en",
                motion="auto",
                existing_stack="html",
                remote_research=False,
                max_extra_js_kib=40,
            ).model_dump(),
            "assumptions": [
                "The host supplied a summary, not a validated brief.",
                "No commercial fact (price, customer, benchmark or integration) was inferred.",
                "The product name and state labels need host confirmation.",
            ],
        }
    )


def apply_brief_edits(brief: Brief, edits: dict[str, str]) -> Brief:
    """Apply preview-level copy edits and revalidate them."""
    allowed = {"product", "headline", "before", "after", "action_label"}
    unknown = set(edits) - allowed
    if unknown:
        raise ValueError(f"unsupported brief edit fields: {', '.join(sorted(unknown))}")
    payload = brief.model_dump(mode="python")
    if "product" in edits:
        payload["product"] = edits["product"]
    if "headline" in edits:
        payload["headline"] = edits["headline"]
    if "action_label" in edits:
        payload["primary_action"]["label"] = edits["action_label"]
    if "before" in edits:
        payload["story"]["before"] = edits["before"]
    if "after" in edits:
        payload["story"]["after"] = edits["after"]
    return Brief.model_validate(payload)
