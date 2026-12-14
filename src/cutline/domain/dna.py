"""Rights-safe Reference DNA normalizer and custom DirectionRecord builder.

Extracts pure mathematical typography, contrast, rhythm, and motion signatures
without retaining third-party copy, HTML, URLs, or raster assets.
"""

from __future__ import annotations

import re
import statistics
from typing import Any

from cutline.domain.color import contrast_ratio
from cutline.domain.models import (
    ColorTokens,
    Cost,
    CutlineError,
    DirectionId,
    DirectionRecord,
    Purpose,
    RadiusTokens,
    SpacingTokens,
    TypeToken,
    TypographyTokens,
)

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_HEX_RE = re.compile(r"^#([0-9A-Fa-f]{6})$")
_RGB_RE = re.compile(r"rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)(?:\s*,\s*([0-9.]+))?\s*\)")


def parse_css_color_to_hex(value: Any, fallback: str) -> str:
    """Convert a CSS hex or rgb()/rgba() string to uppercase #RRGGBB."""
    if not isinstance(value, str):
        return fallback
    text = value.strip()
    m_hex = _HEX_RE.fullmatch(text)
    if m_hex:
        return "#" + m_hex.group(1).upper()
    m_rgb = _RGB_RE.fullmatch(text)
    if m_rgb:
        alpha = float(m_rgb.group(4)) if m_rgb.group(4) is not None else 1.0
        if alpha <= 0.05:
            return fallback
        r = max(0, min(255, round(float(m_rgb.group(1)))))
        g = max(0, min(255, round(float(m_rgb.group(2)))))
        b = max(0, min(255, round(float(m_rgb.group(3)))))
        return f"#{r:02X}{g:02X}{b:02X}"
    return fallback


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    s = hex_color.lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _blend_hex(c1: str, c2: str, weight_c2: float) -> str:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    r = max(0, min(255, round(r1 * (1.0 - weight_c2) + r2 * weight_c2)))
    g = max(0, min(255, round(g1 * (1.0 - weight_c2) + g2 * weight_c2)))
    b = max(0, min(255, round(b1 * (1.0 - weight_c2) + b2 * weight_c2)))
    return f"#{r:02X}{g:02X}{b:02X}"


def _is_dark(hex_color: str) -> bool:
    return contrast_ratio("#FFFFFF", hex_color) > contrast_ratio("#000000", hex_color)


def _sanitize_font_family(value: Any, fallback: str) -> str:
    if not isinstance(value, str) or not value.strip():
        return fallback
    cleaned = re.sub(r"[;{}<>\r\n\t]", "", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)[:180]
    return cleaned or fallback


def _sanitize_name(value: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f<>]", "", value).strip()
    if not cleaned:
        raise CutlineError("INVALID_INPUT", "DNA direction name must be a non-empty string.")
    return cleaned[:60]


