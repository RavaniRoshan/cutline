"""Full-page HTML preview.

Every section is server-rendered. The page runtime only adds the hero timeline
and the local simulator; the settled result, all copy and every link remain
without JavaScript.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from cutline.data import package_assets_dir
from cutline.domain.compiler import tokens_css
from cutline.domain.models import (
    Brief,
    DirectionRecord,
    PageSection,
    ResolvedPlan,
    StudyCandidate,
    StudyDefinition,
)
from cutline.html.visuals import poster, render_visual


@dataclass(slots=True)
class PageContext:
    plan: ResolvedPlan
    brief: Brief
    study: StudyDefinition
    candidate: StudyCandidate
    direction: DirectionRecord
    generated_date: date
    numbers: dict[str, int] = field(default_factory=dict)


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _json_for_html(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _section_marker(section: PageSection, context: PageContext) -> str:
    number = context.numbers.get(section.id, 0)
    return f'<p class="kicker section-number">{number:02d} / {_esc(section.role.value)}</p>'


def _head(section: PageSection, title: str, lede: str, context: PageContext) -> str:
    return f"""
  <div class="section-head">
    <div>{_section_marker(section, context)}<h2 id="{_esc(section.id)}-title">{_esc(title)}</h2></div>
    <p class="lede">{_esc(lede)}</p>
  </div>"""


def _nav(section: PageSection, context: PageContext) -> str:
    content = section.content
    links = content.get("links", [])
    action = content.get("action") or {}
    link_markup = "".join(f'<li><a href="{_esc(link["href"])}">{_esc(link["label"])}</a></li>' for link in links)
    action_markup = (
        f'<a class="nav-action" href="{_esc(action["href"])}">{_esc(action["label"])}</a>' if action else ""
    )
    return f"""
<header class="site-nav" id="top">
  <div class="page-shell nav-inner">
    <a class="nav-brand" href="#top"><i class="nav-mark" aria-hidden="true"></i>{_esc(content["brand"])}</a>
    <nav aria-label="Primary"><ul class="nav-links">{link_markup}</ul></nav>
    {action_markup}
    <details class="nav-menu">
      <summary>Menu</summary>
      <nav aria-label="Mobile"><ul>{link_markup}{f'<li>{action_markup}</li>' if action_markup else ''}</ul></nav>
    </details>
  </div>
</header>"""


def _hero(section: PageSection, context: PageContext) -> str:
    content = section.content
    visual = render_visual(context.study, context.candidate, context.direction)
    action = content.get("action") or {}
    scene = context.plan.scenes[0] if context.plan.scenes else None
    figure = f"""
    <figure class="hero-figure">
      <div class="hero-art" id="hero-stage">
        <svg viewBox="0 0 560 340" role="img" aria-labelledby="hero-art-title">
          <title id="hero-art-title">{_esc(content.get("alt", visual.alt))}</title>
          {visual.svg}
        </svg>
      </div>
      <figcaption class="hero-caption"><span>{_esc(content.get("captions", [visual.alt])[0])}</span><span>{_esc(context.brief.story.evidence_kind.value)} · {"authored timing" if scene else "static composition"}</span></figcaption>
      <div class="hero-controls">{'<button class="replay js-only" type="button" id="hero-replay" hidden disabled>Replay the example</button>' if scene else ''}</div>
    </figure>"""
    return f"""
<section class="page-section hero-section" id="hero" aria-labelledby="hero-title">
  <div class="page-shell">
    <div class="hero-grid">
      <div class="hero-copy">
        <p class="kicker">{_esc(content.get("kicker", context.brief.visitor_doubt))}</p>
        <h1 class="hero-title" id="hero-title">{_esc(content.get("headline", context.brief.headline))}</h1>
        <p class="hero-summary">{_esc(content.get("summary", context.brief.summary))}</p>
        <p class="state-line"><span>{_esc(content.get("before", context.brief.story.before))}</span><i aria-hidden="true"></i><b>{_esc(content.get("after", context.brief.story.after))}</b></p>
        <div class="hero-actions">
          <a class="primary-action" href="{_esc(action.get("href", context.brief.primary_action.href))}">{_esc(action.get("label", context.brief.primary_action.label))}</a>
          <a class="secondary-action" href="#footer">Credits and scope</a>
        </div>
        <p class="disclosure"><span class="tag">{_esc(context.brief.story.evidence_kind.value)}</span>{_esc(context.brief.story.disclosure or "Authored example.")}</p>
      </div>
      {figure}
    </div>
  </div>
