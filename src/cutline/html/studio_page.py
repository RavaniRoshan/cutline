"""The portable studio page: server-rendered, self-contained and offline."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cutline.data import package_assets_dir
from cutline.domain.color import ResolvedTokens, resolve_tokens
from cutline.domain.models import Brief, DirectionRecord, Scene, StudyCandidate, StudyDefinition
from cutline.html.visuals import RenderedVisual, render_visual


@dataclass(frozen=True, slots=True)
class StudyPaneData:
    study: StudyDefinition
    candidate: StudyCandidate
    direction: DirectionRecord
    visual: RenderedVisual
    tokens: ResolvedTokens
    plan_hash: str
    brief_markdown: str
    evidence: list[dict[str, str]]
    differences: list[str]


@dataclass(frozen=True, slots=True)
class StudioPage:
    html: str
    data: dict[str, Any]


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _json_for_html(payload: dict[str, Any]) -> str:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=False)
    return text.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _scene_beats(scene: Scene | None, treatment: str) -> list[dict[str, Any]]:
    if scene is None:
        return [{"ms": 0, "label": "Static treatment. No timeline.", "settled": True}]
    authored = {
        "boundary-trace": [
            (0, "Text, action and the route guide are present."),
            (180, "Routes begin drawing in parallel."),
            (720, "Routes approach the boundary."),
            (1080, "All endpoints meet the fixed boundary."),
            (1260, "The stop emphasis is complete."),
            (2000, "The result holds. No automatic replay."),
        ],
        "instrument-scale": [
            (0, "The scale, headline and action are present."),
            (280, "The pointer begins its slow turn."),
            (1430, "The pointer reaches the limit; the annotation draws."),
            (1780, "The annotated result holds."),
            (2000, "The result is settled."),
        ],
        "aligned-diff": [
            (0, "Both states are readable."),
            (200, "The changed line is highlighted."),
            (650, "The affected check is named."),
            (1200, "Both states remain visible."),
        ],
        "step-flow": [
            (0, "Every stage is labeled."),
            (180, "One operation moves through the stages."),
            (1300, "The halt is visible."),
            (1800, "Later stages remain blocked."),
        ],
        "chapter-rail": [
            (0, "Every chapter is visible."),
            (260, "The marker advances along the numbered rail."),
            (1800, "The current chapter is marked."),
            (2200, "The rail holds."),
        ],
    }
    if treatment in authored:
        rows = authored[treatment]
        return [
            {"ms": ms, "label": label, "settled": ms == scene.duration_ms}
            for ms, label in rows
            if ms <= scene.duration_ms
        ]
    times = sorted(set([0, *scene.sample_ms, scene.duration_ms]))
    beats = []
    for ms in times:
        if ms == 0:
            label = "Settled guide and text are present."
        elif ms == scene.duration_ms:
            label = "The result holds."
        else:
            label = f"Scene state at {ms} ms."
        beats.append({"ms": ms, "label": label, "settled": ms == scene.duration_ms})
    return beats


def _pane_markup(pane: StudyPaneData, index: int, selected: bool) -> str:
    study = pane.study
    candidate = pane.candidate
    direction = pane.direction
    visual = pane.visual
    title_id = f"art-title-{_esc(candidate.id)}"
    figure = f"{chr(65 + index)} / 0{index + 1} · {visual.treatment}"
    evidence_label = study.evidence_kind.value
    selected_attr = ' data-selected="true"' if selected else ' data-selected="false"'
    pressed = "true" if selected else "false"
    return f"""
