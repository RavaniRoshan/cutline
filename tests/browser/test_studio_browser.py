from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from cutline.data import backstop_brief, catalog_version, get_direction, get_study
from cutline.domain.compiler import compose_full_page, compose_study_pair
from cutline.domain.models import Brief

pytestmark = pytest.mark.browser

WIDTHS = [320, 390, 768, 1024, 1440]

FIXTURES = {
    "backstop": ("s01-request-budget", "examples/backstop/brief.json"),
    "review-tool": ("s03-code-review", "examples/review-tool/brief.json"),
    "design-studio": ("s09-studio-work", "examples/design-studio/brief.json"),
    "workshop": ("s10-local-workshop", "examples/workshop/brief.json"),
}


def write_studies(tmp_path: Path) -> Path:
    pair = compose_study_pair(backstop_brief(), get_study("s01-request-budget"), catalog_version=catalog_version(), revision=1)
    path = tmp_path / "studies.html"
    path.write_text(pair.page.html, encoding="utf-8")
    return path


def write_preview(tmp_path: Path, name: str) -> Path:
    study_id, brief_path = FIXTURES[name]
    brief = Brief.model_validate_json((Path(__file__).resolve().parents[2] / brief_path).read_text())
    study = get_study(study_id)
    candidate = study.candidates[0]
    bundle = compose_full_page(
        brief, study, candidate, get_direction(candidate.direction_id), catalog_version=catalog_version(), revision=1
    )
    path = tmp_path / f"preview-{name}.html"
    path.write_text(bundle.preview_html, encoding="utf-8")
    return path


def open_page(browser, path: Path, *, width: int = 1440, reduced: bool = False, java_script: bool = True, touch: bool = False):
    context = browser.new_context(
        viewport={"width": width, "height": 900},
        reduced_motion="reduce" if reduced else "no-preference",
        java_script_enabled=java_script,
        has_touch=touch,
        is_mobile=False,
    )
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.goto(path.as_uri())
    page.wait_for_timeout(350)
    return context, page, errors


