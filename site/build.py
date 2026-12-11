#!/usr/bin/env python3
"""Build the static Cutline product site.

No backend, no external fonts, no invented proof. All counts come from the
catalogue manifest and every internal link is checked after the build.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutline.adapters.catalog import catalog_manifest, load_catalog  # noqa: E402
from cutline.data import backstop_brief, catalog_version, get_direction, get_study, package_assets_dir  # noqa: E402
from cutline.domain.color import resolve_tokens  # noqa: E402
from cutline.domain.compiler import compose_study_pair  # noqa: E402
from cutline.html.visuals import render_visual  # noqa: E402

OUT = ROOT / "site" / "dist"
SRC = ROOT / "site" / "src"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def inline(text: str) -> str:
    text = esc(text)
    text = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: f'<a href="{_doc_href(m.group(2))}">{m.group(1)}</a>', text)
    return text


def _doc_href(href: str) -> str:
    # The surrounding text was already HTML-escaped by inline().
    if href.startswith(("http://", "https://", "#", "mailto:")):
        return href
    clean = href.split("#", 1)[0]
    if clean.endswith(".md"):
        suffix = "#" + href.split("#", 1)[1] if "#" in href else ""
        return clean[:-3] + ".html" + suffix
    return href


def markdown(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    index = 0
    paragraph: list[str] = []

    def flush() -> None:
        nonlocal paragraph
        if paragraph:
            out.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph = []

    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            flush()
            language = line[3:].strip()
            index += 1
            code = []
            while index < len(lines) and not lines[index].startswith("```"):
                code.append(lines[index])
                index += 1
            out.append(f'<pre class="code{" mermaid" if language == "mermaid" else ""}"><code>{esc(chr(10).join(code))}</code></pre>')
            index += 1
            continue
        if not line.strip():
            flush()
            index += 1
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            flush()
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            index += 1
            continue
        if line.lstrip().startswith("|") and index + 1 < len(lines) and re.match(r"^\s*\|?[\s:|-]+\|", lines[index + 1]):
            flush()
            header = [cell.strip() for cell in line.strip().strip("|").split("|")]
            index += 2
            rows = []
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                rows.append([cell.strip() for cell in lines[index].strip().strip("|").split("|")])
                index += 1
            out.append("<div class=table-wrap><table><thead><tr>" + "".join(f"<th>{inline(cell)}</th>" for cell in header) + "</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row) + "</tr>")
            out.append("</tbody></table></div>")
            continue
        if re.match(r"^\s*[-*]\s+", line):
            flush()
            items = []
            while index < len(lines) and re.match(r"^\s*[-*]\s+", lines[index]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[index]))
                index += 1
            out.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
            continue
        if re.match(r"^\s*\d+\.\s+", line):
            flush()
            items = []
            while index < len(lines) and re.match(r"^\s*\d+\.\s+", lines[index]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[index]))
                index += 1
            out.append("<ol>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ol>")
            continue
        if line.startswith(">"):
            flush()
            quoted = []
            while index < len(lines) and lines[index].startswith(">"):
                quoted.append(lines[index].lstrip("> ").rstrip())
                index += 1
            out.append("<blockquote>" + inline(" ".join(quoted)) + "</blockquote>")
            continue
        if re.match(r"^\s*(---|\*\*\*)\s*$", line):
            flush()
            out.append("<hr>")
            index += 1
            continue
        paragraph.append(line.strip())
        index += 1
    flush()
    return "\n".join(out)


NAV = [
    ("Directions", "index.html#directions"),
    ("Gallery", "gallery.html"),
    ("Motion", "motion.html"),
    ("Docs", "docs/index.html"),
    ("Install", "docs/quickstart.html"),
]


def layout(title: str, body: str, *, depth: int = 0, description: str = "", extra_head: str = "", extra_scripts: str = "") -> str:
    up = "../" * depth
    nav = "".join(f'<li><a href="{up}{href}">{esc(label)}</a></li>' for label, href in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="description" content="{esc(description)}">
<title>{esc(title)} · Cutline</title>
<link rel="stylesheet" href="{up}assets/site.css">
{extra_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <div class="header-inner">
    <a class="brand" href="{up}index.html"><i aria-hidden="true"></i>Cutline</a>
    <nav aria-label="Primary"><ul class="nav">{nav}</ul></nav>
    <span class="header-note">Local-first · Apache-2.0</span>
  </div>
</header>
<main id="main">{body}</main>
<footer class="site-footer">
  <div class="footer-inner">
    <div><span class="brand small"><i aria-hidden="true"></i>Cutline</span><p class="footer-note">An open-source art direction and motion design assistant for coding agents. Working title.</p></div>
    <nav aria-label="Footer"><ul class="footer-links"><li><a href="{up}docs/index.html">Documentation</a></li><li><a href="{up}docs/quickstart.html">Installation</a></li><li><a href="{up}docs/contributing.html">Contributing</a></li><li><a href="{up}docs/privacy.html">Privacy</a></li><li><a href="{up}docs/providers.html">Providers</a></li><li><a href="{up}docs/changelog.html">Changelog</a></li></ul></nav>
    <div class="footer-meta"><span>Original work licensed Apache-2.0. No third-party gallery media bundled.</span><span>No analytics. No account required.</span></div>
  </div>
</footer>
{extra_scripts}
</body>
</html>"""


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def study_preview(study_id: str, *, candidate_index: int = 0, compact: bool = False) -> str:
    study = get_study(study_id)
    candidate = study.candidates[candidate_index]
    direction = get_direction(candidate.direction_id)
    visual = render_visual(study, candidate, direction)
    tokens = resolve_tokens(direction)
    return f"""
<div class="study-embed dir-{esc(direction.id.value)}" style="{esc(tokens.as_css_vars())}">
  <div class="study-top"><span class="study-brand">{esc(study.product)}</span><span>{esc(direction.name)} / {esc(visual.treatment)}</span></div>
  <div class="study-grid">
    <div class="study-copy"><h3>{esc(study.headline)}</h3><p class="study-line"><span>{esc(study.before)}</span><i aria-hidden="true"></i><b>{esc(study.after)}</b></p></div>
    <div class="study-art"><svg viewBox="0 0 560 340" role="img" aria-labelledby="study-{esc(study.id)}-title"><title id="study-{esc(study.id)}-title">{esc(visual.alt)}</title>{visual.svg}</svg></div>
  </div>
  <p class="study-caption">{esc(study.captions[0] if study.captions else study.summary)}</p>
</div>"""


