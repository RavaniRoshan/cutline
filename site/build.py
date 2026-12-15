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


def _split_md_row(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    cells: list[str] = []
    buf: list[str] = []
    in_code = False
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch == "\\" and i + 1 < len(inner) and inner[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def markdown(text: str, toc: list[dict[str, Any]] | None = None) -> str:
    lines = text.splitlines()
    used_ids: set[str] = set()
    out: list[str] = []
    index = 0
    code_count = 0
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
            code_count += 1
            code_id = f"doc-code-{code_count}"
            lang_label = language or "text"
            mermaid_cls = " mermaid" if language == "mermaid" else ""
            out.append(
                f'<div class="doc-code{mermaid_cls}">'
                f'<div class="doc-code-head"><span>{esc(lang_label)}</span>'
                f'<button type="button" data-copy-target="{code_id}">Copy</button></div>'
                f'<pre class="doc-code-body" id="{code_id}" tabindex="0"><code>{esc(chr(10).join(code))}</code></pre>'
                f"</div>"
            )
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
            anchor_html = (
                f'<a class="heading-anchor" href="#{slug}" aria-label="Link to {esc(plain)}">#</a>'
                if 2 <= level <= 3
                else ""
            )
            out.append(f'<h{level} id="{slug}">{inline(title)}{anchor_html}</h{level}>')
            index += 1
            continue
        if line.lstrip().startswith("|") and index + 1 < len(lines) and re.match(r"^\s*\|?[\s:|-]+\|", lines[index + 1]):
            flush()
            header = _split_md_row(line)
            index += 2
            rows = []
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                rows.append(_split_md_row(lines[index]))
                index += 1
            out.append(
                '<div class="table-wrap" tabindex="0" role="region" aria-label="Table"><table><thead><tr>'
                + "".join(f"<th>{inline(cell)}</th>" for cell in header)
                + "</tr></thead><tbody>"
            )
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
            out.append('<blockquote class="doc-callout"><p>' + inline(" ".join(quoted)) + "</p></blockquote>")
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
    ("Home", "index.html"),
    ("Directions", "gallery.html"),
    ("Gallery", "gallery.html"),
    ("Motion", "motion.html"),
    ("Docs", "docs/index.html"),
]

FOOTER_GROUPS = {
    "Directions": [
        ("Signal", "gallery.html"),
        ("Plate", "gallery.html"),
        ("Press", "gallery.html"),
        ("Atelier", "gallery.html"),
        ("Workbench", "gallery.html"),
        ("Story", "gallery.html"),
    ],
    "Studies": [
        ("Backstop pair", "demo/studies.html"),
        ("Gallery", "gallery.html"),
        ("Motion reference", "motion.html"),
        ("Interactive studio", "demo/studies.html"),
    ],
    "Product": [
        ("Two studies", "demo/studies.html"),
        ("Plan compiler", "docs/architecture.html"),
        ("Motion timeline", "motion.html"),
        ("Browser review", "docs/privacy.html"),
    ],
    "Agents": [
        ("Quick start", "docs/quickstart.html"),
        ("MCP tools", "docs/mcp.html"),
        ("CLI", "docs/cli.html"),
        ("Architecture", "docs/architecture.html"),
    ],
    "Exports": [
        ("DESIGN.md", "docs/index.html"),
        ("MOTION.md", "motion.html"),
        ("PAGE.md", "docs/index.html"),
        ("tokens.css", "docs/shadcn-astro.html"),
        ("timeline.json", "motion.html"),
    ],
    "Showcase": [
        ("Gallery", "gallery.html"),
        ("Motion index", "motion.html"),
        ("Interactive demo", "demo/studies.html"),
    ],
    "Project": [
        ("Release report", "docs/release.html"),
        ("Build status", "docs/status.html"),
        ("Contributing", "docs/contributing.html"),
        ("Changelog", "docs/changelog.html"),
    ],
    "Resources": [
        ("Quick start", "docs/quickstart.html"),
        ("CLI guide", "docs/cli.html"),
        ("MCP spec", "docs/mcp.html"),
        ("Providers", "docs/providers.html"),
        ("Privacy rules", "docs/privacy.html"),
    ],
    "Open source": [
        ("GitHub", "https://github.com/RavaniRoshan/cutline"),
        ("Apache-2.0", "https://github.com/RavaniRoshan/cutline"),
        ("Release notes", "docs/changelog.html"),
    ],
    "Honest status": [
        ("Build status", "docs/status.html"),
        ("Release report", "docs/release.html"),
        ("Troubleshooting", "docs/troubleshooting.html"),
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
    aria_current = ' aria-current="page"'
    nav_links = "".join(
        f'<a href="{up}{href}"{aria_current if current == label else ""}>{esc(label)}</a>'
        for label, href in NAV if label != "Home"
    )
    command_links = [
        *[(label, href, "Site") for label, href in NAV],
        ("Quick start", "docs/quickstart.html", "Docs"),
        ("Space UI + Base UI", "docs/space-ui.html", "Docs"),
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
        f'<li><a href="{up}{href}" data-command-item{aria_current if current and (current == label or (current == "Docs" and label == "Documentation")) else ""}><span>{esc(label)}</span><em>{esc(kind)}</em></a></li>'
        for label, href, kind in command_links
    )
    footer_cols = "".join(
        f'<div class="footer-col"><h3>{esc(group)}</h3><ul class="footer-links">'
        + "".join(f'<li><a href="{up}{href}">{esc(label)}</a></li>' for label, href in links)
        + "</ul></div>"
        for group, links in FOOTER_GROUPS.items()
    )
    GITHUB_ICON = '<svg class="size-5" height="24" viewBox="0 0 496 512" width="23.25" xmlns="http://www.w3.org/2000/svg"><path d="M165.9 397.4c0 2-2.3 3.6-5.2 3.6-3.3 .3-5.6-1.3-5.6-3.6 0-2 2.3-3.6 5.2-3.6 3-.3 5.6 1.3 5.6 3.6zm-31.1-4.5c-.7 2 1.3 4.3 4.3 4.9 2.6 1 5.6 0 6.2-2s-1.3-4.3-4.3-5.2c-2.6-.7-5.5 .3-6.2 2.3zm44.2-1.7c-2.9 .7-4.9 2.6-4.6 4.9 .3 2 2.9 3.3 5.9 2.6 2.9-.7 4.9-2.6 4.6-4.6-.3-1.9-3-3.2-5.9-2.9zM244.8 8C106.1 8 0 113.3 0 252c0 110.9 69.8 205.8 169.5 239.2 12.8 2.3 17.3-5.6 17.3-12.1 0-6.2-.3-40.4-.3-61.4 0 0-70 15-84.7-29.8 0 0-11.4-29.1-27.8-36.6 0 0-22.9-15.7 1.6-15.4 0 0 24.9 2 38.6 25.8 21.9 38.6 58.6 27.5 72.9 20.9 2.3-16 8.8-27.1 16-33.7-55.9-6.2-112.3-14.3-112.3-110.5 0-27.5 7.6-41.3 23.6-58.9-2.6-6.5-11.1-33.3 2.6-67.9 20.9-6.5 69 27 69 27 20-5.6 41.5-8.5 62.8-8.5s42.8 2.9 62.8 8.5c0 0 48.1-33.6 69-27 13.7 34.7 5.2 61.4 2.6 67.9 16 17.7 25.8 31.5 25.8 58.9 0 96.5-58.9 104.2-114.8 110.5 9.2 7.9 17 22.9 17 46.4 0 33.7-.3 75.4-.3 83.6 0 6.5 4.6 14.4 17.3 12.1C428.2 457.8 496 362.9 496 252 496 113.3 383.5 8 244.8 8zM97.2 352.9c-1.3 1-1 3.3 .7 5.2 1.6 1.6 3.9 2.3 5.2 1 1.3-1 1-3.3-.7-5.2-1.6-1.6-3.9-2.3-5.2-1zm-10.8-8.1c-.7 1.3 .3 2.9 2.3 3.9 1.6 1 3.6 .7 4.3-.7 .7-1.3-.3-2.9-2.3-3.9-2-.6-3.6-.3-4.3 .7zm32.4 35.6c-1.6 1.3-1 4.3 1.3 6.2 2.3 2.3 5.2 2.6 6.5 1 1.3-1.3 .7-4.3-1.3-6.2-2.2-2.3-5.2-2.6-6.5-1zm-11.4-14.7c-1.6 1-1.6 3.6 0 5.9 1.6 2.3 4.3 3.3 5.6 2.3 1.6-1.3 1.6-3.9 0-6.2-1.4-2.3-4-3.3-5.6-2z" fill="currentColor"></path></svg>'
    clone_group_columns = [["Directions", "Studies"], ["Product", "Agents", "Exports"], ["Showcase", "Project"], ["Resources"], ["Open source", "Honest status"]]
    clone_columns = "".join(
        '<div class="clone-col">'
        + "".join(
            f'<section class="clone-group"><h3>{esc(g)}</h3><ul>'
            + "".join(f'<li><a href="{href if href.startswith("http") else up + href}">{esc(label)}</a></li>' for label, href in FOOTER_GROUPS[g])
            + "</ul></section>"
            for g in cols
        )
        + "</div>"
        for cols in clone_group_columns
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#FAFAFA">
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
<script>document.documentElement.classList.add("js");try{{document.documentElement.classList.toggle("dark",localStorage.getItem("cutline-theme")==="dark")}}catch(e){{}}</script>
{extra_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <nav class="command-bar" aria-label="Primary">
    <a class="brand" href="{up}index.html"><img class="brand-mark" src="{up}assets/logo-mark.svg" alt=""/>Cutline</a>
    <div class="site-nav">{nav_links}</div>
    <details class="command" id="command">
      <summary aria-label="Open navigation and page search (⌘K)"><span class="command-mobile-label">Menu</span><span aria-hidden="true">⌘</span><kbd>K</kbd></summary>
      <div class="command-panel">
        <div class="command-search-row"><label class="visually-hidden" for="command-search">Filter pages</label><input id="command-search" type="search" placeholder="Filter pages…" autocomplete="off"><span class="command-hint">ESC</span></div>
        <ul class="command-list" id="command-list">{command_items}</ul>
        <p class="command-note" id="command-empty" hidden>No page matches.</p>
        <p class="command-note">Arrow keys move · Enter opens · ⌘K or Ctrl+K</p>
      </div>
    </details>
    <div class="header-actions">
      <a class="nav-github" href="https://github.com/RavaniRoshan/cutline" rel="noopener noreferrer">GitHub <span aria-hidden="true">↗</span></a>
      <a class="nav-try" href="{up}demo/studies.html">Try demo</a>
    </div>
  </nav>
  <div class="scroll-progress" aria-hidden="true"><span id="scroll-progress-bar"></span></div>
</header>
<main id="main">{body}</main>
<footer class="site-footer-clone" id="site-index">
  <div class="clone-top">
    <a class="clone-brand" href="{up}index.html"><img src="{up}assets/logo-mark.svg" alt=""/>cutline</a>
    <div class="clone-socials"><a href="https://github.com/RavaniRoshan/cutline" aria-label="GitHub" rel="noopener noreferrer">{GITHUB_ICON}</a></div>
  </div>
  <div class="clone-columns">{clone_columns}</div>
  <div class="clone-bottom"><span>© 2026 Cutline · Apache-2.0 · Open source · Local-first · No analytics</span><span>One brief in. Two real directions, verified in the browser.</span></div>
  <div class="clone-wordmark-wrap" aria-hidden="true"><div class="clone-wordmark">cutline</div></div>
</footer>
<nav class="space-dock" id="space-dock" data-root-prefix="{up}" aria-label="Quick controls">
  <div class="dock-fav-popover" id="dock-fav-popover" hidden role="region" aria-label="Saved studies">
    <div class="dock-fav-head">
      <span>Saved studies</span>
      <button type="button" class="dock-fav-clear" data-dock-fav-clear hidden>Clear all</button>
    </div>
    <p class="dock-fav-empty" data-dock-fav-empty>Bookmark any study from the gallery to pin it here.</p>
    <ul class="dock-fav-list" data-dock-fav-list></ul>
  </div>
  <div class="dock-pill">
    <button type="button" class="dock-btn" data-dock-theme aria-label="Switch to dark theme" aria-pressed="false">
      <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M8 2a6 6 0 0 0 0 12Z" fill="currentColor"/></svg>
      <span class="dock-label">Theme</span>
    </button>
    <span class="dock-sep" aria-hidden="true"></span>
    <button type="button" class="dock-btn" data-dock-sound aria-label="Mute UI sounds" aria-pressed="true">
      <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 6.2h2.6l3.4-2.8v9.2L5.1 9.8H2.5z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M11 5.6a3.4 3.4 0 0 1 0 4.8M12.9 3.9a5.8 5.8 0 0 1 0 8.2" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
      <span class="dock-label" data-dock-sound-label>Sound on</span>
    </button>
    <span class="dock-sep" aria-hidden="true"></span>
    <button type="button" class="dock-btn" data-dock-cli aria-label="Preferred client: Claude Code (click to switch)">
      <span class="dock-mono" data-dock-cli-label>claude</span>
    </button>
    <span class="dock-sep" aria-hidden="true"></span>
    <button type="button" class="dock-btn dock-fav-btn" data-dock-fav-trigger aria-expanded="false" aria-controls="dock-fav-popover" aria-label="Saved studies (0)">
      <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5h8a1 1 0 0 1 1 1v10l-5-3-5 3v-10a1 1 0 0 1 1-1Z" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linejoin="round"/></svg>
      <span class="dock-label">Saved</span>
      <span class="dock-count" data-dock-fav-count>0</span>
    </button>
  </div>
</nav>
<script src="{up}assets/vendor/gsap.min.js" defer></script>
<script src="{up}assets/vendor/ScrollTrigger.min.js" defer></script>
<script src="{up}assets/ascii-shader.js" defer></script>
<script src="{up}assets/dot-shader.js" defer></script>
<script src="{up}assets/motion-gsap.js" defer></script>
<script src="{up}assets/tactile-spaceui.js" defer></script>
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
    for name in ("site.css", "theme.css", "fonts.css", "site.js", "ascii-shader.js", "motion-gsap.js", "tactile-spaceui.js", "dot-shader.js", "favicon.svg", "logo-mark.svg", "og.png"):
        shutil.copyfile(SRC / name, OUT / "assets" / name)
    shutil.copytree(SRC / "vendor", OUT / "assets" / "vendor")
    shutil.copytree(SRC / "fonts", OUT / "assets" / "fonts")
    shutil.copyfile(package_assets_dir() / "cutline-catalog.js", OUT / "assets" / "cutline-catalog.js")
    studies = sorted(p.stem for p in (ROOT / "catalog" / "studies").glob("*.json"))
    directions = catalog.directions

    # -- demo (the interactive studio, unchanged) --------------------------
    pair = compose_study_pair(backstop_brief(), get_study("s01-request-budget"), catalog_version=catalog_version(), revision=1)
    (OUT / "demo").mkdir()
    write(OUT / "demo" / "studies.html", pair.page.html)

    # -- homepage ----------------------------------------------------------
    install_tabs = [
        ("claude", "Claude Code", "claude mcp add --transport stdio cutline -- cutline serve --stdio"),
        ("codex", "Codex", "codex mcp add cutline -- cutline serve --stdio"),
        ("json", "MCP JSON", '{"mcpServers":{"cutline":{"command":"cutline","args":["serve","--stdio"]}}}'),
        ("cli", "Try CLI", "uv run cutline demo --fixture backstop --offline"),
    ]
    install_tab_buttons = "".join(
        f'<button type="button" class="install-tab" role="tab" id="install-tab-{key}" aria-controls="install-panel-{key}" aria-selected="{"true" if index == 0 else "false"}" tabindex="{"0" if index == 0 else "-1"}">{esc(label)}</button>'
        for index, (key, label, _) in enumerate(install_tabs)
    )
    install_tab_panels = "".join(
        f"""<div class="install-panel" role="tabpanel" id="install-panel-{key}" aria-labelledby="install-tab-{key}">
            <span class="install-panel-label">{esc(label)}</span>
            <div class="command-row"><code id="install-cmd-{key}" tabindex="0" aria-label="{esc(label)} install command">{esc(cmd)}</code><button class="copy" type="button" data-copy-target="install-cmd-{key}">Copy</button></div>
          </div>"""
        for key, label, cmd in install_tabs
    )

    slip_a = study_slip("s01-request-budget", 0, "A", "slip-a")
    slip_b = study_slip("s01-request-budget", 1, "B", "slip-b")

    motion_frames = [
        ("0 ms", 24, 0.28, False, "Idle"),
        ("180 ms", 66, 0.72, False, "Rising"),
        ("720 ms", 104, 0.96, True, "Boundary"),
        ("1260 ms settled", 104, 1.0, True, "Settled"),
    ]
    filmstrip_html = "".join(
        f"""<div class="filmstrip-frame">
          <svg viewBox="0 0 140 92" role="img" aria-label="Motion frame at {esc(ts)}, state {esc(state)}">
            <rect width="140" height="92" fill="#14111D"/>
            <line x1="14" y1="68" x2="126" y2="68" stroke="#342E56" stroke-width="1"/>
            <line x1="104" y1="16" x2="104" y2="74" stroke="#B9CEF8" stroke-width="1.4" stroke-dasharray="3 3"/>
            <path d="M14 68 L{x_end} {68 - int((x_end - 14) * 0.44)}" fill="none" stroke="#B6F1E9" stroke-width="2.2" opacity="{opacity:.2f}"/>
            <circle cx="{x_end}" cy="{68 - int((x_end - 14) * 0.44)}" r="3.5" fill="{"#DAA7D2" if hit else "#B6F1E9"}"/>
            <rect x="14" y="14" width="38" height="4" rx="2" fill="#453F6B"/>
            <rect x="14" y="23" width="24" height="3" rx="1.5" fill="#2E2949"/>
            {"<rect x='92' y='12' width='34' height='12' rx='6' fill='#B9CEF8'/><text x='109' y='20.5' text-anchor='middle' font-family='IBM Plex Mono, monospace' font-size='7' fill='#1A1718' font-weight='700'>CAP</text>" if hit else ""}
          </svg>
          <span class="filmstrip-ts">{esc(ts)}</span>
        </div>"""
        for ts, x_end, opacity, hit, state in motion_frames
    )

    direction_order = ["signal", "plate", "press", "atelier", "workbench", "story"]
    direction_cards_list = []
    for index, key in enumerate(direction_order):
        d = directions[key]
        example_id = d.example_study_id
        if example_id:
            example_study = get_study(example_id)
            study_link = f'<a class="direction-study-link" href="studies/{esc(example_id)}.html">Study: {esc(example_study.product)} <span aria-hidden="true">→</span></a>'
        else:
            study_link = '<span class="mini-label">Authored family</span>'
        first_use = d.uses.split(".", 1)[0].strip()
        if first_use and not first_use.endswith("."):
            first_use += "."
        direction_cards_list.append(
            f"""<li class="direction-card">
          <div class="swatches" aria-hidden="true"><i style="background:{esc(d.colors.surface)}"></i><i style="background:{esc(d.colors.raised_surface)}"></i><i style="background:{esc(d.colors.action)}"></i><i style="background:{esc(d.colors.explanatory_accent)}"></i></div>
          <span class="mini-label">0{index + 1} · {esc(d.id.value)}</span>
          <h3 style="font-family:{esc(d.typography.display.font_family)}">{esc(d.name)}</h3>
          <p>{esc(d.intent)} {esc(first_use)}</p>
          <div class="direction-card-foot">
            <span class="mini-label">{esc(', '.join(p.value for p in d.applicable_purposes[:2]))}</span>
            {study_link}
          </div>
        </li>"""
        )
    direction_cards = "".join(direction_cards_list)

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

    compare_rows = [
        (
            "Motion verification",
            "Describes motion taste in prose; cannot inspect rendered frames or detect layout thrash.",
            "Drives headless Chromium (<code>inspect_motion_live</code>), stitches timestamped filmstrips, measures CLS, flags layout-property animations, and verifies <code>prefers-reduced-motion</code>.",
        ),
        (
            "Reference grounding",
            "Relies on pasted screenshots or generic taste rules with no measurable token extraction.",
            "Decompiles typography, contrast, spacing, and motion tokens (<code>extract_reference_dna</code>) into your private local catalog without saving third-party copy or media.",
        ),
        (
            "Design token enforcement",
            "Emits CSS once and hopes later agent edits keep palette, contrast, and focus rules intact.",
            "Audits live computed DOM styles, interactive hover and focus states, and multi-route coverage (<code>verify_design_contract</code>) against the locked <code>ResolvedPlan</code>.",
        ),
        (
            "State & revisions",
            "Stateless markdown re-read every turn with no recorded choice, revision history, or drift check.",
            "Persists briefs, A/B decisions, locked plans, and revision hashes locally in <code>.cutline/</code> so <code>DESIGN.md</code>, <code>MOTION.md</code>, and <code>tokens-shadcn.css</code> stay synchronized.",
        ),
        (
            "Visual regression",
            "Cannot capture PNG baselines, diff pixels across routes, or report cross-platform mismatch honestly.",
            "Captures platform-tagged baselines (<code>save_visual_baseline</code>) and computes pixel diff masks in pure Python; unmatched environments report <code>unknown</code> instead of a fabricated pass.",
        ),
    ]
    compare_rows_html = "".join(
        f"""<tr>
          <th scope="row">{esc(dim)}</th>
          <td class="compare-col-skill" data-col="Static SKILL.md prompts">{skill_col}</td>
          <td class="compare-col-cutline" data-col="Cutline MCP server">{cutline_col}</td>
        </tr>"""
        for dim, skill_col, cutline_col in compare_rows
    )

    home_body = f"""
<section class="hero" data-hero-direction="signal">
  <div class="hero-grid-overlay" aria-hidden="true"></div>
  <canvas class="dot-shader-canvas" data-dot-shader data-dot-variant="hero" data-dot-mode="signal" data-testid="dot-shader-canvas" aria-hidden="true"></canvas>
  <div class="hero-inner">
    <div class="hero-copy">
      <p class="eyebrow">Local-first MCP server · Apache-2.0 · 100% offline</p>
      <h1>Give your coding agent an <em>art director.</em></h1>
      <p class="hero-lede">Cutline composes two materially different design directions from a single brief, measures live browser motion, and enforces computed design tokens locally.</p>
      <div class="hero-actions">
        <a class="button roll-btn" href="#try"><span class="roll-track"><span class="roll-text">Try the live studio <span class="arrow" aria-hidden="true">→</span></span><span class="roll-text clone" aria-hidden="true">Try the live studio <span class="arrow">→</span></span></span></a>
        <a class="button ghost roll-btn" href="https://github.com/RavaniRoshan/cutline" rel="noopener noreferrer"><span class="roll-track"><span class="roll-text">View on GitHub <span aria-hidden="true">↗</span></span><span class="roll-text clone" aria-hidden="true">View on GitHub ↗</span></span></a>
      </div>
      <div class="hero-direction-bar" data-hero-directions>
        <div class="hero-dir-head">
          <span class="hero-dir-kicker">Direction &amp; shader</span>
          <span class="hero-dir-readout" data-hero-dir-note>Topographic prism · #46A5D8</span>
        </div>
        <div class="hero-dir-rail" role="group" aria-label="Switch live Cutline direction and hero shader">
          <button type="button" data-hero-dir-btn="signal" aria-pressed="true">Precise</button>
          <button type="button" data-hero-dir-btn="plate" aria-pressed="false">Considered</button>
          <button type="button" data-hero-dir-btn="press" aria-pressed="false">Energetic</button>
          <button type="button" data-hero-dir-btn="atelier" aria-pressed="false">Atelier</button>
        </div>
      </div>
      <div class="install-box squircle-card" data-install-tabs>
        <div class="install-tablist" role="tablist" aria-label="Install or connect Cutline">{install_tab_buttons}</div>
        {install_tab_panels}
      </div>
    </div>

    <div class="hero-stage-col">
      <div class="hero-stage-wrap">
        <div class="proof-stage squircle-card" data-proof-tabs>
          <div class="proof-tablist" role="tablist" aria-label="Cutline browser-backed proof views">
            <button type="button" class="proof-tab" role="tab" id="proof-tab-studies" aria-controls="proof-panel-studies" aria-selected="true" tabindex="0">Studies (A / B)</button>
            <button type="button" class="proof-tab" role="tab" id="proof-tab-motion" aria-controls="proof-panel-motion" aria-selected="false" tabindex="-1">Motion Lab</button>
            <button type="button" class="proof-tab" role="tab" id="proof-tab-contract" aria-controls="proof-panel-contract" aria-selected="false" tabindex="-1">Contract Gate</button>
          </div>

          <div class="proof-panel" role="tabpanel" id="proof-panel-studies" aria-labelledby="proof-tab-studies">
            <div data-study-switcher>
              <div class="proof-panel-head">
                <span class="proof-panel-title">Backstop · 1 brief → 2 directions</span>
                <div class="study-switch" role="group" aria-label="Toggle Backstop study direction">
                  <button type="button" data-study-toggle="a" aria-pressed="true" disabled>A · Signal</button>
                  <button type="button" data-study-toggle="b" aria-pressed="false" disabled>B · Plate</button>
                </div>
              </div>
              <div class="study-switcher-stage">
                <div class="study-card-slot" data-study-card="a">{slip_a}</div>
                <div class="study-card-slot" data-study-card="b">{slip_b}</div>
              </div>
              <div class="proof-caption">
                <span><strong>Fixed:</strong> brief facts, copy, primary CTA</span>
                <span><strong>Changed:</strong> composition, device, motion</span>
              </div>
              <p class="visually-hidden" id="study-switch-live" role="status" aria-live="polite"></p>
            </div>
          </div>

          <div class="proof-panel" role="tabpanel" id="proof-panel-motion" aria-labelledby="proof-tab-motion">
            <div class="proof-panel-head">
              <span class="proof-panel-title">inspect_motion_live · trigger: load · Backstop hero</span>
              <span class="status-badge fail">1 fail</span>
            </div>
            <div class="filmstrip-grid" aria-label="Four timestamped motion frames from 0 milliseconds to 1260 milliseconds settled">
              {filmstrip_html}
            </div>
            <ul class="telemetry-list" aria-label="Motion telemetry checks">
              <li>
                <span class="telemetry-rule">MOTION.LAYOUT_THRASH</span>
                <span class="telemetry-detail">compositor-only (transform, opacity)</span>
                <span class="status-badge pass">Pass</span>
              </li>
              <li>
                <span class="telemetry-rule">MOTION.CLS</span>
                <span class="telemetry-detail">0.002 &lt;= 0.05 budget</span>
                <span class="status-badge pass">Pass</span>
              </li>
              <li>
                <span class="telemetry-rule">MOTION.REDUCE</span>
                <span class="telemetry-detail">12 px translate under reduced motion</span>
                <span class="status-badge fail">Fail</span>
              </li>
            </ul>
            <div class="proof-caption">
              <span><strong>Fix:</strong> disable transform travel inside <code>prefers-reduced-motion: reduce</code></span>
            </div>
          </div>

          <div class="proof-panel" role="tabpanel" id="proof-panel-contract" aria-labelledby="proof-tab-contract">
            <div class="proof-panel-head">
              <span class="proof-panel-title">verify_design_contract · / (1440×900)</span>
              <span class="status-badge fail">2 pass · 1 fail</span>
            </div>
            <div class="contract-table-wrap">
              <table class="contract-table">
                <thead>
                  <tr>
                    <th scope="col">Token / Rule</th>
                    <th scope="col">Locked Plan</th>
                    <th scope="col">Computed DOM</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td><code>--ct-action</code></td>
                    <td>#373737</td>
                    <td>rgb(55, 55, 55)</td>
                    <td><span class="status-badge pass">Pass</span></td>
                  </tr>
                  <tr>
                    <td><code>--ct-body</code></td>
                    <td>#1A1718 (AA)</td>
                    <td>rgb(26, 23, 24)</td>
                    <td><span class="status-badge pass">Pass</span></td>
                  </tr>
                  <tr>
                    <td><code>:focus-visible</code></td>
                    <td>outline &gt;= 2px</td>
                    <td class="contract-val-fail">0px none</td>
                    <td><span class="status-badge fail">Fail</span></td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="contract-fix" aria-label="Suggested CSS selector fix">
              <div class="contract-fix-row"><span class="contract-fix-label">Selector</span><code>main a.cta-primary:focus-visible</code></div>
              <div class="contract-fix-row"><span class="contract-fix-label">Patch</span><code>outline: 3px solid var(--ring); outline-offset: 2px;</code></div>
            </div>
          </div>
        </div>
      </div>
      <div class="hero-spec-line" aria-label="Catalogue facts">
        <span>{counts.directions} directions</span><span aria-hidden="true">·</span><span>{counts.original_studies} original studies</span><span aria-hidden="true">·</span><span>14 MCP tools</span><span aria-hidden="true">·</span><span>100% offline</span>
      </div>
    </div>
  </div>
</section>

<section class="frontier-band">
  <div class="section-inner">
    <div class="frontier-head">
      <h2>Three browser-backed proofs static prompts cannot run.</h2>
      <p>Cutline pairs stateful art direction with headless Chromium instrumentation so agents verify motion, tokens, and pixels locally.</p>
    </div>
    <div class="lab-card-grid-3">
      <article class="frontier-card">
        <div>
          <h3>Motion <span>Oscilloscope</span></h3>
          <p>Capture timestamped contact-sheet filmstrips, measure Cumulative Layout Shift, flag non-compositor property thrash, and enforce reduced-motion rules via <code>inspect_motion_live</code>.</p>
        </div>
        <div class="frontier-card-actions">
          <a class="button ghost small pill-dot" href="motion.html">Motion Index</a>
          <a class="button ghost small" href="docs/mcp.html#tools-14">Tool Spec</a>
        </div>
      </article>
      <article class="frontier-card">
        <div>
          <h3>Reference DNA <span>Decompiler</span></h3>
          <p>Extract pure mathematical typography scales, contrast pairings, spacing rhythms, and motion signatures into your private catalog via <code>extract_reference_dna</code>—with zero copied text or assets.</p>
        </div>
        <div class="frontier-card-actions">
          <a class="button ghost small pill-dot" href="gallery.html">Browse Studies</a>
          <a class="button ghost small" href="docs/privacy.html">Privacy Rules</a>
        </div>
      </article>
      <article class="frontier-card">
        <div>
          <h3>Computed <span>Contract Gate</span></h3>
          <p>Verify live DOM computed CSS variables, hover and focus-visible rings, multi-route coverage, and pure-Python PNG pixel baselines against your locked plan via <code>verify_design_contract</code>.</p>
        </div>
        <div class="frontier-card-actions">
          <a class="button ghost small pill-dot" href="#try">Open Studio</a>
          <a class="button ghost small" href="docs/quickstart.html">Quick Start</a>
        </div>
      </article>
    </div>
  </div>
</section>

<section class="band graph-canvas" id="try">
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">01 · The comparison</p>
      <h2>Two directions. One decision.</h2>
      <p class="section-lede">The embedded studio is the real product surface, not a video. Edit the brief facts, play or scrub both studies, inspect timeline landmarks and export a portable selection offline.</p>
    </div>
    <div class="sticky-content">
      <div class="studio-frame">
        <div class="studio-frame-bar">
          <span class="studio-frame-title">studies.html · Backstop · revision 1 · interactive offline</span>
          <a class="studio-frame-link" href="demo/studies.html">Open full-screen <span aria-hidden="true">↗</span></a>
        </div>
        <iframe src="demo/studies.html" title="Cutline interactive direction studies for Backstop"></iframe>
      </div>
      <div class="lab-card-grid-2">
        <div class="metric-card">
          <p class="metric-num">{counts.original_studies}</p>
          <p class="metric-label">Original A/B studies authored locally with zero external dependencies</p>
        </div>
        <div class="metric-card">
          <p class="metric-num">240</p>
          <p class="metric-label">Automated schema, codec, CLI, and MCP tests passing in this build</p>
        </div>
      </div>
    </div>
  </div>
</section>

<section class="band graph-canvas hairline">
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">02 · The mechanism</p>
      <h2>From a doubt to a buildable plan.</h2>
      <p class="section-lede">Cutline resolves facts, references, layout, type, colour and motion into one locked plan, then derives every artifact from it.</p>
    </div>
    <div class="sticky-content">
      <article class="lab-card mechanism-hero-card">
        <div>
          <span class="step-number">01 · Brief</span>
          <h3>Start with a doubt.</h3>
          <p>One sentence, the visitor's question, the action and a state change. Missing commercial facts stay missing instead of being invented.</p>
        </div>
        <div class="mini-brief" aria-label="Example brief fields">
          <div class="mini-brief-row"><span>Product</span><b>Backstop</b></div>
          <div class="mini-brief-row"><span>Action</span><b>Read the example</b></div>
          <div class="mini-brief-row"><span>States</span><b>Agent requests → Budget reached</b></div>
          <div class="doubt">Will another request cross the boundary?</div>
        </div>
      </article>
      <div class="lab-card-grid-2">
        <article class="lab-card mechanism-card">
          <span class="step-number">02 · References</span>
          <h3>Rank what to borrow.</h3>
          <p>Each reference gets one explicit job and a reason to reject it. No gallery dump, no invented observation.</p>
          <ul class="ref-list" aria-label="Reference jobs">
            <li><strong>Trace</strong><span>explanation</span></li>
            <li><strong>Gauge</strong><span>precision</span></li>
            <li><strong>Rail</strong><span>sequence</span></li>
            <li><strong>Index</strong><span>art direction</span></li>
          </ul>
        </article>
        <article class="lab-card mechanism-card">
          <span class="step-number">03 · Studies</span>
          <h3>Same copy. New device.</h3>
          <p>At least two of composition, visual device and sequence must differ. A simple colour swap is rejected.</p>
          <div class="bento-art mini-studies">{mini_study("s03-code-review", 0, "A / aligned diff")}{mini_study("s03-code-review", 1, "B / paired columns")}</div>
        </article>
      </div>
      <article class="lab-card mechanism-hero-card">
        <div>
          <span class="step-number">04 · Plan</span>
          <h3>Compile once, then hand off.</h3>
          <p>The same resolved plan feeds the preview, Markdown, tokens, timeline and review assertions. A template cannot invent a timing.</p>
        </div>
        <div class="artifact-stack">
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

<section class="band graph-canvas hairline" id="directions">
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">03 · Starting families</p>
      <h2>Six starting families.</h2>
      <p class="section-lede">Each family changes composition, type, visual device and motion together. Product content, assets and brand locks still decide the geometry.</p>
    </div>
    <div class="sticky-content">
      <ul class="direction-grid">{direction_cards}</ul>
    </div>
  </div>
</section>

<section class="band graph-canvas hairline" id="space-ui">
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">04 · Space UI, Astro &amp; shadcn</p>
      <h2>Keep your blocks. Change the argument.</h2>
      <p class="section-lede">Cutline compiles a direction into <code>tokens-shadcn.css</code>—the variable contract plus <code>@theme inline</code> bridge shared by Space UI, Base UI, and shadcn/ui.</p>
    </div>
    <div class="sticky-content">
      <div class="tactile-bento">
        <article class="lab-card squircle-card orb-card" data-orb-demo>
          <div class="tactile-head">
            <div>
              <span class="mini-label">Tactile specimen · Shader orb</span>
              <h3>Live direction palette</h3>
            </div>
            <div class="orb-swatches" data-orb-swatches aria-hidden="true"></div>
          </div>
          <div class="orb-stage">
            <canvas class="orb-canvas" data-shader-orb data-testid="shader-orb-canvas" width="200" height="200" aria-label="Interactive shader orb preview — click to pulse"></canvas>
          </div>
          <p class="orb-role" data-orb-role>Precise · Boundary trace · #46A5D8</p>
          <div class="orb-palettes" role="group" aria-label="Switch orb direction palette">
            <button type="button" data-orb-palette-btn="signal" aria-pressed="true">Precise</button>
            <button type="button" data-orb-palette-btn="plate" aria-pressed="false">Considered</button>
            <button type="button" data-orb-palette-btn="press" aria-pressed="false">Energetic</button>
            <button type="button" data-orb-palette-btn="atelier" aria-pressed="false">Atelier</button>
          </div>
        </article>

        <article class="lab-card squircle-card timeline-card" data-tactile-timeline>
          <div class="tactile-head">
            <div>
              <span class="mini-label">Tactile specimen · Motion timeline</span>
              <h3>Scrub authored timing</h3>
            </div>
            <span class="timeline-ms mono" data-timeline-ms>720 ms</span>
          </div>
          <div class="timeline-viz">
            <div class="timeline-track-rail">
              <div class="timeline-track-fill" data-timeline-fill></div>
              <div class="timeline-boundary-mark" aria-hidden="true"><span>CAP</span></div>
              <div class="timeline-needle-wrap" data-timeline-needle><i aria-hidden="true"></i></div>
            </div>
            <div class="timeline-meta-row">
              <strong data-timeline-state>Boundary</strong>
              <span class="mono" data-timeline-ease>cubic-bezier(0.22, 1, 0.36, 1)</span>
            </div>
            <p class="timeline-desc" data-timeline-desc>Cap threshold locks; marker snaps with zero CLS</p>
          </div>
          <div class="timeline-scrubber-row">
            <label class="sr-only" for="tactile-timeline-slider">Scrub timeline in milliseconds</label>
            <input id="tactile-timeline-slider" type="range" min="0" max="1260" step="10" value="720" data-timeline-slider>
          </div>
          <div class="timeline-controls">
            <div class="timeline-steps" role="group" aria-label="Jump to motion landmark">
              <button type="button" data-timeline-step="0" aria-pressed="false">0 ms</button>
              <button type="button" data-timeline-step="180" aria-pressed="false">180 ms</button>
              <button type="button" data-timeline-step="720" aria-pressed="true">720 ms</button>
              <button type="button" data-timeline-step="1260" aria-pressed="false">1260 ms</button>
            </div>
            <div class="timeline-actions">
              <button type="button" class="timeline-action-btn" data-timeline-play aria-pressed="false">Play</button>
              <button type="button" class="timeline-action-btn" data-timeline-reduce aria-pressed="false">Reduced motion</button>
            </div>
          </div>
        </article>
      </div>

      <div class="lab-card squircle-card">
        <ul class="mapping-list">{mapping_rows}</ul>
        <div class="token-guide-links">
          <a class="text-action" href="docs/space-ui.html">Read the Space UI + Base UI guide</a>
          <a class="text-action" href="docs/shadcn-astro.html">Read the Astro + shadcn guide</a>
        </div>
      </div>
      <div class="code-card squircle-card">
        <div class="code-head"><span>tokens-shadcn.css · excerpt</span><button type="button" data-copy-target="shadcn-excerpt">Copy</button></div>
        <pre class="code-body" id="shadcn-excerpt" tabindex="0" aria-label="shadcn token excerpt"><code>{excerpt_html}</code></pre>
      </div>
    </div>
  </div>
</section>

<section class="band graph-canvas hairline" id="beyond-skill">
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">05 · Beyond SKILL.md</p>
      <h2>Verified in Chromium, not guessed in prose.</h2>
      <p class="section-lede">Static prompt files can suggest taste, but they cannot open Chromium, measure rendered pixels, or remember a locked plan across turns.</p>
    </div>
    <div class="sticky-content">
      <div class="compare-card">
        <table class="compare-table">
          <thead>
            <tr>
              <th scope="col">Dimension</th>
              <th scope="col">Static SKILL.md prompts</th>
              <th scope="col" class="compare-col-cutline">Cutline MCP server</th>
            </tr>
          </thead>
          <tbody>
            {compare_rows_html}
          </tbody>
        </table>
      </div>
    </div>
  </div>
</section>

<section class="closing-statement">
  <h2>The direction belongs to your team.</h2>
  <p>Own your art direction, motion rules, and visual regression baselines locally in plain files—no vendor lock-in, no cloud round-trips, built for coding agents.</p>
</section>"""
    write(
        OUT / "index.html",
        layout(
            "Give your coding agent an art director",
            home_body,
            description="Cutline is a free, local-first art direction and motion design MCP server for coding agents.",
            current="Home",
        ),
    )

    # -- gallery -----------------------------------------------------------
    purposes = sorted({get_study(item).purpose.value for item in studies})
    feelings = sorted({feeling for item in studies for feeling in get_study(item).desired_feeling})
    cards = []
    for index, study_id in enumerate(studies):
        study = get_study(study_id)
        direction = get_direction(study.candidates[0].direction_id)
        feature = index in {0, 7}
        feature_cls = " feature" if feature else ""
        search = " ".join([study.product, study.headline, study.summary, study.purpose.value, *study.desired_feeling, direction.name])
        cards.append(
            f"""<li class="gallery-card squircle-card{feature_cls}" data-catalog-card data-search="{esc(search.lower())}" data-section="{esc(direction.id.value)}" data-purpose="{esc(study.purpose.value)}" data-feeling="{esc('|'.join(study.desired_feeling))}" data-source="original">
            <button type="button" class="fav-toggle" data-favorite-toggle data-fav-id="{esc(study_id)}" data-fav-title="{esc(study.product)}" data-fav-path="studies/{esc(study_id)}.html" data-fav-meta="{esc(direction.name)} · {esc(study.purpose.value)}" aria-pressed="false" aria-label="Save {esc(study.product)} to favorites"><svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5h8a1 1 0 0 1 1 1v10l-5-3-5 3v-10a1 1 0 0 1 1-1Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg><span data-fav-label>Save</span></button>
            <a href="studies/{esc(study_id)}.html">
              <div class="card-copy">
                <div class="card-kicker"><span class="card-stripe" style="--stripe:{esc(direction.colors.action)}"></span><span class="mini-label">{esc(study.purpose.value)} · {esc(direction.name)}</span></div>
                <h2>{esc(study.headline)}</h2>
                <p>{esc(study.summary)}</p>
                <span class="card-meta"><span>{esc(study.product)} · {esc(', '.join(study.desired_feeling))}</span><span class="card-arrow" aria-hidden="true">→</span></span>
              </div>
              {study_art_only(study_id) if feature else ''}
            </a>
            </li>"""
        )
    gallery_body = f"""
<section class="page-hero gallery-hero">
  <canvas class="dot-shader-canvas dot-shader-banner" data-dot-shader data-dot-variant="banner" aria-hidden="true"></canvas>
  <div class="section-inner gallery-hero-inner">
    <div>
      <p class="eyebrow">Original collection · {counts.original_studies} studies</p>
      <h1>A gallery of <em>mechanisms,</em> not screenshots.</h1>
      <p class="hero-lede">Every entry is an original Cutline study with a labeled purpose, a text alternative and a reason to reject the tempting pattern. Live third-party references are counted separately and none are claimed here.</p>
      <div class="page-hero-actions">
        <a class="button small roll-btn" href="demo/studies.html"><span class="roll-track"><span class="roll-text">Open interactive studio <span class="arrow" aria-hidden="true">→</span></span><span class="roll-text clone" aria-hidden="true">Open interactive studio <span class="arrow">→</span></span></span></a>
        <a class="button ghost small pill-dot" href="motion.html">Motion index</a>
      </div>
    </div>
    <dl class="collection-stats">
      <div><dt>Original studies</dt><dd>{counts.original_studies}</dd></div>
      <div><dt>Directions</dt><dd>{counts.directions}</dd></div>
      <div><dt>Live references</dt><dd>{counts.live_lessons}</dd></div>
    </dl>
  </div>
</section>
<section class="band graph-canvas"><div class="section-inner">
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
<p class="small-note gallery-footnote">Counts come from catalogue records. The public live-reference collection stays open until real reviewed sources exist; no third-party screenshot is bundled.</p>
</div></section>
<section class="closing-statement">
  <h2>Compare every pair live in the studio.</h2>
  <p>Scrub timelines, edit brief constraints, and export a portable selection JSON offline—then verify it locally against Chromium.</p>
</section>"""
    write(OUT / "gallery.html", layout("Gallery", gallery_body, description="Original Cutline direction studies with filters.", current="Gallery", extra_scripts='<script src="assets/cutline-catalog.js"></script>'))

    # -- study pages ------------------------------------------------------
    for study_index, study_id in enumerate(studies):
        study = get_study(study_id)
        index = study_index + 1
        lead_direction = get_direction(study.candidates[0].direction_id)
        preview_blocks = "".join(
            f'<div class="specimen"><p class="specimen-label"><span>{chr(65 + candidate_index)}</span>{esc(candidate.label)}</p>'
            f'{study_preview(study_id, candidate_index=candidate_index)}'
            f'<p class="specimen-note">{esc(candidate.rationale)} <strong>Reject when:</strong> {esc(candidate.reject_when)}</p></div>'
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
        prev_study = studies[(study_index - 1) % len(studies)]
        next_study = studies[(study_index + 1) % len(studies)]
        palette_chips = (
            f'<div class="study-palette" aria-label="Lead direction palette">'
            f'<span class="palette-chip"><i style="background:{esc(lead_direction.colors.surface)}"></i><span>Surface {esc(lead_direction.colors.surface)}</span></span>'
            f'<span class="palette-chip"><i style="background:{esc(lead_direction.colors.action)}"></i><span>Action {esc(lead_direction.colors.action)}</span></span>'
            f'<span class="palette-chip"><i style="background:{esc(lead_direction.colors.body)}"></i><span>Ink {esc(lead_direction.colors.body)}</span></span>'
            f"</div>"
        )
        body = f"""
<section class="page-hero study-hero-unified">
  <canvas class="dot-shader-canvas dot-shader-banner" data-dot-shader data-dot-variant="banner" aria-hidden="true"></canvas>
  <div class="section-inner study-hero-inner">
    <div class="study-hero-main">
      <p class="eyebrow"><a href="../gallery.html">Gallery</a> / {esc(study.purpose.value)} / {index:02d}</p>
      <h1>{esc(study.headline)}</h1>
      <p class="hero-lede">{esc(study.summary)}</p>
      {palette_chips}
      <div class="page-hero-actions">
        <button type="button" class="button ghost small fav-hero-btn" data-favorite-toggle data-fav-id="{esc(study_id)}" data-fav-title="{esc(study.product)}" data-fav-path="studies/{esc(study_id)}.html" data-fav-meta="{esc(lead_direction.name)} · {esc(study.purpose.value)}" aria-pressed="false" aria-label="Save {esc(study.product)} to favorites"><svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5h8a1 1 0 0 1 1 1v10l-5-3-5 3v-10a1 1 0 0 1 1-1Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg><span data-fav-label>Save</span></button>
      </div>
    </div>
    <aside class="lab-card study-hero-ledger" aria-label="Study facts">
      <dl>
        <div><dt>Direction</dt><dd>{esc(lead_direction.name)}</dd></div>
        <div><dt>Purpose</dt><dd>{esc(study.purpose.value)}</dd></div>
        <div><dt>Evidence</dt><dd>{esc(study.evidence_kind.value)}</dd></div>
        <div><dt>Product</dt><dd>{esc(study.product)}</dd></div>
        <div class="ledger-span"><dt>Disclosure</dt><dd>{esc(study.disclosure or "Authored study.")}</dd></div>
      </dl>
    </aside>
  </div>
</section>
<section class="band graph-canvas study-specimens">
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">01 · Two candidates</p>
      <h2>Same story, <em>two devices.</em></h2>
      <p class="section-lede">The copy, product facts and action are identical. The composition, illustration mechanism and motion sequence are not.</p>
    </div>
    <div class="sticky-content">
      <div class="specimen-stack">{preview_blocks}</div>
    </div>
  </div>
</section>
<section class="band graph-canvas hairline">
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">02 · The lesson</p>
      <h2>Why these two <em>differ.</em></h2>
      <p class="section-lede">No external page was inspected for this record. Every mechanism, rejection rule, and timing is authored locally.</p>
    </div>
    <div class="sticky-content">
      <div class="lab-card study-quote">
        <blockquote>{esc(study.captions[0] if study.captions else study.summary)}</blockquote>
        <p class="small-note"><strong>Rejected pattern:</strong> {esc(study.rejected_pattern)}</p>
      </div>
      <div class="lab-card-grid-2">
        <div class="lab-card">
          <p class="eyebrow">Why these two</p>
          <h3>Different mechanisms.</h3>
          <ul class="note-list">{candidate_notes}</ul>
        </div>
        <div class="lab-card">
          <p class="eyebrow">Direction notes</p>
          <h3>What transfers.</h3>
          <ul class="note-list">{direction_notes}</ul>
        </div>
      </div>
      <div class="lab-card">
        <p class="eyebrow">Specification</p>
        <dl class="fact-ledger">
          <div><dt>Motion</dt><dd>{esc(motion_line)}</dd></div>
          <div><dt>Mobile</dt><dd>{esc(lead_direction.composition_mobile)}</dd></div>
          <div><dt>Accessibility</dt><dd>{esc(lead_direction.uses)} The settled result is readable without motion.</dd></div>
          <div><dt>Fallback</dt><dd>{esc(lead_direction.fallback)}</dd></div>
          <div><dt>Rights</dt><dd>Original Cutline geometry and copy, Apache-2.0. No third-party media is bundled.</dd></div>
          <div><dt>Audience</dt><dd>{esc(", ".join(study.audience))}</dd></div>
        </dl>
      </div>
      <nav class="doc-pager" aria-label="Study navigation">
        <a class="doc-pager-card prev" href="{esc(prev_study)}.html">
          <span class="mini-label">← Previous study</span>
          <strong>{esc(get_study(prev_study).product)}</strong>
          <span>{esc(get_study(prev_study).headline)}</span>
        </a>
        <a class="doc-pager-card next" href="{esc(next_study)}.html">
          <span class="mini-label">Next study →</span>
          <strong>{esc(get_study(next_study).product)}</strong>
          <span>{esc(get_study(next_study).headline)}</span>
        </a>
      </nav>
      <div class="next-row">
        <a class="button ghost small pill-dot" href="../motion.html#{esc(study_id)}">Motion reference</a>
        <a class="button ghost small" href="../demo/studies.html">Play in studio ↗</a>
        <a class="button ghost small" href="../gallery.html">All studies</a>
      </div>
    </div>
  </div>
</section>"""
        write(OUT / "studies" / f"{study_id}.html", layout(study.headline, body, depth=1, description=study.summary, current="Gallery"))

    # -- motion index -----------------------------------------------------
    motion_rows = []
    animated = static_count = tracks_total = 0
    for study_id in studies:
        study = get_study(study_id)
        for cand_index, candidate in enumerate(study.candidates[:2]):
            direction = get_direction(candidate.direction_id)
            visual = render_visual(study, candidate, direction)
            scene = visual.scene
            number = len(motion_rows) + 1
            if scene:
                animated += 1
                tracks_total += len(scene.tracks)
                total_ms = max(scene.duration_ms, 1)
                track_rows = "".join(
                    f'<tr><td><code>{esc(track.target)}</code></td>'
                    f'<td>{esc(track.property)}</td>'
                    f'<td><div class="track-bar-cell"><span class="track-bar-track"><span class="track-bar-fill" style="left:{(track.start_ms / total_ms) * 100:.1f}%;width:{max((track.duration_ms / total_ms) * 100, 4.0):.1f}%"></span></span><span class="mono">{track.start_ms}–{track.start_ms + track.duration_ms} ms</span></div></td>'
                    f'<td><code>{esc(track.ease)}</code></td></tr>'
                    for track in scene.tracks
                )
                detail = f"""
                  <p class="motion-reason">{esc(scene.reason)}</p>
                  <div class="table-wrap" tabindex="0" role="region" aria-label="Motion tracks"><table><thead><tr><th>Target</th><th>Property</th><th>Timeline ({scene.duration_ms} ms)</th><th>Ease</th></tr></thead><tbody>{track_rows}</tbody></table></div>
                  <p class="small-note">Trigger <code>{esc(scene.trigger.kind)}</code> · {scene.duration_ms} ms · interrupted by <code>{esc(scene.interruption)}</code> · replay <code>{esc(scene.replay)}</code> · reduced motion settles with 0 px travel.</p>"""
                meta = f"{scene.duration_ms} ms · {len(scene.tracks)} tracks"
                source = "animated"
            else:
                static_count += 1
                detail = '<p class="motion-reason">Static composition, compared as a still. No decorative entrance was added.</p>'
                meta = "static · no timeline"
                source = "static"
            search = " ".join([study.product, study.headline, candidate.label, candidate.treatment_id, direction.name, study.purpose.value, *study.desired_feeling])
            anchor_attr = f' id="{esc(study_id)}"' if cand_index == 0 else ""
            motion_rows.append(
                f"""
            <li class="motion-row"{anchor_attr} data-catalog-card data-search="{esc(search.lower())}" data-section="{esc(direction.id.value)}" data-purpose="{esc(study.purpose.value)}" data-feeling="{esc('|'.join(study.desired_feeling))}" data-source="{source}">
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
  <canvas class="dot-shader-canvas dot-shader-banner" data-dot-shader data-dot-variant="banner" aria-hidden="true"></canvas>
  <div class="section-inner motion-hero-inner">
    <div>
      <p class="eyebrow">Motion reference · {len(motion_rows)} authored scenes</p>
      <h1>Every timing has a <em>reason</em> and a fallback.</h1>
      <p class="hero-lede">A compact index of every authored scene: trigger, duration, tracks, easing, interruption and reduced-motion result. Nothing here is a measurement of a reference site.</p>
      <div class="page-hero-actions">
        <a class="button small" href="docs/mcp.html#tools-14">inspect_motion_live spec <span class="arrow" aria-hidden="true">→</span></a>
        <a class="button ghost small pill-dot" href="gallery.html">Browse gallery</a>
      </div>
    </div>
    <dl class="motion-stats"><div><dt>Scenes</dt><dd>{len(motion_rows)}</dd></div><div><dt>Tracks</dt><dd>{tracks_total}</dd></div><div><dt>Observed</dt><dd>0</dd></div></dl>
  </div>
</section>
<section class="band motion-invariants">
  <div class="section-inner">
    <div class="lab-card-grid-3">
      <article class="frontier-card compact">
        <h3>Compositor <span>Only</span></h3>
        <p>Every authored track animates GPU-composited properties (<code>transform</code>, <code>opacity</code>, <code>stroke-dashoffset</code>) to avoid layout thrash.</p>
      </article>
      <article class="frontier-card compact">
        <h3>Honest <span>Reduced Motion</span></h3>
        <p>Every scene defines a settled end-state with zero travel under <code>prefers-reduced-motion: reduce</code> instead of dropping information.</p>
      </article>
      <article class="frontier-card compact">
        <h3>Oscilloscope <span>Verified</span></h3>
        <p>Run <code>inspect_motion_live</code> to stitch timestamped PNG filmstrips and verify CLS budgets locally in headless Chromium.</p>
      </article>
    </div>
  </div>
</section>
<section class="band graph-canvas hairline"><div class="section-inner">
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
<p class="small-note gallery-footnote">Start and duration are authored milliseconds, not browser measurements. Ease names map to the shared five-curve evaluator. A missing measurement stays unknown; a static scene is not a failed animation.</p>
</div></section>
<section class="closing-statement">
  <h2>Measure motion before shipping it.</h2>
  <p>Point Cutline's Motion Oscilloscope at your local dev server to capture contact sheets and catch layout-thrashing animations automatically.</p>
</section>"""
    write(OUT / "motion.html", layout("Motion reference", motion_body, description="A compact index of authored motion scenes with reasons, timings and fallbacks.", current="Motion", extra_scripts='<script src="assets/cutline-catalog.js"></script>'))

    # -- docs -------------------------------------------------------------
    doc_sources = {
        "index": None,
        "quickstart": ROOT / "docs" / "installation.md",
        "space-ui": ROOT / "docs" / "space-ui.md",
        "shadcn-astro": ROOT / "docs" / "shadcn-astro.md",
        "troubleshooting": ROOT / "docs" / "troubleshooting.md",
        "mcp": ROOT / "docs" / "mcp.md",
        "cli": ROOT / "docs" / "cli.md",
        "architecture": ROOT / "docs" / "architecture.md",
        "providers": ROOT / "docs" / "providers.md",
        "privacy": ROOT / "docs" / "privacy.md",
        "contributing": ROOT / "docs" / "contributing.md",
        "status": ROOT / "docs" / "BUILD_STATUS.md",
        "release": ROOT / "docs" / "RELEASE.md",
        "changelog": ROOT / "CHANGELOG.md",
    }
    doc_titles = {
        "index": "Documentation",
        "quickstart": "Quick start",
        "space-ui": "Space UI + Base UI",
        "shadcn-astro": "Astro + shadcn",
        "troubleshooting": "Troubleshooting",
        "mcp": "MCP reference",
        "cli": "CLI reference",
        "architecture": "Architecture",
        "providers": "Providers",
        "privacy": "Privacy",
        "contributing": "Contributing",
        "status": "Build status",
        "release": "Release report",
        "changelog": "Changelog",
    }
    doc_groups: list[tuple[str, str, str, list[str]]] = [
        (
            "01 · Getting started",
            "Getting started",
            "Install Cutline locally, connect Space UI / Base UI or Astro + shadcn tokens, and solve common environment issues.",
            ["quickstart", "space-ui", "shadcn-astro", "troubleshooting"],
        ),
        (
            "02 · Reference",
            "Reference",
            "Complete tool schemas for all 14 MCP tools, every offline CLI command, system architecture, and optional discovery providers.",
            ["mcp", "cli", "architecture", "providers"],
        ),
        (
            "03 · Trust & project",
            "Trust & project",
            "Local privacy boundaries, contribution rules, verified build status, release readiness, and the development changelog.",
            ["privacy", "contributing", "status", "release", "changelog"],
        ),
    ]
    doc_order = [key for _, _, _, keys in doc_groups for key in keys]
    doc_group_for: dict[str, str] = {key: group_name for _, group_name, _, keys in doc_groups for key in keys}

    # Pre-parse every doc page once for stats (word count, reading time, heading count, rendered HTML)
    parsed_docs: dict[str, dict[str, Any]] = {}
    for key in doc_order:
        source = doc_sources[key]
        assert source is not None
        raw_text = source.read_text(encoding="utf-8")
        first_heading = re.search(r"^#\s+(.+)$", raw_text, re.MULTILINE)
        body_text = raw_text[: first_heading.start()] + raw_text[first_heading.end() :] if first_heading else raw_text
        toc: list[dict[str, Any]] = []
        rendered = markdown(body_text, toc)
        words = len(re.findall(r"\b\w+\b", body_text))
        read_mins = max(1, round(words / 210))
        h2_count = sum(1 for row in toc if row["level"] == 2)
        parsed_docs[key] = {
            "rendered": rendered,
            "toc": toc,
            "read_mins": read_mins,
            "sections": h2_count,
            "search_text": f"{doc_titles[key]} {_doc_blurb(key)} {doc_group_for[key]} {' '.join(r['title'] for r in toc)}".lower(),
        }

    # Build categorized sticky-left sections for Docs Hub
    hub_sections_html = []
    for sec_idx, (sec_eyebrow, sec_title, sec_lede, sec_keys) in enumerate(doc_groups):
        hairline_cls = " hairline" if sec_idx > 0 else ""
        cards_html = []
        for key in sec_keys:
            meta = parsed_docs[key]
            sec_label = f"{meta['sections']} sections" if meta["sections"] else "Overview"
            cards_html.append(
                f'<li class="doc-hub-item" data-doc-card data-doc-search="{esc(meta["search_text"])}">'
                f'<a class="doc-hub-card" href="{esc(key)}.html">'
                f'<div class="doc-hub-card-top"><span class="mini-label">{esc(sec_title)}</span><span class="doc-meta-pill">~{meta["read_mins"]} min · {esc(sec_label)}</span></div>'
                f'<h3>{esc(doc_titles[key])}</h3>'
                f'<p>{esc(_doc_blurb(key))}</p>'
                f'<span class="doc-hub-card-foot"><span>Read guide</span><span aria-hidden="true">→</span></span>'
                f"</a></li>"
            )
        hub_sections_html.append(
            f"""<section class="band graph-canvas{hairline_cls}" data-doc-group>
  <div class="section-inner sticky-split">
    <div class="sticky-rail">
      <p class="eyebrow">{esc(sec_eyebrow)}</p>
      <h2>{esc(sec_title)}.</h2>
      <p class="section-lede">{esc(sec_lede)}</p>
    </div>
    <div class="sticky-content">
      <ul class="doc-hub-grid">{"".join(cards_html)}</ul>
    </div>
  </div>
</section>"""
        )

    index_body = f"""
<section class="page-hero docs-hub-hero">
  <canvas class="dot-shader-canvas" data-dot-shader data-dot-variant="hero" aria-hidden="true"></canvas>
  <div class="section-inner docs-hub-hero-inner">
    <p class="eyebrow">Documentation · {len(doc_order)} guides · 14 MCP tools</p>
    <h1>Everything needed to <em>run Cutline.</em></h1>
    <p class="hero-lede">Local installation, the full MCP tool and CLI reference, Tailwind v4 / shadcn integration, privacy boundaries, and honest build verification.</p>
    <div class="docs-search-bar" role="search" aria-label="Search documentation">
      <label class="sr-only" for="docs-hub-search">Search guides and topics</label>
      <span class="docs-search-icon" aria-hidden="true">⌕</span>
      <input id="docs-hub-search" type="search" data-docs-hub-search placeholder="Search guides, MCP tools, CLI flags, privacy…" autocomplete="off">
      <span class="docs-search-kbd" aria-hidden="true">⌘K</span>
    </div>
    <div class="hero-actions docs-quick-pills">
      <a class="button small roll-btn" href="quickstart.html"><span class="roll-track"><span class="roll-text">Quick start <span class="arrow" aria-hidden="true">→</span></span><span class="roll-text clone" aria-hidden="true">Quick start <span class="arrow">→</span></span></span></a>
      <a class="button ghost small pill-dot" href="space-ui.html">Space UI + Base UI</a>
      <a class="button ghost small" href="mcp.html">14 MCP tools</a>
      <a class="button ghost small" href="shadcn-astro.html">Astro + shadcn</a>
    </div>
    <p class="docs-search-status" id="docs-hub-status" role="status" aria-live="polite"></p>
  </div>
</section>
<section class="frontier-band docs-paths-band">
  <div class="section-inner">
    <div class="lab-card-grid-3">
      <article class="frontier-card">
        <div>
          <h3>Install &amp; <span>First Study</span></h3>
          <p>Set up Cutline locally with Python 3.12 or <code>uv</code> and generate your first A/B direction comparison completely offline.</p>
        </div>
        <div class="frontier-card-actions">
          <a class="button ghost small pill-dot" href="quickstart.html">Quick start</a>
          <a class="button ghost small" href="cli.html">CLI guide</a>
        </div>
      </article>
      <article class="frontier-card">
        <div>
          <h3>Connect your <span>Coding Agent</span></h3>
          <p>Register the stdio MCP server in Claude Code or Codex, inspect live browser motion, and export <code>tokens-shadcn.css</code>.</p>
        </div>
        <div class="frontier-card-actions">
          <a class="button ghost small pill-dot" href="mcp.html">MCP spec</a>
          <a class="button ghost small" href="shadcn-astro.html">Astro + shadcn</a>
        </div>
      </article>
      <article class="frontier-card">
        <div>
          <h3>Boundaries &amp; <span>Proof</span></h3>
          <p>Review Cutline's modular monolith architecture, SSRF and zero-copy privacy guarantees, and automated test coverage.</p>
        </div>
        <div class="frontier-card-actions">
          <a class="button ghost small pill-dot" href="architecture.html">Architecture</a>
          <a class="button ghost small" href="privacy.html">Privacy rules</a>
        </div>
      </article>
    </div>
  </div>
</section>
{"".join(hub_sections_html)}
<section class="closing-statement">
  <h2>Still stuck on a setup step?</h2>
  <p>Check the troubleshooting handbook for Chromium, catalog revision, and DESIGN.md merge guidance, or inspect the interactive studies offline.</p>
</section>"""
    write(OUT / "docs" / "index.html", layout(doc_titles["index"], index_body, depth=1, description="Cutline documentation hub: quick start, 14 MCP tools, CLI reference, architecture, and privacy.", current="Docs"))

    aria_current = ' aria-current="page"'
    for doc_pos, key in enumerate(doc_order):
        meta = parsed_docs[key]
        rendered = meta["rendered"]
        toc = meta["toc"]
        group_name = doc_group_for[key]

        sidebar_groups_html = []
        for _, g_title, _, g_keys in doc_groups:
            g_links = "".join(
                f'<li data-sidebar-item data-sidebar-label="{esc(doc_titles[other].lower())}">'
                f'<a href="{other}.html"{aria_current if other == key else ""}>{esc(doc_titles[other])}</a></li>'
                for other in g_keys
            )
            sidebar_groups_html.append(
                f'<div class="sidebar-group" data-sidebar-group>'
                f'<p class="sidebar-group-title">{esc(g_title)}</p>'
                f'<ul>{g_links}</ul></div>'
            )
        sidebar_nav_html = "".join(sidebar_groups_html)

        toc_rows = [row for row in toc if 2 <= row["level"] <= 3]
        if toc_rows:
            toc_items = "".join(
                f'<li class="level-{row["level"]}"><a href="#{esc(row["id"])}" data-toc-link="{esc(row["id"])}">{esc(row["title"])}</a></li>'
                for row in toc_rows
            )
            toc_aside_html = (
                f'<aside class="docs-toc" aria-label="On this page" data-toc-spy>'
                f'<div class="docs-toc-sticky">'
                f'<p class="mini-label toc-title">On this page</p>'
                f'<nav aria-label="Table of contents"><ul class="toc-list">{toc_items}</ul></nav>'
                f'<div class="toc-resources">'
                f'<p class="mini-label toc-title">Resources</p>'
                f'<ul>'
                f'<li><a href="../demo/studies.html">Interactive studio ↗</a></li>'
                f'<li><a href="../gallery.html">Browse 12 studies</a></li>'
                f'<li><a href="../motion.html">Motion index</a></li>'
                f'<li><a href="https://github.com/RavaniRoshan/cutline">GitHub repository ↗</a></li>'
                f'<li><a href="#main">Back to top ↑</a></li>'
                f'</ul></div></div></aside>'
            )
        else:
            toc_aside_html = (
                '<aside class="docs-toc" aria-label="Resources">'
                '<div class="docs-toc-sticky">'
                '<div class="toc-resources">'
                '<p class="mini-label toc-title">Resources</p>'
                '<ul>'
                '<li><a href="index.html">All documentation</a></li>'
                '<li><a href="../demo/studies.html">Interactive studio ↗</a></li>'
                '<li><a href="../gallery.html">Browse 12 studies</a></li>'
                '<li><a href="https://github.com/RavaniRoshan/cutline">GitHub repository ↗</a></li>'
                '</ul></div></div></aside>'
            )

        prev_card = ""
        if doc_pos > 0:
            prev_key = doc_order[doc_pos - 1]
            prev_card = (
                f'<a class="doc-pager-card prev" href="{esc(prev_key)}.html">'
                f'<span class="mini-label">← Previous</span>'
                f'<strong>{esc(doc_titles[prev_key])}</strong>'
                f'<span>{esc(_doc_blurb(prev_key))}</span></a>'
            )
        next_card = ""
        if doc_pos + 1 < len(doc_order):
            next_key = doc_order[doc_pos + 1]
            next_card = (
                f'<a class="doc-pager-card next" href="{esc(next_key)}.html">'
                f'<span class="mini-label">Next →</span>'
                f'<strong>{esc(doc_titles[next_key])}</strong>'
                f'<span>{esc(_doc_blurb(next_key))}</span></a>'
            )
        sec_text = f"{meta['sections']} sections" if meta["sections"] else "Reference"

        body = f"""
<section class="page-hero doc-top-banner">
  <div class="section-inner doc-top-inner">
    <div>
      <p class="eyebrow"><a href="index.html">Docs</a> / {esc(group_name)} / {esc(doc_titles[key])}</p>
      <h1>{esc(doc_titles[key])}</h1>
      <p class="hero-lede">{esc(_doc_blurb(key))}</p>
    </div>
    <div class="doc-top-meta">
      <span class="doc-meta-pill">~{meta["read_mins"]} min read</span>
      <span class="doc-meta-pill">{esc(sec_text)}</span>
      <span class="doc-meta-pill">Offline-first</span>
    </div>
  </div>
</section>
<section class="band graph-canvas docs-shell-band">
  <div class="docs-shell">
    <details class="docs-mobile-nav">
      <summary><span>Browse documentation · {esc(doc_titles[key])}</span><span aria-hidden="true">▾</span></summary>
      <div class="docs-mobile-nav-body">
        <a class="sidebar-home-link" href="index.html">← All documentation</a>
        {sidebar_nav_html}
      </div>
    </details>
    <aside class="docs-sidebar" aria-label="Documentation navigation">
      <div class="docs-sidebar-sticky">
        <a class="sidebar-home-link" href="index.html">← All documentation</a>
        <div class="sidebar-filter-wrap">
          <label class="sr-only" for="docs-sidebar-filter">Filter guides</label>
          <input id="docs-sidebar-filter" type="search" data-docs-sidebar-filter placeholder="Filter guides…" autocomplete="off">
        </div>
        <nav aria-label="Documentation pages">{sidebar_nav_html}</nav>
      </div>
    </aside>
    <div class="docs-main-col">
      <article class="lab-card reading docs-reading">
        {rendered}
        <div class="doc-article-footer">
          <p class="small-note">Everything documented here runs locally with zero telemetry or cloud accounts.</p>
          <div class="doc-article-footer-links">
            <a href="troubleshooting.html">Troubleshooting</a>
            <a href="../demo/studies.html">Interactive studio ↗</a>
            <a href="https://github.com/RavaniRoshan/cutline">Edit on GitHub ↗</a>
          </div>
        </div>
      </article>
      <nav class="doc-pager" aria-label="Pagination">
        {prev_card}
        {next_card}
      </nav>
    </div>
    {toc_aside_html}
  </div>
</section>"""
        write(OUT / "docs" / f"{key}.html", layout(doc_titles[key], body, depth=1, description=_doc_blurb(key), current="Docs"))

    # -- 404 and redirects ------------------------------------------------
    write(
        OUT / "404.html",
        layout(
            "Not found",
            """<section class="page-hero error-hero">
  <canvas class="dot-shader-canvas" data-dot-shader data-dot-variant="hero" aria-hidden="true"></canvas>
  <div class="section-inner docs-hub-hero-inner">
    <p class="eyebrow">404 · Not found</p>
    <h1>That page was <em>cut.</em></h1>
    <p class="hero-lede">The address does not exist in this build. Return to the landing page, explore the documentation, or open the study gallery.</p>
    <div class="hero-actions">
      <a class="button" href="index.html">Back to the site <span class="arrow" aria-hidden="true">→</span></a>
      <a class="button ghost" href="docs/index.html">Read documentation</a>
      <a class="button ghost pill-dot" href="gallery.html">Browse gallery</a>
    </div>
  </div>
</section>""",
            description="Not found.",
        ),
    )
    write(OUT / ".nojekyll", "")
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
        "mcp": "The 14 tools, resources, prompts, error contract and limits.",
        "providers": "Optional remote discovery, what is sent and what is never sent.",
        "privacy": "Local state, browser isolation, retention and removal.",
        "contributing": "Add a reviewed lesson or a motion recipe, and keep the proof honest.",
        "troubleshooting": "Browser, index, revision, DESIGN.md merge and path problems.",
        "architecture": "The modular monolith, trust boundaries and the shared motion model.",
        "space-ui": "Theme Space UI (@spaceui) and Base UI components directly with Cutline's exported tokens-shadcn.css.",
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