</section>"""


def _simulator(section: PageSection, context: PageContext) -> str:
    content = section.content
    default = content["default"]
    rows = "".join(
        f'<li class="request-row {_esc(row["decision"])}"><span class="request-number">Request {row["request"]}</span><span class="request-cost">cost {row["cost"]}</span><code>{_esc(row["expression"])}</code><strong>{_esc(row["decision"])}</strong></li>'
        for row in default["rows"]
    )
    table_rows = "".join(
        f'<tr><td>{row["request"]}</td><td>{row["cost"]}</td><td>{_esc(row["decision"])}</td><td>{row["spent_after"]}</td><td>{row["remaining"]}</td></tr>'
        for row in default["rows"]
    )
    costs = content["costs"]
    message = (
        f'At a {default["limit"]}-unit limit: {default["admitted"]} admitted, {default["blocked"]} blocked. '
        f'Spent {default["spent"]}, remaining {default["remaining"]}.'
    )
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], section.question, context)}
    <div class="sim-grid">
      <div class="sim-controls">
        <form id="budget-form" novalidate>
          <div class="field">
            <label for="budget-limit">Spending limit ({_esc(content["unit"])}, 1–99)</label>
            <input class="budget-input" id="budget-limit" name="limit" type="text" inputmode="numeric" autocomplete="off" value="{default["limit"]}" aria-describedby="budget-help budget-error" data-budget-input data-requires-js disabled>
          </div>
          <p class="field-error" id="budget-error" aria-live="polite"></p>
          <p class="rule-note" id="budget-help">Rule: <code data-budget-rule>{_esc(content["rule"])}</code>. Costs are {', '.join(str(cost) for cost in costs)} units.</p>
          <div class="quick-row">
            <button type="button" data-limit="10" data-requires-js disabled>Limit 10</button>
            <button type="button" data-limit="12" data-requires-js disabled>Set limit to 12</button>
            <button type="button" id="budget-reset" data-requires-js disabled>Reset</button>
          </div>
          <button class="primary" type="submit" data-requires-js disabled>{_esc(content.get("apply_label", "Apply limit"))}</button>
        </form>
        <p class="rule-note">{_esc(content["intro"])}</p>
        <noscript><p class="no-js-note">The default example is shown below. Changing the limit needs JavaScript; the CLI can compile the same page without it.</p></noscript>
      </div>
      <div class="sim-visual">
        <div class="budget-bar" aria-hidden="true"><span class="spent" data-bar-spent style="width:{(default["spent"] / default["limit"]) * 100:.1f}%"></span><span class="free" data-bar-free style="width:{(default["remaining"] / default["limit"]) * 100:.1f}%"></span></div>
        <div class="budget-legend"><span>Spent <strong data-budget-spent>{default["spent"]}</strong></span><span>Remaining <strong data-budget-remaining>{default["remaining"]}</strong></span><span>Limit <strong data-budget-limit-label>{default["limit"]}</strong></span><span>Admitted <strong data-budget-admitted>{default["admitted"]}</strong> · Blocked <strong data-budget-blocked>{default["blocked"]}</strong></span></div>
        <ul class="request-list" data-budget-rows>{rows}</ul>
        <p class="budget-result" id="budget-result" role="status" aria-live="polite">{_esc(message)}</p>
        <div class="table-scroll">
          <table class="budget-table" data-budget-table>
            <caption>Every request, as a readable table</caption>
            <thead><tr><th scope="col">Request</th><th scope="col">Cost</th><th scope="col">Decision</th><th scope="col">Spent after</th><th scope="col">Remaining</th></tr></thead>
            <tbody>{table_rows}</tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</section>"""


def _rule(section: PageSection, context: PageContext) -> str:
    content = section.content
    examples = "".join(
        f'<div class="rule-card {_esc(example["verdict"])}"><code>{_esc(example["expression"])}</code><span class="verdict">{_esc(example["verdict"])}</span><p>{_esc(example["note"])}</p></div>'
        for example in content["examples"]
    )
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], content["intro"], context)}
    <div class="rule-layout">
      <div>
        <p class="formula">{_esc(content["rule"])}</p>
        <p class="rule-note">{_esc(content["note"])}</p>
      </div>
      <div class="rule-examples">{examples}</div>
    </div>
  </div>
</section>"""


def _diff(section: PageSection, context: PageContext) -> str:
    content = section.content
    changed = int(content["changed_index"])

    def panel(title: str, lines: list[str], active: bool) -> str:
        rows = "".join(
            f'<div class="code-line{" changed" if active and index == changed else ""}"><span class="ln">{index + 1}</span><span>{_esc(line)}</span></div>'
            for index, line in enumerate(lines)
        )
        return f'<div class="code-panel"><div class="code-head"><span>{_esc(title)}</span><span>{"changed line " + str(changed + 1) if active else _esc(content["check_name"])}</span></div><div class="code-body">{rows}</div></div>'

    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], content["intro"], context)}
    <div class="diff-grid">{panel(content["before_heading"], content["before_lines"], False)}{panel(content["after_heading"], content["after_lines"], True)}</div>
    <p class="rule-note"><span class="tag">Illustrative</span>{_esc(content["disclosure"])}</p>
  </div>
</section>"""


