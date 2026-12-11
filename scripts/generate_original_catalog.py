#!/usr/bin/env python3
"""Generate the reviewable catalogue records for the 12 original studies.

The study definitions in catalog/studies are the source. This script writes
derived site, page, section and licence records so every lesson is inspectable
as JSON. It never invents a live site or a measured observation.
"""

from __future__ import annotations

import json
from pathlib import Path

from cutline.data import load_studies
from cutline.domain.models import canonical_hash

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"
CHECKED = "2026-12-11"
SECTION_BY_STUDY = {
    "s01-request-budget": "hero",
    "s02-storage-capacity": "hero",
    "s03-code-review": "feature",
    "s04-plan-options": "comparison",
    "s05-plaintext-edit": "feature",
    "s06-data-cleanup": "feature",
    "s07-build-pipeline": "walkthrough",
    "s08-onboarding": "walkthrough",
    "s09-studio-work": "gallery",
    "s10-local-workshop": "use_case",
    "s11-learning-feedback": "feature",
    "s12-research-article": "proof",
}
COMPOSITION_BY_TREATMENT = {
    "boundary-trace": ["split", "annotated-object", "single-focus"],
    "instrument-scale": ["split", "annotated-object"],
    "aligned-diff": ["list-detail", "split"],
    "paired-columns": ["split", "horizontal-bands"],
    "anchored-edit": ["editorial-column", "annotated-object"],
    "split-reveal": ["split", "list-detail"],
    "step-flow": ["horizontal-bands", "modular-grid"],
    "chapter-rail": ["list-detail", "editorial-column"],
    "image-led": ["full-bleed", "modular-grid"],
    "type-index": ["editorial-column", "modular-grid"],
    "annotated-chart": ["annotated-object", "editorial-column"],
}


def main() -> None:
    studies = load_studies()
    pages = []
    sections = []
    for study in studies.values():
        page_id = f"cutline-original-{study.id}"
        pages.append(
            {
                "schema_version": "1.0",
                "id": page_id,
                "site_id": "cutline-original",
                "canonical_url": None,
                "locale": "en",
                "page_type": "study",
                "observed_at": CHECKED,
                "provider": "cutline-local",
                "active": True,
                "content_digest": canonical_hash(study.model_dump(mode="json")),
            }
        )
        first = study.candidates[0]
        direction = json.loads((CATALOG / "directions" / f"{first.direction_id.value}.json").read_text())
        record = {
            "schema_version": "1.0",
            "id": f"ref-{study.id}-v1",
            "site_id": "cutline-original",
            "page_id": page_id,
            "source": {
                "kind": "original",
                "url": None,
                "creator": "Cutline examples",
                "provider_id": "cutline-local",
                "language": "en",
            },
            "section": SECTION_BY_STUDY[study.id],
            "audience": study.audience,
            "question": study.visitor_doubt,
            "purpose": [study.purpose.value],
            "composition": COMPOSITION_BY_TREATMENT[first.treatment_id],
            "art": ["original-illustration", "diagram", direction["id"], "svg"],
            "type": [direction["typography"]["display"]["font_family"], direction["typography"]["label"]["font_family"]],
            "feeling": study.desired_feeling,
            "mechanism": first.rationale,
            "lesson": study.captions[0],
            "avoid_when": study.rejected_pattern,
            "motion": {
                "trigger": "enter",
                "evidence": "authored",
                "duration_ms": 2000 if study.purpose.value in {"limit", "sequence", "compare", "transform"} else None,
                "start_ms": 0,
                "uncertainty_ms": None,
                "note": "Authored Cutline timing. Not an observation of a reference site.",
            },
            "mobile": direction["composition_mobile"],
            "accessibility": "The settled SVG, headline, action and caption are readable without motion. The figure has a text alternative.",
            "cost": "low",
            "rights": {
                "metadata": "original",
                "media": "original",
                "credit": "Cutline examples",
                "license": "Apache-2.0",
                "permitted_uses": ["inspect", "cache", "display", "redistribute", "derive"],
                "expires_at": None,
            },
            "review": {
                "state": "reviewed",
                "checked_at": CHECKED,
                "reviewer_type": "original",
                "note": "Authored and reviewed as an original Cutline study.",
            },
            "text_alternative": f"{study.before} becomes {study.after}. {study.captions[0]}",
            "language": "en",
            "observed_at": CHECKED,
            "takeaway": f"Reuse the {first.treatment_id} idea only when the story has this shape: {study.summary}",
            "limitation": "Authored illustration and timing. It is not a measurement of a real site and does not establish universal behaviour.",
            "evidence": ["authored"],
            "confidence": 0.7,
            "active": True,
            "study_id": study.id,
            "extensions": {
                "cutline.direction-feeling": [
                    tag
                    for tag in direction.get("tags", [])
                    if tag in {"precise", "dependable", "calm", "curious", "playful", "bold", "intimate", "luxurious", "urgent", "contemplative"}
                ]
            },
        }
        sections.append(record)
    site = {
        "schema_version": "1.0",
        "id": "cutline-original",
        "name": "Cutline original studies",
        "canonical_url": None,
        "domain": None,
        "locale": "en",
        "source_kind": "original",
        "active": True,
        "pages": pages,
        "note": "Original studies authored by the Cutline team. No third-party media is included.",
        "extensions": {},
    }
    licence = {
        "schema_version": "1.0",
        "id": "cutline-original-apache-2",
        "name": "Apache License 2.0",
        "spdx": "Apache-2.0",
        "url": "https://www.apache.org/licenses/LICENSE-2.0",
        "permits": ["inspect", "cache", "display", "redistribute", "derive"],
        "attribution": "Cutline examples",
        "notes": "Original Cutline implementation, geometry and writing. External sites and assets keep their own terms.",
        "applies_to": ["cutline-original", *[s["id"] for s in sections]],
    }
    (CATALOG / "sites" / "cutline-original.json").write_text(json.dumps(site, indent=2) + "\n")
    (CATALOG / "licenses" / "cutline-original.json").write_text(json.dumps(licence, indent=2) + "\n")
    for record in sections:
        (CATALOG / "sections" / f"{record['id']}.json").write_text(json.dumps(record, indent=2) + "\n")
    print(f"wrote 1 site with {len(pages)} pages, {len(sections)} section lessons, 1 licence")


if __name__ == "__main__":
    main()
