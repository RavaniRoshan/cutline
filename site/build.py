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
from cutline.data import (  # noqa: E402
    backstop_brief,
    catalog_version,
    get_direction,
    get_study,
    package_assets_dir,
)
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


def markdown(text: str, toc: list[dict[str, Any]] | None = None) -> str:
    lines = text.splitlines()
    used_ids: set[str] = set()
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
            out.append(f'<pre class="code{" mermaid" if language == "mermaid" else ""}" tabindex="0"><code>{esc(chr(10).join(code))}</code></pre>')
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
            title = heading.group(2).strip()
            plain = re.sub(r"[`*_\[\]()]", "", title)
            slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or f"section-{index}"
            base_slug = slug
            counter = 2
            while slug in used_ids:
                slug = f"{base_slug}-{counter}"
                counter += 1
            used_ids.add(slug)
            if toc is not None:
                toc.append({"level": level, "title": plain, "id": slug})
            out.append(f'<h{level} id="{slug}">{inline(title)}</h{level}>')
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
            out.append('<div class="table-wrap" tabindex="0" role="region" aria-label="Table"><table><thead><tr>' + "".join(f"<th>{inline(cell)}</th>" for cell in header) + "</tr></thead><tbody>")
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
]

FOOTER_GROUPS = {
    "Product": [
        ("Directions", "index.html#directions"),
        ("Gallery", "gallery.html"),
        ("Motion reference", "motion.html"),
        ("Interactive studies", "demo/studies.html"),
    ],
    "Docs": [
        ("Quick start", "docs/quickstart.html"),
        ("CLI", "docs/cli.html"),
        ("MCP", "docs/mcp.html"),
        ("Astro + shadcn", "docs/shadcn-astro.html"),
        ("Privacy", "docs/privacy.html"),
    ],
    "Project": [
        ("Release report", "docs/release.html"),
        ("Build status", "docs/status.html"),
        ("Contributing", "docs/contributing.html"),
        ("Troubleshooting", "docs/troubleshooting.html"),
        ("Changelog", "docs/changelog.html"),
    ],
}


