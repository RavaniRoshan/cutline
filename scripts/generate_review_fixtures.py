#!/usr/bin/env python3
"""Generate the paired passing/broken review fixtures.

Each pair isolates one seeded defect. The fixed page keeps the same content and
structure so a rule's verdict is comparable.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "review"

BASE_CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #faf9f5; color: #1d1d1b; font: 16px/1.6 Arial, sans-serif; }
a { color: #1a4d8f; }
:focus-visible { outline: 3px solid #1a4d8f; outline-offset: 3px; }
header, main, footer { max-width: 860px; margin: 0 auto; padding: 16px 24px; }
header { display: flex; gap: 18px; align-items: center; border-bottom: 1px solid #d8d3c7; }
header a { min-height: 44px; display: inline-flex; align-items: center; }
main { padding-bottom: 40px; }
h1 { font: 400 clamp(2rem, 5vw, 3.2rem)/1.05 Georgia, serif; letter-spacing: -.03em; }
.primary-action { display: inline-flex; align-items: center; min-height: 44px; padding: 9px 14px; background: #1a4d8f; color: #fff; text-decoration: none; border-radius: 5px; font-weight: 700; }
.primary-action:focus-visible { outline-color: #0c2d57; }
.card { border: 1px solid #d8d3c7; padding: 14px; margin: 16px 0; background: #fff; }
.muted { color: #5a5851; }
.disclosure { font-size: 12px; color: #5a5851; }
button, .tab { min-height: 44px; }
.tabs { display: flex; gap: 6px; margin: 12px 0; }
.tab { padding: 8px 14px; border: 1px solid #8a857a; background: #fff; }
.tab[aria-selected="true"] { background: #1a4d8f; color: #fff; }
svg { max-width: 100%; height: auto; display: block; }
"""


def hero_svg(end_x: int = 443, stop_opacity: float = 1) -> str:
    return f"""
<svg viewBox="0 0 560 340" width="560" height="340" role="img" aria-labelledby="hero-title">
  <title id="hero-title">A request route stops at a fixed boundary.</title>
  <rect width="560" height="340" fill="#f0eee8"></rect>
  <g data-cutline-id="boundary"><line x1="443" y1="20" x2="443" y2="320" stroke="#1d1d1b" stroke-width="2"></line></g>
  <g data-cutline-id="trace"><path data-cutline-path d="M20 160 C180 160 260 160 {end_x} 160" fill="none" stroke="#1a4d8f" stroke-width="3"></path></g>
  <g data-cutline-id="stop" opacity="{stop_opacity}"><circle cx="{end_x}" cy="160" r="8" fill="#b23b22"></circle></g>
  <g data-cutline-id="outcome"><text x="20" y="300" font-family="Arial" font-size="16" fill="#1d1d1b">Budget reached</text></g>
</svg>"""


def page(title: str, body: str, *, script: str = "", css: str = "", extra_head: str = "") -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{BASE_CSS}{css}</style>
{extra_head}
</head>
<body>
<a class="skip-link" href="#main" style="position:absolute;left:8px;top:-60px">Skip to content</a>
<header>
  <a href="#hero">Cutline fixture</a>
  <a href="#example">Example</a>
  <a href="#notes">Notes</a>
</header>
<main id="main">
  <h1>{title}</h1>
  <p>This is an authored review fixture. It contains no real customer, metric or repository. The page exists to seed one browser-observable defect and its repair.</p>
  <section id="hero">
    {body}
  </section>
  <section id="example" class="card">
    <h2>The example</h2>
    <p class="muted">A second readable block gives the page enough content to review without JavaScript.</p>
    <p class="disclosure">Illustrative example.</p>
  </section>
  <section id="notes">
    <h2>Notes</h2>
    <p>The outcome label and the primary action remain in the initial HTML.</p>
  </section>
</main>
<footer><p class="muted">Authored fixture · Apache-2.0</p></footer>
<script>{script}</script>
</body>
</html>
"""


def delayed_cta(broken: bool) -> str:
    style = ' style="pointer-events:none"' if broken else ""
    script = """
const action = document.querySelector('.primary-action');
setTimeout(() => { action.style.pointerEvents = 'auto'; }, 800);
""" if broken else ""
    body = f"""
    <h2>Delayed action</h2>
    {hero_svg()}
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example"{style}>Read the example</a></p>
    <p class="muted">The action must be available before the illustration moves.</p>
    """
    return page("A delayed action" if broken else "An immediate action", body, script=script)


def crossed_boundary(broken: bool) -> str:
    body = f"""
    <h2>A request at the line</h2>
    {hero_svg(end_x=500 if broken else 443)}
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example">Read the example</a></p>
    """
    return page("A crossed boundary" if broken else "A held boundary", body)


def wrong_stop_time(broken: bool) -> str:
    stop_delay = 900 if broken else 1080
    script = f"""
