from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from cutline.data import catalog_version, get_direction, get_study
from cutline.domain.compiler import compose_full_page
from cutline.domain.consistency import check_bundle
from cutline.domain.models import Brief

FIXTURES = {
    "backstop": ("s01-request-budget", "examples/backstop/brief.json"),
    "review-tool": ("s03-code-review", "examples/review-tool/brief.json"),
    "design-studio": ("s09-studio-work", "examples/design-studio/brief.json"),
    "workshop": ("s10-local-workshop", "examples/workshop/brief.json"),
}


def build(name: str):
    study_id, path = FIXTURES[name]
    brief = Brief.model_validate_json(Path(path).read_text(encoding="utf-8"))
    study = get_study(study_id)
    candidate = study.candidates[0]
    direction = get_direction(candidate.direction_id)
    bundle = compose_full_page(
        brief, study, candidate, direction, catalog_version=catalog_version(), revision=1
    )
    artifacts = {
        "preview.html": bundle.preview_html,
        "DESIGN.md": bundle.design_md,
        "MOTION.md": bundle.motion_md,
        "PAGE.md": bundle.page_md,
        "tokens.css": bundle.tokens_css,
        "timeline.json": json.dumps(bundle.timeline, indent=2) + "\n",
    }
    manifest = {
        "artifacts": [
            {
                "path": name_,
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "bytes": len(text.encode()),
            }
            for name_, text in artifacts.items()
        ]
    }
    artifacts["manifest.json"] = json.dumps(manifest)
    return brief, bundle, artifacts


@pytest.mark.parametrize("name", list(FIXTURES))
def test_full_page_bundle_is_consistent(name):
    brief, bundle, artifacts = build(name)
    assert bundle.design_validation == []
    errors = check_bundle(bundle.plan, brief, get_direction(bundle.plan.direction_id), artifacts)
    assert errors == []
    assert bundle.preview_html.count("<main") == 1
    assert bundle.preview_html.count("</main>") == 1
    assert "cutline-page.js" not in bundle.preview_html  # runtime is inlined
    assert "http://" not in bundle.preview_html
    assert not re.search(r'(src|href)="https?://', bundle.preview_html)


def test_four_examples_have_distinct_directions_and_compositions():
    directions = []
    for name in FIXTURES:
        _, bundle, _ = build(name)
        directions.append(bundle.plan.direction_id.value)
    assert len(set(directions)) == 4


@pytest.mark.parametrize("name", list(FIXTURES))
def test_static_html_carries_message_action_and_sections(name):
    brief, bundle, artifacts = build(name)
    html = artifacts["preview.html"]
    assert brief.headline in html
    assert brief.primary_action.label in html
    for section in bundle.plan.sections:
        assert f'id="{section.id}"' in html
    assert "Skip to content" in html


def test_backstop_simulator_default_is_in_initial_html():
    _, _bundle, artifacts = build("backstop")
    html = artifacts["preview.html"]
    assert "At a 10-unit limit: 2 admitted, 1 blocked. Spent 7, remaining 3." in html
    assert "Request 3" in html and "blocked" in html
    assert "spent + requested &lt;= limit" in html or "spent + requested <= limit" in html
    assert "<noscript>" in html


def test_motion_md_names_reason_trigger_curve_sequence_interruption_and_fallback():
    _, bundle, _ = build("backstop")
    text = bundle.motion_md
    for needle in ("Trigger:", "Interruption:", "## Reduced motion", "## Fallback", "## Performance budget", "out_cubic", "Sample landmarks"):
        assert needle in text, needle
    assert "authored" in text.lower()


def test_design_md_contains_canonical_sections_in_order():
    _, bundle, _ = build("backstop")
    headings = re.findall(r"^## (.+)$", bundle.design_md, re.MULTILINE)
    canonical = ["Overview", "Colors", "Typography", "Layout", "Elevation & Depth", "Shapes", "Motion & Micro-interaction", "Voice & Content Strategy", "Components", "Do's and Don'ts"]
    assert headings == canonical


def test_inconsistent_token_is_rejected():
    brief, bundle, artifacts = build("backstop")
    direction = get_direction(bundle.plan.direction_id)
    key = next(iter(bundle.plan.tokens))
    css = artifacts["tokens.css"]
    from cutline.domain.compiler import css_name

    css_var = css_name(key.split("."))
    mutated = re.sub(rf"{re.escape(css_var)}:\s*[^;]+;", f"{css_var}: #000000;", css, count=1)
    assert mutated != css
    artifacts = {**artifacts, "tokens.css": mutated}
    errors = check_bundle(bundle.plan, brief, direction, artifacts)
    assert any("tokens.css" in error for error in errors)


def test_inconsistent_manifest_hash_is_rejected():
    brief, bundle, artifacts = build("backstop")
    direction = get_direction(bundle.plan.direction_id)
    manifest = json.loads(artifacts["manifest.json"])
    manifest["artifacts"][0]["sha256"] = "0" * 64
    artifacts = {**artifacts, "manifest.json": json.dumps(manifest)}
    errors = check_bundle(bundle.plan, brief, direction, artifacts)
    assert any("manifest hash" in error for error in errors)


def test_dead_fragment_is_rejected():
    brief, bundle, artifacts = build("backstop")
    direction = get_direction(bundle.plan.direction_id)
    html = artifacts["preview.html"].replace("</body>", '<a href="#missing-target">broken</a></body>')
    artifacts = {**artifacts, "preview.html": html}
    errors = check_bundle(bundle.plan, brief, direction, artifacts)
    assert any("dead fragment" in error for error in errors)


def test_missing_section_in_page_md_is_rejected():
    brief, bundle, artifacts = build("backstop")
    direction = get_direction(bundle.plan.direction_id)
    page = artifacts["PAGE.md"].replace("## 3. walkthrough / `example`", "## 3. walkthrough / `removed-section`")
    artifacts = {**artifacts, "PAGE.md": page}
    errors = check_bundle(bundle.plan, brief, direction, artifacts)
    assert any("PAGE.md omits section" in error for error in errors)
