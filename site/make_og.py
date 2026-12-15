#!/usr/bin/env python3
"""Render the 1200x630 social card from real Cutline study geometry."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutline.data import get_direction, get_study  # noqa: E402
from cutline.domain.color import resolve_tokens  # noqa: E402
from cutline.html.visuals import render_visual  # noqa: E402


def slip(study_id: str, index: int, letter: str, variant: str) -> str:
    study = get_study(study_id)
    candidate = study.candidates[index]
    direction = get_direction(candidate.direction_id)
    visual = render_visual(study, candidate, direction)
    tokens = resolve_tokens(direction)
    return f"""
    <div class="slip {variant}" style="{tokens.as_css_vars()}">
      <div class="slip-head"><span>{letter} / {direction.name}</span><span>0{index + 1}</span></div>
      <svg viewBox="0 0 560 340" role="img" aria-label="{visual.alt}">{visual.svg}</svg>
    </div>"""


def main() -> None:
    fonts = ROOT / "site" / "src" / "fonts"
    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
@font-face {{ font-family:'Fraunces'; font-weight:300 900; src:url('file://{fonts}/fraunces-variable-normal-latin.woff2') format('woff2'); }}
@font-face {{ font-family:'Plus Jakarta Sans'; font-weight:400 700; src:url('file://{fonts}/plus-jakarta-sans-400-normal-latin.woff2') format('woff2'); }}
@font-face {{ font-family:'IBM Plex Mono'; font-weight:400; src:url('file://{fonts}/ibm-plex-mono-400-normal-latin.woff2') format('woff2'); }}
* {{ box-sizing:border-box; }}
html,body {{ margin:0; width:1200px; height:630px; overflow:hidden; background:#FAFAFA; color:#1A1718; font-family:'Plus Jakarta Sans', sans-serif; }}
.card {{ position:relative; width:1200px; height:630px; padding:56px 64px; background:radial-gradient(64% 72% at 82% 18%, rgba(245,142,93,0.35) 0%, transparent 68%), radial-gradient(56% 64% at 72% 84%, rgba(182,241,233,0.38) 0%, transparent 66%), radial-gradient(48% 54% at 14% 88%, rgba(218,167,210,0.32) 0%, transparent 65%), #FAFAFA; }}
.marks path {{ stroke:#D55E1E; stroke-width:1.5; fill:none; }}
.eyebrow {{ font:500 13px 'IBM Plex Mono', monospace; letter-spacing:2.4px; text-transform:uppercase; color:#9A3D0E; }}
h1 {{ margin:26px 0 0; font-family:'Fraunces', Georgia, serif; font-weight:400; font-size:104px; line-height:.86; letter-spacing:-5px; color:#1A1718; }}
.rule {{ margin-top:20px; display:flex; align-items:center; gap:0; }}
.rule i {{ display:block; width:110px; height:2px; background:#1A1718; }}
.rule b {{ display:block; width:2px; height:20px; background:#1A1718; }}
.rule em {{ display:block; width:8px; height:8px; border-radius:50%; background:#D55E1E; margin-left:-5px; }}
.tagline {{ margin:24px 0 0; font-family:'Lora', Georgia, serif; font-size:30px; line-height:1.24; letter-spacing:-.6px; color:#525252; max-width:520px; }}
.actions {{ display:flex; gap:10px; margin-top:24px; align-items:center; font-size:12px; }}
.pill {{ background:#1A1718; color:#FAFAFA; border-radius:999px; padding:9px 16px; font-weight:600; }}
.mono {{ font:500 11px 'IBM Plex Mono', monospace; color:#525252; letter-spacing:.6px; text-transform:uppercase; }}
.tray {{ position:absolute; right:56px; top:86px; width:512px; height:436px; border-radius:30px; background:linear-gradient(135deg, rgba(146,186,248,0.45), rgba(168,236,226,0.38) 52%, rgba(224,174,218,0.42)); border:1px solid #E9D8C3; }}
.tray::before {{ content:""; position:absolute; inset:10px; background:#FFFFFF; border:1px solid #D6E2FB; border-radius:22px; }}
.chip {{ position:absolute; left:50%; top:-14px; transform:translateX(-50%); background:#1A1718; color:#FAFAFA; border-radius:999px; padding:8px 14px; font:600 10px 'IBM Plex Mono', monospace; letter-spacing:1.2px; text-transform:uppercase; white-space:nowrap; box-shadow:0 4px 12px rgba(26,23,24,.14); }}
.slip {{ position:absolute; border-radius:18px; border:1px solid #D4CBB5; padding:12px 14px 8px; box-shadow:0 10px 26px rgba(20,26,42,.14); overflow:hidden; }}
.slip .slip-head {{ display:flex; justify-content:space-between; font:500 9px 'IBM Plex Mono', monospace; letter-spacing:1.4px; text-transform:uppercase; }}
.slip svg {{ display:block; width:100%; height:auto; margin-top:8px; }}
.slip-a {{ width:340px; left:28px; top:38px; background:#101414; color:#EDF3EE; border-color:#34403A; transform:rotate(-1.5deg); }}
.slip-b {{ width:330px; right:26px; bottom:34px; background:#FAF6E9; color:#2A261D; transform:rotate(1.4deg); }}
.bottom {{ position:absolute; left:0; right:0; bottom:0; height:58px; background:#1A1718; color:#FAFAFA; display:flex; align-items:center; justify-content:space-between; padding:0 64px; font:500 12px 'IBM Plex Mono', monospace; letter-spacing:1.2px; text-transform:uppercase; }}
</style></head>
<body><div class="card">
  <svg class="marks" width="1200" height="630" style="position:absolute;inset:0" aria-hidden="true"><path d="M32 56 V32 H56"/><path d="M1144 32 H1168 V56"/><path d="M32 574 V598 H56"/><path d="M1144 598 H1168 V574"/></svg>
  <div class="eyebrow">Local-first MCP server · Apache-2.0 · 100% offline</div>
  <h1>Cutline</h1>
  <div class="rule" aria-hidden="true"><i></i><b></b><em></em></div>
  <p class="tagline">Give your coding agent<br>an art director.</p>
  <div class="actions"><span class="pill">Two directions</span><span class="mono">Verified in headless Chromium</span></div>
  <div class="tray"><span class="chip">1 brief → 2 directions</span>{slip("s01-request-budget", 0, "A", "slip-a")}{slip("s01-request-budget", 1, "B", "slip-b")}</div>
  <div class="bottom"><span>14 MCP tools · 12 studies · 6 directions</span><span>Apache-2.0</span></div>
</div></body></html>"""
    preview = ROOT / "site" / "og-preview.html"
    preview.write_text(html, encoding="utf-8")
    from playwright.sync_api import sync_playwright

    executable = None
    for candidate in sorted((Path.home() / ".cache" / "ms-playwright").glob("chromium-*/chrome-linux64/chrome"), reverse=True):
        executable = candidate
        break
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(executable) if executable else None)
        page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        page.goto(preview.as_uri())
        page.wait_for_timeout(400)
        page.evaluate("document.fonts.ready")
        page.screenshot(path=str(ROOT / "site" / "src" / "og.png"))
        browser.close()
    preview.unlink(missing_ok=True)
    print("wrote site/src/og.png")


if __name__ == "__main__":
    main()