def _clamp_float(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num != num:  # NaN
        return default
    return max(lo, min(hi, num))


def _sanitize_easing(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = re.sub(r"[;{}<>\r\n\t]", "", value).strip()[:60]
    if not text or text in {"all", "none"}:
        return None
    return text


def normalize_dna_measurements(name: str, measurements: dict[str, Any]) -> dict[str, Any]:
    """Normalize raw numeric/CSS measurements into a pure rights-safe DNA dict."""
    clean_name = _sanitize_name(name)
    m = measurements if isinstance(measurements, dict) else {}

    # Typography
    body_size = _clamp_float(m.get("body_font_size_px"), 16.0, 10.0, 48.0)
    h1_size = _clamp_float(m.get("h1_font_size_px"), body_size * 2.5, 14.0, 160.0)
    mono_size = _clamp_float(m.get("mono_font_size_px"), max(12.0, body_size * 0.85), 10.0, 32.0)

    h1_lh_px = _clamp_float(m.get("h1_line_height_px"), h1_size * 1.1, h1_size * 0.85, h1_size * 2.2)
    body_lh_px = _clamp_float(m.get("body_line_height_px"), body_size * 1.55, body_size * 1.0, body_size * 2.5)
    h1_lh_ratio = round(h1_lh_px / h1_size, 2)
    body_lh_ratio = round(body_lh_px / body_size, 2)

    h1_weight = int(_clamp_float(m.get("h1_font_weight"), 700, 100, 900))
    body_weight = int(_clamp_float(m.get("body_font_weight"), 400, 100, 900))

    display_font = _sanitize_font_family(m.get("h1_font_family"), "Georgia, serif")
    body_font = _sanitize_font_family(m.get("body_font_family"), "Arial, Helvetica, sans-serif")
    mono_font = _sanitize_font_family(m.get("mono_font_family"), '"Courier New", Courier, monospace')

    body_width_px = _clamp_float(m.get("body_width_px"), body_size * 38.0, 200.0, 1600.0)
    body_measure_ch = round(
        _clamp_float(m.get("body_measure_ch"), body_width_px / (body_size * 0.55), 25.0, 140.0),
        1,
    )

    # Surface architecture
    surface = parse_css_color_to_hex(m.get("surface_rgb"), "#FFFFFF")
    dark = _is_dark(surface)
    default_body = "#EDF3EE" if dark else "#1A1D1F"
    body_hex = parse_css_color_to_hex(m.get("body_rgb"), default_body)
    raised = parse_css_color_to_hex(m.get("raised_rgb"), _blend_hex(surface, body_hex, 0.06))
    muted = parse_css_color_to_hex(m.get("muted_rgb"), _blend_hex(body_hex, surface, 0.32))
    default_action = "#C1FC77" if dark else "#1C4D8A"
    action = parse_css_color_to_hex(m.get("action_rgb"), default_action)
    default_on_action = "#101414" if contrast_ratio("#101414", action) >= contrast_ratio("#FFFFFF", action) else "#FFFFFF"
    on_action = parse_css_color_to_hex(m.get("on_action_rgb"), default_on_action)
    border = parse_css_color_to_hex(m.get("border_rgb"), _blend_hex(surface, body_hex, 0.18))

    contrasts = {
        "body_on_surface": round(contrast_ratio(body_hex, surface), 2),
        "muted_on_surface": round(contrast_ratio(muted, surface), 2),
        "action_on_surface": round(contrast_ratio(action, surface), 2),
        "on_action_on_action": round(contrast_ratio(on_action, action), 2),
    }

    # Rhythm
    max_container = int(_clamp_float(m.get("max_container_width_px"), 1160.0, 320.0, 2400.0))
    raw_paddings = m.get("section_paddings_y_px")
    valid_paddings = [
        float(v)
        for v in (raw_paddings if isinstance(raw_paddings, list) else [])
        if isinstance(v, (int, float)) and 8.0 <= float(v) <= 400.0
    ]
    median_section_pad = round(statistics.median(valid_paddings)) if valid_paddings else 64
    control_radius = round(_clamp_float(m.get("control_radius_px"), 6.0, 0.0, 999.0))
    surface_radius = round(_clamp_float(m.get("surface_radius_px"), 10.0, 0.0, 999.0))

    # Motion signature
    raw_durations = m.get("transition_durations_ms")
    durations = sorted(
        {
            round(float(v))
            for v in (raw_durations if isinstance(raw_durations, list) else [])
            if isinstance(v, (int, float)) and 10.0 <= float(v) <= 10_000.0
        }
    )[:8]
    raw_easings = m.get("transition_easings")
    easings = sorted(
        {
            cleaned
            for item in (raw_easings if isinstance(raw_easings, list) else [])
            if (cleaned := _sanitize_easing(item)) is not None
        }
    )[:8]
    motion_mode = "observed" if durations else "static"

    return {
        "name": clean_name,
        "typography": {
            "h1_to_body_ratio": round(h1_size / body_size, 2),
            "display_font_family": display_font,
            "body_font_family": body_font,
            "mono_font_family": mono_font,
            "display_size_px": round(h1_size, 1),
            "body_size_px": round(body_size, 1),
            "mono_size_px": round(mono_size, 1),
            "display_weight": h1_weight,
            "body_weight": body_weight,
            "display_line_height": str(h1_lh_ratio),
            "body_line_height": str(body_lh_ratio),
            "body_measure_ch": body_measure_ch,
        },
        "surface_architecture": {
            "surface": surface,
            "raised_surface": raised,
            "body": body_hex,
            "muted": muted,
            "action": action,
            "on_action": on_action,
            "border": border,
            "dark_surface": dark,
            "contrast_ratios": contrasts,
        },
        "rhythm": {
            "max_container_width_px": max_container,
            "median_section_padding_y_px": median_section_pad,
            "control_radius_px": f"{control_radius}px",
            "surface_radius_px": f"{surface_radius}px",
        },
        "motion_signature": {
            "mode": motion_mode,
            "durations_ms": durations,
            "easings": easings,
        },
    }


def _choose_base_direction_id(dna: dict[str, Any]) -> DirectionId:
    surface = dna["surface_architecture"]
    typo = dna["typography"]
    display_lower = typo["display_font_family"].lower()
    is_serif = any(token in display_lower for token in ("serif", "georgia", "fraunces", "garamond", "palatino", "lora"))
    if surface["dark_surface"]:
        return DirectionId.signal
    if is_serif:
        return DirectionId.plate
    if typo["h1_to_body_ratio"] >= 2.8:
        return DirectionId.press
    return DirectionId.workbench


def direction_record_from_dna(
    slug: str,
    name: str,
    dna: dict[str, Any],
    *,
    base_direction: DirectionId | None = None,
) -> DirectionRecord:
    """Build a schema-valid DirectionRecord carrying normalized DNA tokens with zero source copy."""
    if not _SLUG_RE.fullmatch(slug):
        raise CutlineError(
            "INVALID_INPUT",
            "Custom direction slug must match ^[a-z0-9][a-z0-9-]{0,63}$.",
            recovery="Use lowercase letters, digits, and hyphens.",
        )
    clean_name = _sanitize_name(name)
    surf = dna["surface_architecture"]
    typo = dna["typography"]
    rhythm = dna["rhythm"]
    motion = dna["motion_signature"]
    dark = bool(surf.get("dark_surface", _is_dark(surf["surface"])))

    direction_id = base_direction or _choose_base_direction_id(dna)
    error_hex = "#FF9C9C" if dark else "#A02C2C"
    success_hex = "#8EE6B0" if dark else "#2E6B4F"
    focus_hex = surf["action"] if contrast_ratio(surf["action"], surf["surface"]) >= 3.0 else surf["body"]
    link_hex = surf["action"] if contrast_ratio(surf["action"], surf["surface"]) >= 4.5 else surf["body"]

    median_pad = max(16, min(400, int(rhythm["median_section_padding_y_px"])))
    max_container = int(rhythm["max_container_width_px"])
    display_px = float(typo["display_size_px"])
    body_px = float(typo["body_size_px"])
    mono_px = float(typo.get("mono_size_px", 13.0))

    motion_speed = 1.0
    if motion["mode"] == "observed" and motion["durations_ms"]:
        median_ms = statistics.median(motion["durations_ms"])
        motion_speed = round(max(0.5, min(2.0, 240.0 / max(80.0, median_ms))), 2)

    ease_choice = "out_cubic"
    if motion["mode"] == "static":
        ease_choice = "linear"
    elif any("ease-in-out" in e for e in motion.get("easings", [])):
        ease_choice = "in_out_cosine"

    return DirectionRecord(
        id=direction_id,
        name=clean_name,
        feeling=f"Extracted mathematical DNA ({'dark' if dark else 'light'} surface, {typo['h1_to_body_ratio']}x type scale).",
        intent=f"Apply extracted surface, typography, and rhythm ratios from {clean_name} without reusing source copy or imagery.",
        uses=f"Pages adopting a {max_container}px container, {median_pad}px vertical rhythm, and {rhythm['control_radius_px']} control radius.",
        avoid="Do not copy source wording, layout markup, or third-party media from the analyzed reference.",
        composition_desktop=f"Contained {max_container}px measure with {median_pad}px section cadence and {typo['body_measure_ch']}ch body column.",
        composition_mobile="Single-column reflow keeping the primary action reachable before motion settles.",
        interaction=(
            f"Observed transition timings ({motion['durations_ms']} ms) mapped onto compositor-only motion."
            if motion["mode"] == "observed"
            else "Static rhythm with restrained focus and hover feedback."
        ),
        incompatibilities=[
            "Verbatim visual cloning or reuse of third-party assets",
            "Low-contrast text over unverified photographic backgrounds",
        ],
        colors=ColorTokens(
            surface=surf["surface"],
            raised_surface=surf["raised_surface"],
            body=surf["body"],
            muted=surf["muted"],
            link=link_hex,
            focus=focus_hex,
            border=surf["border"],
            action=surf["action"],
            on_action=surf["on_action"],
            error=error_hex,
            success=success_hex,
            explanatory_accent=surf["action"],
        ),
        typography=TypographyTokens(
            display=TypeToken(
                font_family=typo["display_font_family"],
                font_size=f"{display_px:.0f}px",
                font_weight=int(typo.get("display_weight", 700)),
                line_height=str(typo["display_line_height"]),
                letter_spacing="-0.03em",
            ),
            body=TypeToken(
                font_family=typo["body_font_family"],
                font_size=f"{body_px:.0f}px",
                font_weight=int(typo.get("body_weight", 400)),
                line_height=str(typo["body_line_height"]),
                letter_spacing="0",
            ),
            label=TypeToken(
                font_family=typo["mono_font_family"],
                font_size="12px",
                font_weight=400,
                line_height="1.4",
                letter_spacing="0.08em",
            ),
            mono=TypeToken(
                font_family=typo["mono_font_family"],
                font_size=f"{mono_px:.0f}px",
                font_weight=400,
                line_height="1.5",
                letter_spacing="0",
            ),
        ),
        radius=RadiusTokens(
            control=str(rhythm["control_radius_px"]),
            surface=str(rhythm["surface_radius_px"]),
        ),
        spacing=SpacingTokens(
            gutter_mobile=20,
            gutter_tablet=32,
            gutter_desktop=48,
            section=median_pad,
        ),
        motion_speed=motion_speed,
        motion_default_ease=ease_choice,
        applicable_purposes=[Purpose.limit, Purpose.compare, Purpose.transform, Purpose.sequence, Purpose.static],
        tags=["custom", "dna", slug, "dark" if dark else "light"],
        reference_ids=[],
        required_assets=[],
        fallback="Render static semantic tokens with full contrast and zero motion.",
        cost=Cost.low,
        example_study_id=None,
        extensions={
            "cutline.custom-slug": slug,
            "cutline.origin": "extracted-dna",
            "cutline.dna": dna,
        },
    )