def build() -> dict[str, Any]:
    catalog = load_catalog()
    manifest = catalog_manifest(catalog)
    counts = catalog.counts()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "assets").mkdir()
    shutil.copyfile(SRC / "site.css", OUT / "assets" / "site.css")
    shutil.copyfile(package_assets_dir() / "cutline-catalog.js", OUT / "assets" / "cutline-catalog.js")
    studies = sorted(p.stem for p in (ROOT / "catalog" / "studies").glob("*.json"))
    directions = catalog.directions

    # -- demo (the interactive studio, unchanged) --------------------------
    pair = compose_study_pair(backstop_brief(), get_study("s01-request-budget"), catalog_version=catalog_version(), revision=1)
    (OUT / "demo").mkdir()
    write(OUT / "demo" / "studies.html", pair.page.html)

    # -- homepage ----------------------------------------------------------
    install = "uv sync --all-extras --frozen && pnpm --dir studio build && uv run cutline demo --fixture backstop --offline"
    direction_order = ["signal", "plate", "press", "atelier", "workbench", "story"]
    direction_cards = "".join(
        f"""<li class="direction-card"><span class="swatches" aria-hidden="true"><i style="background:{esc(d.colors.surface)}"></i><i style="background:{esc(d.colors.action)}"></i><i style="background:{esc(d.colors.explanatory_accent)}"></i></span><h3>{esc(d.name)}</h3><p>{esc(d.intent)}</p><span class="mini-label">{esc(d.id.value)} · {esc(', '.join(p.value for p in d.applicable_purposes[:3]))}</span></li>"""
        for d in (directions[key] for key in direction_order)
    )
    gallery_cards = "".join(
        f'<li><a class="mini-study" href="studies/{esc(study_id)}.html"><span class="mini-index">0{index + 1}</span><strong>{esc(get_study(study_id).product)}</strong><span>{esc(get_study(study_id).purpose.value)} · {esc(get_study(study_id).headline)}</span></a></li>'
        for index, study_id in enumerate(studies[:6])
    )
    home_body = f"""
<section class="hero">
  <div class="hero-inner">
    <div class="hero-copy">
      <p class="eyebrow">Open source · local-first · for coding agents</p>
      <h1>Give your coding agent an art director.</h1>
      <p class="hero-lede">Start with one sentence about a product. Cutline finds relevant references without asking for URLs, composes two materially different studies of the same story, records the direction you choose and compiles a complete page plan, portable preview and design tokens.</p>
      <div class="hero-actions"><a class="button" href="#try">Try the studies</a><a class="text-action" href="docs/quickstart.html">Read the quick start</a></div>
      <div class="install-block">
        <p class="mini-label">Verified in this source checkout</p>
        <div class="command-row"><code id="install-command">{esc(install)}</code><button type="button" class="copy" data-copy-target="install-command">Copy</button></div>
        <p class="command-note">No API key. No gallery account. A browser is optional for text and exports.</p>
      </div>
    </div>
    <figure class="hero-figure">
      {study_preview("s01-request-budget")}
      <figcaption class="figure-caption">One of two studies. The other direction uses an instrument scale. Both carry the same product facts, copy and action.</figcaption>
    </figure>
  </div>
</section>

<section class="band" id="try">
  <div class="section-inner">
    <div class="section-head"><div><p class="eyebrow">01 / Try it</p><h2>Your sentence, two directions.</h2></div><p class="section-lede">The embedded studio is the real product surface: edit the brief facts, play or scrub both studies, inspect timeline landmarks and create a portable selection. No network is used.</p></div>
    <div class="embed-frame">
      <iframe src="demo/studies.html" title="Cutline interactive direction studies for Backstop"></iframe>
    </div>
    <p class="embed-note">Prefer a full window? <a href="demo/studies.html">Open the studies directly</a>. The file also works from <code>file://</code> after download.</p>
  </div>
</section>

<section class="band alt" id="directions">
  <div class="section-inner">
    <div class="section-head"><div><p class="eyebrow">02 / Six starting families</p><h2>A direction is more than a palette.</h2></div><p class="section-lede">Each family changes composition, type, visual device and motion together. Content, assets and the story still decide the geometry.</p></div>
    <ul class="direction-grid">{direction_cards}</ul>
  </div>
</section>

<section class="band">
  <div class="section-inner">
    <div class="section-head"><div><p class="eyebrow">03 / Original collection</p><h2>Twelve studies, counted honestly.</h2></div><p class="section-lede">Original work is counted separately from live references. The public live collection is a development build until real reviewed sources exist.</p></div>
    <div class="count-strip"><div><strong>{counts.original_studies}</strong><span>original studies</span></div><div><strong>{counts.original_lessons}</strong><span>original lessons</span></div><div><strong>{counts.live_lessons}</strong><span>live references</span></div><div><strong>{counts.directions}</strong><span>directions</span></div><div><strong>{counts.original_recipes}</strong><span>recipes</span></div></div>
    <ul class="mini-gallery">{gallery_cards}</ul>
    <p class="small-note">The public collection gate is <strong>{esc(manifest["public_collection_gate"]["status"])}</strong>: {esc("; ".join(manifest["public_collection_gate"]["open"]) or "all listed gates met")}. No live site was invented to fill it.</p>
    <a class="text-action" href="gallery.html">Open the gallery →</a>
  </div>
</section>

<section class="band dark">
  <div class="section-inner split">
    <div><p class="eyebrow">04 / What it refuses to do</p><h2>No fake proof. No hidden model call.</h2><p>The host agent supplies language judgment. Cutline supplies validated references, exact geometry, replayable states and evidence. Illustrative examples are labeled. A missing measurement stays unknown. Remote research is off unless you configure it.</p></div>
    <ul class="principle-list"><li><strong>Two studies, one story.</strong> Same facts and CTA; different composition, device and sequence.</li><li><strong>A plan, not a vibe.</strong> One resolved plan feeds the preview, Markdown, tokens and timeline.</li><li><strong>Accessible by default.</strong> Settled results are readable without JavaScript; motion has a reduced state.</li><li><strong>Local.</strong> The core needs no paid API, account or hosted database.</li></ul>
  </div>
</section>

<section class="band">
  <div class="section-inner two-col">
    <div><p class="eyebrow">05 / Start</p><h2>Three commands.</h2><pre class="code"><code>uv sync --all-extras --frozen
pnpm --dir studio install --frozen-lockfile
uv run cutline demo --fixture backstop --offline</code></pre><p>Open <code>artifacts/demo-backstop/studies.html</code>.</p></div>
    <div><p class="eyebrow">06 / Handoff</p><h2>Then give it to your agent.</h2><p>Register the MCP server or call the CLI. The companion workflow reads the product first, assigns a job to each reference and verifies the rendered result.</p><pre class="code"><code>codex mcp add cutline -- cutline serve --stdio
claude mcp add --transport stdio cutline -- cutline serve --stdio</code></pre><p class="small-note">Client syntax changes. Verify the current help before release.</p></div>
  </div>
</section>"""
    write(OUT / "index.html", layout("Give your coding agent an art director", home_body, description="Cutline is a free, local-first art direction and motion design assistant for coding agents.", extra_scripts=f'<script>document.querySelectorAll("[data-copy-target]").forEach(button => button.addEventListener("click", async () => {{ const target = document.getElementById(button.dataset.copyTarget); if (!target) return; try {{ await navigator.clipboard.writeText(target.textContent); button.textContent = "Copied"; }} catch {{ button.textContent = "Select and copy"; const range = document.createRange(); range.selectNodeContents(target); const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range); }} }}));</script>'))

    # -- gallery -----------------------------------------------------------
    cards = []
    for study_id in studies:
        study = get_study(study_id)
        direction = get_direction(study.candidates[0].direction_id)
        search = " ".join([study.product, study.headline, study.summary, study.purpose.value, *study.desired_feeling, direction.name])
        cards.append(
            f"""<li class="gallery-card" data-catalog-card data-search="{esc(search.lower())}" data-section="{esc(direction.id.value)}" data-purpose="{esc(study.purpose.value)}" data-feeling="{esc('|'.join(study.desired_feeling))}" data-source="original">
            <a href="studies/{esc(study_id)}.html"><span class="card-stripe" style="--stripe:{esc(direction.colors.action)}"></span><span class="mini-label">{esc(study.purpose.value)} · {esc(direction.name)}</span><h2>{esc(study.headline)}</h2><p>{esc(study.summary)}</p><span class="card-meta">{esc(study.product)} · {esc(', '.join(study.desired_feeling))}</span></a>
            </li>"""
        )
    purposes = sorted({get_study(item).purpose.value for item in studies})
    feelings = sorted({feeling for item in studies for feeling in get_study(item).desired_feeling})
    directions_options = "".join(f'<option value="{esc(key)}">{esc(value.name)}</option>' for key, value in directions.items())
    gallery_body = f"""
<section class="page-hero"><div class="section-inner"><p class="eyebrow">Original collection · {counts.original_studies} studies</p><h1>A gallery of mechanisms, not screenshots.</h1><p class="hero-lede">Every entry is an original Cutline study with a labeled purpose, a text alternative and a reason to reject the tempting pattern. Live third-party references are counted separately and none are claimed here.</p></div></section>
<section class="band"><div class="section-inner">
<form class="filters" id="catalog-filters" role="search" aria-label="Filter studies">
  <div class="field"><label for="catalog-search">Search</label><input id="catalog-search" type="search" name="q" placeholder="onboarding, editorial, chart…" autocomplete="off"></div>
  <div class="field"><label for="filter-section">Direction</label><select id="filter-section" name="section"><option value="">All</option>{directions_options}</select></div>
  <div class="field"><label for="filter-purpose">Purpose</label><select id="filter-purpose" name="purpose"><option value="">All</option>{''.join(f'<option value="{esc(value)}">{esc(value)}</option>' for value in purposes)}</select></div>
  <div class="field"><label for="filter-feeling">Feeling</label><select id="filter-feeling" name="feeling"><option value="">All</option>{''.join(f'<option value="{esc(value)}">{esc(value)}</option>' for value in feelings)}</select></div>
  <button type="button" id="catalog-reset">Reset</button>
</form>
<p class="catalog-count" id="catalog-count" role="status">{len(cards)} of {len(cards)} studies</p>
<noscript><p class="small-note">Filters need JavaScript. All {len(cards)} studies are shown.</p></noscript>
<ul class="gallery-grid">{''.join(cards)}</ul>
<p class="empty-state" id="catalog-empty" hidden>No study matches those filters.</p>
</div></section>"""
    write(OUT / "gallery.html", layout("Gallery", gallery_body, description="Original Cutline direction studies with filters.", extra_scripts='<script src="assets/cutline-catalog.js"></script>'))

    # -- study pages ------------------------------------------------------
    for study_id in studies:
        study = get_study(study_id)
        previews = "".join(study_preview(study_id, candidate_index=index) for index in range(min(2, len(study.candidates))))
        candidate_notes = "".join(
            f"<li><strong>{esc(candidate.label)}</strong><span>{esc(candidate.rationale)}</span><em>Reject when: {esc(candidate.reject_when)}</em></li>"
            for candidate in study.candidates
        )
        direction_notes = "".join(
            f"<li><strong>{esc(get_direction(candidate.direction_id).name)}</strong><span>{esc(get_direction(candidate.direction_id).uses)}</span><em>Avoid: {esc(get_direction(candidate.direction_id).avoid)}</em></li>"
            for candidate in study.candidates[:2]
        )
        body = f"""
<section class="page-hero study-hero"><div class="section-inner"><p class="eyebrow"><a href="../gallery.html">Gallery</a> / {esc(study.purpose.value)} / {esc(study.evidence_kind.value)}</p><h1>{esc(study.headline)}</h1><p class="hero-lede">{esc(study.summary)}</p><p class="small-note">{esc(study.disclosure or "Authored study.")} · {esc(study.product)}</p></div></section>
<section class="band"><div class="section-inner">{previews}</div></section>
<section class="band alt"><div class="section-inner two-col">
  <div><p class="eyebrow">Why these two</p><h2>Same facts, different mechanisms.</h2><ul class="note-list">{candidate_notes}</ul></div>
  <div><p class="eyebrow">Direction notes</p><h2>What transfers, what does not.</h2><ul class="note-list">{direction_notes}</ul><p class="small-note">Rejected pattern: {esc(study.rejected_pattern)}</p><p class="small-note">No external page was inspected for this record. The illustration and timings are authored.</p></div>
</div></section>
<section class="band"><div class="section-inner"><p class="eyebrow">Continue</p><div class="next-row"><a class="text-action" href="../motion.html#{esc(study_id)}">Motion reference →</a><a class="text-action" href="../demo/studies.html">Play the studies →</a></div></div></section>"""
        write(OUT / "studies" / f"{study_id}.html", layout(study.headline, body, depth=1, description=study.summary))

    # -- motion index -----------------------------------------------------
    motion_sections = []
    for study_id in studies:
        study = get_study(study_id)
        rows = []
        for candidate in study.candidates:
            direction = get_direction(candidate.direction_id)
            visual = render_visual(study, candidate, direction)
            scene = visual.scene
            if scene:
                tracks = "".join(
                    f"<tr><td><code>{esc(track.target)}</code></td><td>{esc(track.property)}</td><td>{track.start_ms} ms</td><td>{track.duration_ms} ms</td><td><code>{esc(track.ease)}</code></td></tr>"
                    for track in scene.tracks
                )
                detail = f'<p class="small-note">{esc(scene.reason)}</p><div class="table-wrap"><table><thead><tr><th>Target</th><th>Property</th><th>Start</th><th>Duration</th><th>Ease</th></tr></thead><tbody>{tracks}</tbody></table></div><p class="small-note">Trigger {esc(scene.trigger.kind)} · {scene.duration_ms} ms total · reduced: {esc(scene.reduced.mode)} · interruption: {esc(scene.interruption)} · replay: {esc(scene.replay)}</p>'
            else:
                detail = '<p class="small-note">Static composition, compared as a still. No decorative entrance.</p>'
            rows.append(f"<li><h3>{esc(candidate.label)}</h3><p class=\"mini-label\">{esc(direction.name)} · {esc(candidate.treatment_id)}</p>{detail}<p class=\"small-note\"><strong>Fallback:</strong> {esc(direction.fallback)}</p></li>")
        motion_sections.append(
            f'<section class="motion-group" id="{esc(study_id)}"><div class="motion-head"><p class="eyebrow">{esc(study.purpose.value)} · {esc(study.product)}</p><h2>{esc(study.headline)}</h2><a class="text-action" href="studies/{esc(study_id)}.html">Study →</a></div><ul class="motion-list">{"".join(rows)}</ul></section>'
        )
    motion_body = f"""
<section class="page-hero"><div class="section-inner"><p class="eyebrow">Motion reference</p><h1>Every timing has a reason and a fallback.</h1><p class="hero-lede">Authored Cutline defaults, not observations of a reference site. Reduced motion settles each scene and keeps the labeled result. No perpetual loop runs after the final frame.</p></div></section>
<section class="band"><div class="section-inner">{''.join(motion_sections)}</div></section>"""
    write(OUT / "motion.html", layout("Motion reference", motion_body, description="Authored motion sequences with reasons, timings and fallbacks."))

    # -- docs -------------------------------------------------------------
    doc_sources = {
        "index": None,
        "quickstart": ROOT / "docs" / "installation.md",
        "cli": ROOT / "docs" / "cli.md",
        "mcp": ROOT / "docs" / "mcp.md",
        "providers": ROOT / "docs" / "providers.md",
        "privacy": ROOT / "docs" / "privacy.md",
        "contributing": ROOT / "docs" / "contributing.md",
        "troubleshooting": ROOT / "docs" / "troubleshooting.md",
        "architecture": ROOT / "docs" / "architecture.md",
        "changelog": ROOT / "CHANGELOG.md",
        "status": ROOT / "docs" / "BUILD_STATUS.md",
        "release": ROOT / "docs" / "RELEASE.md",
    }
    doc_titles = {
        "index": "Documentation",
        "quickstart": "Quick start",
        "cli": "CLI reference",
        "mcp": "MCP reference",
        "providers": "Providers",
        "privacy": "Privacy",
        "contributing": "Contributing",
        "troubleshooting": "Troubleshooting",
        "architecture": "Architecture",
        "changelog": "Changelog",
        "status": "Build status",
        "release": "Release report",
    }
    doc_links = "".join(
        f'<li><a href="{esc(key)}.html"><strong>{esc(doc_titles[key])}</strong><span>{esc(_doc_blurb(key))}</span></a></li>'
        for key in doc_sources
        if key != "index"
    )
    index_body = f"""
<section class="page-hero"><div class="section-inner"><p class="eyebrow">Documentation</p><h1>Everything needed to run it.</h1><p class="hero-lede">Source installation, the complete CLI and MCP surface, provider and privacy boundaries, contribution rules and the honest build status.</p></div></section>
<section class="band"><div class="section-inner"><ul class="doc-index">{doc_links}</ul></div></section>"""
    write(OUT / "docs" / "index.html", layout(doc_titles["index"], index_body, depth=1, description="Cutline documentation index."))
    for key, source in doc_sources.items():
        if key == "index":
            continue
        assert source is not None
        text = source.read_text(encoding="utf-8")
        # The first heading is rendered by the page hero.
        first_heading = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        if first_heading:
            text = text[: first_heading.start()] + text[first_heading.end():]
        body = f'<section class="page-hero doc-hero"><div class="section-inner"><p class="eyebrow"><a href="index.html">Docs</a> / {esc(key)}</p><h1>{esc(doc_titles[key])}</h1></div></section><section class="band"><div class="section-inner reading">{markdown(text)}</div></section>'
        write(OUT / "docs" / f"{key}.html", layout(doc_titles[key], body, depth=1, description=_doc_blurb(key)))

    # -- 404 and redirects ------------------------------------------------
    write(OUT / "404.html", layout("Not found", '<section class="page-hero"><div class="section-inner"><p class="eyebrow">404</p><h1>That page is not here.</h1><p class="hero-lede">Return to the <a href="index.html">product site</a> or the <a href="gallery.html">gallery</a>.</p></div></section>', description="Not found."))
    write(OUT / "robots.txt", "User-agent: *\nDisallow:\n")
    report = {
        "pages": sum(1 for _ in OUT.rglob("*.html")),
        "counts": counts.as_dict(),
        "public_collection_gate": manifest["public_collection_gate"],
        "catalog_version": manifest["catalog_version"],
        "notes": ["All counts come from catalog records.", "No external assets or fonts are referenced."],
    }
    write(OUT / "build-manifest.json", json.dumps(report, indent=2) + "\n")
    return report


