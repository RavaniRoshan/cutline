from __future__ import annotations

import json
from pathlib import Path

import pytest

from cutline.adapters.catalog import load_catalog
from cutline.adapters.dna_extractor import extract_dna_from_html
from cutline.domain.models import DirectionRecord

pytestmark = pytest.mark.browser

DNA_FIXTURE_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>SECRET_TITLE_SHOULD_NEVER_LEAK</title>
<style>
  body {
    margin: 0;
    background-color: #121619;
    color: #eef2f5;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 16px;
    line-height: 24px;
  }
  main { max-width: 1120px; margin: 0 auto; }
  section { padding: 72px 24px; }
  h1 {
    font-family: Georgia, serif;
    font-size: 48px;
    font-weight: 700;
    line-height: 52px;
    margin: 0 0 16px 0;
  }
  p { max-width: 600px; }
  .card {
    background-color: #1b2226;
    border: 1px solid #354149;
    border-radius: 14px;
    padding: 24px;
  }
  .muted { color: #96a4ad; }
  code { font-family: "Courier New", monospace; font-size: 13px; }
  .cta {
    display: inline-block;
    background-color: #c1fc77;
    color: #121619;
    border-radius: 8px;
    padding: 12px 20px;
    transition: transform 240ms cubic-bezier(0.22, 1, 0.36, 1), opacity 180ms ease-out;
  }
</style>
</head>
<body>
  <main>
    <section>
      <h1>PROPRIETARY_HEADLINE_CANARY_99182</h1>
      <p>CONFIDENTIAL_BODY_PARAGRAPH_CANARY_77412 that must never appear in extracted DNA tokens.</p>
      <div class="card">
        <p class="muted">PRIVATE_CAPTION_CANARY_55201</p>
        <code>SECRET_SNIPPET_CANARY_33104</code>
        <a class="cta" href="#go">SECRET_CTA_CANARY_11902</a>
      </div>
    </section>
    <section>
      <p>ANOTHER_CONFIDENTIAL_SENTENCE_88421</p>
    </section>
  </main>
</body>
</html>
"""


def test_browser_dna_extraction_zero_copy_leak_and_accurate_tokens(tmp_path: Path, monkeypatch, chromium_path: Path):
    monkeypatch.setenv("CUTLINE_DATA_DIR", str(tmp_path / "data"))
    fixture = tmp_path / "reference.html"
    fixture.write_text(DNA_FIXTURE_HTML, encoding="utf-8")

    result = extract_dna_from_html(fixture, name="Dark Instrument", save_as="dark-instrument")

    serialized = json.dumps(result)
    for canary in (
        "SECRET_TITLE_SHOULD_NEVER_LEAK",
        "PROPRIETARY_HEADLINE_CANARY_99182",
        "CONFIDENTIAL_BODY_PARAGRAPH_CANARY_77412",
        "PRIVATE_CAPTION_CANARY_55201",
        "SECRET_SNIPPET_CANARY_33104",
        "SECRET_CTA_CANARY_11902",
        "ANOTHER_CONFIDENTIAL_SENTENCE_88421",
    ):
        assert canary not in serialized, f"Leaked source text canary: {canary}"

    dna = result["dna"]
    assert dna["typography"]["h1_to_body_ratio"] == pytest.approx(3.0, abs=0.05)
    assert "Georgia" in dna["typography"]["display_font_family"]
    assert "Arial" in dna["typography"]["body_font_family"]
    assert dna["surface_architecture"]["surface"] == "#121619"
    assert dna["surface_architecture"]["body"] == "#EEF2F5"
    assert dna["surface_architecture"]["action"] == "#C1FC77"
    assert dna["surface_architecture"]["contrast_ratios"]["body_on_surface"] > 14.0
    assert dna["rhythm"]["control_radius_px"] == "8px"
    assert dna["rhythm"]["surface_radius_px"] == "14px"
    assert dna["rhythm"]["median_section_padding_y_px"] == 72
    assert dna["motion_signature"]["mode"] == "observed"
    assert 240 in dna["motion_signature"]["durations_ms"]

    record = DirectionRecord.model_validate(result["direction_record"])
    assert record.extensions["cutline.custom-slug"] == "dark-instrument"
    assert result["saved_slug"] == "dark-instrument"

    # Saved custom direction is discoverable via load_catalog()
    catalog = load_catalog()
    assert len(catalog.directions) == 6
    assert "dark-instrument" in catalog.custom_directions
