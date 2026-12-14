"""Computed-style design contract verification against a locked ResolvedPlan.

Compares live browser computed styles and interactive state matrices against
planned design tokens, emitting deterministic CONTRACT.TOKENS and CONTRACT.STATES
findings. Unmeasured checks stay unknown.
"""

from __future__ import annotations

import re
from typing import Any

from cutline.domain.dna import parse_css_color_to_hex
from cutline.domain.models import EvidenceBasis, Finding, FindingStatus

_PX_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*px\s*$", re.IGNORECASE)
_REM_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*rem\s*$", re.IGNORECASE)
_VW_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*vw\s*$", re.IGNORECASE)
_NUM_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*$")
_CLAMP_RE = re.compile(r"^\s*clamp\(\s*([^,]+)\s*,\s*([^,]+)\s*,\s*([^)]+)\s*\)\s*$", re.IGNORECASE)


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _colors_match(expected_hex: str, observed_hex: str, *, channel_tolerance: int = 2) -> bool:
    r1, g1, b1 = _hex_to_rgb(expected_hex)
    r2, g2, b2 = _hex_to_rgb(observed_hex)
    return (
        abs(r1 - r2) <= channel_tolerance
        and abs(g1 - g2) <= channel_tolerance
        and abs(b1 - b2) <= channel_tolerance
    )


def _parse_length_expr_px(expr: str, *, width: int, root_font_px: float = 16.0) -> float | None:
    text = expr.strip()
    if not text:
        return None
    if m := _PX_RE.match(text):
        return float(m.group(1))
    if m := _REM_RE.match(text):
        return float(m.group(1)) * root_font_px
    if m := _VW_RE.match(text):
        return float(m.group(1)) * (width / 100.0)
    if m := _NUM_RE.match(text):
        return float(m.group(1))
    # Support simple additive expressions like "1.2rem + 3.4vw"
    if "+" in text:
        total = 0.0
        for part in text.split("+"):
            val = _parse_length_expr_px(part, width=width, root_font_px=root_font_px)
            if val is None:
                return None
            total += val
        return total
    return None


def _expected_length_bounds(token_value: str, *, width: int, is_display: bool) -> tuple[float, float, str] | None:
    """Return (min_allowed_px, max_allowed_px, label) for a CSS length or clamp() token."""
    text = token_value.strip()
    if m := _CLAMP_RE.match(text):
        lo = _parse_length_expr_px(m.group(1), width=width)
        hi = _parse_length_expr_px(m.group(3), width=width)
        if lo is None or hi is None:
            return None
        low_px, high_px = min(lo, hi), max(lo, hi)
        return (low_px * 0.85, high_px * 1.20, f"{text} ({low_px:.1f}–{high_px:.1f}px)")
    exact = _parse_length_expr_px(text, width=width)
    if exact is None:
        return None
    tol = max(2.0, exact * 0.12) if is_display else max(1.5, exact * 0.10)
    return (exact - tol, exact + tol, f"{text} ({exact:.1f}px)")


def _make_finding(
    rule: str,
    status: FindingStatus,
    *,
    severity: str,
    route: str,
    width: int,
    scenario: str,
    target: str,
    expected: str,
    observed: str,
    basis: EvidenceBasis,
    fix: str | None = None,
    units: str | None = None,
) -> Finding:
    return Finding(
        rule=rule,
        status=status,
        severity=severity,
        scope={"route": route, "width": width, "state": scenario},
        target=target,
        expected=expected,
        observed=observed[:600],
        units=units,
        basis=basis,
        evidence=[],
        fix=fix,
        retest="Re-run verify_design_contract after aligning CSS tokens.",
    )


