from __future__ import annotations

from pathlib import Path

import pytest

from cutline.adapters.motion_lab import inspect_motion_target
from cutline.domain.models import CutlineError
from cutline.domain.png_codec import decode_png

pytestmark = pytest.mark.browser

CLEAN_MOTION_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Clean Motion</title>
<style>
  body { margin: 0; padding: 24px; background: #101414; color: #edf3ee; font-family: Arial, sans-serif; }
  .card {
    width: 240px; height: 120px; background: #171d1b; border: 1px solid #34403a;
    animation: fadeSlide 600ms ease-out forwards;
  }
  @keyframes fadeSlide {
    from { opacity: 0.2; transform: translateY(16px); }
    to { opacity: 1; transform: translateY(0px); }
  }
  @media (prefers-reduced-motion: reduce) {
    .card { animation: none; opacity: 1; transform: none; }
  }
</style>
</head>
<body>
  <main>
    <h1>Clean motion fixture</h1>
    <div id="hero-card" class="card">Settled card</div>
  </main>
</body>
</html>
"""

BROKEN_MOTION_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Broken Motion</title>
<style>
  body { margin: 0; padding: 24px; background: #101414; color: #edf3ee; font-family: Arial, sans-serif; }
  .stage { position: relative; height: 420px; }
  .box {
    position: absolute;
    width: 180px;
    height: 110px;
    background: #c1fc77;
    color: #101414;
    top: 20px;
    left: 20px;
  }
  #b1 { animation: thrashMove 1200ms linear infinite; }
  #b2 { top: 150px; animation: thrashWidth 1200ms linear infinite; }
  #b3 { top: 280px; animation: thrashMove 1200ms linear infinite; }
  @keyframes thrashMove {
    from { left: 20px; margin-left: 0px; }
    to { left: 260px; margin-left: 40px; }
  }
  @keyframes thrashWidth {
    from { width: 180px; left: 20px; }
    to { width: 320px; left: 180px; }
  }
  #banner { height: 0; overflow: hidden; background: #ff9c9c; color: #101414; }
  #content { height: 220px; background: #171d1b; margin-top: 8px; }
</style>
</head>
<body>
  <div id="banner">Injected late banner</div>
  <div id="content">Main block that shifts down unexpectedly</div>
  <div class="stage">
    <div id="b1" class="box">Box 1</div>
    <div id="b2" class="box">Box 2</div>
    <div id="b3" class="box">Box 3</div>
  </div>
  <script>
    setTimeout(() => {
      document.getElementById('banner').style.height = '180px';
    }, 80);
  </script>
</body>
</html>
"""

CLICK_TRIGGER_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Click Motion</title>
<style>
  body { margin: 0; padding: 24px; background: #101414; color: #edf3ee; font-family: Arial, sans-serif; }
  #panel { width: 200px; height: 100px; background: #171d1b; opacity: 0.4; transition: transform 300ms ease-out, opacity 300ms ease-out; }
  #panel.open { opacity: 1; transform: translateX(20px); }
  @media (prefers-reduced-motion: reduce) {
    #panel { transition: none; transform: none; }
    #panel.open { opacity: 1; transform: none; }
  }
</style>
</head>
<body>
  <button id="toggle" type="button">Toggle</button>
  <div id="panel">Panel</div>
  <script>
    document.getElementById('toggle').addEventListener('click', () => {
      document.getElementById('panel').classList.add('open');
    });
  </script>
</body>
</html>
"""


def _by_rule(result: dict) -> dict[str, dict]:
    return {item["rule"]: item for item in result["findings"]}


def test_clean_transform_opacity_fixture_passes_all_checks(tmp_path: Path, chromium_path: Path):
    fixture = tmp_path / "clean.html"
    fixture.write_text(CLEAN_MOTION_HTML, encoding="utf-8")

    result = inspect_motion_target(
        html_path=fixture,
        trigger="load",
        sample_ms=[0, 150, 350, 700],
        viewport={"width": 480, "height": 320},
    )

    findings = _by_rule(result)
    assert findings["MOTION.LAYOUT_THRASH"]["status"] == "pass"
    assert findings["MOTION.CLS"]["status"] == "pass"
    assert findings["MOTION.CONCURRENT_FOCAL"]["status"] == "pass"
    assert findings["MOTION.REDUCE_TRAVEL"]["status"] == "pass"
    assert result["frame_timestamps_ms"] == [0, 150, 350, 700]
    assert result["summary_text"]
    stitched = decode_png(result["contact_sheet_png"])
    assert stitched.width == 480 * 4 + 8 * 3
    assert stitched.height == 320


def test_broken_fixture_flags_thrash_cls_concurrent_and_reduced_travel(tmp_path: Path, chromium_path: Path):
    fixture = tmp_path / "broken.html"
    fixture.write_text(BROKEN_MOTION_HTML, encoding="utf-8")

    result = inspect_motion_target(
        html_path=fixture,
        trigger="load",
        sample_ms=[0, 150, 350, 700, 1000],
        viewport={"width": 480, "height": 360},
    )

    findings = _by_rule(result)
    assert findings["MOTION.LAYOUT_THRASH"]["status"] == "fail"
    assert findings["MOTION.CLS"]["status"] == "fail"
    assert findings["MOTION.CONCURRENT_FOCAL"]["status"] == "fail"
    assert findings["MOTION.REDUCE_TRAVEL"]["status"] == "fail"
    assert result["telemetry"]["cls"] > 0.05
    assert result["telemetry"]["thrashing_properties"]
    assert result["telemetry"]["max_concurrent_focal"] > 2
    assert result["telemetry"]["reduced_motion_max_travel_px"] > 2.0
    stitched = decode_png(result["contact_sheet_png"])
    assert stitched.width == 480 * 5 + 8 * 4
    assert stitched.height == 360


def test_click_trigger_requires_selector_and_runs_cleanly(tmp_path: Path, chromium_path: Path):
    fixture = tmp_path / "click.html"
    fixture.write_text(CLICK_TRIGGER_HTML, encoding="utf-8")

    with pytest.raises(CutlineError) as missing_sel:
        inspect_motion_target(html_path=fixture, trigger="click")
    assert missing_sel.value.code == "INVALID_INPUT"

    result = inspect_motion_target(
        html_path=fixture,
        trigger="click",
        selector="#toggle",
        sample_ms=[0, 150, 350],
        viewport={"width": 480, "height": 320},
    )
    findings = _by_rule(result)
    assert findings["MOTION.LAYOUT_THRASH"]["status"] == "pass"
    assert findings["MOTION.REDUCE_TRAVEL"]["status"] == "pass"
    assert decode_png(result["contact_sheet_png"]).width == 480 * 3 + 8 * 2
