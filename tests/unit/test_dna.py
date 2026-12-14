from __future__ import annotations

import json
from pathlib import Path

import pytest

from cutline.adapters.catalog import load_catalog
from cutline.adapters.dna_extractor import validate_dna_url
from cutline.domain.dna import direction_record_from_dna, normalize_dna_measurements
from cutline.domain.models import CutlineError, DirectionRecord


def _sample_measurements() -> dict:
    return {
        "h1_font_size_px": 48.0,
        "h1_font_family": '"Fraunces", Georgia, serif',
        "h1_font_weight": 700,
        "h1_line_height_px": 52.8,
        "body_font_size_px": 16.0,
        "body_font_family": '"Plus Jakarta Sans", Arial, sans-serif',
        "body_font_weight": 400,
        "body_line_height_px": 25.6,
        "body_width_px": 640.0,
        "mono_font_family": '"IBM Plex Mono", monospace',
        "mono_font_size_px": 13.0,
        "surface_rgb": "rgb(250, 246, 233)",
        "raised_rgb": "rgb(243, 237, 220)",
        "body_rgb": "rgb(42, 38, 29)",
        "muted_rgb": "rgb(110, 101, 85)",
        "action_rgb": "rgb(172, 56, 24)",
        "on_action_rgb": "rgb(255, 248, 236)",
        "border_rgb": "rgb(212, 203, 181)",
        "max_container_width_px": 1180,
        "section_paddings_y_px": [64, 80, 96, 80],
        "control_radius_px": 6.0,
        "surface_radius_px": 12.0,
        "transition_durations_ms": [180, 320, 180],
        "transition_easings": ["cubic-bezier(0.22, 1, 0.36, 1)", "ease-out"],
    }


def test_normalize_dna_measurements_computes_ratios_contrast_rhythm_and_motion():
    dna = normalize_dna_measurements("Warm Editorial", _sample_measurements())
    assert dna["typography"]["h1_to_body_ratio"] == pytest.approx(3.0)
    assert "Fraunces" in dna["typography"]["display_font_family"]
    assert "Plus Jakarta Sans" in dna["typography"]["body_font_family"]
    assert dna["typography"]["body_measure_ch"] > 40

    surface = dna["surface_architecture"]
    assert surface["surface"] == "#FAF6E9"
    assert surface["raised_surface"] == "#F3EDDC"
    assert surface["body"] == "#2A261D"
    assert surface["action"] == "#AC3818"
    assert surface["contrast_ratios"]["body_on_surface"] > 12.0
    assert surface["contrast_ratios"]["on_action_on_action"] > 4.5

    rhythm = dna["rhythm"]
    assert rhythm["max_container_width_px"] == 1180
    assert rhythm["median_section_padding_y_px"] == 80
    assert rhythm["control_radius_px"] == "6px"
    assert rhythm["surface_radius_px"] == "12px"

    motion = dna["motion_signature"]
    assert motion["mode"] == "observed"
    assert motion["durations_ms"] == [180, 320]
    assert "ease-out" in motion["easings"]


def test_normalize_dna_static_motion_when_no_transitions_observed():
    raw = _sample_measurements()
    raw["transition_durations_ms"] = []
    raw["transition_easings"] = []
    dna = normalize_dna_measurements("Quiet Print", raw)
    assert dna["motion_signature"]["mode"] == "static"
    assert dna["motion_signature"]["durations_ms"] == []


def test_direction_record_from_dna_validates_and_loads_in_custom_catalog(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CUTLINE_DATA_DIR", str(tmp_path / "data"))
    dna = normalize_dna_measurements("Warm Editorial", _sample_measurements())
    record = direction_record_from_dna("warm-editorial", "Warm Editorial", dna)
    validated = DirectionRecord.model_validate(record.model_dump(mode="json"))
    assert validated.name == "Warm Editorial"
    assert validated.extensions["cutline.custom-slug"] == "warm-editorial"
    assert validated.colors.surface == "#FAF6E9"

    custom_dir = tmp_path / "data" / "catalog" / "custom_directions"
    custom_dir.mkdir(parents=True)
    (custom_dir / "warm-editorial.json").write_text(validated.model_dump_json(indent=2) + "\n", encoding="utf-8")

    catalog = load_catalog()
    assert len(catalog.directions) == 6
    assert "warm-editorial" in catalog.custom_directions
    assert catalog.custom_directions["warm-editorial"].name == "Warm Editorial"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://example.com/",
        "https://127.0.0.1/",
        "https://10.0.0.5/app",
        "https://192.168.1.10/",
        "https://169.254.169.254/latest/meta-data/",
        "https://[::1]/",
        "https://localhost/dashboard",
        "file:///etc/passwd",
        "javascript:alert(1)",
    ],
)
def test_ssrf_and_scheme_rejection(bad_url: str, monkeypatch):
    monkeypatch.setenv("CUTLINE_DNA_ALLOW_URL", "1")
    with pytest.raises(CutlineError) as err:
        validate_dna_url(bad_url, allow_file=False)
    assert err.value.code == "TARGET_DENIED"


def test_external_url_requires_opt_in_env_var(monkeypatch):
    monkeypatch.delenv("CUTLINE_DNA_ALLOW_URL", raising=False)
    with pytest.raises(CutlineError) as err:
        validate_dna_url("https://example.com/", allow_file=False)
    assert err.value.code == "TARGET_DENIED"


def test_no_copy_fields_present_in_normalized_dna():
    raw = _sample_measurements()
    raw["secret_text"] = "DO_NOT_LEAK_THIS_PROPRIETARY_COPY"
    dna = normalize_dna_measurements("Clean Spec", raw)
    serialized = json.dumps(dna)
    assert "DO_NOT_LEAK_THIS_PROPRIETARY_COPY" not in serialized