def layout(
    title: str,
    body: str,
    *,
    depth: int = 0,
    description: str = "",
    extra_head: str = "",
    extra_scripts: str = "",
    current: str | None = None,
) -> str:
    up = "../" * depth
    command_links = [
        ("Home", "index.html", "Site"),
        *[(label, href, "Site") for label, href in NAV],
        ("Quick start", "docs/quickstart.html", "Docs"),
        ("CLI", "docs/cli.html", "Docs"),
        ("MCP", "docs/mcp.html", "Docs"),
        ("Astro + shadcn", "docs/shadcn-astro.html", "Docs"),
        ("Providers", "docs/providers.html", "Docs"),
        ("Privacy", "docs/privacy.html", "Docs"),
        ("Contributing", "docs/contributing.html", "Docs"),
        ("Troubleshooting", "docs/troubleshooting.html", "Docs"),
        ("Release report", "docs/release.html", "Project"),
        ("Build status", "docs/status.html", "Project"),
        ("Changelog", "docs/changelog.html", "Project"),
    ]
    command_items = "".join(
        f'<li><a href="{up}{href}" data-command-item{" aria-current=\"page\"" if current and (current == label or (current == "Docs" and label == "Documentation")) else ""}><span>{esc(label)}</span><em>{esc(kind)}</em></a></li>'
        for label, href, kind in command_links
    )
    footer_cols = "".join(
        f'<div class="footer-col"><h3>{esc(group)}</h3><ul class="footer-links">'
        + "".join(f'<li><a href="{up}{href}">{esc(label)}</a></li>' for label, href in links)
        + "</ul></div>"
        for group, links in FOOTER_GROUPS.items()
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#F2470C">
<link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml">
<meta name="description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Cutline">
<meta property="og:title" content="{esc(title)} · Cutline">
<meta property="og:description" content="{esc(description)}">
<meta property="og:image" content="https://ravaniroshan.github.io/cutline/assets/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)} · Cutline">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="https://ravaniroshan.github.io/cutline/assets/og.png">
<title>{esc(title)} · Cutline</title>
<link rel="stylesheet" href="{up}assets/theme.css">
<link rel="stylesheet" href="{up}assets/fonts.css">
<link rel="stylesheet" href="{up}assets/site.css">
<script>document.documentElement.classList.add("js");</script>
{extra_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <div class="command-bar">
    <a class="brand" href="{up}index.html"><i aria-hidden="true"></i>Cutline</a>
    <details class="command" id="command">
      <summary><span class="command-icon" aria-hidden="true">⌘</span><span class="command-label">Jump to a page</span><kbd>K</kbd></summary>
      <div class="command-panel">
        <div class="command-search-row"><label class="visually-hidden" for="command-search">Filter pages</label><input id="command-search" type="search" placeholder="Filter pages…" autocomplete="off"><span class="command-hint">ESC</span></div>
        <ul class="command-list" id="command-list">{command_items}</ul>
        <p class="command-note" id="command-empty" hidden>No page matches.</p>
        <p class="command-note">Arrow keys move · Enter opens · ⌘K or Ctrl+K</p>
      </div>
    </details>
    <span class="command-meta">Art direction / coding agents</span>
    <div class="header-actions">
      <button class="theme-toggle" id="theme-toggle" type="button" aria-label="Switch to dark theme" aria-pressed="false">
        <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M8 1.75a6.25 6.25 0 0 0 0 12.5Z" fill="currentColor"/></svg>
      </button>
      <a class="nav-cta" href="{up}docs/quickstart.html">Start <span aria-hidden="true">↗</span></a>
    </div>
  </div>
  <div class="scroll-progress" aria-hidden="true"><span id="scroll-progress-bar"></span></div>
</header>
<main id="main">{body}</main>
<footer class="site-footer" id="site-index">
  <div class="footer-inner">
    <div>
      <div class="footer-brand">Cutline</div>
      <p class="footer-note">An open-source art direction and motion design assistant for coding agents. Local-first, honestly labeled, working title.</p>
    </div>
    {footer_cols}
    <div class="footer-meta"><span>Apache-2.0 · original work</span><span>No analytics · no third-party requests</span><span>Designed with the owner's shadcn theme</span></div>
  </div>
</footer>
<script src="{up}assets/site.js" defer></script>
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



def study_slip(study_id: str, candidate_index: int, letter: str, variant: str) -> str:
    study = get_study(study_id)
    candidate = study.candidates[candidate_index]
    direction = get_direction(candidate.direction_id)
    visual = render_visual(study, candidate, direction)
    tokens = resolve_tokens(direction)
    return f"""
      <div class="study-slip {variant}" style="{esc(tokens.as_css_vars())}">
        <div class="slip-head"><span>{esc(letter)} / {esc(direction.name)}</span><span>0{candidate_index + 1}</span></div>
        <div class="slip-foot"><b>{esc(candidate.treatment_id.replace('-', ' '))}</b><span>{esc(' / '.join(study.desired_feeling[:2]))}</span></div>
        <svg viewBox="0 0 560 340" role="img" aria-label="{esc(visual.alt)}">{visual.svg}</svg>
      </div>"""


def mini_study(study_id: str, candidate_index: int, label: str) -> str:
    study = get_study(study_id)
    candidate = study.candidates[candidate_index]
    direction = get_direction(candidate.direction_id)
    visual = render_visual(study, candidate, direction)
    tokens = resolve_tokens(direction)
    return (
        f'<div><div class="mini-study-art" style="{esc(tokens.as_css_vars())}">'
        f'<svg viewBox="0 0 560 340" role="img" aria-label="{esc(visual.alt)}">{visual.svg}</svg></div>'
        f'<p class="mini-label">{esc(label)}</p></div>'
    )


def study_art_only(study_id: str, candidate_index: int = 0) -> str:
    study = get_study(study_id)
    candidate = study.candidates[candidate_index]
    direction = get_direction(candidate.direction_id)
    visual = render_visual(study, candidate, direction)
    tokens = resolve_tokens(direction)
    return (
        f'<div class="card-art" style="{esc(tokens.as_css_vars())}">'
        f'<svg viewBox="0 0 560 340" role="img" aria-label="{esc(visual.alt)}">{visual.svg}</svg>'
        "</div>"
    )


def cta_art() -> str:
    routes = "".join(
        f'<path d="M18 {70 + index * 38} H120 C240 {70 + index * 38} 250 {150 + index * 10} 340 {150 + index * 10} H404" fill="none" stroke="currentColor" stroke-width="1.4" opacity="{0.9 - index * 0.1:.2f}"/>'
        for index in range(6)
    )
    return f"""<svg viewBox="0 0 520 360" aria-hidden="true" focusable="false">
      <g>{routes}</g>
      <line x1="404" y1="34" x2="404" y2="326" stroke="currentColor" stroke-width="2"/>
      <line x1="394" y1="34" x2="414" y2="34" stroke="currentColor" stroke-width="2"/>
      <line x1="394" y1="326" x2="414" y2="326" stroke="currentColor" stroke-width="2"/>
      <circle cx="404" cy="188" r="7" fill="currentColor"/>
    </svg>"""


def _highlight_css(line: str) -> str:
    if line.strip().startswith("/*"):
        return f'<span class="c">{esc(line)}</span>'
    match = re.match(r"^(\s*)(--[a-z0-9-]+)(:\s*)([^;]+)(;.*)$", line)
    if match:
        return (
            f'{esc(match.group(1))}<span class="k">{esc(match.group(2))}</span>'
            f'{esc(match.group(3))}<span class="v">{esc(match.group(4))}</span>{esc(match.group(5))}'
        )
    return esc(line)


def shadcn_excerpt() -> str:
    from cutline.domain.compiler import shadcn_tokens_css

    css = shadcn_tokens_css(get_direction("signal"), backstop_brief())
    root_part = css.split("@theme inline", 1)[0]
    keep = re.compile(r"^\s*--(background|foreground|primary|primary-foreground|accent|border|ring|radius|font-sans|font-serif|font-mono):")
    lines = [line for line in root_part.splitlines() if keep.match(line)]
    snippet = [
        "/* excerpt · tokens-shadcn.css · signal direction */",
        ":root {",
        *lines,
        "}",
        "",
        "@theme inline {",
        "  --color-background: var(--background);",
        "  --color-primary: var(--primary);",
        "  --radius-lg: var(--radius);",
        "}",
    ]
    return "\n".join(snippet)


def theme_css_vars() -> dict[str, str]:
    """Read the owner-supplied static theme values for swatches and labels."""
    text = (SRC / "theme.css").read_text(encoding="utf-8")
    root = text.split(".dark", 1)[0]
    values = dict(re.findall(r"--([a-z0-9-]+):\s*([^;]+);", root))
    return values



def build() -> dict[str, Any]:
    catalog = load_catalog()
    manifest = catalog_manifest(catalog)
    counts = catalog.counts()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "assets").mkdir()
    for name in ("site.css", "theme.css", "fonts.css", "site.js", "favicon.svg", "og.png"):
        shutil.copyfile(SRC / name, OUT / "assets" / name)
    shutil.copytree(SRC / "fonts", OUT / "assets" / "fonts")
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
    install = "uv sync --all-extras --frozen && uv run cutline demo --fixture backstop --offline"
    slip_a = study_slip("s01-request-budget", 0, "A", "slip-a")
    slip_b = study_slip("s01-request-budget", 1, "B", "slip-b")
    direction_order = ["signal", "plate", "press", "atelier", "workbench", "story"]
    direction_cards = "".join(
        f"""<li class="direction-card">
          <div class="swatches" aria-hidden="true"><i style="background:{esc(d.colors.surface)}"></i><i style="background:{esc(d.colors.raised_surface)}"></i><i style="background:{esc(d.colors.action)}"></i><i style="background:{esc(d.colors.explanatory_accent)}"></i></div>
          <span class="mini-label">0{index + 1} · {esc(d.id.value)}</span>
          <h3 style="font-family:{esc(d.typography.display.font_family)}">{esc(d.name)}</h3>
          <p>{esc(d.intent)} {esc(d.uses[:110])}</p>
          <span class="mini-label">{esc(d.id.value)} · {esc(d.example_study_id or 'authored example')}</span>
        </li>"""
        for index, d in enumerate(directions[key] for key in direction_order)
    )
    excerpt = shadcn_excerpt()
    excerpt_html = "\n".join(_highlight_css(line) for line in excerpt.splitlines())
    mapping = [
        ("--primary", "Cutline action", "var(--primary)"),
        ("--background", "surface", "var(--background)"),
        ("--accent", "raised surface", "var(--accent)"),
        ("--muted-foreground", "muted text", "var(--muted-foreground)"),
        ("--ring", "focus", "var(--ring)"),
    ]
    mapping_rows = "".join(
        f'<li><span class="swatch" style="background:{esc(swatch)}"></span><span class="from">{esc(name)}</span><span class="to">{esc(role)}</span></li>'
        for name, role, swatch in mapping
    )
    home_body = f"""
<section class="hero hero-play">
  <span class="hero-orbit" aria-hidden="true"></span>
  <div class="hero-inner">
    <div class="hero-meta"><span>01 / Design review desk</span><span>Open source · local-first · Apache-2.0</span></div>
    <div class="hero-center">
      <h1>Give your coding agent an <span class="underline-wrap"><em>art director.</em><svg class="hero-underline" viewBox="0 0 420 18" aria-hidden="true" focusable="false"><path d="M4 12 C 92 3, 176 17, 258 8 S 364 5, 416 11" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></svg></span></h1>
      <p class="hero-lede">One sentence about a product becomes two materially different studies, a recorded choice, and a complete page plan your agent can build. No URLs, accounts or paid gallery required.</p>
      <div class="hero-actions">
        <a class="button" href="#try">Try the studies <span class="arrow" aria-hidden="true">→</span></a>
        <a class="text-action" href="docs/quickstart.html">Read the quick start</a>
      </div>
      <div class="install-block">
        <p class="mini-label">Verified in this source checkout</p>
        <div class="command-row"><code id="install-command" tabindex="0" aria-label="Install command">{esc(install)}</code><button class="copy" type="button" data-copy-target="install-command">Copy</button></div>
        <p class="command-note">A browser is optional for text, exports and the CLI. No API key is needed.</p>
      </div>
    </div>
    <div class="mini-studio" data-mini-studio>
      <div class="mini-studio-bar">
        <span class="mini-studio-title">Mini studio / 01</span>
        <div class="mini-toggle" role="group" aria-label="Choose a direction">
          <button type="button" data-mini-toggle="a" aria-pressed="true" disabled>A / Trace</button>
          <button type="button" data-mini-toggle="b" aria-pressed="false" disabled>B / Instrument</button>
        </div>
        <span class="mini-studio-note">Same brief · same CTA</span>
      </div>
      <div class="mini-stage">
        <div class="mini-card" data-mini-card="a">{slip_a}</div>
        <div class="mini-card" data-mini-card="b">{slip_b}</div>
      </div>
      <div class="mini-caption"><span>Fig. 01 · Two directions from one sentence</span><span>Authored · offline · 390 / 1440</span></div>
      <p class="visually-hidden" id="mini-live" role="status" aria-live="polite"></p>
    </div>
    <div class="hero-meta hero-meta-bottom"><span>12 studies · 6 directions · 10 MCP tools</span><span>Working title · no live reference claimed</span></div>
  </div>
</section>
<div class="metric-band" aria-label="Actual catalogue counts">
  <div class="metric-inner">
    <div class="metric"><strong>{counts.directions:02d}</strong><span>Directions</span></div>
    <div class="metric"><strong>{counts.original_studies:02d}</strong><span>Original studies</span></div>
    <div class="metric"><strong>{len({get_study(item).purpose for item in studies}):02d}</strong><span>Story purposes</span></div>
    <div class="metric"><strong>10</strong><span>MCP tools</span></div>
    <div class="metric"><strong>{counts.original_recipes:02d}</strong><span>Recipes</span></div>
  </div>
</div>

<section class="band" id="try">
  <div class="section-inner">
    <div class="section-head">
      <div><p class="eyebrow">01 / The comparison</p><h2>Two directions. One decision.</h2></div>
      <p class="section-lede">The embedded studio is the real product surface, not a video. Edit the brief facts, play or scrub both studies, inspect the timeline landmarks and export a portable selection. Everything here runs offline.</p>
    </div>
    <div class="tray embed-frame">
      <div class="surface">
        <div class="browser-bar"><span class="browser-dots" aria-hidden="true"><i></i><i></i><i></i></span><span class="browser-url">studies.html · Backstop · revision 1</span><span class="browser-tag">Interactive · no network</span></div>
        <iframe src="demo/studies.html" title="Cutline interactive direction studies for Backstop"></iframe>
      </div>
    </div>
    <p class="embed-note">Prefer a full window? <a href="demo/studies.html">Open the studies directly</a>. The file also works from <code>file://</code> after download.</p>
  </div>
</section>

<section class="band tint">
  <div class="section-inner">
    <div class="section-head">
      <div><p class="eyebrow">02 / The mechanism</p><h2>From a doubt to a buildable plan.</h2></div>
      <p class="section-lede">Cutline does not generate a mood board. It resolves facts, references, layout, type, colour and motion into one plan, then derives every artifact from it.</p>
    </div>
    <div class="bento">
      <article class="bento-card wide">
        <div><span class="step-number">01 · Brief</span><h3>Start with a doubt.</h3><p>One sentence, the visitor's question, the action and a state change. Missing commercial facts stay missing.</p></div>
        <div class="bento-art mini-brief" aria-label="Example brief fields">
          <div class="mini-brief-row"><span>Product</span><b>Backstop</b></div>
          <div class="mini-brief-row"><span>Action</span><b>Read the example</b></div>
          <div class="mini-brief-row"><span>States</span><b>Agent requests → Budget reached</b></div>
          <div class="doubt">Will another request cross the boundary?</div>
        </div>
      </article>
      <article class="bento-card narrow">
        <div><span class="step-number">02 · References</span><h3>Rank what to borrow.</h3><p>Each reference gets one job and a reason to reject it. No gallery dump, no invented observation.</p></div>
        <div class="bento-art ref-row">
          <span class="ref-chip">Trace · explanation</span><span class="ref-chip">Gauge · precision</span><span class="ref-chip">Rail · sequence</span><span class="ref-chip">Index · art direction</span>
        </div>
      </article>
      <article class="bento-card narrow ink">
        <div><span class="step-number">03 · Studies</span><h3>Same copy. New device.</h3><p>At least two of composition, visual device and sequence must differ. A colour swap is rejected.</p></div>
        <div class="bento-art mini-studies">{mini_study("s01-request-budget", 0, "A / boundary trace")}{mini_study("s01-request-budget", 1, "B / instrument scale")}</div>
      </article>
      <article class="bento-card wide">
        <div><span class="step-number">04 · Plan</span><h3>Compile once, then hand off.</h3><p>The same resolved plan feeds the preview, Markdown, tokens, timeline and review assertions. A template cannot invent a timing.</p></div>
        <div class="bento-art artifact-stack">
          <div class="artifact-row accent"><b>DESIGN.md</b><span>tokens + rationale</span></div>
          <div class="artifact-row"><b>MOTION.md</b><span>trigger · curve · reduced</span></div>
          <div class="artifact-row"><b>PAGE.md</b><span>sections · acceptance</span></div>
          <div class="artifact-row"><b>preview.html</b><span>settled + interactive</span></div>
          <div class="artifact-row"><b>tokens-shadcn.css</b><span>your block system</span></div>
        </div>
      </article>
    </div>
  </div>
</section>

<section class="band" id="directions">
  <div class="section-inner">
    <div class="section-head">
      <div><p class="eyebrow">03 / Six starting families</p><h2>A direction is more than a palette.</h2></div>
      <p class="section-lede">Each family changes composition, type, visual device and motion together. Product content, assets and brand locks still decide the geometry.</p>
    </div>
    <ul class="direction-grid">{direction_cards}</ul>
  </div>
</section>

<section class="band tint">
  <div class="section-inner">
    <div class="split">
      <div>
        <p class="eyebrow">04 / For Astro + shadcn</p>
        <h2>Keep your blocks. Change the argument.</h2>
        <p class="section-lede">Cutline compiles a direction into <code>tokens-shadcn.css</code>: the shadcn variable contract plus the <code>@theme inline</code> bridge Tailwind v4 expects. Drop it into an Astro project, keep your shadcn blocks, and let the direction govern the theme.</p>
        <ul class="mapping-list">{mapping_rows}</ul>
        <p><a class="text-action" href="docs/shadcn-astro.html">Read the Astro + shadcn guide</a></p>
      </div>
      <div class="code-card">
        <div class="code-head"><span>tokens-shadcn.css · excerpt</span><button type="button" data-copy-target="shadcn-excerpt">Copy</button></div>
        <pre class="code-body" id="shadcn-excerpt" tabindex="0" aria-label="shadcn token excerpt"><code>{excerpt_html}</code></pre>
      </div>
    </div>
  </div>
</section>

<section class="band">
  <div class="section-inner">
    <div class="status-panel">
      <div>
        <p class="eyebrow">05 / Status</p>
        <h2>What is real, what is open.</h2>
        <p class="section-lede">The offline original collection is complete. The public live collection is a development build until real reviewed sources exist. No gap was filled with an invented site, metric or rating.</p>
        <a class="text-action" href="docs/release.html">Read the release report</a>
      </div>
      <div class="status-cols">
        <div class="status-col">
          <h3>Verified here</h3>
          <ul class="status-list">
            <li><span class="yes">✓</span>197 Python tests, including 30 browser tests; 6 studio tests</li>
            <li><span class="yes">✓</span>12 studies across 6 directions and all 5 purposes</li>
            <li><span class="yes">✓</span>Fresh wheel install and a real stdio MCP client</li>
            <li><span class="yes">✓</span>Search p95 65.5 ms · page runtime 2.96 KiB gzip</li>
          </ul>
        </div>
        <div class="status-col">
          <h3>Still open</h3>
          <ul class="status-list">
            <li><span class="open">○</span>Live references: 0/30 domains, 0/60 lessons (gate open)</li>
            <li><span class="open">○</span>Human evaluation and the A/B/C comparison: not run</li>
            <li><span class="open">○</span>Firefox/WebKit; Windows/macOS not exercised locally</li>
            <li><span class="open">○</span>Live One Page Love check; approved visual-drift baseline</li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</section>

<section class="band">
  <div class="section-inner">
    <div class="cta-panel">
      <div class="cta-art" aria-hidden="true">{cta_art()}</div>
      <div>
        <p class="eyebrow">Start</p>
        <h2>Give your agent a direction.</h2>
        <p>One sentence in. Two studies, a recorded choice and a plan your agent can build out. The core runs locally.</p>
      </div>
      <div class="cta-actions">
        <a class="button" href="docs/quickstart.html">Read the quick start <span class="arrow" aria-hidden="true">→</span></a>
        <a class="button ghost" href="docs/release.html">Release report <span class="arrow" aria-hidden="true">→</span></a>
      </div>
    </div>
  </div>
</section>"""
    write(
        OUT / "index.html",
        layout(
            "Give your coding agent an art director",
            home_body,
            description="Cutline is a free, local-first art direction and motion design assistant for coding agents.",
        ),
    )
    write(OUT / "index.html", layout("Give your coding agent an art director", home_body, description="Cutline is a free, local-first art direction and motion design assistant for coding agents.", extra_scripts='<script>document.querySelectorAll("[data-copy-target]").forEach(button => button.addEventListener("click", async () => { const target = document.getElementById(button.dataset.copyTarget); if (!target) return; try { await navigator.clipboard.writeText(target.textContent); button.textContent = "Copied"; } catch { button.textContent = "Select and copy"; const range = document.createRange(); range.selectNodeContents(target); const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range); } }));</script>'))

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
    cards = []
    for index, study_id in enumerate(studies):
        study = get_study(study_id)
        direction = get_direction(study.candidates[0].direction_id)
        feature = index in {0, 7}
        search = " ".join([study.product, study.headline, study.summary, study.purpose.value, *study.desired_feeling, direction.name])
        cards.append(
            f"""<li class="gallery-card{' feature' if feature else ''}" data-catalog-card data-search="{esc(search.lower())}" data-section="{esc(direction.id.value)}" data-purpose="{esc(study.purpose.value)}" data-feeling="{esc('|'.join(study.desired_feeling))}" data-source="original">
            <a href="studies/{esc(study_id)}.html">
              <div class="card-copy"><span class="card-stripe" style="--stripe:{esc(direction.colors.action)}"></span><span class="mini-label">{esc(study.purpose.value)} · {esc(direction.name)}</span><h2>{esc(study.headline)}</h2><p>{esc(study.summary)}</p><span class="card-meta">{esc(study.product)} · {esc(', '.join(study.desired_feeling))}</span></div>
              {study_art_only(study_id) if feature else ''}
            </a>
            </li>"""
        )
    gallery_body = f"""
<section class="page-hero gallery-hero">
  <div class="section-inner gallery-hero-inner">
    <div>
      <p class="eyebrow">Original collection · {counts.original_studies} studies</p>
      <h1>A gallery of mechanisms, not screenshots.</h1>
      <p class="hero-lede">Every entry is an original Cutline study with a labeled purpose, a text alternative and a reason to reject the tempting pattern. Live third-party references are counted separately and none are claimed here.</p>
    </div>
    <dl class="collection-stats">
      <div><dt>Original studies</dt><dd>{counts.original_studies}</dd></div>
      <div><dt>Directions</dt><dd>{counts.directions}</dd></div>
      <div><dt>Live references</dt><dd>{counts.live_lessons}</dd></div>
    </dl>
  </div>
</section>
<section class="band"><div class="section-inner">
<form class="filters" id="catalog-filters" role="search" aria-label="Filter studies">
  <div class="field"><label for="catalog-search">Search</label><input id="catalog-search" type="search" name="q" placeholder="onboarding, editorial, chart…" autocomplete="off"></div>
  <div class="field"><label for="filter-section">Direction</label><select id="filter-section" name="section"><option value="">All</option>{''.join(f'<option value="{esc(key)}">{esc(value.name)}</option>' for key, value in directions.items())}</select></div>
  <div class="field"><label for="filter-purpose">Purpose</label><select id="filter-purpose" name="purpose"><option value="">All</option>{''.join(f'<option value="{esc(value)}">{esc(value)}</option>' for value in purposes)}</select></div>
  <div class="field"><label for="filter-feeling">Feeling</label><select id="filter-feeling" name="feeling"><option value="">All</option>{''.join(f'<option value="{esc(value)}">{esc(value)}</option>' for value in feelings)}</select></div>
  <button type="button" id="catalog-reset">Reset</button>
</form>
<p class="catalog-count" id="catalog-count" role="status">{len(cards)} of {len(cards)} studies</p>
<noscript><p class="small-note">Filters need JavaScript. All {len(cards)} studies are shown.</p></noscript>
<ul class="gallery-grid">{''.join(cards)}</ul>
<p class="empty-state" id="catalog-empty" hidden>No study matches those filters.</p>
<p class="small-note">Counts come from catalogue records. The public live-reference collection stays open until real reviewed sources exist; no third-party screenshot is bundled.</p>
</div></section>"""
    write(OUT / "gallery.html", layout("Gallery", gallery_body, description="Original Cutline direction studies with filters.", current="Gallery", extra_scripts='<script src="assets/cutline-catalog.js"></script>'))

    # -- study pages ------------------------------------------------------
    for study_index, study_id in enumerate(studies):
        study = get_study(study_id)
        index = study_index + 1
        lead_direction = get_direction(study.candidates[0].direction_id)
        hero_style = (
            f"--study-surface:{lead_direction.colors.surface};"
            f"--study-ink:{lead_direction.colors.body};"
            f"--study-muted:{lead_direction.colors.muted};"
            f"--study-accent:{lead_direction.colors.action};"
            f"--study-border:{lead_direction.colors.border};"
        )
        preview_blocks = "".join(
            f'<div class="specimen"><p class="specimen-label"><span>{chr(65 + candidate_index)}</span>{esc(candidate.label)}</p>'
            f'{study_preview(study_id, candidate_index=candidate_index)}'
            f'<p class="specimen-note">{esc(candidate.rationale)} Reject when: {esc(candidate.reject_when)}</p></div>'
            for candidate_index, candidate in enumerate(study.candidates[:2])
        )
        candidate_notes = "".join(
            f"<li><strong>{esc(candidate.label)}</strong><span>{esc(candidate.rationale)}</span><em>Reject when: {esc(candidate.reject_when)}</em></li>"
            for candidate in study.candidates[:2]
        )
        direction_notes = "".join(
            f"<li><strong>{esc(get_direction(candidate.direction_id).name)}</strong><span>{esc(get_direction(candidate.direction_id).uses)}</span><em>Avoid: {esc(get_direction(candidate.direction_id).avoid)}</em></li>"
            for candidate in study.candidates[:2]
        )
        scene = render_visual(study, study.candidates[0], lead_direction).scene
        motion_line = (
            f"{scene.duration_ms} ms authored {scene.purpose.value} scene; reduced motion settles to {scene.reduced.mode}."
            if scene
            else "Static composition; compared as a still."
        )
        next_study = studies[(study_index + 1) % len(studies)]
        body = f"""
<section class="page-hero study-hero" style="{esc(hero_style)}">
  <div class="section-inner study-hero-inner">
    <div class="study-hero-main">
      <p class="eyebrow"><a href="../gallery.html">Gallery</a> / {esc(study.purpose.value)} / {index:02d}</p>
      <h1>{esc(study.headline)}</h1>
      <p class="hero-lede">{esc(study.summary)}</p>
    </div>
    <aside class="study-hero-ledger" aria-label="Study facts">
      <dl>
        <div><dt>Direction</dt><dd>{esc(lead_direction.name)}</dd></div>
        <div><dt>Purpose</dt><dd>{esc(study.purpose.value)}</dd></div>
        <div><dt>Evidence</dt><dd>{esc(study.evidence_kind.value)}</dd></div>
        <div><dt>Product</dt><dd>{esc(study.product)}</dd></div>
        <div><dt>Disclosure</dt><dd>{esc(study.disclosure or "Authored study.")}</dd></div>
      </dl>
    </aside>
  </div>
</section>
<section class="band study-specimens"><div class="section-inner">
  <div class="section-head"><div><p class="eyebrow">01 / Two candidates</p><h2>Same story, two devices.</h2></div><p class="section-lede">The copy, product facts and action are identical. The composition, illustration mechanism and motion sequence are not.</p></div>
  <div class="specimen-stack">{preview_blocks}</div>
</div></section>
<section class="band tint"><div class="section-inner">
  <div class="study-quote"><p class="eyebrow">02 / The lesson</p><blockquote>{esc(study.captions[0] if study.captions else study.summary)}</blockquote><p class="small-note">{esc(study.rejected_pattern)}</p></div>
  <div class="two-col" style="margin-top:clamp(2rem,4vw,3.5rem)">
    <div><p class="eyebrow">Why these two</p><h2>Different mechanisms.</h2><ul class="note-list">{candidate_notes}</ul></div>
    <div><p class="eyebrow">Direction notes</p><h2>What transfers.</h2><ul class="note-list">{direction_notes}</ul><p class="small-note">No external page was inspected for this record. The illustration and timings are authored.</p></div>
  </div>
  <dl class="fact-ledger">
    <div><dt>Motion</dt><dd>{esc(motion_line)}</dd></div>
    <div><dt>Mobile</dt><dd>{esc(lead_direction.composition_mobile)}</dd></div>
    <div><dt>Accessibility</dt><dd>{esc(lead_direction.uses)} The settled result is readable without motion.</dd></div>
    <div><dt>Fallback</dt><dd>{esc(lead_direction.fallback)}</dd></div>
    <div><dt>Rights</dt><dd>Original Cutline geometry and copy, Apache-2.0. No third-party media is bundled.</dd></div>
    <div><dt>Audience</dt><dd>{esc(", ".join(study.audience))}</dd></div>
  </dl>
</div></section>
<section class="band"><div class="section-inner"><p class="eyebrow">Continue</p><div class="next-row"><a class="text-action" href="../motion.html#{esc(study_id)}">Motion reference</a><a class="text-action" href="../demo/studies.html">Play the studies</a><a class="text-action" href="{esc(next_study)}.html">Next: {esc(get_study(next_study).product)}</a></div></div></section>"""
        write(OUT / "studies" / f"{study_id}.html", layout(study.headline, body, depth=1, description=study.summary, current="Gallery"))

    # -- motion index -----------------------------------------------------
    motion_rows = []
    animated = static_count = tracks_total = 0
    for study_id in studies:
        study = get_study(study_id)
        for candidate in study.candidates[:2]:
            direction = get_direction(candidate.direction_id)
            visual = render_visual(study, candidate, direction)
            scene = visual.scene
            number = len(motion_rows) + 1
            if scene:
                animated += 1
                tracks_total += len(scene.tracks)
                track_rows = "".join(
                    f'<tr><td><code>{esc(track.target)}</code></td><td>{esc(track.property)}</td><td>{track.start_ms} ms</td><td>{track.duration_ms} ms</td><td><code>{esc(track.ease)}</code></td></tr>'
                    for track in scene.tracks
                )
                detail = f"""
                  <p class="small-note">{esc(scene.reason)}</p>
                  <div class="table-wrap" tabindex="0" role="region" aria-label="Motion tracks"><table><thead><tr><th>Target</th><th>Property</th><th>Start</th><th>Duration</th><th>Ease</th></tr></thead><tbody>{track_rows}</tbody></table></div>
                  <p class="small-note">Trigger <code>{esc(scene.trigger.kind)}</code> · {scene.duration_ms} ms · interrupted by <code>{esc(scene.interruption)}</code> · replay <code>{esc(scene.replay)}</code> · reduced motion settles with 0 px travel.</p>"""
                meta = f"{scene.duration_ms} ms · {len(scene.tracks)} tracks"
                source = "animated"
            else:
                static_count += 1
                detail = '<p class="small-note">Static composition, compared as a still. No decorative entrance was added.</p>'
                meta = "static · no timeline"
                source = "static"
            search = " ".join([study.product, study.headline, candidate.label, candidate.treatment_id, direction.name, study.purpose.value, *study.desired_feeling])
            motion_rows.append(
                f"""
            <li class="motion-row" data-catalog-card data-search="{esc(search.lower())}" data-section="{esc(direction.id.value)}" data-purpose="{esc(study.purpose.value)}" data-feeling="{esc('|'.join(study.desired_feeling))}" data-source="{source}">
              <details>
                <summary><span class="motion-row-number">{number:02d}</span><span class="motion-row-main"><strong>{esc(study.product)} / {esc(candidate.label)}</strong><em>{esc(study.purpose.value)} · {esc(direction.name)} · {esc(candidate.treatment_id)}</em></span><span class="motion-row-meta">{esc(meta)}</span><span class="motion-row-toggle" aria-hidden="true"></span></summary>
                <div class="motion-row-body">
                  {detail}
                  <p class="small-note"><strong>Fallback:</strong> {esc(direction.fallback)}</p>
                  <p class="small-note"><strong>Evidence:</strong> authored by Cutline. No external site was measured.</p>
                  <a class="text-action" href="studies/{esc(study_id)}.html">Open the study</a>
                </div>
              </details>
            </li>"""
            )
    motion_body = f"""
<section class="page-hero motion-hero motion-hero-compact">
  <div class="section-inner motion-hero-inner">
    <div><p class="eyebrow">Motion reference</p><h1>Every timing has a reason and a fallback.</h1><p class="hero-lede">A compact index of every authored scene: trigger, duration, tracks, easing, interruption and reduced-motion result. Nothing here is a measurement of a reference site.</p></div>
    <dl class="motion-stats"><div><dt>Scenes</dt><dd>{len(motion_rows)}</dd></div><div><dt>Tracks</dt><dd>{tracks_total}</dd></div><div><dt>Observed</dt><dd>0</dd></div></dl>
  </div>
</section>
<section class="band"><div class="section-inner">
<form class="filters motion-filters" id="catalog-filters" role="search" aria-label="Filter motion scenes">
  <div class="field"><label for="catalog-search">Search</label><input id="catalog-search" type="search" name="q" placeholder="trace, gauge, onboarding…" autocomplete="off"></div>
  <div class="field"><label for="filter-section">Direction</label><select id="filter-section" name="section"><option value="">All</option>{''.join(f'<option value="{esc(key)}">{esc(value.name)}</option>' for key, value in directions.items())}</select></div>
  <div class="field"><label for="filter-purpose">Purpose</label><select id="filter-purpose" name="purpose"><option value="">All</option>{''.join(f'<option value="{esc(value)}">{esc(value)}</option>' for value in purposes)}</select></div>
  <div class="field"><label for="filter-source">Kind</label><select id="filter-source" name="source"><option value="">All</option><option value="animated">Animated</option><option value="static">Static</option></select></div>
  <button type="button" id="catalog-reset">Reset</button>
</form>
<p class="catalog-count" id="catalog-count" role="status">{len(motion_rows)} of {len(motion_rows)} scenes · {animated} animated · {static_count} static</p>
<noscript><p class="small-note">Filters need JavaScript. Every scene is listed and expandable.</p></noscript>
<ul class="motion-index">{''.join(motion_rows)}</ul>
<p class="empty-state" id="catalog-empty" hidden>No scene matches those filters.</p>
<p class="small-note">Start and duration are authored milliseconds, not browser measurements. Ease names map to the shared five-curve evaluator. A missing measurement stays unknown; a static scene is not a failed animation.</p>
</div></section>"""
    write(OUT / "motion.html", layout("Motion reference", motion_body, description="A compact index of authored motion scenes with reasons, timings and fallbacks.", current="Motion", extra_scripts='<script src="assets/cutline-catalog.js"></script>'))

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
        "shadcn-astro": ROOT / "docs" / "shadcn-astro.md",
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
        "shadcn-astro": "Astro + shadcn",
        "changelog": "Changelog",
        "status": "Build status",
        "release": "Release report",
    }
    doc_links = "".join(
        f'<li{" class=\"feature\"" if key == "quickstart" else ""}><a href="{esc(key)}.html"><strong>{esc(doc_titles[key])}</strong><span>{esc(_doc_blurb(key))}</span></a></li>'
        for key in doc_sources
        if key != "index"
    )
    index_body = f"""
<section class="page-hero"><div class="section-inner"><p class="eyebrow">Documentation</p><h1>Everything needed to run it.</h1><p class="hero-lede">Source installation, the complete CLI and MCP surface, provider and privacy boundaries, contribution rules and the honest build status.</p></div></section>
<section class="band"><div class="section-inner"><ul class="doc-index">{doc_links}</ul></div></section>"""
    write(OUT / "docs" / "index.html", layout(doc_titles["index"], index_body, depth=1, description="Cutline documentation index.", current="Docs"))
    for key, source in doc_sources.items():
        if key == "index":
            continue
        assert source is not None
        text = source.read_text(encoding="utf-8")
        first_heading = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        if first_heading:
            text = text[: first_heading.start()] + text[first_heading.end():]
        toc: list[dict[str, Any]] = []
        rendered = markdown(text, toc)
        rail_links = "".join(
            f'<li><a href="{other}.html"{" aria-current=\"page\"" if other == key else ""}>{esc(doc_titles[other])}</a></li>'
            for other in doc_sources
            if other != "index"
        )
        toc_html = ""
        toc_rows = [row for row in toc if 2 <= row["level"] <= 3]
        if toc_rows:
            toc_html = '<p class="mini-label rail-label">On this page</p><nav aria-label="On this page"><ul class="rail-toc">' + "".join(
                f'<li class="level-{row["level"]}"><a href="#{esc(row["id"])}">{esc(row["title"])}</a></li>'
                for row in toc_rows
            ) + "</ul></nav>"
        body = f"""
<section class="page-hero doc-hero"><div class="section-inner"><p class="eyebrow"><a href="index.html">Docs</a> / {esc(key)}</p><h1>{esc(doc_titles[key])}</h1><p class="small-note">{esc(_doc_blurb(key))}</p></div></section>
<section class="band"><div class="docs-layout">
  <aside class="docs-rail" aria-label="Documentation">
    <a class="rail-home" href="index.html">All documentation</a>
    <nav aria-label="Documentation pages"><ul>{rail_links}</ul></nav>
    {toc_html}
  </aside>
  <article class="reading docs-reading">{rendered}</article>
</div></section>"""
        write(OUT / "docs" / f"{key}.html", layout(doc_titles[key], body, depth=1, description=_doc_blurb(key), current="Docs"))

    # -- 404 and redirects ------------------------------------------------
    write(
        OUT / "404.html",
        layout(
            "Not found",
            '<section class="page-hero error-hero"><div class="section-inner"><p class="eyebrow">404 / Not found</p><h1>That page was cut.</h1><p class="hero-lede">The address does not exist in this build. Return to the product site, browse the gallery, or read the quick start.</p><div class="hero-actions"><a class="button" href="index.html">Back to the site <span class="arrow" aria-hidden="true">→</span></a><a class="text-action" href="gallery.html">Browse the gallery</a></div></div></section>',
            description="Not found.",
        ),
    )
    write(OUT / "robots.txt", "User-agent: *\nAllow: /\nSitemap: https://ravaniroshan.github.io/cutline/sitemap.xml\n")
    base_url = "https://ravaniroshan.github.io/cutline/"
    sitemap_pages = sorted(path.relative_to(OUT).as_posix() for path in OUT.rglob("*.html"))
    write(
        OUT / "sitemap.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{base_url}{esc(page)}</loc></url>\n" for page in sitemap_pages)
        + "</urlset>\n",
    )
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
        "shadcn-astro": "Use Cutline's exported shadcn/Tailwind v4 tokens in an Astro project.",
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