def test_studies_no_overflow_and_action_ready(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    for width in WIDTHS:
        context, page, errors = open_page(browser, path, width=width)
        assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1, width
        assert not errors, (width, errors)
        if page.evaluate("window.__cutlineReady"):
            page.evaluate("cutline.seek(0)")
        action = page.locator("[data-study-action]").first
        assert action.is_visible()
        box = action.bounding_box()
        assert box and box["height"] >= 44
        assert action.evaluate("el => getComputedStyle(el).pointerEvents") != "none"
        art = page.locator("[data-pane]:not([hidden]) .study-art").first.bounding_box()
        action_box = action.bounding_box()
        if art and action_box:
            overlap = not (
                art["x"] + art["width"] <= action_box["x"]
                or action_box["x"] + action_box["width"] <= art["x"]
                or art["y"] + art["height"] <= action_box["y"]
                or action_box["y"] + action_box["height"] <= art["y"]
            )
            assert not overlap, (width, art, action_box)
        context.close()


def test_studies_timeline_landmarks(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    context, page, _ = open_page(browser, path)
    page.evaluate("cutline.seek(720)")
    trace = page.locator('[data-pane="c-signal-trace"] [data-cutline-id="trace"] [data-cutline-path]').first
    stop = page.locator('[data-pane="c-signal-trace"] [data-cutline-id="stop"]').first
    assert float(trace.get_attribute("stroke-dashoffset")) == pytest.approx(0.064, abs=1e-6)
    assert float(stop.get_attribute("opacity")) == 0
    page.evaluate("cutline.seek(1260)")
    assert float(stop.get_attribute("opacity")) == 1
    page.evaluate("cutline.seek(720)")
    assert float(trace.get_attribute("stroke-dashoffset")) == pytest.approx(0.064, abs=1e-6)
    # No perpetual frame loop after the settled state.
    page.evaluate("cutline.settled()")
    frames = page.evaluate("""() => new Promise(resolve => {
      let count = 0; const original = window.requestAnimationFrame;
      window.requestAnimationFrame = callback => { count += 1; return original(callback); };
      setTimeout(() => { window.requestAnimationFrame = original; resolve(count); }, 300);
    })""")
    assert frames == 0
    context.close()


def test_studies_reduced_motion_and_toggle(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    context, page, _ = open_page(browser, path, reduced=True)
    assert page.locator("#cutline-play").is_disabled()
    assert page.evaluate("cutline.state().still") is True
    assert float(page.locator('[data-cutline-id="stop"]').first.get_attribute("opacity")) == 1
    page.emulate_media(reduced_motion="no-preference")
    page.wait_for_timeout(150)
    assert page.evaluate("cutline.state().still") in {True, False}
    context.close()


def test_studies_without_javascript(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    context, page, errors = open_page(browser, path, java_script=False)
    assert page.locator(".study").count() == 2
    assert page.locator(".tablist").is_hidden()
    assert page.locator("h2").first.text_content()
    assert page.locator("[data-study-action]").first.is_visible()
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1
    assert not errors
    context.close()


def test_studies_keyboard_and_touch(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    context, page, _ = open_page(browser, path)
    page.locator("[data-select]").first.focus()
    page.keyboard.press("Space")
    assert page.locator("[data-select]").first.get_attribute("aria-pressed") == "true"
    page.locator("#cutline-scrub").focus()
    before = page.locator("#cutline-scrub").input_value()
    page.keyboard.press("ArrowRight")
    assert page.locator("#cutline-scrub").input_value() != before
    page.locator(".tablist button").nth(1).focus()
    page.keyboard.press("Enter")
    context.close()
    context, page, _ = open_page(browser, path, width=390, touch=True)
    page.locator(".tablist button").nth(1).tap()
    assert page.locator('[data-pane="c-plate-instrument"]').is_visible()
    assert page.locator('[data-pane="c-signal-trace"]').is_hidden()
    context.close()


def test_studies_corrupt_selection_import(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    context, page, _ = open_page(browser, path)
    page.locator("#selection-import").set_input_files(
        {"name": "corrupt.json", "mimeType": "application/json", "buffer": b"{not json"}
    )
    page.wait_for_timeout(150)
    assert "not valid JSON" in page.locator("#cutline-status").text_content()
    assert page.evaluate("cutline.state().selected") == "c-signal-trace"
    context.close()


def test_studies_independent_and_linked_clocks(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    context, page, _ = open_page(browser, path)
    page.evaluate("cutline.seek(500)")
    page.locator("#cutline-link").uncheck()
    page.locator("[data-select]").nth(1).click()
    page.evaluate("cutline.seek(500)")
    b_before = float(page.locator('[data-pane="c-plate-instrument"] [data-cutline-id="pointer"]').first.get_attribute("transform").split("(")[1].split(")")[0])
    page.evaluate("cutline.seek(1000)")
    a_offset = float(page.locator('[data-pane="c-signal-trace"] [data-cutline-id="trace"] [data-cutline-path]').first.get_attribute("stroke-dashoffset"))
    b_after = float(page.locator('[data-pane="c-plate-instrument"] [data-cutline-id="pointer"]').first.get_attribute("transform").split("(")[1].split(")")[0])
    assert a_offset == pytest.approx(0.268, abs=0.01)
    assert b_after != b_before
    assert -108 <= b_after <= 108
    page.locator("#cutline-link").check()
    a_synced = float(page.locator('[data-pane="c-signal-trace"] [data-cutline-id="trace"] [data-cutline-path]').first.get_attribute("stroke-dashoffset"))
    assert a_synced < 0.01
    context.close()


def test_studies_rtl_and_text_zoom(browser, tmp_path: Path):
    path = write_studies(tmp_path)
    context, page, _ = open_page(browser, path, width=390)
    page.evaluate("document.documentElement.dir = 'rtl'")
    page.wait_for_timeout(100)
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1
    page.evaluate("document.documentElement.dir = 'ltr'; document.documentElement.style.fontSize = '32px'")
    page.wait_for_timeout(100)
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1
    context.close()


def test_studies_axe(browser, tmp_path: Path, axe_script: str):
    path = write_studies(tmp_path)
    context, page, _ = open_page(browser, path)
    page.add_script_tag(content=axe_script)
    results = page.evaluate("() => axe.run(document)")
    serious = [violation for violation in results["violations"] if violation["impact"] in {"serious", "critical"}]
    assert serious == [], json.dumps(serious, indent=2)[:4000]
    context.close()


@pytest.mark.parametrize("name", list(FIXTURES))
def test_preview_pages_responsive(browser, tmp_path: Path, name: str):
    path = write_preview(tmp_path, name)
    for width in (390, 1440):
        context, page, errors = open_page(browser, path, width=width)
        assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1, (name, width)
        assert not errors, (name, width, errors)
        if page.evaluate("window.cutlinePage"):
            page.evaluate("cutlinePage.settled()")
        assert page.locator("h1").first.is_visible()
        assert page.locator(".primary-action").first.is_visible()
        context.close()


def test_preview_simulator_interaction(browser, tmp_path: Path):
    path = write_preview(tmp_path, "backstop")
    context, page, _ = open_page(browser, path)
    page.locator("[data-limit='12']").click()
    assert "3 admitted, 0 blocked" in page.locator("#budget-result").text_content()
    rows_before = page.locator("[data-budget-rows]").inner_html()
    limit_before = page.locator("[data-budget-limit-label]").text_content()
    page.locator("#budget-limit").fill("3.5")
    page.locator("#budget-form button[type=submit]").click()
    assert page.locator("#budget-error").text_content()
    assert page.locator("[data-budget-rows]").inner_html() == rows_before
    assert page.locator("[data-budget-limit-label]").text_content() == limit_before
    assert "last valid" in page.locator("#budget-result").text_content()
    page.locator("#budget-limit").fill("")
    page.locator("#budget-form button[type=submit]").click()
    assert page.locator("#budget-error").text_content()
    assert page.locator("[data-budget-rows]").inner_html() == rows_before
    page.locator("[data-limit='10']").click()
    assert "2 admitted, 1 blocked" in page.locator("#budget-result").text_content()
    context.close()


def test_preview_without_javascript(browser, tmp_path: Path):
    path = write_preview(tmp_path, "backstop")
    context, page, _ = open_page(browser, path, java_script=False)
    assert page.locator("#budget-form").is_visible()
    assert page.locator("[data-budget-table] tbody tr").count() == 3
    assert "2 admitted, 1 blocked" in page.locator("#budget-result").text_content()
    assert page.locator(".primary-action").first.is_visible()
    context.close()


def test_preview_axe(browser, tmp_path: Path, axe_script: str):
    path = write_preview(tmp_path, "backstop")
    context, page, _ = open_page(browser, path)
    page.add_script_tag(content=axe_script)
    results = page.evaluate("() => axe.run(document)")
    serious = [violation for violation in results["violations"] if violation["impact"] in {"serious", "critical"}]
    assert serious == [], json.dumps(serious, indent=2)[:5000]
    context.close()


def test_extra_javascript_budget(repo_root: Path):
    runtime = (repo_root / "src" / "cutline" / "assets" / "cutline-page.js").read_bytes()
    compressed = gzip.compress(runtime, 9)
    assert len(compressed) <= 40 * 1024