def _check(section: PageSection, context: PageContext) -> str:
    content = section.content
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], "The changed assertion, its observed value and a narrow correction.", context)}
    <div class="check-layout">
      <div>
        <p class="assertion"><strong>Expected</strong>{_esc(content["expected"])}</p>
        <p class="assertion"><strong>Observed</strong>{_esc(content["observed"])}</p>
        <p class="fix-note">{_esc(content["fix"])}</p>
      </div>
      <div>
        <p>{_esc(content["why"])}</p>
        <p class="rule-note"><span class="tag">Illustrative</span>{_esc(content["note"])}</p>
      </div>
    </div>
  </div>
</section>"""


def _proof(section: PageSection, context: PageContext) -> str:
    content = section.content
    rows = "".join(
        f'<div class="proof-row"><dt>{_esc(row["label"])}</dt><dd>{_esc(row["value"])}</dd></div>' for row in content.get("rows", [])
    )
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], content.get("lede", "A worked example with its method and limitation."), context)}
    <div class="proof-grid">
      <div>
        <h3>{_esc(content["claim"])}</h3>
        <p><strong>Method.</strong> {_esc(content["method"])}</p>
        <p><strong>Result.</strong> {_esc(content["result"])}</p>
        <p class="limitation"><span class="tag">Limit</span>{_esc(content["limitation"])}</p>
      </div>
      <dl class="proof-rows">{rows}</dl>
    </div>
  </div>
</section>"""


def _gallery(section: PageSection, context: PageContext) -> str:
    content = section.content
    cards = "".join(
        f"""
      <figure class="poster-card">
        <div class="poster-frame"><svg viewBox="0 0 400 300" role="img" aria-label="{_esc(project["title"] + ". " + project["caption"])}">{poster(int(project["poster"]), 400, 300)}</svg></div>
        <figcaption><span class="index">0{int(project["index"])}</span><h3>{_esc(project["title"])}</h3><p>{_esc(project["caption"])}</p></figcaption>
      </figure>"""
        for project in content["projects"]
    )
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], content["intro"], context)}
    <div class="gallery-grid">{cards}</div>
    <p class="gallery-note">{_esc(content["note"])}</p>
  </div>
</section>"""


def _process(section: PageSection, context: PageContext) -> str:
    content = section.content
    steps = "".join(
        f'<li class="process-item"><span class="process-number">{_esc(step["number"])}</span><div><h3>{_esc(step["title"])}</h3><p>{_esc(step["text"])}</p></div></li>'
        for step in content["steps"]
    )
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], content["intro"], context)}
    <ol class="process-list">{steps}</ol>
    <p class="rule-note">{_esc(content["note"])}</p>
  </div>
</section>"""


def _services(section: PageSection, context: PageContext) -> str:
    content = section.content
    contact = content.get("contact", {})
    rows = "".join(
        f'<li class="service-row"><h3>{_esc(row["name"])}</h3><p>{_esc(row["detail"])}</p><span class="availability">{_esc(row["availability"])}</span></li>'
        for row in content["services"]
    )
    route_note = ""
    if contact:
        href = str(contact.get("href", ""))
        route_note = (
            f'<a class="route-note" href="{_esc(href)}" data-project-route="{_esc(href)}">{_esc(contact.get("label", "Contact"))} →</a>'
            f'<span class="route-note">{_esc(contact.get("note", ""))}</span>'
        )
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], content["intro"], context)}
    <ul class="service-list">{rows}</ul>
    <p>{route_note}</p>
  </div>
</section>"""


def _materials(section: PageSection, context: PageContext) -> str:
    content = section.content
    cards = "".join(
        f'<div class="material-card"><h3>{_esc(item["name"])}</h3><p>{_esc(item["note"])}</p></div>' for item in content["items"]
    )
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    {_head(section, content["title"], content["intro"], context)}
    <div class="material-grid">{cards}</div>
    <p class="limitation">{_esc(content["limitation"])}</p>
  </div>
</section>"""