def diff_computed_tokens(
    plan_tokens: dict[str, str],
    observed: dict[str, Any],
    *,
    route: str = "/",
    width: int = 1440,
    scenario: str = "contract",
) -> list[Finding]:
    """Compare live computed CSS values against locked ResolvedPlan tokens."""
    if not plan_tokens:
        return [
            _make_finding(
                "CONTRACT.TOKENS",
                FindingStatus.unknown,
                severity="advisory",
                route=route,
                width=width,
                scenario=scenario,
                target="document",
                expected="Locked ResolvedPlan tokens available for verification",
                observed="No plan tokens were supplied for this revision.",
                basis=EvidenceBasis.unknown,
                fix="Select a direction so plan.json contains locked tokens.",
            )
        ]

    obs = observed if isinstance(observed, dict) else {}
    failures: list[Finding] = []
    checked = 0

    # 1. Color token checks
    color_specs = [
        ("colors.surface", "surface", "body", "Set body background-color to var(--ct-colors-surface)."),
        ("colors.body", "body_color", "body", "Set body color to var(--ct-colors-body)."),
        ("colors.action", "action_color", ".primary-action", "Set primary CTA background-color to var(--ct-colors-action)."),
    ]
    for token_key, obs_key, default_selector, fix in color_specs:
        expected_raw = plan_tokens.get(token_key)
        entry = obs.get(obs_key)
        if not expected_raw or not isinstance(entry, dict) or not entry.get("value"):
            continue
        expected_hex = parse_css_color_to_hex(expected_raw, "")
        observed_hex = parse_css_color_to_hex(entry.get("value"), "")
        if not expected_hex or not observed_hex:
            continue
        checked += 1
        selector = str(entry.get("selector") or default_selector)
        if not _colors_match(expected_hex, observed_hex):
            failures.append(
                _make_finding(
                    "CONTRACT.TOKENS",
                    FindingStatus.fail,
                    severity="major",
                    route=route,
                    width=width,
                    scenario=scenario,
                    target=f"{selector} ({token_key})",
                    expected=f"{token_key} = {expected_hex}",
                    observed=f"{selector} computed {observed_hex} ({entry.get('value')})",
                    basis=EvidenceBasis.observed_dom,
                    fix=f"{fix} Expected {expected_hex}, got {observed_hex}.",
                )
            )

    # 2. Typography size checks
    size_specs = [
        (
            "typography.display.fontSize",
            "display_font_size",
            "h1",
            True,
            "Apply the planned display scale token (--ct-typography-display-font-size) to h1.",
        ),
        (
            "typography.body.fontSize",
            "body_font_size",
            "body",
            False,
            "Apply var(--ct-typography-body-font-size) to body text.",
        ),
    ]
    for token_key, obs_key, default_selector, is_display, fix in size_specs:
        expected_raw = plan_tokens.get(token_key)
        entry = obs.get(obs_key)
        if not expected_raw or not isinstance(entry, dict) or entry.get("value") is None:
            continue
        bounds = _expected_length_bounds(expected_raw, width=width, is_display=is_display)
        observed_px = _parse_length_expr_px(str(entry.get("value")), width=width)
        if bounds is None or observed_px is None:
            continue
        checked += 1
        lo_px, hi_px, label = bounds
        selector = str(entry.get("selector") or default_selector)
        if not (lo_px <= observed_px <= hi_px):
            failures.append(
                _make_finding(
                    "CONTRACT.TOKENS",
                    FindingStatus.fail,
                    severity="major",
                    route=route,
                    width=width,
                    scenario=scenario,
                    target=f"{selector} ({token_key})",
                    expected=f"{token_key} = {label}",
                    observed=f"{selector} computed {observed_px:.1f}px",
                    basis=EvidenceBasis.observed_dom,
                    fix=fix,
                    units="px",
                )
            )

    # 3. Control border radius check
    expected_radius_raw = plan_tokens.get("rounded.control")
    radius_entry = obs.get("control_radius")
    if expected_radius_raw and isinstance(radius_entry, dict) and radius_entry.get("value") is not None:
        exp_radius = _parse_length_expr_px(expected_radius_raw, width=width)
        obs_radius = _parse_length_expr_px(str(radius_entry.get("value")), width=width)
        if exp_radius is not None and obs_radius is not None:
            checked += 1
            selector = str(radius_entry.get("selector") or ".primary-action")
            # Pill radii (>= 24px vs 999px) count as matching pill geometry
            pill_match = exp_radius >= 24.0 and obs_radius >= 24.0
            if not pill_match and abs(obs_radius - exp_radius) > 2.0:
                failures.append(
                    _make_finding(
                        "CONTRACT.TOKENS",
                        FindingStatus.fail,
                        severity="minor",
                        route=route,
                        width=width,
                        scenario=scenario,
                        target=f"{selector} (rounded.control)",
                        expected=f"rounded.control = {exp_radius:.0f}px",
                        observed=f"{selector} computed border-radius {obs_radius:.1f}px",
                        basis=EvidenceBasis.observed_dom,
                        fix=f"Set border-radius on {selector} to var(--ct-rounded-control) ({exp_radius:.0f}px).",
                        units="px",
                    )
                )

    if checked == 0:
        return [
            _make_finding(
                "CONTRACT.TOKENS",
                FindingStatus.unknown,
                severity="advisory",
                route=route,
                width=width,
                scenario=scenario,
                target="document",
                expected="Computed styles measured against planned design tokens",
                observed="No matching computed style probes were collected.",
                basis=EvidenceBasis.unknown,
                fix="Ensure body, h1, and primary action controls are rendered and visible.",
            )
        ]

    if failures:
        return failures

    return [
        _make_finding(
            "CONTRACT.TOKENS",
            FindingStatus.pass_,
            severity="info",
            route=route,
            width=width,
            scenario=scenario,
            target="tokens",
            expected="Computed styles match locked ResolvedPlan tokens",
            observed=f"{checked} of {checked} measured computed tokens matched the locked plan.",
            basis=EvidenceBasis.observed_dom,
        )
    ]