<article class="study dir-{_esc(direction.id.value)}" id="panel-{_esc(candidate.id)}" role="tabpanel" aria-labelledby="tab-{_esc(candidate.id)}" data-pane="{_esc(candidate.id)}" data-direction="{_esc(direction.id.value)}" data-candidate="{_esc(candidate.id)}"{selected_attr} style="{_esc(pane.tokens.as_css_vars())}">
  <header class="study-top">
    <span class="study-brand"><i class="brand-mark" aria-hidden="true"></i><span data-copy="product">{_esc(study.product)}</span></span>
    <span class="study-figure">{_esc(figure)}</span>
  </header>
  <div class="study-grid">
    <div class="study-copy">
      <p class="study-kicker">{_esc(candidate.label)}</p>
      <h2 class="study-headline" id="headline-{_esc(candidate.id)}"><span data-copy="headline">{_esc(study.headline)}</span></h2>
      <p class="study-summary">{_esc(study.summary)}</p>
      <p class="study-motion-line" aria-label="Story states"><span data-copy="before">{_esc(study.before)}</span><i aria-hidden="true"></i><b data-copy="after">{_esc(study.after)}</b></p>
      <a class="study-action" href="{_esc(study.primary_action.href)}" data-study-action><span data-copy="action_label">{_esc(study.primary_action.label)}</span></a>
    </div>
    <div class="study-art">
      <svg viewBox="0 0 560 340" role="img" aria-labelledby="{title_id}">
        <title id="{title_id}">{_esc(visual.alt)}</title>
        {visual.svg}
      </svg>
      <p class="art-caption">{_esc(study.captions[0] if study.captions else visual.caption)}</p>
    </div>
  </div>
  <footer class="study-foot">
    <span class="study-disclosure"><span class="evidence-tag">{_esc(evidence_label)}</span>{_esc(study.disclosure or study.summary)}</span>
    <button type="button" class="study-select" data-select="{_esc(candidate.id)}" aria-pressed="{pressed}">Use this direction</button>
  </footer>