def _cta(section: PageSection, context: PageContext) -> str:
    content = section.content
    action = content.get("action") or section.action
    secondary = content.get("secondary")
    links = content.get("links", [])
    action_markup = (
        f'<a class="primary-action" href="{_esc(action.href if hasattr(action, "href") else action["href"])}"{" data-project-route" if str(action.href if hasattr(action, "href") else action["href"]).startswith("/") else ""}>{_esc(action.label if hasattr(action, "label") else action["label"])}</a>'
        if action
        else ""
    )
    secondary_markup = (
        f'<a class="secondary-action" href="{_esc(secondary["href"])}">{_esc(secondary["label"])}</a>' if secondary else ""
    )
    link_markup = "".join(f'<a href="{_esc(link["href"])}">{_esc(link["label"])}</a>' for link in links)
    return f"""
<section class="page-section" id="{_esc(section.id)}" aria-labelledby="{_esc(section.id)}-title">
  <div class="page-shell">
    <div class="cta-band">
      <div><p class="kicker">{_esc(section.question)}</p><h2 id="{_esc(section.id)}-title">{_esc(content["title"])}</h2><p>{_esc(content["text"])}</p></div>
      <div class="cta-actions">{action_markup}{secondary_markup}<div class="cta-links">{link_markup}</div></div>
    </div>
  </div>
</section>"""


def _footer(section: PageSection, context: PageContext) -> str:
    content = section.content
    links = "".join(f'<li><a href="{_esc(link["href"])}">{_esc(link["label"])}</a></li>' for link in content.get("links", []))
    return f"""
<footer class="site-footer" id="footer">
  <div class="page-shell footer-inner">
    <div><div class="footer-brand">{_esc(content.get("brand", context.study.product))}</div><p class="footer-note">{_esc(content.get("note", ""))}</p></div>
    <nav aria-label="Footer"><ul class="footer-links">{links}</ul></nav>
    <div class="footer-meta"><span>{_esc(content.get("license", "Apache-2.0"))} · original Cutline work</span><span>No analytics · no third-party requests · {context.generated_date.isoformat()}</span></div>
  </div>
</footer>"""


RENDERERS = {
    "nav": _nav,
    "hero": _hero,
    "simulator": _simulator,
    "rule": _rule,
    "diff": _diff,
    "check": _check,
    "proof": _proof,
    "gallery": _gallery,
    "process": _process,
    "services": _services,
    "materials": _materials,
    "cta": _cta,
    "footer": _footer,
}


def render_full_page(context: PageContext) -> str:
    plan = context.plan
    sections = plan.sections
    nav = next((section for section in sections if section.role.value == "navigation"), None)
    footer = next((section for section in sections if section.role.value == "footer"), None)
    body_sections = [section for section in sections if not (section is nav or section is footer)]
    context.numbers = {section.id: index for index, section in enumerate(body_sections, start=1)}
    body_html = []
    for section in body_sections:
        renderer = RENDERERS.get(section.renderer) or _cta
        body_html.append(renderer(section, context))
    nav_html = _nav(nav, context) if nav else ""
    footer_html = _footer(footer, context) if footer else ""
    page_css = (package_assets_dir() / "page.css").read_text(encoding="utf-8")
    runtime_path = package_assets_dir() / "cutline-page.js"
    if not runtime_path.exists():
        runtime_path = Path(__file__).resolve().parents[3] / "studio" / "dist" / "cutline-page.js"
    try:
        runtime = runtime_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        runtime = ""
    scene = plan.scenes[0] if plan.scenes else None
    sim_section = next((section for section in sections if section.renderer == "simulator"), None)
    page_data = {
        "hero": {"stage_id": "hero-stage", "scene": scene.model_dump(mode="json", by_alias=True) if scene else None},
        "simulator": (
            {
                "min": int(sim_section.content.get("range", {}).get("min", 1)),
                "max": int(sim_section.content.get("range", {}).get("max", 99)),
                "rule": str(sim_section.content.get("rule", "spent + requested <= limit")),
                "costs": list(sim_section.content.get("costs", [3, 4, 5])),
            }
            if sim_section
            else None
        ),
    }
    tokens = tokens_css(context.direction, context.brief)
    title = f"{context.study.product} · {context.brief.headline}"
    return f"""<!doctype html>
<html lang="{_esc(context.brief.constraints.language)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="description" content="{_esc(context.brief.summary[:180])}">
<meta name="generator" content="Cutline">
<title>{_esc(title)}</title>
<style>{tokens}</style>
<style>{page_css}</style>
</head>
<body class="page dir-{_esc(context.direction.id.value)}">
<a class="skip-link" href="#main">Skip to content</a>
{nav_html}
<main id="main">{''.join(body_html)}</main>
{footer_html}
<script type="application/json" id="cutline-page-data">{_json_for_html(page_data)}</script>
<script>{runtime.replace("</script>", "<\\/script>")}</script>
</body>
</html>"""