const media = matchMedia('(prefers-reduced-motion: reduce)');
const trace = document.querySelector('[data-cutline-id="trace"] path');
const stop = document.querySelector('[data-cutline-id="stop"]');
const settle = () => {{
  document.getAnimations().forEach(animation => animation.cancel());
  trace.style.strokeDashoffset = '0';
  stop.style.opacity = '1';
}};
if (media.matches) {{
  settle();
}} else {{
  trace.animate([{{strokeDashoffset: 1}}, {{strokeDashoffset: 0}}], {{duration: 900, delay: 180, fill: 'both'}});
  stop.animate([{{opacity: 0}}, {{opacity: 1}}], {{duration: 180, delay: {stop_delay}, fill: 'both'}});
  media.addEventListener('change', event => {{ if (event.matches) settle(); }});
}}
"""
    body = f"""
    <h2>Timing</h2>
    {hero_svg()}
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example">Read the example</a></p>
    """
    return page("A wrong stop time" if broken else "An authored stop time", body, script=script)


def missing_reduced(broken: bool) -> str:
    css = """
@media (prefers-reduced-motion: reduce) {
  [data-cutline-id="stop"] { opacity: 0 !important; }
  [data-cutline-id="outcome"] { display: none !important; }
}
""" if broken else ""
    body = f"""
    <h2>Reduced motion</h2>
    {hero_svg()}
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example">Read the example</a></p>
    """
    return page("A missing reduced result" if broken else "A settled reduced result", body, css=css)


def overflow(broken: bool) -> str:
    width = "800px" if broken else "100%"
    body = f"""
    <h2>Overflow</h2>
    {hero_svg()}
    <div style="width:{width};padding:12px;border:1px solid #8a857a">A wide specimen block that must stay inside the page.</div>
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example">Read the example</a></p>
    """
    return page("A root overflow" if broken else "A contained page", body)


def dead_link(broken: bool) -> str:
    href = "#missing-target" if broken else "#notes"
    body = f"""
    <h2>Links</h2>
    {hero_svg()}
    <p><a href="{href}">Read the notes</a></p>
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example">Read the example</a></p>
    """
    return page("A dead link" if broken else "A working link", body)


def inaccessible_tabs(broken: bool) -> str:
    if broken:
        body = """
    <h2>Tabs</h2>
    <div data-tabs class="tabs">
      <div class="tab" onclick="this.parentElement.nextElementSibling.textContent='One'">One</div>
      <div class="tab" onclick="this.parentElement.nextElementSibling.textContent='Two'">Two</div>
    </div>
    <p class="card">One</p>
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example">Read the example</a></p>
    """
        script = ""
    else:
        body = """
    <h2>Tabs</h2>
    <div data-tabs role="tablist" aria-label="Example tabs" class="tabs">
      <button role="tab" aria-selected="true" aria-controls="panel-one" id="tab-one">One</button>
      <button role="tab" aria-selected="false" aria-controls="panel-two" id="tab-two" tabindex="-1">Two</button>
    </div>
    <p class="card" role="tabpanel" id="panel-one" aria-labelledby="tab-one">One</p>
    <p class="card" role="tabpanel" id="panel-two" aria-labelledby="tab-two" hidden>Two</p>
    <p><a class="primary-action" data-cutline-id="primary-action" href="#example">Read the example</a></p>
    """
        script = """
const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
const select = index => {
  tabs.forEach((tab, i) => { tab.setAttribute('aria-selected', String(i === index)); tab.tabIndex = i === index ? 0 : -1; });
  document.querySelectorAll('[role="tabpanel"]').forEach((panel, i) => panel.hidden = i !== index);
};
tabs.forEach((tab, index) => {
  tab.addEventListener('click', () => select(index));
  tab.addEventListener('keydown', event => {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
    event.preventDefault();
    let next = index;
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
    if (event.key === 'ArrowLeft') next = (index - 1 + tabs.length) % tabs.length;
    if (event.key === 'Home') next = 0;
    if (event.key === 'End') next = tabs.length - 1;
    select(next); tabs[next].focus();
  });
});
"""
    return page("Tabs without a keyboard path" if broken else "Keyboard tabs", body, script=script)


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    fixtures = {
        "delayed-cta": (delayed_cta(True), delayed_cta(False)),
        "crossed-boundary": (crossed_boundary(True), crossed_boundary(False)),
        "wrong-stop-time": (wrong_stop_time(True), wrong_stop_time(False)),
        "missing-reduced": (missing_reduced(True), missing_reduced(False)),
        "overflow": (overflow(True), overflow(False)),
        "dead-link": (dead_link(True), dead_link(False)),
        "inaccessible-tabs": (inaccessible_tabs(True), inaccessible_tabs(False)),
    }
    for name, (broken, fixed) in fixtures.items():
        (ROOT / f"{name}-broken.html").write_text(broken)
        (ROOT / f"{name}-fixed.html").write_text(fixed)
    print(f"wrote {len(fixtures) * 2} review fixtures to {ROOT.relative_to(ROOT.parents[2])}")


if __name__ == "__main__":
    main()