</article>"""


def _facts(brief: Brief) -> str:
    facts = [
        f"Purpose · {brief.story.purpose.value}",
        *[f"Audience · {audience}" for audience in brief.audience[:2]],
        *[f"Feeling · {feeling}" for feeling in brief.desired_feeling[:2]],
        f"Evidence · {brief.story.evidence_kind.value}",
        f"Stack · {brief.constraints.existing_stack}",
    ]
    if brief.constraints.remote_research:
        facts.append("Research · remote enabled")
    else:
        facts.append("Research · offline")
    return "".join(f'<span class="fact">{_esc(fact)}</span>' for fact in facts)


def build_studio_page(
    brief: Brief,
    panes: list[StudyPaneData],
    *,
    selected_candidate: str | None = None,
    catalog_version: str = "unknown",
    revision: int | None = None,
    source_note: str = "Two original studies authored by Cutline. No external page was inspected.",
) -> StudioPage:
    if len(panes) != 2:
        raise ValueError("a studio comparison requires exactly two studies")
    runtime_path = package_assets_dir() / "cutline-runtime.js"
    if not runtime_path.exists():
        runtime_path = Path(__file__).resolve().parents[3] / "studio" / "dist" / "cutline-runtime.js"
    try:
        runtime = runtime_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        runtime = ""
    css_path = package_assets_dir() / "studio.css"
    css = css_path.read_text(encoding="utf-8")
    if selected_candidate not in {pane.candidate.id for pane in panes}:
        selected_candidate = panes[0].candidate.id

    candidate_payload = []
    for pane in panes:
        candidate_payload.append(
            {
                "candidate_id": pane.candidate.id,
                "direction_id": pane.direction.id.value,
                "direction_name": pane.direction.name,
                "treatment_id": pane.candidate.treatment_id,
                "treatment_name": pane.visual.treatment,
                "plan_hash": pane.plan_hash,
                "label": pane.candidate.label,
                "rationale": pane.candidate.rationale,
                "reject_when": pane.candidate.reject_when,
                "scene": pane.visual.scene.model_dump(mode="json", by_alias=True) if pane.visual.scene else None,
                "brief_markdown": pane.brief_markdown,
                "evidence": pane.evidence,
                "differences": pane.differences,
            }
        )
    payload = {
        "schema_version": "1.0",
        "project": {
            "id": brief.project_id,
            "revision": revision or brief.revision,
            "product": brief.product,
            "headline": brief.headline,
            "summary": brief.summary,
            "before": brief.story.before,
            "after": brief.story.after,
            "action_label": brief.primary_action.label,
            "action_href": brief.primary_action.href,
            "evidence_kind": brief.story.evidence_kind.value,
            "disclosure": brief.story.disclosure or "",
            "catalog_version": catalog_version,
            "brief": brief.model_dump(mode="json"),
        },
        "candidates": candidate_payload,
        "selection": {"candidate_id": selected_candidate, "motion_mode": "auto"},
    }

    pane_markup = "".join(
        _pane_markup(pane, index, pane.candidate.id == selected_candidate)
        for index, pane in enumerate(panes)
    )
    tabs = "".join(
        f'<button type="button" role="tab" id="tab-{_esc(pane.candidate.id)}" aria-controls="panel-{_esc(pane.candidate.id)}" aria-selected="{str(pane.candidate.id == selected_candidate).lower()}" data-tab="{_esc(pane.candidate.id)}">'
        f"{chr(65 + index)} · {_esc(pane.direction.name)}</button>"
        for index, pane in enumerate(panes)
    )
    beat_lanes = "".join(
        _beat_lane(pane, chr(65 + index), "primary" if index == 0 else "secondary")
        for index, pane in enumerate(panes)
    )
    decision_cards = "".join(
        f"""
        <div class="decision-card" data-decision="{_esc(pane.candidate.id)}" data-selected="{str(pane.candidate.id == selected_candidate).lower()}">
          <div>
            <h3>{chr(65 + index)} · {_esc(pane.direction.name)}</h3>
            <p class="meta">{_esc(pane.visual.treatment)} · {_esc(pane.candidate.rationale)}</p>
            <p class="meta">Reject when: {_esc(pane.candidate.reject_when)}</p>
          </div>
          <button type="button" class="button" data-select="{_esc(pane.candidate.id)}" aria-pressed="{str(pane.candidate.id == selected_candidate).lower()}">Use {chr(65 + index)}</button>
        </div>"""
        for index, pane in enumerate(panes)
    )
    evidence_items = "".join(
        f"""
        <li>
          <h3>{chr(65 + index)} · {_esc(pane.direction.name)} / {_esc(pane.visual.treatment)}</h3>
          <p>{_esc(pane.visual.note)}</p>
          {''.join(f'<p><strong>{_esc(item.get("title", "Evidence"))}</strong> · {_esc(item.get("detail", ""))}</p>' for item in pane.evidence)}
          <p><strong>Rejected pattern</strong> · {_esc(pane.study.rejected_pattern)}</p>
        </li>"""
        for index, pane in enumerate(panes)
    )
    diff_items = "".join(
        f"<li><strong>{chr(65 + index)}</strong> · {_esc('; '.join(pane.differences))}</li>"
        for index, pane in enumerate(panes)
    )
    lead = panes[0]
    second = panes[1]
    headline = f"Two directions for {brief.product}"
    intro = (
        f"The same product facts, copy and primary action, composed twice. "
        f"<strong>{_esc(lead.direction.name)}</strong> and <strong>{_esc(second.direction.name)}</strong> "
        f"differ in composition, visual device and motion sequence."
    )
    revision_text = revision or brief.revision
    generated_note = f"revision {revision_text} · catalog {catalog_version}"
    anchor_section = ""
    if brief.primary_action.href.startswith("#"):
        anchor_id = brief.primary_action.href[1:]
        anchor_section = f"""
  <section class="panel" id="{_esc(anchor_id)}" style="margin-top:20px" aria-labelledby="anchor-title">
    <h2 id="anchor-title">The example this action opens</h2>
    <p class="panel-sub">A worked example for <strong>{_esc(brief.product)}</strong>. The full page adds the interactive example; this portable comparison keeps the destination real.</p>
    <p style="max-width:64ch;margin:0;font-size:14px">{_esc(brief.summary)}</p>
    <p style="max-width:64ch;margin:8px 0 0;color:var(--shell-muted);font-size:13px"><strong>{_esc(brief.story.before)}</strong> → <strong>{_esc(brief.story.after)}</strong>. {_esc(brief.story.disclosure or "")}</p>
  </section>"""
    title = f"Cutline — {brief.product} direction studies"
    html_text = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="generator" content="Cutline">
<title>{_esc(title)}</title>
<style>{css}</style>
</head>
<body>
<a class="skip-link" href="#comparison">Skip to the studies</a>
<div class="shell">
  <header class="shell-header">
    <span class="wordmark"><i aria-hidden="true"></i>Cutline</span>
    <span class="header-project"><span class="project-name">{_esc(brief.product)}</span><span class="revision">rev {revision_text}</span></span>
    <span class="header-meta"><span><span class="status-dot" aria-hidden="true"></span>Local · offline</span><span class="full">schema 1.0</span></span>
  </header>
  <section class="shell-intro" aria-labelledby="page-title">
    <div>
      <h1 id="page-title">{_esc(headline)}</h1>
      <p>{intro}</p>
      <div class="fact-row">{_facts(brief)}</div>
    </div>
    <div>
      <p class="study-kicker" style="margin-bottom:4px">The brief</p>
      <p style="margin:0;max-width:50ch">{_esc(brief.summary)}</p>
      <details class="brief-editor">
        <summary>Edit the brief facts</summary>
        <form class="brief-form" onsubmit="return false">
          <div class="field"><label for="copy-product">Product</label><input id="copy-product" data-copy-field="product" value="{_esc(brief.product)}" maxlength="120" autocomplete="off"></div>
          <div class="field"><label for="copy-headline">Headline</label><input id="copy-headline" data-copy-field="headline" value="{_esc(brief.headline)}" maxlength="200" autocomplete="off"></div>
          <div class="field"><label for="copy-before">Start state</label><input id="copy-before" data-copy-field="before" value="{_esc(brief.story.before)}" maxlength="120" autocomplete="off"></div>
          <div class="field"><label for="copy-after">End state</label><input id="copy-after" data-copy-field="after" value="{_esc(brief.story.after)}" maxlength="120" autocomplete="off"></div>
          <div class="field"><label for="copy-action">Action label</label><input id="copy-action" data-copy-field="action_label" value="{_esc(brief.primary_action.label)}" maxlength="80" autocomplete="off"></div>
          <div class="field"><label>Destination</label><input value="{_esc(brief.primary_action.href)}" readonly aria-readonly="true"></div>
          <p class="form-note">Edits update both studies in this file and are exported with the selection. The authoritative plan is rebuilt by the CLI or MCP; this file never writes to a project.</p>
          <div class="form-actions"><button type="button" class="button" id="copy-reset">Reset to compiled brief</button></div>
        </form>
      </details>
    </div>
  </section>

  <div class="brief-bar">
    <div class="summary"><strong>{_esc(brief.story.before)}</strong> <span>→</span> <strong>{_esc(brief.story.after)}</strong><br><span>{_esc(brief.visitor_doubt)}</span></div>
    <div class="fact"><span>{_esc(catalog_version)}</span></div>
  </div>

  <div class="tablist" role="tablist" aria-label="Study comparison">
    {tabs}
  </div>
  <main id="comparison" class="comparison" aria-label="Two studies of the same product">
    {pane_markup}
  </main>

  <section class="transport" aria-label="Timeline controls">
    <div class="transport-main">
      <button type="button" id="cutline-play" disabled>Play</button>
      <button type="button" id="cutline-replay" disabled>Replay</button>
      <button type="button" id="cutline-still" aria-pressed="false" disabled>Still mode</button>
    </div>
    <div class="scrub-wrap">
      <input id="cutline-scrub" type="range" min="0" max="2000" step="1" value="0" aria-label="Study time in milliseconds" disabled>
      <output id="cutline-time" class="time-output" for="cutline-scrub">0.00 s</output>
    </div>
    <div class="transport-options">
      <label class="check"><input type="checkbox" id="cutline-link" checked> Link progress</label><span class="mini-label" id="cutline-link-label">Both studies</span>
    </div>
  </section>
  <details class="beats">
    <summary>Timeline landmarks and authored reasons</summary>
    <div class="beat-grid">{beat_lanes}</div>
  </details>

  <div class="lower">
    <section class="panel" aria-labelledby="decision-title">
      <h2 id="decision-title">Choose a direction</h2>
      <p class="panel-sub">Pick the composition that answers the visitor's doubt. Export the selection as portable JSON; the CLI or MCP validates it against this revision before compiling a page.</p>
      <div class="decision-list">{decision_cards}</div>
      <div class="decision-actions">
        <button type="button" class="button primary" id="cutline-copy">Copy selection</button>
        <button type="button" class="button" id="cutline-download">Download selection</button>
        <label class="import-label" for="selection-import">Import selection
          <input class="file-input" id="selection-import" type="file" accept="application/json,.json">
        </label>
        <button type="button" class="button" id="cutline-copy-brief">Copy agent brief</button>
        <button type="button" class="button" id="cutline-download-brief">Download brief JSON</button>
      </div>
      <p class="selection-state" id="cutline-status" role="status">Selection is loaded from this revision. Nothing has been written.</p>
      <details>
        <summary class="study-kicker" style="cursor:pointer;min-height:44px;display:flex;align-items:center">Selection JSON</summary>
        <label class="study-kicker" for="selection-json">Portable selection payload</label>
        <textarea class="selection-output" id="selection-json" readonly aria-readonly="true"></textarea>
      </details>
    </section>
    <section class="panel" aria-labelledby="evidence-title">
      <h2 id="evidence-title">Evidence and decisions</h2>
      <p class="panel-sub">What each study reuses, what it rejects, and what remains unknown. Source links are recorded, never executed.</p>
      <ul class="evidence-list">{evidence_items}</ul>
      <h3 class="study-kicker" style="margin-top:16px">What actually differs</h3>
      <ul class="evidence-list">{diff_items}</ul>
      <p class="unknown-note">{_esc(source_note)} Browser timing was not measured. The authored timings in MOTION.md are proposals, not observations of a reference site.</p>
    </section>
  </div>
  {anchor_section}
  <div id="cutline-live" class="study-art-title" role="status" aria-live="polite"></div>
  <noscript><p class="noscript-note">JavaScript is off. Both studies are rendered at their settled state, with readable copy, primary actions and captions. Playback, copy editing and selection export need JavaScript; the CLI can compile the full page without it.</p></noscript>
  <footer class="shell-footer">
    <span>Cutline · {_esc(brief.constraints.existing_stack)} · {_esc(generated_note)}</span>
    <span>Original studies. Apache-2.0. No network requests, accounts or paid services.</span>
    <span class="print-hide">Generated { _esc(__import__("datetime").date.today().isoformat()) }</span>
  </footer>
</div>
<script type="application/json" id="cutline-data">{_json_for_html(payload)}</script>
<script>{runtime.replace("</script>", "<\\/script>")}</script>
</body>
</html>"""
    return StudioPage(html=html_text, data=payload)


