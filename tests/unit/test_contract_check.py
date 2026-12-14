from __future__ import annotations

from cutline.domain.contract_check import diff_computed_tokens, evaluate_state_matrix
from cutline.domain.models import FindingStatus


def _sample_plan_tokens() -> dict[str, str]:
    return {
        "colors.surface": "#101414",
        "colors.body": "#EDF3EE",
        "colors.action": "#C1FC77",
        "typography.display.fontSize": "clamp(2.4rem, 1.2rem + 3.4vw, 4.4rem)",
        "typography.body.fontSize": "1.0625rem",
        "rounded.control": "6px",
    }


def _matching_observed() -> dict:
    return {
        "surface": {"selector": "body", "value": "rgb(16, 20, 20)"},
        "body_color": {"selector": "body", "value": "rgb(237, 243, 238)"},
        "action_color": {"selector": ".primary-action", "value": "rgb(193, 252, 119)"},
        "display_font_size": {"selector": "h1", "value": "64px"},
        "body_font_size": {"selector": "body", "value": "17px"},
        "control_radius": {"selector": ".primary-action", "value": "6px"},
    }


def test_diff_computed_tokens_passes_when_matching():
    findings = diff_computed_tokens(_sample_plan_tokens(), _matching_observed(), route="/", width=1440)
    assert findings
    assert all(f.rule == "CONTRACT.TOKENS" for f in findings)
    assert all(f.status == FindingStatus.pass_ for f in findings)
    assert all(f.scope["route"] == "/" and f.scope["width"] == 1440 for f in findings)


def test_diff_computed_tokens_flags_color_drift_with_selector_and_fix():
    observed = _matching_observed()
    observed["surface"] = {"selector": "body", "value": "rgb(255, 255, 255)"}
    observed["action_color"] = {"selector": ".primary-action", "value": "rgb(0, 0, 255)"}
    findings = diff_computed_tokens(_sample_plan_tokens(), observed, route="/pricing", width=1440)
    fails = [f for f in findings if f.status == FindingStatus.fail]
    assert len(fails) == 2
    targets = {f.target for f in fails}
    assert "body (colors.surface)" in targets
    assert ".primary-action (colors.action)" in targets
    for finding in fails:
        assert finding.rule == "CONTRACT.TOKENS"
        assert finding.scope["route"] == "/pricing"
        assert finding.fix
        assert "#" in finding.expected and "#" in finding.observed


def test_diff_computed_tokens_flags_typography_and_radius_drift():
    observed = _matching_observed()
    observed["display_font_size"] = {"selector": "h1", "value": "18px"}
    observed["body_font_size"] = {"selector": "body", "value": "12px"}
    observed["control_radius"] = {"selector": ".primary-action", "value": "24px"}
    findings = diff_computed_tokens(_sample_plan_tokens(), observed, route="/", width=1440)
    fails = [f for f in findings if f.status == FindingStatus.fail]
    assert len(fails) == 3
    rules_hit = {f.target for f in fails}
    assert "h1 (typography.display.fontSize)" in rules_hit
    assert "body (typography.body.fontSize)" in rules_hit
    assert ".primary-action (rounded.control)" in rules_hit


def test_diff_computed_tokens_reports_unknown_when_unmeasured():
    findings = diff_computed_tokens(_sample_plan_tokens(), {}, route="/", width=1440)
    assert findings
    assert any(f.status == FindingStatus.unknown for f in findings)
    assert not any(f.status == FindingStatus.pass_ for f in findings)


def test_evaluate_state_matrix_passes_when_focus_hover_and_disabled_differ():
    observations = [
        {
            "selector": ".primary-action",
            "focus_visible_distinct": True,
            "focus_indicator": "outline: 3px solid rgb(193, 252, 119)",
            "hover_distinct": True,
            "hover_changed": ["filter"],
        },
        {
            "selector": "button.submit",
            "focus_visible_distinct": True,
            "focus_indicator": "outline: 3px solid rgb(193, 252, 119)",
            "hover_distinct": True,
            "hover_changed": ["borderColor"],
            "disabled_checked": True,
            "disabled_distinct": True,
        },
    ]
    findings = evaluate_state_matrix(observations, route="/", width=1440)
    assert findings
    assert all(f.rule == "CONTRACT.STATES" for f in findings)
    assert all(f.status == FindingStatus.pass_ for f in findings)


def test_evaluate_state_matrix_fails_missing_focus_hover_and_disabled():
    observations = [
        {
            "selector": ".broken-cta",
            "focus_visible_distinct": False,
            "focus_indicator": "none",
            "hover_distinct": False,
            "hover_changed": [],
            "disabled_checked": True,
            "disabled_distinct": False,
        }
    ]
    findings = evaluate_state_matrix(observations, route="/checkout", width=768)
    fails = [f for f in findings if f.status == FindingStatus.fail]
    assert len(fails) >= 2
    assert all(f.rule == "CONTRACT.STATES" for f in fails)
    assert all(f.scope["route"] == "/checkout" and f.scope["width"] == 768 for f in fails)
    assert any("focus" in f.observed.lower() for f in fails)
    assert any("hover" in f.observed.lower() for f in fails)


def test_evaluate_state_matrix_unknown_when_no_controls_measured():
    findings = evaluate_state_matrix([], route="/", width=1440)
    assert len(findings) == 1
    assert findings[0].rule == "CONTRACT.STATES"
    assert findings[0].status == FindingStatus.unknown