def _doc_blurb(key: str) -> str:
    return {
        "quickstart": "Install from source or a wheel, then generate the first pair of studies.",
        "cli": "Every essential operation without a chat client, with exit codes and examples.",
        "mcp": "The ten tools, resources, error contract and limits.",
        "providers": "Optional remote discovery, what is sent and what is never sent.",
        "privacy": "Local state, browser isolation, retention and removal.",
        "contributing": "Add a reviewed lesson or a motion recipe, and keep the proof honest.",
        "troubleshooting": "Browser, index, revision, DESIGN.md merge and path problems.",
        "architecture": "The modular monolith, trust boundaries and the shared motion model.",
        "changelog": "What changed in this development release.",
        "status": "Milestone gates, verified evidence, open external dependencies and remaining human checks.",
        "release": "Final sign-off, test results, release readiness and remaining risks.",
    }.get(key, "")


def check_links() -> list[str]:
    problems = []
    for page in OUT.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        for attribute, href in re.findall(r'(href|src)="([^"]+)"', text):
            if href.startswith(("http://", "https://", "mailto:", "data:", "javascript:")):
                if attribute == "src":
                    problems.append(f"{page.relative_to(OUT)}: external asset {href}")
                continue
            if href.startswith("#"):
                if f'id="{href[1:]}"' not in text:
                    problems.append(f"{page.relative_to(OUT)}: missing anchor {href}")
                continue
            target = (page.parent / href.split("#", 1)[0]).resolve()
            if href.split("#", 1)[0] and not target.exists():
                problems.append(f"{page.relative_to(OUT)}: missing {href}")
    return problems


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    report = build()
    if args.check:
        problems = check_links()
        if problems:
            print("Link problems:\n" + "\n".join(problems[:40]), file=sys.stderr)
            return 1
        print("Site links check: all internal targets exist and no external asset is referenced.")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
