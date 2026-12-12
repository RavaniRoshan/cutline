"""The one-way compiler: resolved plan in, every artifact out.

The plan is immutable once resolved. Markdown, CSS, JSON and HTML are all
derived from it, so a template cannot invent a timing or a colour that the
plan does not contain.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

import yaml

from cutline.domain.color import contrast_findings, resolve_tokens
from cutline.domain.models import (
    AssetDirection,
    Brief,
    Claim,
    DirectionRecord,
    EvidenceKind,
    MeasurementRule,
    PageSection,
    ReferenceUse,
    ResolvedPlan,
    Scene,
    SectionRole,
    Selection,
    SourceKind,
    StudyCandidate,
    StudyDefinition,
)
from cutline.html.studio_page import StudioPage, StudyPaneData, build_studio_page, build_study_pane

SCHEMA_VERSION = "1.0"
DESIGN_MD_FORMAT_STATUS = "alpha (observed 2026-12-11)"


class CompileError(Exception):
    pass


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------


def token_dictionary(direction: DirectionRecord, brief: Brief) -> dict[str, Any]:
    resolved = resolve_tokens(direction, brief)
    colors = resolved.values
    typography = direction.typography
    return {
        "name": f"{brief.product} / {direction.name}",
        "description": (
            f"Art direction for {brief.product}. Authored by Cutline from the brief; "
            "not sampled from a third-party site."
        ),
        "version": "alpha",
        "colors": {
            "surface": colors["surface"],
            "raised": colors["raised_surface"],
            "body": colors["body"],
            "muted": colors["muted"],
            "link": colors["link"],
            "focus": colors["focus"],
            "border": colors["border"],
            "action": colors["action"],
            "on-action": colors["on_action"],
            "error": colors["error"],
            "success": colors["success"],
            "accent": colors["explanatory_accent"],
        },
        "typography": {
            "display": {
                "fontFamily": resolved.font_family_display,
                "fontSize": typography.display.font_size,
                "fontWeight": typography.display.font_weight,
                "lineHeight": typography.display.line_height,
                "letterSpacing": typography.display.letter_spacing,
            },
            "body": {
                "fontFamily": resolved.font_family,
                "fontSize": typography.body.font_size,
                "fontWeight": typography.body.font_weight,
                "lineHeight": typography.body.line_height,
                "letterSpacing": typography.body.letter_spacing,
            },
            "label": {
                "fontFamily": resolved.font_family_label,
                "fontSize": typography.label.font_size,
                "fontWeight": typography.label.font_weight,
                "lineHeight": typography.label.line_height,
                "letterSpacing": typography.label.letter_spacing,
            },
            "mono": {
                "fontFamily": typography.mono.font_family if typography.mono else 'Menlo, Consolas, "Courier New", monospace',
                "fontSize": typography.mono.font_size if typography.mono else "13px",
                "fontWeight": typography.mono.font_weight if typography.mono else 400,
                "lineHeight": typography.mono.line_height if typography.mono else "1.5",
                "letterSpacing": typography.mono.letter_spacing if typography.mono else "0",
            },
        },
        "spacing": {
            "gutter-mobile": f"{direction.spacing.gutter_mobile}px",
            "gutter-tablet": f"{direction.spacing.gutter_tablet}px",
            "gutter-desktop": f"{direction.spacing.gutter_desktop}px",
            "section": f"{direction.spacing.section}px",
        },
        "rounded": {"control": direction.radius.control, "surface": direction.radius.surface},
        "motion": {
            "feedback": {"duration": "120ms", "delay": "0ms", "timingFunction": "ease-out"},
            "entrance": {"duration": "900ms", "delay": "180ms", "timingFunction": "cubic-bezier(0.215, 0.61, 0.355, 1)"},
            "settle": {"duration": "180ms", "delay": "0ms", "timingFunction": "linear"},
        },
        "components": {
            "button-primary": {
                "backgroundColor": "{colors.action}",
                "textColor": "{colors.on-action}",
                "rounded": "{rounded.control}",
                "padding": "12px",
            },
            "button-primary-hover": {"backgroundColor": "{colors.body}"},
            "link": {"textColor": "{colors.link}"},
            "navigation": {"backgroundColor": "{colors.surface}", "textColor": "{colors.body}"},
            "card": {"backgroundColor": "{colors.raised}", "rounded": "{rounded.surface}"},
            "focus-ring": {"backgroundColor": "{colors.focus}"},
            "disclosure": {"textColor": "{colors.muted}"},
        },
    }


_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")


def css_name(path: list[str]) -> str:
    parts = []
    for part in path:
        parts.append(_CAMEL_RE.sub(r"\1-\2", part).replace("_", "-").lower())
    return "--ct-" + "-".join(parts)


def flatten_tokens(value: Any, path: list[str] | None = None) -> dict[str, str]:
    path = path or []
    if isinstance(value, dict):
        out: dict[str, str] = {}
        for key, child in value.items():
            out.update(flatten_tokens(child, [*path, str(key)]))
        return out
    if isinstance(value, list):
        return {".".join(path): ", ".join(str(item) for item in value)}
    return {".".join(path): str(value)}


def flat_plan_tokens(direction: DirectionRecord, brief: Brief) -> dict[str, str]:
    dictionary = token_dictionary(direction, brief)
    flat = flatten_tokens({key: dictionary[key] for key in ("colors", "typography", "spacing", "rounded", "motion")})
    return {key: value for key, value in flat.items()}


def tokens_css(direction: DirectionRecord, brief: Brief) -> str:
    dictionary = token_dictionary(direction, brief)
    lines = [
        "/* Generated by Cutline from the resolved plan. Do not hand-edit. */",
        ":root {",
        "  color-scheme: light;",
    ]
    for key in ("colors", "typography", "spacing", "rounded", "motion"):
        section = dictionary[key]
        for path, value in flatten_tokens(section, [key]).items():
            name = css_name(path.split("."))
            lines.append(f"  {name}: {value};")
    # Convenience aliases used by the page layer. They point at the same values.
    lines.extend(
        [
            "  --ct-font-display: var(--ct-typography-display-font-family);",
            "  --ct-font-body: var(--ct-typography-body-font-family);",
            "  --ct-font-label: var(--ct-typography-label-font-family);",
            "  --ct-font-mono: var(--ct-typography-mono-font-family);",
            "  --ct-surface: var(--ct-colors-surface);",
            "  --ct-raised: var(--ct-colors-raised);",
            "  --ct-body: var(--ct-colors-body);",
            "  --ct-muted: var(--ct-colors-muted);",
            "  --ct-link: var(--ct-colors-link);",
            "  --ct-focus: var(--ct-colors-focus);",
            "  --ct-border: var(--ct-colors-border);",
            "  --ct-action: var(--ct-colors-action);",
            "  --ct-on-action: var(--ct-colors-on-action);",
            "  --ct-error: var(--ct-colors-error);",
            "  --ct-success: var(--ct-colors-success);",
            "  --ct-accent: var(--ct-colors-accent);",
            "  --ct-radius: var(--ct-rounded-control);",
            "  --ct-radius-surface: var(--ct-rounded-surface);",
            "  --ct-gutter: var(--ct-spacing-gutter-desktop);",
            "  --ct-section-space: var(--ct-spacing-section);",
            "}",
            "",
            "@media (max-width: 900px) { :root { --ct-gutter: var(--ct-spacing-gutter-tablet); } }",
            "@media (max-width: 620px) { :root { --ct-gutter: var(--ct-spacing-gutter-mobile); } }",
        ]
    )
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Plan construction
# ---------------------------------------------------------------------------


def _section_for_study(study: StudyDefinition, brief: Brief, scene: Scene | None) -> PageSection:
    return PageSection(
        id="hero",
        role=SectionRole.hero,
        question=study.visitor_doubt,
        proof=study.disclosure or "Illustrative example",
        content={
            "headline": brief.headline,
            "summary": brief.summary,
            "before": brief.story.before,
            "after": brief.story.after,
            "action": brief.primary_action.model_dump(),
            "captions": study.captions,
        },
        layout={
            "mobile": "Headline, action and explanation first. The full-width labeled visual follows.",
            "tablet": "Two columns with the visual at half width.",
            "desktop": "Two columns with the visual dominant and one focal event.",
        },
        visual=study.captions[0] if study.captions else study.summary,
        action=brief.primary_action,
        root_selector="#hero",
        scene_ids=[scene.id] if scene else [],
        acceptance=[
            "The primary action is available in the initial frame.",
            "The settled result is readable without JavaScript.",
            "No request crosses the boundary in any frame.",
        ],
        renderer="study-hero",
    )


def _references_for_study(study: StudyDefinition, direction: DirectionRecord) -> list[ReferenceUse]:
    return [
        ReferenceUse(
            id=study.id,
            role="Hero hierarchy and evidence pacing",
            principle=direction.intent,
            scope=f"Composition and motion for the {study.purpose.value} story.",
            rejected=study.rejected_pattern,
            source_kind=SourceKind.original_fixture,
            inspected=True,
            evidence="Original Cutline study authored in this repository; no external page inspected.",
        )
    ]


def _asset_direction(study: StudyDefinition, direction: DirectionRecord) -> AssetDirection:
    return AssetDirection(
        id=f"{study.id}-art",
        job="Carry the mechanism without hiding the explanation.",
        subject=f"{study.before} to {study.after}",
        medium="original-svg",
        crop="Full-width figure at 560 by 340; no photographic crop.",
        focal_point="The boundary or changed state named in the caption.",
        alt=study.captions[0] if study.captions else study.summary,
        ratios={"mobile": "4 / 3", "desktop": "28 / 17"},
        fallback=direction.fallback,
        rights="Original Cutline geometry, Apache-2.0.",
    )


def _measurement_rules() -> list[MeasurementRule]:
    return [
        MeasurementRule(rule="ACTION.READY", selector="#hero [data-study-action]", expected="Available from first rendered opportunity", severity="blocker", unit="ms"),
        MeasurementRule(rule="LAYOUT.OVERFLOW", selector="html", expected="No root horizontal overflow", severity="blocker", tolerance=1, unit="px"),
        MeasurementRule(rule="MOTION.REDUCE", selector="#hero", expected="Settled result with no spatial travel", severity="major", unit="boolean"),
        MeasurementRule(rule="STATE.STATIC", selector="#hero", expected="Headline, action and labeled result in initial HTML", severity="major", unit="boolean"),
        MeasurementRule(rule="STATE.TRUTH", selector="#hero", expected="No route crosses the boundary", severity="blocker", unit="boolean"),
        MeasurementRule(rule="ACCESS.CONTRAST", selector=":root", expected="WCAG 2.2 AA for text pairs", severity="major", unit="text"),
        MeasurementRule(rule="ACCESS.KEYBOARD", selector=":root", expected="Logical focus order with visible focus", severity="major", unit="boolean"),
        MeasurementRule(rule="CONTENT.HIERARCHY", selector="main", expected="One page heading and a real primary destination", severity="major", unit="text"),
    ]


def compile_study_plan(
    brief: Brief,
    study: StudyDefinition,
    candidate: StudyCandidate,
    direction: DirectionRecord,
    *,
    catalog_version: str,
    revision: int,
    timing_factor: float = 1.0,
) -> ResolvedPlan:
    from cutline.html.visuals import render_visual

    visual = render_visual(study, candidate, direction)
    scene = visual.scene
    if scene is not None and timing_factor != 1.0:
        from cutline.domain.motion import scale_scene

        scene = scale_scene(scene, timing_factor)
    motion_mode = "auto"
    if brief.constraints.motion == "static":
        motion_mode = "static"
    elif brief.constraints.motion == "reduced":
        motion_mode = "reduced"
    selection = Selection(
        project_id=brief.project_id,
        revision=revision,
        candidate_id=candidate.id,
        direction_id=direction.id,
        treatment_id=candidate.treatment_id,
        palette_id=direction.id.value,
        type_id=direction.id.value,
        timing_profile="authored",
        motion_mode=motion_mode,  # type: ignore[arg-type]
        method="guided",
        reason=candidate.rationale,
        plan_hash="0" * 64,
        compatibility_notes=[],
        edits={},
    )
    unverified: list[Claim] = []
    if brief.story.evidence_kind in {EvidenceKind.illustrative, EvidenceKind.unknown}:
        unverified.append(
            Claim(
                text=f"{brief.story.disclosure or 'Illustrative example'}. No real product behaviour was measured.",
                source_kind=brief.story.evidence_kind,
            )
        )
    plan = ResolvedPlan(
        schema_version="1.0",
        project_id=brief.project_id,
        revision=revision,
        brief_hash=brief.normalized_hash(),
        catalog_version=catalog_version,
        direction_id=direction.id,
        selection=selection,
        rationale=[
            direction.intent,
            candidate.rationale,
            "Author-authored timing. No external site was measured or copied.",
        ],
        references=_references_for_study(study, direction),
        tokens=flat_plan_tokens(direction, brief),
        breakpoints={"mobile": 390, "tablet": 768, "desktop": 1440},
        sections=[_section_for_study(study, brief, scene)],
        scenes=[scene] if scene else [],
        assets=[_asset_direction(study, direction)],
        measurement_rules=_measurement_rules(),
        unverified_claims=unverified,
        fallbacks=[
            direction.fallback,
            "Without JavaScript the settled illustration, headline, action and caption remain readable.",
        ],
        generated_at=None,
    )
    digest = plan.content_hash()
    final = plan.model_copy(update={"selection": selection.model_copy(update={"plan_hash": digest})})
    return ResolvedPlan.model_validate(final.model_dump(mode="python"))


# ---------------------------------------------------------------------------
# Markdown exports
# ---------------------------------------------------------------------------


def compile_design_md(plan: ResolvedPlan, brief: Brief, direction: DirectionRecord) -> str:
    dictionary = token_dictionary(direction, brief)
    front = {key: dictionary[key] for key in ("name", "description", "version", "colors", "typography", "spacing", "rounded", "motion", "components")}
    yaml_text = yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=100).strip()
    findings = contrast_findings(resolve_tokens(direction, brief).values)
    contrast_note = (
        "All tested text pairs meet WCAG 2.2 AA at their intended size."
        if not findings
        else "These pairs need a manual decision: "
        + "; ".join(f"{item['foreground']} on {item['background']} is {item['ratio']}:1" for item in findings)
    )
    sections = [
        f"---\n{yaml_text}\n---",
        "## Overview",
        f"{direction.intent} {direction.feeling} The page explains {brief.story.before} → {brief.story.after} for {', '.join(brief.audience[:3])}. The visitor's doubt is: {brief.visitor_doubt}",
        f"Direction `{direction.id.value}` is a starting family. The product's content, assets and story decide the geometry; the palette and type roles are the stable part.",
        "## Colors",
        *[f"- **{name}** (`{{colors.{name}}}`): " + _color_role(name) for name in dictionary["colors"]],
        f"Resolve token references before use. {contrast_note} An accent that works for graphics may still fail for small text; the action and body pairs above are the ones checked.",
        "## Typography",
        f"Display uses {direction.typography.display.font_family} at {direction.typography.display.font_size} with {direction.typography.display.line_height} leading. Body copy uses {direction.typography.body.font_family} at {direction.typography.body.font_size}. Labels use a mono face and sentence-length strings only.",
        "Keep a 45–75 character measure. Test 200% zoom, long translated copy and scripts with different vertical metrics. The font stack is local; no web font request is required.",
        "## Layout",
        f"Desktop: {direction.composition_desktop} Mobile: {direction.composition_mobile} Content width defaults to 1200 px with {direction.spacing.gutter_mobile}/{direction.spacing.gutter_tablet}/{direction.spacing.gutter_desktop} px gutters at mobile, tablet and desktop.",
        "Sections follow the visitor's questions. Omit a section when there is no useful content. Do not shrink a desktop page into a mobile frame.",
        "## Elevation & Depth",
        "Depth comes from rule weight, surface contrast and one raised surface. Avoid decorative shadows on inert panels. The selected study may use a single outline for the active choice.",
        "## Shapes",
        f"Controls use {direction.radius.control}; surfaces use {direction.radius.surface}. Shapes are consistent within a page: do not mix a pill and a sharp control in the same action group.",
        "## Motion & Micro-interaction",
        f"Motion is authored, not observed. The default ease is {direction.motion_default_ease}; the full page uses one focal event at a time. Primary button feedback is 90–140 ms. Navigation disclosure is at most 160 ms and 4 px of travel. Reduced motion settles every scene.",
        "Do not animate layout properties in a frame loop. Stop timers offscreen and after the final frame.",
        "## Voice & Content Strategy",
        f"Speak to {', '.join(brief.audience[:3])}. Name the doubt plainly: {brief.visitor_doubt} Prefer a concrete state change over an adjective. Never invent a customer, price, benchmark or integration.",
        "## Components",
        "- **button-primary**: `{components.button-primary}`",
        "- **button-primary-hover**: `{components.button-primary-hover}`",
        "- **link**: `{components.link}`",
        "- **navigation**: `{components.navigation}`",
        "- **card**: `{components.card}`",
        "- **focus-ring**: `{components.focus-ring}`",
        "- **disclosure**: `{components.disclosure}`",
        "Include hover, active, disabled, focus and error states. A disabled control keeps readable text and is not the only way to explain a limit.",
        "## Do's and Don'ts",
        "- Do keep the boundary visible before any route moves.",
        "- Do preserve the primary action in the first frame.",
        "- Don't use a bounce on a hard limit.",
        "- Don't use color as the only signal for a changed state.",
        f"- Don't claim that {brief.product} was measured when the evidence is illustrative.",
        f"- Avoid: {', '.join(brief.avoid) or 'unearned urgency'}.",
    ]
    return "\n\n".join(sections) + "\n"


def _color_role(name: str) -> str:
    roles = {
        "surface": "the page field for this direction.",
        "raised": "a card, inset panel or expanded control.",
        "body": "primary text and the strongest rule.",
        "muted": "secondary labels, captions and metadata.",
        "link": "inline links and the editorial action.",
        "focus": "the visible focus ring.",
        "border": "hairlines and inactive boundaries.",
        "action": "the primary action and active state.",
        "on-action": "text and icons placed on the action.",
        "error": "text and icon for a failed state; pair with words.",
        "success": "confirmed state; pair with words.",
        "accent": "the explanatory annotation only, not small text by default.",
    }
    return roles.get(name, "a semantic role.")


def compile_motion_md(plan: ResolvedPlan, brief: Brief, direction: DirectionRecord) -> str:
    lines = [
        f"# Motion / {brief.product}",
        f"Direction `{direction.id.value}` · purpose `{brief.story.purpose.value}` · evidence authored",
        "",
        "## Intended feeling and limits",
        f"{direction.feeling} The motion should make one change legible. It does not establish that any reference site behaves this way. All values below are authored proposals, with no external measurement claim.",
        "",
        "## Timing vocabulary",
        "- `linear`: mechanical emphasis and holds.",
        "- `out_cubic`: arriving at a stop without overshoot.",
        "- `in_out_cosine`: a deliberate turn from one resting position to another.",
        "- `out_quad` and `in_out_cubic`: supporting curves for local feedback.",
        "",
    ]
    for scene in plan.scenes:
        lines.extend(
            [
                f"## {scene.id} / {scene.purpose.value}",
                scene.description,
                "",
                f"Trigger: `{scene.trigger.kind}`" + (f" at {scene.trigger.visible_fraction:.0%} visibility" if scene.trigger.visible_fraction else "") + f". Replay: `{scene.replay}`. Interruption: `{scene.interruption}`.",
                "| Start | Track | Property | From → to | Ease | Focus |",
                "|---|---|---|---|---|---|",
            ]
        )
        for track in scene.tracks:
            lines.append(
                f"| {track.start_ms} ms | `{track.target}` | `{track.property}` | {track.from_:g} → {track.to:g} | `{track.ease}` | {track.focus or '—'} |"
            )
        lines.extend(
            [
                "",
                f"Durations: {', '.join(f'{track.duration_ms} ms' for track in scene.tracks) or 'none (discrete)'}. Total {scene.duration_ms} ms. Persistent content: {', '.join(scene.persistent) or 'none'}.",
                f"Sample landmarks: {', '.join(f'{ms} ms' for ms in scene.sample_ms) or 'none'}.",
                f"Mobile: route count {scene.mobile.route_count or 'as desktop'}, travel × {scene.mobile.travel_scale:g}. Reduced motion: `{scene.reduced.mode}` with 0 px travel.",
                "",
            ]
        )
    if not plan.scenes:
        lines.append("This direction is static. Compare stills; no decorative entrance is added.")
    lines.extend(
        [
            "## Interruptions and re-entry",
            "Leaving the viewport settles the scene. A replay is explicit and restores focus to its control. A change to the reduced-motion preference interrupts spatial effects immediately.",
            "## Hover and touch equivalents",
            direction.interaction,
            "## Page transitions",
            "Use normal navigation. If a shared element transition is supported, keep it to 140–220 ms of continuity; never wait behind a curtain.",
            "## Mobile changes",
            direction.composition_mobile,
            "## Reduced motion",
            "Render the labeled ending. Keep the action, explanation and captions. Do not replace the result with a spinner or an empty frame.",
            "## Fallback",
            direction.fallback,
            "Without JavaScript, the settled SVG, headline, action and caption are already in the HTML.",
            "## Performance budget",
            f"Extra interactive JavaScript target: at most {brief.constraints.max_extra_js_kib} KiB gzip. Use transforms, opacity and bounded SVG path updates. Stop RAF when offscreen or settled. No third-party requests in bundled demos.",
            "",
            "## Evidence",
            "Authored by Cutline. No browser timing, frame capture or external site inspection supports these values.",
        ]
    )
    return "\n".join(lines) + "\n"


def compile_page_md(plan: ResolvedPlan, brief: Brief) -> str:
    lines = [
        f"# Page plan / {brief.product}",
        f"Revision {plan.revision} · direction `{plan.direction_id.value}` · plan `{plan.selection.plan_hash[:12]}`",
        "",
        "## Implementation order",
        "1. Render the semantic hero and its action.",
        "2. Add the labeled example and one real interaction.",
        "3. Add supporting sections only where the brief supplies content.",
        "4. Verify mobile, reduced motion and no-JS states.",
        "5. Run the local review against the generated page.",
        "",
    ]
    for index, section in enumerate(plan.sections, start=1):
        lines.extend(
            [
                f"## {index}. {section.role.value} / `{section.id}`",
                f"**Question.** {section.question}",
                f"**Proof.** {section.proof}",
                f"**Visual.** {section.visual}",
                f"**Action.** {section.action.label + ' → ' + section.action.href if section.action else 'None'}",
                "**Layout.** " + " ".join(f"{key}: {value}" for key, value in section.layout.items()),
                "**Content.**",
                "```json",
                json.dumps(section.content, indent=2, ensure_ascii=False),
                "```",
                f"**Root selector.** `{section.root_selector}`",
                f"**Scenes.** {', '.join(section.scene_ids) or 'none'}",
                "**Acceptance.**",
                *[f"- {item}" for item in section.acceptance],
                "",
            ]
        )
    lines.extend(
        [
            "## References and their jobs",
            *[
                f"- `{ref.id}` · {ref.role} · {ref.principle} Scope: {ref.scope} Rejected: {ref.rejected} Inspected: {'yes' if ref.inspected else 'no'}."
                for ref in plan.references
            ],
            "",
            "## Rejected patterns",
            *[f"- {ref.rejected}" for ref in plan.references],
            "",
            "## Unresolved facts",
            *([f"- {claim.text} ({claim.source_kind.value})" for claim in plan.unverified_claims] or ["- None recorded."]),
            "",
            "Do not paste source HTML or downloaded CSS into this plan. Build with the target repository's components.",
        ]
    )
    return "\n".join(lines) + "\n"


def compile_timeline(plan: ResolvedPlan, brief: Brief) -> dict[str, Any]:
    duration = max((scene.duration_ms for scene in plan.scenes), default=0)
    return {
        "schema_version": "1.0",
        "project_id": plan.project_id,
        "revision": plan.revision,
        "direction_id": plan.direction_id.value,
        "clock": "time_ms",
        "duration_ms": duration,
        "evidence": "authored",
        "scenes": [scene.model_dump(mode="json", by_alias=True) for scene in plan.scenes],
        "profiles": [
            {"id": "authored", "label": "Authored", "speed": 1.0},
            {"id": "brisk", "label": "Brisk", "speed": 1.25},
            {"id": "considered", "label": "Considered", "speed": 0.8},
        ],
        "reduced_motion": {
            "mode": "settled",
            "travel_px": 0,
            "note": "The labeled ending remains; no spatial travel.",
        },
        "notes": [
            "All timings are authored by Cutline. No browser or reference site was measured.",
            f"Story purpose: {brief.story.purpose.value}.",
        ],
    }


# ---------------------------------------------------------------------------
# DESIGN.md validation
# ---------------------------------------------------------------------------


def validate_design_md(text: str) -> list[str]:
    """Validate the documented DESIGN.md subset used by Cutline.

    Returns errors. Warnings are not errors: unknown component properties are
    preserved by the format's consumer contract.
    """
    errors: list[str] = []
    if not text.startswith("---\n"):
        return ["DESIGN.md must start with YAML front matter"]
    end = text.find("\n---\n", 4)
    if end < 0:
        return ["DESIGN.md front matter is not closed"]
    try:
        front = yaml.safe_load(text[4:end])
    except yaml.YAMLError as error:
        return [f"invalid YAML: {error}"]
    if not isinstance(front, dict):
        return ["front matter must be a mapping"]
    if "name" not in front:
        errors.append("missing required token: name")
    canonical = ["Overview", "Colors", "Typography", "Layout", "Elevation & Depth", "Shapes", "Motion & Micro-interaction", "Voice & Content Strategy", "Components", "Do's and Don'ts"]
    headings = re.findall(r"^## (.+)$", text[end + 5 :], re.MULTILINE)
    seen: list[str] = []
    for heading in headings:
        if heading in seen:
            errors.append(f"duplicate section: {heading}")
        seen.append(heading)
        if heading not in canonical:
            continue
        if canonical.index(heading) < max((canonical.index(item) for item in seen if item in canonical and item != heading), default=-1):
            errors.append(f"section out of canonical order: {heading}")
    references = re.findall(r"\{([a-zA-Z0-9_.-]+)\}", text)
    for reference in references:
        if not _token_exists(front, reference):
            errors.append(f"broken token reference: {{{reference}}}")
    for kind in ("colors", "typography", "spacing", "rounded", "motion", "components"):
        if kind in front and not isinstance(front[kind], dict):
            errors.append(f"{kind} must be a mapping")
    components = front.get("components")
    if isinstance(components, dict):
        valid = {"backgroundColor", "textColor", "typography", "rounded", "padding", "size", "height", "width"}
        for name, props in components.items():
            if not isinstance(props, dict):
                errors.append(f"component {name} must be a mapping")
                continue
            for prop in props:
                if prop not in valid:
                    # The format says unknown component properties are warnings.
                    continue
    return errors


def _token_exists(front: dict[str, Any], reference: str) -> bool:
    node: Any = front
    for part in reference.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


# ---------------------------------------------------------------------------
# Composition used by the application layer
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class ComposedPair:
    page: StudioPage
    plans: list[ResolvedPlan]
    brief: Brief
    directions: list[DirectionRecord]
    design_md: str
    motion_md: str
    page_md: str
    timeline: dict[str, Any]
    tokens_css: str
    design_validation: list[str]


def compose_study_pair(
    brief: Brief,
    study: StudyDefinition,
    *,
    catalog_version: str,
    revision: int,
    selected_candidate: str | None = None,
) -> ComposedPair:
    from cutline.data import get_direction

    panes: list[StudyPaneData] = []
    plans: list[ResolvedPlan] = []
    directions: list[DirectionRecord] = []
    for candidate in study.candidates[:2]:
        direction = get_direction(candidate.direction_id)
        directions.append(direction)
        plan = compile_study_plan(brief, study, candidate, direction, catalog_version=catalog_version, revision=revision)
        plans.append(plan)
        design = compile_design_md(plan, brief, direction)
        motion = compile_motion_md(plan, brief, direction)
        pane = build_study_pane(
            study,
            candidate,
            direction,
            plan_hash=plan.selection.plan_hash,
            brief_markdown=f"{design}\n\n{motion}",
            evidence=[
                {"title": "Reference job", "detail": f"{direction.intent} Original study; no external page inspected."},
                {"title": "Evidence basis", "detail": f"{brief.story.evidence_kind.value}. {brief.story.disclosure or ''}"},
                {"title": "Rights", "detail": "Original geometry and copy by Cutline. Apache-2.0."},
            ],
        )
        panes.append(pane)
    differences_a = [
        f"Direction: {panes[0].direction.name}",
        f"Treatment: {panes[0].visual.treatment}",
        f"Scene: {panes[0].visual.scene.duration_ms if panes[0].visual.scene else 'static'} ms",
    ]
    differences_b = [
        f"Direction: {panes[1].direction.name}",
        f"Treatment: {panes[1].visual.treatment}",
        f"Scene: {panes[1].visual.scene.duration_ms if panes[1].visual.scene else 'static'} ms",
    ]
    panes[0] = replace(panes[0], differences=differences_a)
    panes[1] = replace(panes[1], differences=differences_b)
    page = build_studio_page(
        brief,
        panes,
        selected_candidate=selected_candidate or panes[0].candidate.id,
        catalog_version=catalog_version,
        revision=revision,
    )
    design = compile_design_md(plans[0], brief, directions[0])
    motion = compile_motion_md(plans[0], brief, directions[0])
    return ComposedPair(
        page=page,
        plans=plans,
        brief=brief,
        directions=directions,
        design_md=design,
        motion_md=motion,
        page_md=compile_page_md(plans[0], brief),
        timeline=compile_timeline(plans[0], brief),
        tokens_css=tokens_css(directions[0], brief),
        design_validation=validate_design_md(design),
    )


# ---------------------------------------------------------------------------
# Full-page plans
# ---------------------------------------------------------------------------


def _page_kind(study: StudyDefinition, brief: Brief) -> str:
    if study.id == "s01-request-budget" or brief.product.lower() == "backstop":
        return "backstop"
    if study.id == "s03-code-review" or brief.product.lower() in {"patchline", "review tool"}:
        return "review"
    if study.id == "s09-studio-work":
        return "studio"
    if study.id == "s10-local-workshop":
        return "workshop"
    return "generic"


def _section(
    section_id: str,
    role: SectionRole,
    question: str,
    proof: str,
    renderer: str,
    content: dict[str, Any],
    *,
    visual: str = "",
    action: Any = None,
    scene_ids: list[str] | None = None,
    acceptance: list[str] | None = None,
) -> PageSection:
    return PageSection(
        id=section_id,
        role=role,
        question=question,
        proof=proof,
        content=content,
        layout={
            "mobile": "One column in source order. Controls are at least 44 px and the result follows its input.",
            "tablet": "Two columns where the content is genuinely paired; otherwise keep the reading measure.",
            "desktop": "Content is capped at 1200 px with a deliberate focal object and a stable section rhythm.",
        },
        visual=visual or "Typographic section with one focal element.",
        action=action,
        root_selector=f"#{section_id}",
        scene_ids=scene_ids or [],
        acceptance=acceptance
        or [
            "All text is real and readable without JavaScript.",
            "Every link has a real destination in this document or a declared project route.",
            "No invented customer, price, rating or measurement appears.",
        ],
        renderer=renderer,
    )


def _hero_content(brief: Brief, study: StudyDefinition, candidate: StudyCandidate, scene: Scene | None, visual_alt: str) -> dict[str, Any]:
    return {
        "kicker": brief.visitor_doubt,
        "headline": brief.headline,
        "summary": brief.summary,
        "before": brief.story.before,
        "after": brief.story.after,
        "action": brief.primary_action.model_dump(),
        "captions": study.captions,
        "alt": visual_alt,
        "study_id": study.id,
        "candidate_id": candidate.id,
        "treatment_id": candidate.treatment_id,
        "scene_id": scene.id if scene else None,
        "evidence_kind": brief.story.evidence_kind.value,
        "disclosure": brief.story.disclosure,
    }


def _nav_links(sections: list[PageSection]) -> list[dict[str, str]]:
    rows = []
    for section in sections:
        if section.role in {SectionRole.footer, SectionRole.navigation, SectionRole.hero}:
            continue
        role = section.role.value
        label = {
            "walkthrough": "Example" if section.id == "example" else ("Process" if section.id == "process" else "Walkthrough"),
            "feature": "The rule" if section.id == "rule" else "Detail",
            "proof": "Proof",
            "gallery": "Work",
            "use_case": "Process" if section.id == "process" else "Services",
            "comparison": "Compare",
            "pricing": "Pricing",
            "faq": "Questions",
            "cta": "Contact" if section.id == "contact" else "Try it",
            "documentation": "Notes",
        }.get(role, section.id.replace("-", " ").title())
        rows.append({"label": label, "href": f"#{section.id}"})
    return rows


def compile_full_plan(
    brief: Brief,
    study: StudyDefinition,
    candidate: StudyCandidate,
    direction: DirectionRecord,
    *,
    catalog_version: str,
    revision: int,
    timing_factor: float = 1.0,
) -> ResolvedPlan:
    from cutline.domain.budget import simulate_budget
    from cutline.html.visuals import render_visual

    visual = render_visual(study, candidate, direction)
    scene = visual.scene
    if scene is not None and timing_factor != 1.0:
        from cutline.domain.motion import scale_scene

        scene = scale_scene(scene, timing_factor)
    kind = _page_kind(study, brief)
    costs = [3, 4, 5]
    default_budget = simulate_budget(10, costs)
    body: list[PageSection] = []

    body.append(
        _section(
            "hero",
            SectionRole.hero,
            brief.visitor_doubt,
            brief.story.disclosure or brief.summary,
            "hero",
            _hero_content(brief, study, candidate, scene, visual.alt),
            visual=study.captions[0] if study.captions else study.summary,
            action=brief.primary_action,
            scene_ids=[scene.id] if scene else [],
            acceptance=[
                "The headline, action and labeled result are present in the initial HTML.",
                "The motion has a settled state and never gates the action.",
                "At 390 px the copy comes first and the visual remains full width.",
            ],
        )
    )

    if kind == "backstop":
        body.append(
            _section(
                "example",
                SectionRole.walkthrough,
                "Can I change the limit?",
                "Illustrative simulator. No real system is called.",
                "simulator",
                {
                    "title": "Move the limit",
                    "intro": "This local example admits requests while spent + cost stays within the limit. It calls no service and stores no input.",
                    "rule": "spent + requested <= limit",
                    "limit": 10,
                    "costs": costs,
                    "unit": "units",
                    "default": default_budget,
                    "range": {"min": 1, "max": 99},
                    "quick_limits": [10, 12],
                    "disclosure": brief.story.disclosure or "Illustrative example.",
                    "reset_label": "Reset to 10",
                    "apply_label": "Apply limit",
                },
                visual="Three request bars with admitted and blocked states, a spent meter and a remaining figure. Every state is also written in words.",
                acceptance=[
                    "The default example is in the initial HTML.",
                    "An empty, fractional, negative or non-finite limit keeps the last valid state and shows text feedback.",
                    "The final result is announced once per intentional change.",
                ],
            )
        )
        body.append(
            _section(
                "rule",
                SectionRole.feature,
                "What happens at the edge?",
                "Demonstration logic, clearly scoped.",
                "rule",
                {
                    "title": "The edge is a comparison",
                    "intro": "The example admits a request only when the next cost still fits. Equality is admitted.",
                    "rule": "spent + requested <= limit",
                    "examples": [
                        {"expression": "7 + 5 <= 12", "verdict": "admitted", "note": "Exactly at the limit. The request fits."},
                        {"expression": "7 + 5 <= 10", "verdict": "blocked", "note": "Two units over. The request is refused."},
                    ],
                    "note": "This is original demonstration logic for the page. It is not a claim about Backstop internals.",
                },
                visual="A single comparison shown twice: equality admitted, over-limit blocked. The word admits or blocks, not only the colour.",
            )
        )
        body.append(
            _section(
                "notes",
                SectionRole.cta,
                "How do I try it?",
                "Credits and illustrative scope.",
                "cta",
                {
                    "title": "Try the example again",
                    "text": "The budget is illustrative: a 10-unit limit and request costs of 3, 4 and 5 units. No real savings, customer or benchmark is claimed. Original geometry, copy and code by Cutline, Apache-2.0.",
                    "action": {"label": "Replay the example", "href": "#example"},
                    "secondary": {"label": "Read the rule", "href": "#rule"},
                    "links": [{"label": "The edge rule", "href": "#rule"}],
                },
            )
        )
    elif kind == "review":
        rows = study.fixture.get("rows") or ["subtotal = items_total()", "refund = 4", "assert total == 10", "return total"]
        body.append(
            _section(
                "diff",
                SectionRole.walkthrough,
                "Which line changed?",
                "Illustrative diff. No repository was inspected.",
                "diff",
                {
                    "title": "One changed line",
                    "intro": "The left column is the submitted state. The right column is the corrected state. Line numbers and the check name are shared.",
                    "before_heading": "Submitted",
                    "after_heading": "Corrected",
                    "before_lines": [str(row) for row in rows],
                    "after_lines": [str(row) if index != int(study.fixture.get("changed_index", 2)) else str(study.fixture.get("corrected", "assert total == 12")) for index, row in enumerate(rows)],
                    "changed_index": int(study.fixture.get("changed_index", 2)),
                    "check_name": str(study.fixture.get("check_name", "test_refund_total")),
                    "disclosure": brief.story.disclosure or "Illustrative diff.",
                },
                visual="Two aligned code columns with one changed assertion highlighted and a named failing check.",
                acceptance=["Both states remain readable at once.", "The changed line is identifiable without colour."],
            )
        )
        body.append(
            _section(
                "check",
                SectionRole.feature,
                "Why does the check fail?",
                "An authored explanation, not a live test run.",
                "check",
                {
                    "title": "The assertion is one step too early",
                    "expected": "assert total == 12",
                    "observed": "assert total == 10",
                    "why": "The refund of 4 is applied after the total is computed, so the assertion sees 10 while the returned value is 12.",
                    "fix": "Move the assertion after the refund, or compare against the post-refund total. Keep the check name.",
                    "note": "This explanation is authored for the fixture. No repository was run.",
                },
            )
        )
        body.append(
            _section(
                "example",
                SectionRole.proof,
                "What would a corrected review look like?",
                "Illustrative worked scenario.",
                "proof",
                {
                    "title": "Worked scenario",
                    "claim": "The reviewer sees the changed line, the failing check and the correction in one place.",
                    "method": "Authored fixture with four rows and one assertion.",
                    "result": "The corrected assertion matches the returned total.",
                    "limitation": "No real project, test runner or coverage number is represented.",
                    "rows": [
                        {"label": "Changed line", "value": "3"},
                        {"label": "Failing check", "value": "test_refund_total"},
                        {"label": "Observed", "value": "10"},
                        {"label": "Corrected", "value": "12"},
                    ],
                },
            )
        )
        body.append(
            _section(
                "notes",
                SectionRole.cta,
                "What next?",
                "The example stays scoped.",
                "cta",
                {
                    "title": "Keep the review narrow",
                    "text": "A useful review names the line, the check and the correction. It does not invent a score or a benchmark.",
                    "action": {"label": "Walk through the diff again", "href": "#diff"},
                    "secondary": {"label": "Read the check", "href": "#check"},
                    "links": [],
                },
            )
        )
    elif kind == "studio":
        projects = study.fixture.get("projects") if isinstance(study.fixture.get("projects"), list) else []
        body.append(
            _section(
                "work",
                SectionRole.gallery,
                "Is the work any good, and what is each project?",
                "Original abstract posters, not client work.",
                "gallery",
                {
                    "title": "Selected studies",
                    "intro": "Three original poster studies. Captions stay visible; nothing is hidden behind hover.",
                    "projects": [
                        {"index": index + 1, "poster": index, "title": str(item.get("title", "")), "caption": str(item.get("caption", ""))}
                        for index, item in enumerate(projects)
                        if isinstance(item, dict)
                    ],
                    "note": "These are original studies, not commissioned client work. No client logo or testimonial is invented.",
                },
                visual="Three captioned abstract posters with visible index numbers.",
            )
        )
        body.append(
            _section(
                "process",
                SectionRole.use_case,
                "How is the work made?",
                "An authored process, not a guarantee.",
                "process",
                {
                    "title": "A short, visible process",
                    "intro": "Each step leaves something a client can read.",
                    "steps": [
                        {"number": "01", "title": "Listen", "text": "Name the audience, the doubt and the one action."},
                        {"number": "02", "title": "Draw", "text": "Make two directions with the same copy and different devices."},
                        {"number": "03", "title": "Test", "text": "Inspect 390 and 1440 px, keyboard, reduced motion and no JS."},
                        {"number": "04", "title": "Hand off", "text": "Deliver the design, motion and page instructions with evidence."},
                    ],
                    "note": "Illustrative studio process for this fixture.",
                },
            )
        )
        body.append(
            _section(
                "about",
                SectionRole.proof,
                "Who made this index?",
                "Original work with a clear scope.",
                "proof",
                {
                    "title": "About the index",
                    "claim": "A small studio index that remains useful without images or hover.",
                    "method": "Original SVG poster geometry and authored captions.",
                    "result": "Every project has a number, title and caption.",
                    "limitation": "No client, award, press mention or performance claim is represented.",
                    "rows": [
                        {"label": "Projects", "value": str(len(projects))},
                        {"label": "Medium", "value": "Original SVG"},
                        {"label": "Caption", "value": "Always visible"},
                    ],
                },
            )
        )
        body.append(
            _section(
                "contact",
                SectionRole.cta,
                "How do I start a project?",
                "Declared project route, not a live form.",
                "cta",
                {
                    "title": "Start with one sentence",
                    "text": "Tell us the audience and the doubt. The contact route is project-relative and resolves in the deployed app; this portable page sends nothing.",
                    "action": {"label": "Open the contact route", "href": "/contact"},
                    "secondary": {"label": "Revisit the work", "href": "#work"},
                    "links": [{"label": "Route: /contact", "href": "/contact"}],
                },
            )
        )
    elif kind == "workshop":
        steps = study.fixture.get("process") if isinstance(study.fixture.get("process"), list) else []
        body.append(
            _section(
                "process",
                SectionRole.walkthrough,
                "What happens after I ask for a shelf?",
                "Illustrative process. No request is sent.",
                "process",
                {
                    "title": "Measured, made and fitted",
                    "intro": "A local process with a visible next step at each stage.",
                    "steps": [
                        {"number": f"0{index + 1}", "title": str(step), "text": text}
                        for index, (step, text) in enumerate(
                            zip(
                                steps or ["Measure", "Agree", "Make", "Fit"],
                                [
                                    "Bring the wall dimensions; we check the fixing points.",
                                    "A drawing sets the shelf, materials and finish.",
                                    "The piece is made in the workshop.",
                                    "The shelf is fitted locally and adjusted.",
                                ],
                                strict=False,
                            )
                        )
                    ],
                    "note": "The process is an authored example for this fixture.",
                },
            )
        )
        body.append(
            _section(
                "services",
                SectionRole.use_case,
                "What can I ask for?",
                "One offered service with an honest availability note.",
                "services",
                {
                    "title": "One service, explained",
                    "intro": "The index names the work, the material and how to start.",
                    "services": [
                        {"name": str(study.fixture.get("service", "Fitted oak shelf")), "detail": "Solid oak, wall-fixed, made to the measured opening.", "availability": "By appointment"},
                        {"name": "Repair and refit", "detail": "Adjust an existing shelf or replace a failed fixing.", "availability": "Ask first"},
                    ],
                    "contact": {"label": "Contact route", "href": "/contact", "note": "Project-relative route. This page does not send a request."},
                },
            )
        )
        body.append(
            _section(
                "materials",
                SectionRole.proof,
                "What is it made of?",
                "Materials named, not performance claimed.",
                "materials",
                {
                    "title": "Materials and limits",
                    "intro": "What the example shelf uses, and what it does not promise.",
                    "items": [
                        {"name": "Oak", "note": "Visible grain; finish chosen with the drawing."},
                        {"name": "Brass fixings", "note": "Chosen for the wall type after inspection."},
                        {"name": "Wall anchors", "note": "The wall decides the fixing; no load rating is claimed."},
                        {"name": "Hard wax finish", "note": "A sample is agreed before making."},
                    ],
                    "limitation": "No review, rating, price or live availability is invented.",
                },
            )
        )
        body.append(
            _section(
                "contact",
                SectionRole.cta,
                "How do I start?",
                "A declared route, not a live booking.",
                "cta",
                {
                    "title": "Bring a measurement",
                    "text": "A wall width and a photograph are enough to start a conversation. The route below is declared for the target app; the portable page sends nothing.",
                    "action": {"label": "Open the contact route", "href": "/contact"},
                    "secondary": {"label": "Read the process", "href": "#process"},
                    "links": [{"label": "Route: /contact", "href": "/contact"}],
                },
            )
        )
    else:
        body.append(
            _section(
                "notes",
                SectionRole.cta,
                "What next?",
                "The example is scoped.",
                "cta",
                {
                    "title": "Read the example",
                    "text": brief.summary,
                    "action": brief.primary_action.model_dump(),
                    "secondary": {"label": "Back to the top", "href": "#hero"},
                    "links": [],
                },
            )
        )

    footer = _section(
        "footer",
        SectionRole.footer,
        "Where else can I go?",
        "Navigation and credits only.",
        "footer",
        {
            "brand": study.product,
            "note": "Illustrative example authored by Cutline. Apache-2.0 original work.",
            "links": [],
            "license": "Apache-2.0",
        },
    )
    nav_links = _nav_links(body)
    nav = _section(
        "top",
        SectionRole.navigation,
        "What is this?",
        study.product,
        "nav",
        {"brand": study.product, "links": nav_links, "action": brief.primary_action.model_dump()},
        acceptance=["Brand returns to the top.", "Every link points to a section that exists.", "The mobile menu is keyboard-operable."],
    )
    footer.content["links"] = [{"label": "Top", "href": "#top"}, *nav_links]
    sections = [nav, *body, footer]

    selection = Selection(
        project_id=brief.project_id,
        revision=revision,
        candidate_id=candidate.id,
        direction_id=direction.id,
        treatment_id=candidate.treatment_id,
        palette_id=direction.id.value,
        type_id=direction.id.value,
        timing_profile="authored",
        motion_mode="static" if brief.constraints.motion == "static" else "auto",
        method="guided",
        reason=candidate.rationale,
        plan_hash="0" * 64,
    )
    unverified = [
        Claim(
            text=f"{brief.story.disclosure or 'Illustrative example'}. No real product, customer or benchmark was measured.",
            source_kind=brief.story.evidence_kind if brief.story.evidence_kind.value in {"illustrative", "unknown"} else "unknown",
        )
    ]
    plan = ResolvedPlan(
        schema_version="1.0",
        project_id=brief.project_id,
        revision=revision,
        brief_hash=brief.normalized_hash(),
        catalog_version=catalog_version,
        direction_id=direction.id,
        selection=selection,
        rationale=[
            direction.intent,
            candidate.rationale,
            "Sections follow the visitor's questions. No section is added without content.",
            "Authored timing. No external page was measured or copied.",
        ],
        references=_references_for_study(study, direction),
        tokens=flat_plan_tokens(direction, brief),
        breakpoints={"mobile": 390, "tablet": 768, "desktop": 1440},
        sections=sections,
        scenes=[scene] if scene else [],
        assets=[_asset_direction(study, direction)],
        measurement_rules=[
            *_measurement_rules(),
            MeasurementRule(rule="CONTENT.LINKS", selector="a[href]", expected="Every fragment destination exists", severity="blocker", unit="text"),
            MeasurementRule(rule="ACCESS.KEYBOARD", selector="main", expected="Logical order and visible focus", severity="major", unit="boolean"),
            MeasurementRule(rule="MOTION.FOCUS", selector="#hero", expected="One primary focal group", severity="advisory", unit="count"),
        ],
        unverified_claims=unverified,
        fallbacks=[
            direction.fallback,
            "Without JavaScript the settled hero, simulator table, all links and the primary action remain.",
            "Reduced motion leaves the labeled ending in place.",
        ],
    )
    digest = plan.content_hash()
    final = plan.model_copy(update={"selection": selection.model_copy(update={"plan_hash": digest})})
    return ResolvedPlan.model_validate(final.model_dump(mode="python"))


@dataclass(slots=True)
class FullPageBundle:
    plan: ResolvedPlan
    preview_html: str
    design_md: str
    motion_md: str
    page_md: str
    timeline: dict[str, Any]
    tokens_css: str
    design_validation: list[str]


def compose_full_page(
    brief: Brief,
    study: StudyDefinition,
    candidate: StudyCandidate,
    direction: DirectionRecord,
    *,
    catalog_version: str,
    revision: int,
    generated_on: Any = None,
    timing_factor: float = 1.0,
) -> FullPageBundle:

    from cutline.html.page import PageContext, render_full_page

    plan = compile_full_plan(
        brief,
        study,
        candidate,
        direction,
        catalog_version=catalog_version,
        revision=revision,
        timing_factor=timing_factor,
    )
    context = PageContext(
        plan=plan,
        brief=brief,
        study=study,
        candidate=candidate,
        direction=direction,
        generated_date=generated_on or date.today(),
    )
    design = compile_design_md(plan, brief, direction)
    return FullPageBundle(
        plan=plan,
        preview_html=render_full_page(context),
        design_md=design,
        motion_md=compile_motion_md(plan, brief, direction),
        page_md=compile_page_md(plan, brief),
        timeline=compile_timeline(plan, brief),
        tokens_css=tokens_css(direction, brief),
        design_validation=validate_design_md(design),
    )


def shadcn_tokens_css(direction: DirectionRecord, brief: Brief) -> str:
    """Map one Cutline direction onto the shadcn/Tailwind v4 variable contract.

    This is an export for the user's own Astro + shadcn project. It does not
    install anything, and it keeps Cutline's semantic roles traceable in
    comments. The @theme inline bridge is the same shape shadcn uses.
    """
    from cutline.domain.color import contrast_ratio

    values = resolve_tokens(direction, brief).values
    on_error = values["on_action"] if contrast_ratio(values["on_action"], values["error"]) >= 4.5 else values["surface"]
    accent_fg = values["body"]
    mapping = {
        "background": ("surface", values["surface"]),
        "foreground": ("body", values["body"]),
        "card": ("raised_surface", values["raised_surface"]),
        "card-foreground": ("body", values["body"]),
        "popover": ("raised_surface", values["raised_surface"]),
        "popover-foreground": ("body", values["body"]),
        "primary": ("action", values["action"]),
        "primary-foreground": ("on_action", values["on_action"]),
        "secondary": ("raised_surface", values["raised_surface"]),
        "secondary-foreground": ("body", values["body"]),
        "muted": ("raised_surface", values["raised_surface"]),
        "muted-foreground": ("muted", values["muted"]),
        "accent": ("raised_surface", values["raised_surface"]),
        "accent-foreground": ("body", accent_fg),
        "destructive": ("error", values["error"]),
        "destructive-foreground": ("on_action or surface", on_error),
        "border": ("border", values["border"]),
        "input": ("border", values["border"]),
        "ring": ("focus", values["focus"]),
        "chart-1": ("action", values["action"]),
        "chart-2": ("explanatory_accent", values["explanatory_accent"]),
        "chart-3": ("success", values["success"]),
        "chart-4": ("link", values["link"]),
        "chart-5": ("error", values["error"]),
    }
    root_lines = [
        "/* Generated by Cutline from the resolved plan. Do not hand-edit. */",
        f"/* Direction: {direction.id.value} · brief: {brief.project_id} · shadcn/Tailwind v4 contract. */",
        ":root {",
    ]
    for name, (role, value) in mapping.items():
        root_lines.append(f"  --{name}: {value}; /* {role} */")
    root_lines.extend(
        [
            f"  --radius: {direction.radius.surface};",
            f"  --font-sans: {direction.typography.body.font_family};",
            f"  --font-serif: {direction.typography.display.font_family};",
            f"  --font-mono: {direction.typography.mono.font_family if direction.typography.mono else 'ui-monospace, Menlo, monospace'};",
            "}",
            "",
            "@theme inline {",
        ]
    )
    for name in mapping:
        root_lines.append(f"  --color-{name}: var(--{name});")
    root_lines.extend(
        [
            "  --font-sans: var(--font-sans);",
            "  --font-serif: var(--font-serif);",
            "  --font-mono: var(--font-mono);",
            "  --radius-sm: calc(var(--radius) - 4px);",
            "  --radius-md: calc(var(--radius) - 2px);",
            "  --radius-lg: var(--radius);",
            "  --radius-xl: calc(var(--radius) + 4px);",
            "}",
            "",
            "/* Astro + shadcn: import this file after Tailwind. Components keep their",
            "   structure; only the theme roles change. The mapping is documented in",
            "   docs/shadcn-astro.md. */",
        ]
    )
    return "\n".join(root_lines) + "\n"