def evaluate_state_matrix(
    state_observations: list[dict[str, Any]],
    *,
    route: str = "/",
    width: int = 1440,
    scenario: str = "contract",
) -> list[Finding]:
    """Verify interactive controls expose distinct :focus-visible, :hover, and :disabled states."""
    if not state_observations:
        return [
            _make_finding(
                "CONTRACT.STATES",
                FindingStatus.unknown,
                severity="advisory",
                route=route,
                width=width,
                scenario=scenario,
                target="interactive-controls",
                expected="Interactive controls tested for focus-visible, hover, and disabled differentiation",
                observed="No visible interactive controls were measured.",
                basis=EvidenceBasis.unknown,
                fix="Render visible buttons or links with explicit :focus-visible and :hover styles.",
            )
        ]

    failures: list[Finding] = []
    focus_checked = 0
    hover_checked = 0
    disabled_checked = 0

    for item in state_observations:
        selector = str(item.get("selector") or "control")
        if "focus_visible_distinct" in item and item["focus_visible_distinct"] is not None:
            focus_checked += 1
            if not bool(item["focus_visible_distinct"]):
                failures.append(
                    _make_finding(
                        "CONTRACT.STATES",
                        FindingStatus.fail,
                        severity="major",
                        route=route,
                        width=width,
                        scenario=scenario,
                        target=f"{selector} (:focus-visible)",
                        expected="Visible :focus-visible indicator (outline, box-shadow, or border change)",
                        observed=f"{selector} showed no distinct :focus-visible indicator ({item.get('focus_indicator', 'none')}).",
                        basis=EvidenceBasis.observed_dom,
                        fix=f"Add a clear :focus-visible outline using var(--ct-colors-focus) on {selector}.",
                    )
                )
        if "hover_distinct" in item and item["hover_distinct"] is not None:
            hover_checked += 1
            if not bool(item["hover_distinct"]):
                failures.append(
                    _make_finding(
                        "CONTRACT.STATES",
                        FindingStatus.fail,
                        severity="minor",
                        route=route,
                        width=width,
                        scenario=scenario,
                        target=f"{selector} (:hover)",
                        expected="Visible :hover style change on pointer hover",
                        observed=f"{selector} had no measurable computed style change on :hover.",
                        basis=EvidenceBasis.observed_dom,
                        fix=f"Add a distinct :hover treatment (background, border, color, underline, or filter) on {selector}.",
                    )
                )
        if item.get("disabled_checked"):
            disabled_checked += 1
            if not bool(item.get("disabled_distinct")):
                failures.append(
                    _make_finding(
                        "CONTRACT.STATES",
                        FindingStatus.fail,
                        severity="minor",
                        route=route,
                        width=width,
                        scenario=scenario,
                        target=f"{selector} (:disabled)",
                        expected="Disabled control is visually distinct from enabled controls",
                        observed=f"{selector} disabled state was visually indistinguishable from enabled state.",
                        basis=EvidenceBasis.observed_dom,
                        fix=f"Reduce opacity and set cursor: not-allowed on {selector}:disabled.",
                    )
                )

    if focus_checked == 0 and hover_checked == 0 and disabled_checked == 0:
        return [
            _make_finding(
                "CONTRACT.STATES",
                FindingStatus.unknown,
                severity="advisory",
                route=route,
                width=width,
                scenario=scenario,
                target="interactive-controls",
                expected="Interactive states measured",
                observed="Controls were present but no interactive state transitions could be measured.",
                basis=EvidenceBasis.unknown,
            )
        ]

    if failures:
        return failures

    return [
        _make_finding(
            "CONTRACT.STATES",
            FindingStatus.pass_,
            severity="info",
            route=route,
            width=width,
            scenario=scenario,
            target="interactive-controls",
            expected="Interactive controls have distinct :focus-visible, :hover, and :disabled states",
            observed=(
                f"Verified {focus_checked} focus-visible, {hover_checked} hover"
                + (f", and {disabled_checked} disabled" if disabled_checked else "")
                + " control state(s)."
            ),
            basis=EvidenceBasis.observed_dom,
        )
    ]