def _beat_lane(pane: StudyPaneData, letter: str, lane: str) -> str:
    beats = _scene_beats(pane.visual.scene, pane.candidate.treatment_id)
    scene = pane.visual.scene
    reason = scene.reason if scene else "Static composition. Compared as a still."
    buttons = "".join(
        f'<li><button type="button" data-seek="{beat["ms"]}"><time>{beat["ms"]} ms</time><span>{_esc(beat["label"])}</span></button></li>'
        for beat in beats
    )
    return f"""
    <div class="beat-lane" data-lane="{lane}">
      <h3>{_esc(letter)} · {_esc(pane.direction.name)} / {_esc(pane.visual.treatment)}</h3>
      <ul class="beat-list">{buttons}</ul>
      <p class="form-note">{_esc(reason)}</p>
    </div>"""


def build_study_pane(
    study: StudyDefinition,
    candidate: StudyCandidate,
    direction: DirectionRecord,
    *,
    plan_hash: str,
    brief_markdown: str = "",
    evidence: list[dict[str, str]] | None = None,
    differences: list[str] | None = None,
) -> StudyPaneData:
    visual = render_visual(study, candidate, direction)
    tokens = resolve_tokens(direction)
    return StudyPaneData(
        study=study,
        candidate=candidate,
        direction=direction,
        visual=visual,
        tokens=tokens,
        plan_hash=plan_hash,
        brief_markdown=brief_markdown,
        evidence=evidence or [
            {
                "title": "Original Cutline study",
                "detail": f"Authored geometry and captions for {study.product}. No external page inspected.",
            }
        ],
        differences=differences
        or [
            f"{direction.name} composition",
            candidate.label,
            f"{visual.treatment} treatment",
        ],
    )
