"""Static, single-frame study HTML used for MCP image previews and tests."""

from __future__ import annotations

import html

from cutline.data import study_brief
from cutline.domain.color import resolve_tokens
from cutline.domain.models import Brief, DirectionRecord, StudyCandidate, StudyDefinition
from cutline.html.visuals import RenderedVisual


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def study_frame_html(
    *,
    brief: Brief | None,
    study: StudyDefinition,
    candidate: StudyCandidate,
    direction: DirectionRecord,
    visual: RenderedVisual,
    time_ms: int,
    width: int = 1440,
) -> str:
    resolved_brief = brief or study_brief(study)
    tokens = resolve_tokens(direction, resolved_brief)
    title_id = "frame-title"
    return f"""<!doctype html>
<html lang="{_esc(resolved_brief.constraints.language)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(study.product)} frame at {time_ms} ms</title>
<style>
html, body {{ margin: 0; background: #e9e8e2; }}
body {{ padding: 16px; font-family: var(--ct-font); }}
.study {{
  width: 100%; max-width: 760px; margin: 0 auto; container-type: inline-size;
  background: var(--ct-surface); color: var(--ct-body); padding: 28px;
  border-radius: var(--ct-radius); font-family: var(--ct-font);
  box-sizing: border-box;
}}
.top {{ display: flex; justify-content: space-between; gap: 14px; align-items: center;
  font: 11px/1.4 var(--ct-font-label); letter-spacing: .1em; text-transform: uppercase; color: var(--ct-muted); }}
.brand {{ display: flex; gap: 8px; align-items: center; font-weight: 700; color: var(--ct-body); }}
.mark {{ width: 16px; height: 12px; border: 1.5px solid currentColor; display: inline-block; }}
.dir-signal .mark {{ border: 0; background: repeating-linear-gradient(90deg, currentColor 0 4px, transparent 4px 6px); transform: skew(-18deg); }}
.dir-plate .mark {{ border-radius: 50%; width: 13px; height: 13px; }}
.dir-press .mark {{ background: var(--ct-action); border-color: var(--ct-action); }}
.dir-atelier .mark {{ border: 0; border-radius: 50%; width: 10px; height: 10px; background: var(--ct-action); }}
.dir-workbench .mark {{ border: 0; border-left: 3px solid currentColor; border-right: 3px solid currentColor; width: 12px; height: 14px; }}
.dir-story .mark {{ border: 0; border-radius: 50% 50% 50% 0; width: 11px; height: 11px; background: var(--ct-action); transform: rotate(-45deg); }}
.grid {{ display: grid; grid-template-columns: 45% 55%; gap: 22px; align-items: center; padding: 24px 0 8px; }}
.dir-plate .grid {{ grid-template-columns: 53% 47%; }}
.dir-plate .copy {{ grid-column: 2; }}
.dir-plate .art {{ grid-column: 1; grid-row: 1; }}
.dir-atelier .grid, .dir-story .grid {{ grid-template-columns: 55% 45%; }}
.dir-atelier .copy, .dir-story .copy {{ grid-column: 2; }}
.dir-atelier .art, .dir-story .art {{ grid-column: 1; grid-row: 1; }}
.dir-workbench .grid {{ grid-template-columns: 42% 58%; }}
.dir-press .grid {{ grid-template-columns: 50% 50%; }}
.kicker {{ margin: 0 0 10px; font: 10px/1.4 var(--ct-font-label); letter-spacing: .08em; text-transform: uppercase; color: var(--ct-muted); }}
h1 {{ margin: 0; font-family: var(--ct-font-display); font-weight: 400; line-height: 1.02;
  font-size: clamp(1.8rem, 5.2cqw, 3.2rem); letter-spacing: -0.045em; text-wrap: balance; overflow-wrap: anywhere; }}
.dir-signal h1 {{ font-weight: 700; }}
.dir-press h1 {{ text-transform: uppercase; font-weight: 800; font-size: clamp(1.9rem, 5.6cqw, 3.4rem); }}
.summary {{ color: var(--ct-muted); font-size: 13px; line-height: 1.5; margin: 12px 0; max-width: 38ch; }}
.states {{ display: flex; gap: 7px; flex-wrap: wrap; align-items: center; color: var(--ct-muted);
  font: 10px/1.4 var(--ct-font-label); letter-spacing: .05em; text-transform: uppercase; }}
.states i {{ width: 20px; height: 1px; background: currentColor; }}
.states b {{ color: var(--ct-body); }}
.action {{ display: inline-flex; min-height: 40px; align-items: center; margin-top: 12px; padding: 9px 13px;
  border-radius: var(--ct-radius); background: var(--ct-action); color: var(--ct-on-action);
  text-decoration: none; font-size: 12.5px; font-weight: 700; }}
.dir-plate .action, .dir-atelier .action {{ background: transparent; color: var(--ct-link); padding-left: 0; padding-right: 0; border-bottom: 1px solid currentColor; border-radius: 0; }}
.dir-press .action {{ border-radius: 0; text-transform: uppercase; }}
.dir-story .action {{ border-radius: 999px; }}
.art svg {{ display: block; width: 100%; height: auto; overflow: visible; }}
.foot {{ display: flex; justify-content: space-between; gap: 14px; border-top: 1px solid var(--ct-border);
  margin-top: 22px; padding-top: 12px; color: var(--ct-muted); font-size: 10.5px; line-height: 1.4; }}
.tag {{ border: 1px solid currentColor; padding: 1px 4px; font: 9px/1.3 var(--ct-font-label); text-transform: uppercase; letter-spacing: .06em; color: var(--ct-body); margin-right: 5px; }}
.time {{ font-family: var(--ct-font-label); white-space: nowrap; }}
@media (max-width: 620px) {{
  .grid, .dir-plate .grid, .dir-atelier .grid, .dir-story .grid, .dir-workbench .grid, .dir-press .grid {{ grid-template-columns: 1fr; }}
  .dir-plate .copy, .dir-plate .art, .dir-atelier .copy, .dir-atelier .art, .dir-story .copy, .dir-story .art {{ grid-column: 1; grid-row: auto; }}
  .study {{ padding: 20px; }}
}}
</style>
</head>
<body>
<article class="study dir-{_esc(direction.id.value)}" style="{tokens.as_css_vars()}">
  <header class="top"><span class="brand"><i class="mark" aria-hidden="true"></i>{_esc(study.product)}</span><span>{_esc(candidate.label)}</span></header>
  <div class="grid">
    <div class="copy">
      <p class="kicker">Authored study · {time_ms} ms</p>
      <h1>{_esc(study.headline)}</h1>
      <p class="summary">{_esc(study.summary)}</p>
      <p class="states"><span>{_esc(study.before)}</span><i aria-hidden="true"></i><b>{_esc(study.after)}</b></p>
      <a class="action" href="{_esc(study.primary_action.href)}">{_esc(study.primary_action.label)}</a>
    </div>
    <div class="art">
      <svg viewBox="0 0 560 340" role="img" aria-labelledby="{title_id}">
        <title id="{title_id}">{_esc(visual.alt)}</title>
        {visual.svg}
      </svg>
    </div>
  </div>
  <footer class="foot"><span><span class="tag">{_esc(study.evidence_kind.value)}</span>{_esc(study.disclosure or study.summary)}</span><span class="time">{time_ms} / {visual.scene.duration_ms if visual.scene else 0} ms</span></footer>
</article>
</body>
</html>"""
