"""Bounded browser review with stable rule IDs and evidence.

Every value in a finding is measured in this run or explicitly unknown. A model
may interpret a design, but it cannot supply a browser measurement here.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cutline.adapters.browser import browser_page, chromium_browser
from cutline.domain.models import (
    BrowserContext,
    CutlineError,
    EvidenceBasis,
    Finding,
    FindingStatus,
    ReviewReport,
)

DEFAULT_VIEWPORTS = [390, 768, 1440]
SCENARIO_TIMEOUT_MS = 30_000
JOB_TIMEOUT_S = 180
MAX_EVIDENCE_BYTES = 25 * 1024 * 1024
MAX_EVIDENCE_FRAMES = 120


@dataclass(slots=True)
class ReviewSpec:
    target_id: str = "local"
    allowed_origin: str | None = None
    routes: list[str] = field(default_factory=lambda: ["/"])
    widths: list[int] = field(default_factory=lambda: list(DEFAULT_VIEWPORTS))
    primary_action_label: str | None = None
    disclosure_text: str | None = None
    expected_trace_start_ms: int = 180
    expected_trace_end_ms: int = 1080
    expected_stop_start_ms: int = 1080
    expected_stop_end_ms: int = 1260
    expected_duration_ms: int = 2000
    expected_budget: dict[str, Any] | None = None
    plan_digest: str = "unknown"
    build_digest: str = "unknown"
    route: str = "/"
    strict_static: bool = True


def _finding(
    rule: str,
    status: FindingStatus,
    *,
    severity: str,
    expected: str,
    observed: str,
    basis: EvidenceBasis,
    width: int,
    scenario: str,
    fix: str | None = None,
    evidence: list[str] | None = None,
    target: str | None = None,
    units: str | None = None,
    retest: str | None = None,
    note: str | None = None,
    route: str = "/",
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
        evidence=evidence or [],
        fix=fix,
        retest=retest,
        note=note,
    )


def _save_evidence(page: Any, selector: str | None, directory: Path, name: str, counter: list[int]) -> list[str]:
    if counter[0] >= MAX_EVIDENCE_FRAMES:
        return []
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{name}.png"
    try:
        if selector:
            element = page.locator(selector).first
            if element.count():
                element.screenshot(path=str(target), animations="disabled")
            else:
                page.screenshot(path=str(target), animations="disabled")
        else:
            page.screenshot(path=str(target), animations="disabled")
    except Exception:
        return []
    counter[0] += 1
    if target.stat().st_size > MAX_EVIDENCE_BYTES:
        target.unlink(missing_ok=True)
        return []
    return [target.name]


PRIMARY_CANDIDATES = "[data-cutline-id='primary-action'], .primary-action, [data-study-action]"


def _primary_probe_script(label: str | None) -> str:
    label_json = json.dumps(label)
    return f"""
(() => {{
  const started = performance.now();
  window.__cutlineProbe = {{ started, ready: null, box: null, hit: null, reason: null }};
  const candidates = {json.dumps(PRIMARY_CANDIDATES)};
  const label = {label_json};
  const find = () => {{
    let els = Array.from(document.querySelectorAll(candidates));
    if (!els.length && label) {{
      els = Array.from(document.querySelectorAll('a,button')).filter(el => (el.textContent || '').trim().includes(label));
    }}
    return els.find(el => {{
      const style = getComputedStyle(el);
      const rect = el.getBoundingClientRect();
      return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0 && !el.disabled && style.pointerEvents !== 'none';
    }}) || null;
  }};
  const poll = () => {{
    if (window.__cutlineProbe.ready !== null) return;
    const el = find();
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + Math.min(rect.height / 2, 22));
    window.__cutlineProbe = {{
      started,
      ready: performance.now() - started,
      box: {{ width: rect.width, height: rect.height, top: rect.top, left: rect.left }},
      hit: !!hit && (hit === el || el.contains(hit)),
      reason: null,
    }};
  }};
  const timer = setInterval(poll, 20);
  window.addEventListener('load', poll, {{ once: true }});
  window.addEventListener('DOMContentLoaded', poll, {{ once: true }});
}})();
"""


def _probe_action(page: Any, spec: ReviewSpec, width: int, scenario: str, evidence: Path, counter: list[int]) -> Finding:
    try:
        page.wait_for_timeout(600)
        data = page.evaluate("() => window.__cutlineProbe || null")
    except Exception:
        data = None
    if not data or data.get("ready") is None:
        return _finding(
            "ACTION.READY",
            FindingStatus.unknown,
            severity="major",
            expected="Primary action is present and measurable",
            observed="No primary action was found within the observation window.",
            basis=EvidenceBasis.observed_dom,
            width=width,
            scenario=scenario,
            fix="Give the primary action a stable role/name or data-cutline-id.",
            target="primary-action",
        )
    ready = float(data["ready"])
    box = data.get("box") or {}
    hit = bool(data.get("hit"))
    failed = ready > 250 or not hit or box.get("height", 0) < 24
    return _finding(
        "ACTION.READY",
        FindingStatus.fail if failed else FindingStatus.pass_,
        severity="blocker" if failed else "info",
        expected="Available from the first rendered opportunity, with a real hit area",
        observed=f"Ready after {ready:.0f} ms (sampling ±20 ms); hit-test {'passed' if hit else 'failed'}; box {box.get('width', 0):.0f}×{box.get('height', 0):.0f} px.",
        basis=EvidenceBasis.observed_event,
        width=width,
        scenario=scenario,
        fix="Remove the delay from the action wrapper. Animate only the diagram." if failed else None,
        retest="Focus and hit-test the action before the first moving frame.",
        evidence=_save_evidence(page, PRIMARY_CANDIDATES, evidence, f"action-ready-{width}", counter) if failed else [],
        target="primary-action",
        units="ms",
    )


def _overflow(page: Any, width: int, scenario: str) -> Finding:
    delta = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    failed = delta > 1
    return _finding(
        "LAYOUT.OVERFLOW",
        FindingStatus.fail if failed else FindingStatus.pass_,
        severity="blocker" if failed else "info",
        expected="Root horizontal overflow is at most 1 CSS px",
        observed=f"{delta} px root overflow",
        basis=EvidenceBasis.observed_dom,
        width=width,
        scenario=scenario,
        fix="Constrain the wide element, wrap long labels, and keep code in a contained scroller." if failed else None,
        target="html",
        units="px",
    )


def _collect_animations(page: Any) -> list[dict[str, Any]]:
    return page.evaluate(
        """() => document.getAnimations().map(animation => {
          const effect = animation.effect;
          const timing = effect.getComputedTiming();
          const target = effect.target;
          const owner = target && target.closest ? target.closest('[data-cutline-id]') : null;
          return {
            target: owner ? owner.getAttribute('data-cutline-id') : (target && target.getAttribute ? target.getAttribute('data-cutline-id') : null),
            delay: Number(timing.delay || 0),
            duration: Number(timing.duration || 0),
            endTime: Number(timing.endTime || 0),
            playState: animation.playState,
          };
        }).filter(row => row.target)"""
    )


def _timing_from_animations(animations: list[dict[str, Any]], spec: ReviewSpec) -> tuple[bool, str, list[str]]:
    notes: list[str] = []
    by_target: dict[str, dict[str, Any]] = {}
    for animation in animations:
        target = animation["target"]
        if target in {"trace", "stop"} and target not in by_target:
            by_target[target] = animation
    if "trace" not in by_target or "stop" not in by_target:
        return False, "No browser animation records for both trace and stop.", notes
    trace, stop = by_target["trace"], by_target["stop"]
    def tolerance(expected):
        return max(50.0, expected * 0.1)
    checks = [
        ("trace start", trace["delay"], spec.expected_trace_start_ms),
        ("trace end", trace["delay"] + trace["duration"], spec.expected_trace_end_ms),
        ("stop start", stop["delay"], spec.expected_stop_start_ms),
        ("stop end", stop["delay"] + stop["duration"], spec.expected_stop_end_ms),
    ]
    bad = []
    for name, observed, expected in checks:
        if abs(observed - expected) > tolerance(expected):
            bad.append(f"{name}: {observed:.0f} ms (expected {expected} ± {tolerance(expected):.0f})")
    observed_text = "; ".join(f"{name}={observed:.0f} ms" for name, observed, _ in checks)
    return (not bad), (observed_text + (". Out of tolerance: " + ", ".join(bad) if bad else "")), notes


def _timing_from_runtime(page: Any, spec: ReviewSpec) -> tuple[bool, str]:
    if not page.evaluate("() => !!((window.cutline && window.cutline.play && window.cutline.seek) || (window.cutlinePage && window.cutlinePage.seek))"):
        return False, "No Web Animations and no deterministic runtime API."
    result = page.evaluate(
        """async ({duration}) => {
          const api = (window.cutline && window.cutline.play) ? window.cutline : window.cutlinePage;
          if (api.pause) api.pause();
          api.seek(0);
          const traceOwner = document.querySelector('[data-cutline-id="trace"]');
          const trace = (traceOwner && traceOwner.querySelector('[data-cutline-path]')) || traceOwner;
          const stop = document.querySelector('[data-cutline-id="stop"]');
          if (!trace || !stop) return null;
          const events = { traceStart: null, traceEnd: null, stopStart: null, stopEnd: null };
          const start = performance.now();
          const read = () => {
            const elapsed = performance.now() - start;
            const offset = parseFloat(getComputedStyle(trace).strokeDashoffset || trace.getAttribute('stroke-dashoffset') || '1');
            const opacity = parseFloat(getComputedStyle(stop).opacity || stop.getAttribute('opacity') || '0');
            if (events.traceStart === null && offset < 0.999) events.traceStart = elapsed;
            if (events.traceEnd === null && offset <= 0.001) events.traceEnd = elapsed;
            if (events.stopStart === null && opacity > 0.02) events.stopStart = elapsed;
            if (events.stopEnd === null && opacity >= 0.999) events.stopEnd = elapsed;
            if (Object.values(events).every(value => value !== null)) clearInterval(timer);
          };
          const timer = setInterval(read, 16);
          if (api.play) api.play();
          await new Promise(resolve => setTimeout(resolve, duration + 500));
          clearInterval(timer);
          return events;
        }""",
        {"duration": spec.expected_duration_ms},
    )
    if not result or any(result.get(key) is None for key in ("traceStart", "traceEnd", "stopStart", "stopEnd")):
        return False, f"Incomplete runtime observation: {result}"
    checks = [
        ("trace start", result["traceStart"], spec.expected_trace_start_ms),
        ("trace end", result["traceEnd"], spec.expected_trace_end_ms),
        ("stop start", result["stopStart"], spec.expected_stop_start_ms),
        ("stop end", result["stopEnd"], spec.expected_stop_end_ms),
    ]
    bad = [
        f"{name}: {observed:.0f} ms (expected {expected} ± {max(50, expected * 0.1):.0f})"
        for name, observed, expected in checks
        if abs(observed - expected) > max(50, expected * 0.1)
    ]
    text = "; ".join(f"{name}={observed:.0f} ms" for name, observed, _ in checks)
    return (not bad), text + (". Out of tolerance: " + ", ".join(bad) if bad else "")


def _timing(page: Any, spec: ReviewSpec, width: int, scenario: str, evidence: Path, counter: list[int]) -> Finding:
    animations = _collect_animations(page)
    basis = EvidenceBasis.observed_dom
    measured = bool(animations)
    if animations:
        passed, observed, _notes = _timing_from_animations(animations, spec)
    else:
        passed, observed = _timing_from_runtime(page, spec)
        basis = EvidenceBasis.observed_event
        measured = not observed.startswith(("No Web Animations", "Incomplete runtime"))
    if not measured:
        return _finding(
            "MOTION.TIMING",
            FindingStatus.unknown,
            severity="major",
            expected="Planned start, end and precedence within tolerance",
            observed=observed,
            basis=EvidenceBasis.unknown,
            width=width,
            scenario=scenario,
            fix="Expose the authored scene through a deterministic runtime or Web Animations.",
            target="hero",
        )
    return _finding(
        "MOTION.TIMING",
        FindingStatus.pass_ if passed else FindingStatus.fail,
        severity="major" if not passed else "info",
        expected=f"trace {spec.expected_trace_start_ms}–{spec.expected_trace_end_ms} ms, stop {spec.expected_stop_start_ms}–{spec.expected_stop_end_ms} ms (±50 ms or 10%)",
        observed=observed,
        basis=basis,
        width=width,
        scenario=scenario,
        fix="Correct the scene timing or remove the extra delay; do not change the expected story." if not passed else None,
        retest="Re-run the same viewport and compare event deltas.",
        evidence=_save_evidence(page, "main", evidence, f"timing-{width}", counter) if not passed else [],
        target="hero",
        units="ms",
    )


def _reduced(spec: ReviewSpec, width: int, scenario: str, page: Any, evidence: Path, counter: list[int]) -> Finding:
    try:
        observed = page.evaluate(
            """() => {
              const stop = document.querySelector('[data-cutline-id="stop"]');
              const outcome = document.querySelector('[data-cutline-id="outcome"], [data-cutline-id="outcome-label"]');
              const trace = document.querySelector('[data-cutline-id="trace"] [data-cutline-path]');
              const action = document.querySelector("[data-cutline-id='primary-action'], .primary-action, [data-study-action]");
              const rect = outcome ? outcome.getBoundingClientRect() : null;
              return {
                still: window.cutline ? !!cutline.state().still : matchMedia('(prefers-reduced-motion: reduce)').matches,
                stopOpacity: stop ? parseFloat(getComputedStyle(stop).opacity || stop.getAttribute('opacity') || '0') : null,
                traceOffset: trace ? parseFloat(getComputedStyle(trace).strokeDashoffset || trace.getAttribute('stroke-dashoffset') || '0') : null,
                outcomeVisible: outcome ? !!(rect && rect.width > 0 && rect.height > 0 && getComputedStyle(outcome).visibility !== 'hidden') : null,
                actionVisible: action ? !!(action.getBoundingClientRect().width > 0 && getComputedStyle(action).visibility !== 'hidden') : false,
              };
            }"""
        )
    except Exception as error:
        return _finding(
            "MOTION.REDUCE",
            FindingStatus.unknown,
            severity="major",
            expected="Settled meaning with no spatial travel",
            observed=f"Could not inspect reduced motion: {error}",
            basis=EvidenceBasis.unknown,
            width=width,
            scenario=scenario,
            fix="Keep the settled result in the DOM under reduced motion.",
        )
    problems = []
    if observed["stopOpacity"] is not None and observed["stopOpacity"] < 0.95:
        problems.append(f"stop opacity {observed['stopOpacity']}")
    if observed["traceOffset"] is not None and observed["traceOffset"] > 0.02:
        problems.append(f"trace offset {observed['traceOffset']}")
    if observed["outcomeVisible"] is False:
        problems.append("outcome hidden")
    if not observed["actionVisible"]:
        problems.append("action hidden")
    if not observed["still"]:
        problems.append("runtime not in a reduced/still state")
    passed = not problems
    return _finding(
        "MOTION.REDUCE",
        FindingStatus.pass_ if passed else FindingStatus.fail,
        severity="major" if not passed else "info",
        expected="No nonessential spatial travel; settled meaning and controls remain",
        observed=json.dumps(observed, sort_keys=True),
        basis=EvidenceBasis.observed_dom,
        width=width,
        scenario=scenario,
        fix="Render the labeled ending and keep the outcome and action visible." if not passed else None,
        retest="Reload with reduced motion and toggle it mid-play.",
        evidence=_save_evidence(page, "main", evidence, f"reduced-{width}", counter) if not passed else [],
        target="hero",
    )


def _static_review(page: Any, width: int, scenario: str, strict: bool) -> Finding:
    try:
        observed = page.evaluate(
            """() => {
              const text = (document.querySelector('main') || document.body).innerText || '';
              const h1 = document.querySelectorAll('h1');
              const action = document.querySelector("[data-cutline-id='primary-action'], .primary-action, [data-study-action]");
              return {
                chars: text.trim().length,
                h1: h1.length,
                h1text: h1[0] ? h1[0].textContent.trim() : '',
                action: action ? (action.getAttribute('href') || action.getAttribute('data-href') || '') : '',
                actionText: action ? action.textContent.trim() : '',
                disclosure: !!document.querySelector('.disclosure, [data-cutline-id="disclosure"], .evidence-tag'),
              };
            }"""
        )
    except Exception as error:
        return _finding(
            "STATE.STATIC",
            FindingStatus.unknown,
            severity="major",
            expected="Core message, proof and primary route without JS",
            observed=f"Could not inspect no-JS HTML: {error}",
            basis=EvidenceBasis.unknown,
            width=width,
            scenario=scenario,
            fix="Render meaningful HTML without requiring JavaScript.",
        )
    passed = observed["chars"] > 200 and observed["h1"] == 1 and bool(observed["action"]) and bool(observed["actionText"])
    status = FindingStatus.pass_ if passed else (FindingStatus.fail if strict else FindingStatus.unknown)
    return _finding(
        "STATE.STATIC",
        status,
        severity="major" if not passed else "info",
        expected="Core message, proof and primary route in initial HTML",
        observed=json.dumps(observed, sort_keys=True),
        basis=EvidenceBasis.observed_dom,
        width=width,
        scenario=scenario,
        fix="Render the heading, explanation, proof and working primary link in HTML." if not passed else None,
        target="main",
    )


def _truth(page: Any, spec: ReviewSpec, width: int, scenario: str, evidence: Path, counter: list[int]) -> list[Finding]:
    findings: list[Finding] = []
    try:
        geometry = page.evaluate(
            """() => {
              const boundaryEl = document.querySelector('[data-cutline-id="boundary"] line') || document.querySelector('[data-cutline-id="stop"] line') || document.querySelector('[data-cutline-id="boundary"]');
              let boundary = null;
              if (boundaryEl) {
                if (boundaryEl.tagName.toLowerCase() === 'line') boundary = parseFloat(boundaryEl.getAttribute('x1'));
                else { const box = boundaryEl.getBBox(); boundary = box.x + box.width; }
              }
              const paths = Array.from(document.querySelectorAll('[data-cutline-id="trace"] path, [data-cutline-id="trace"] [data-cutline-path]'));
              const ends = paths.map(path => {
                try { return path.getPointAtLength(path.getTotalLength()).x; } catch { return null; }
              }).filter(value => value !== null);
              return { boundary, maxEnd: ends.length ? Math.max(...ends) : null, routes: paths.length };
            }"""
        )
        if geometry["boundary"] is not None and geometry["maxEnd"] is not None:
            crossed = geometry["maxEnd"] > geometry["boundary"] + 0.5
            findings.append(
                _finding(
                    "STATE.TRUTH",
                    FindingStatus.fail if crossed else FindingStatus.pass_,
                    severity="blocker" if crossed else "info",
                    expected="No route crosses the fixed boundary",
                    observed=f"boundary {geometry['boundary']:.1f}, furthest route end {geometry['maxEnd']:.1f}, routes {geometry['routes']}",
                    basis=EvidenceBasis.observed_dom,
                    width=width,
                    scenario=scenario,
                    fix="Clamp every route endpoint to the boundary and keep the stop fixed." if crossed else None,
                    target="boundary",
                    units="px",
                    evidence=_save_evidence(page, "[data-cutline-id='trace']", evidence, f"crossed-{width}", counter) if crossed else [],
                )
            )
        else:
            findings.append(
                _finding(
                    "STATE.TRUTH",
                    FindingStatus.unknown,
                    severity="major",
                    expected="Boundary and route endpoints can be compared",
                    observed="Boundary or route geometry was not present.",
                    basis=EvidenceBasis.unknown,
                    width=width,
                    scenario=scenario,
                    fix="Expose the boundary and trace with data-cutline-id.",
                    target="boundary",
                )
            )
    except Exception as error:
        findings.append(
            _finding(
                "STATE.TRUTH",
                FindingStatus.unknown,
                severity="major",
                expected="Boundary and route endpoints can be compared",
                observed=f"Geometry inspection failed: {error}",
                basis=EvidenceBasis.unknown,
                width=width,
                scenario=scenario,
                fix="Keep the illustration in the DOM.",
            )
        )
    if spec.expected_budget and page.evaluate("() => !!window.cutlinePage"):
        try:
            result = page.evaluate(
                """async ({limit, costs}) => {
                  const a = cutlinePage.setLimit(String(limit));
                  const read = () => ({
                    rows: Array.from(document.querySelectorAll('[data-budget-rows] .request-row')).map(row => row.className.includes('blocked') ? 'blocked' : 'admitted'),
                    spent: document.querySelector('[data-budget-spent]')?.textContent,
                    remaining: document.querySelector('[data-budget-remaining]')?.textContent,
                  });
                  const first = read();
                  const b = cutlinePage.setLimit('12');
                  const second = read();
                  cutlinePage.setLimit(String(limit));
                  return {a, b, first, second, costs};
                }""",
                {"limit": spec.expected_budget.get("limit", 10), "costs": spec.expected_budget.get("costs", [3, 4, 5])},
            )
            expected_rows = ["admitted", "admitted", "blocked"]
            ok = result["first"]["rows"] == expected_rows and result["first"]["spent"] == "7" and result["first"]["remaining"] == "3"
            ok = ok and result["second"]["rows"] == ["admitted", "admitted", "admitted"] and result["second"]["spent"] == "12"
            findings.append(
                _finding(
                    "STATE.TRUTH",
                    FindingStatus.pass_ if ok else FindingStatus.fail,
                    severity="blocker" if not ok else "info",
                    expected="Default limit 10 admits 2 and blocks 1; limit 12 admits all",
                    observed=json.dumps(result["first"] | {"at12": result["second"]}, sort_keys=True),
                    basis=EvidenceBasis.observed_dom,
                    width=width,
                    scenario=scenario,
                    fix="Recompute decisions as spent + cost <= limit and keep the last valid state." if not ok else None,
                    target="simulator",
                    evidence=_save_evidence(page, "#example", evidence, f"truth-budget-{width}", counter) if not ok else [],
                )
            )
        except Exception as error:
            findings.append(
                _finding(
                    "STATE.TRUTH",
                    FindingStatus.unknown,
                    severity="major",
                    expected="Displayed budget agrees with the fixture",
                    observed=f"Simulator could not be driven: {error}",
                    basis=EvidenceBasis.unknown,
                    width=width,
                    scenario=scenario,
                    fix="Expose a deterministic simulator state or test hooks.",
                )
            )
    if spec.disclosure_text:
        text = page.inner_text("body")
        present = spec.disclosure_text.split(".")[0].strip()[:40] in text
        findings.append(
            _finding(
                "STATE.TRUTH",
                FindingStatus.pass_ if present else FindingStatus.fail,
                severity="major" if not present else "info",
                expected="Illustrative scope is disclosed in the UI",
                observed="Disclosure present" if present else "Disclosure text not found",
                basis=EvidenceBasis.observed_dom,
                width=width,
                scenario=scenario,
                fix="Put the disclosure next to the example, not only in a tooltip." if not present else None,
                target="disclosure",
            )
        )
    return findings


def _keyboard(page: Any, spec: ReviewSpec, width: int, scenario: str, evidence: Path, counter: list[int]) -> list[Finding]:
    findings: list[Finding] = []
    try:
        tabs = page.locator(spec_tab_selector(spec)).count() if spec_tab_selector(spec) else 0
        tabs_visible = page.locator(spec_tab_selector(spec)).first.is_visible() if tabs else False
    except Exception:
        tabs = 0
        tabs_visible = False
    if tabs and tabs_visible:
        ok = page.evaluate(
            """() => {
              const list = document.querySelector('[role="tablist"], [data-tabs]');
              if (!list) return false;
              const tabs = Array.from(list.querySelectorAll('[role="tab"], button'));
              if (tabs.length < 2) return false;
              tabs[0].focus();
              return document.activeElement === tabs[0];
            }"""
        )
        if ok:
            page.keyboard.press("ArrowRight")
            ok = page.evaluate("() => !!document.activeElement && (document.activeElement.getAttribute('role') === 'tab' || document.activeElement.tagName === 'BUTTON')")
        findings.append(
            _finding(
                "ACCESS.KEYBOARD",
                FindingStatus.pass_ if ok else FindingStatus.fail,
                severity="major" if not ok else "info",
                expected="Tab switcher is keyboard operable with roles and visible selection",
                observed="ArrowRight moved focus" if ok else "The tab switcher is not reachable or not operable by keyboard.",
                basis=EvidenceBasis.observed_dom,
                width=width,
                scenario=scenario,
                fix="Use native buttons with role=tab, roving tabindex and Arrow/Home/End handling." if not ok else None,
                target="tab-switcher",
                evidence=_save_evidence(page, "[data-tabs], [role=tablist]", evidence, f"tabs-{width}", counter) if not ok else [],
            )
        )
    # Bounded focus walk.
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    seen: list[str] = []
    invisible: list[str] = []
    stalled = 0
    for _ in range(24):
        page.keyboard.press("Tab")
        info = page.evaluate(
            """() => {
              const el = document.activeElement;
              if (!el || el === document.body) return {tag: 'BODY', id: '', outline: 'none'};
              const style = getComputedStyle(el);
              const rect = el.getBoundingClientRect();
              let indicator = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0;
              let parent = el.parentElement;
              for (let i = 0; i < 2 && parent; i++, parent = parent.parentElement) {
                const ps = getComputedStyle(parent);
                if (ps.outlineStyle !== 'none' && parseFloat(ps.outlineWidth) > 0) { indicator = true; break; }
              }
              return {
                tag: el.tagName, id: el.id || el.getAttribute('data-select') || el.getAttribute('data-copy-field') || (el.textContent || '').trim().slice(0, 22),
                outline: indicator ? 'visible' : 'none',
                visible: rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden',
              };
            }"""
        )
        key = f"{info['tag']}:{info['id']}"
        if info["tag"] == "BODY":
            stalled += 1
            if stalled > 2:
                break
            continue
        stalled = 0
        if key in seen:
            break
        seen.append(key)
        if not info["visible"] or info["outline"] == "none":
            invisible.append(key)
    passed = len(seen) >= 4 and not invisible
    findings.append(
        _finding(
            "ACCESS.KEYBOARD",
            FindingStatus.pass_ if passed else FindingStatus.fail,
            severity="major" if not passed else "info",
            expected="Logical focus order, visible focus, no trap or lost selection",
            observed=f"visited {len(seen)} controls; invisible focus: {invisible or 'none'}",
            basis=EvidenceBasis.observed_dom,
            width=width,
            scenario=scenario,
            fix="Give each control native focusability and a visible :focus-visible style." if not passed else None,
            target="focus-order",
            evidence=_save_evidence(page, "main", evidence, f"keyboard-{width}", counter) if not passed else [],
        )
    )
    select = page.locator("[data-select]").first
    if select.count():
        select.focus()
        page.keyboard.press("Space")
        pressed = select.get_attribute("aria-pressed")
        findings.append(
            _finding(
                "ACCESS.KEYBOARD",
                FindingStatus.pass_ if pressed == "true" else FindingStatus.fail,
                severity="major" if pressed != "true" else "info",
                expected="Space activates the selection control",
                observed=f"aria-pressed is {pressed}",
                basis=EvidenceBasis.observed_dom,
                width=width,
                scenario=scenario,
                fix="Use a native button and update aria-pressed." if pressed != "true" else None,
                target="selection",
            )
        )
    return findings


def spec_tab_selector(spec: ReviewSpec) -> str | None:
    return getattr(spec, "tab_selector", None) or "[role=tablist], [data-tabs]"


def _contrast(page: Any, width: int, scenario: str) -> Finding:
    result = page.evaluate(
        """() => {
          const parse = value => {
            const match = value.match(/rgba?\\(([^)]+)\\)/);
            if (!match) return null;
            const parts = match[1].split(',').map(Number);
            return {r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1};
          };
          const lum = ({r, g, b}) => {
            const channel = c => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
            return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
          };
          const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
          const els = Array.from(document.querySelectorAll('h1,h2,h3,h4,p,li,a,button,label,td,th,summary,strong,code,dt,dd,span')).slice(0, 140);
          const failures = []; let tested = 0; let unverifiable = 0;
          for (const el of els) {
            const ownText = Array.from(el.childNodes).some(node => node.nodeType === 3 && node.textContent.trim());
            if (!ownText) continue;
            const style = getComputedStyle(el);
            const rect = el.getBoundingClientRect();
            if (rect.width === 0 || rect.height === 0 || style.visibility === 'hidden' || style.display === 'none') continue;
            const fg = parse(style.color); if (!fg) { unverifiable++; continue; }
            let node = el, bg = null;
            while (node && node !== document.documentElement) {
              const candidate = parse(getComputedStyle(node).backgroundColor);
              if (candidate && candidate.a > 0.95) { bg = candidate; break; }
              const image = getComputedStyle(node).backgroundImage;
              if (image && image !== 'none') { bg = null; break; }
              node = node.parentElement;
            }
            if (!bg) { unverifiable++; continue; }
            tested++;
            const size = parseFloat(style.fontSize); const weight = parseInt(style.fontWeight, 10) || 400;
            const large = size >= 24 || (size >= 18.66 && weight >= 700);
            const value = ratio(fg, bg);
            if (value < (large ? 3 : 4.5)) failures.push({text: (el.textContent || '').trim().slice(0, 40), ratio: Math.round(value * 100) / 100, size, tag: el.tagName, cls: el.className});
          }
          return {failures, tested, unverifiable};
        }"""
    )
    if result["failures"]:
        status, severity, observed = FindingStatus.fail, "major", f"{len(result['failures'])} of {result['tested']} tested text elements fall below AA: {json.dumps(result['failures'][:4])}"
    elif result["unverifiable"]:
        status, severity, observed = FindingStatus.unknown, "advisory", f"{result['tested']} pairs passed; {result['unverifiable']} text elements sit over artwork or unresolved backgrounds and need human inspection."
    else:
        status, severity, observed = FindingStatus.pass_, "info", f"{result['tested']} text pairs passed the applicable AA threshold."
    return _finding(
        "ACCESS.CONTRAST",
        status,
        severity=severity,
        expected="WCAG 2.2 AA contrast for text",
        observed=observed,
        basis=EvidenceBasis.observed_dom,
        width=width,
        scenario=scenario,
        fix="Increase the foreground/background contrast or remove the text from the artwork." if status == FindingStatus.fail else None,
        target="text",
        note="Automated scans do not certify accessibility.",
    )


def _hierarchy(page: Any, width: int, scenario: str) -> Finding:
    result = page.evaluate(
        """() => {
          const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).map(h => Number(h.tagName[1]));
          const dead = Array.from(document.querySelectorAll('a[href^="#"]')).filter(a => a.hash.length > 1 && !document.getElementById(a.hash.slice(1))).map(a => a.getAttribute('href'));
          const emptyLinks = Array.from(document.querySelectorAll('a')).filter(a => !(a.textContent.trim() || a.getAttribute('aria-label') || a.querySelector('img[alt]'))).map(a => a.getAttribute('href'));
          const images = Array.from(document.querySelectorAll('img')).filter(img => !img.getAttribute('alt') && !img.getAttribute('aria-hidden')).length;
          const skipped = [];
          for (let i = 1; i < headings.length; i++) if (headings[i] - headings[i-1] > 1) skipped.push(`${headings[i-1]} -> ${headings[i]}`);
          return {h1: headings.filter(h => h === 1).length, dead, emptyLinks, images, skipped};
        }"""
    )
    passed = result["h1"] == 1 and not result["dead"] and not result["emptyLinks"] and result["images"] == 0 and not result["skipped"]
    return _finding(
        "CONTENT.HIERARCHY",
        FindingStatus.pass_ if passed else FindingStatus.fail,
        severity="major" if not passed else "info",
        expected="One page heading, ordered headings, named links and no dead generated links",
        observed=json.dumps(result, sort_keys=True),
        basis=EvidenceBasis.observed_dom,
        width=width,
        scenario=scenario,
        fix="Fix heading order, give each link a name, and point fragments at real targets." if not passed else None,
        target="document",
    )


def _errors(errors: list[str], width: int, scenario: str) -> Finding | None:
    if not errors:
        return None
    return _finding(
        "PAGE.ERRORS",
        FindingStatus.fail,
        severity="major",
        expected="No uncaught page or console errors",
        observed="; ".join(errors[:4]),
        basis=EvidenceBasis.observed_event,
        width=width,
        scenario=scenario,
        fix="Repair the failing script or remove the unsupported feature.",
    )


def _drift(width: int, scenario: str) -> Finding:
    return _finding(
        "VISUAL.DRIFT",
        FindingStatus.unknown,
        severity="advisory",
        expected="Settled screenshot compared with an approved same-platform baseline",
        observed="No approved baseline exists for this page in this run.",
        basis=EvidenceBasis.unknown,
        width=width,
        scenario=scenario,
        fix="Create a reviewed baseline on the same browser/device scale before enabling drift checks.",
        target="page",
    )


@dataclass(slots=True)
class ReviewOutcome:
    findings: list[Finding]
    notes: list[str]
    user_agent: str = ""


def review_html_file(
    html_path: Path,
    spec: ReviewSpec,
    evidence_dir: Path,
    *,
    widths: list[int] | None = None,
) -> ReviewOutcome:
    """Run every applicable rule against one local HTML file."""
    html_path = html_path.expanduser().resolve()
    if not html_path.exists():
        raise CutlineError("INVALID_INPUT", f"Review source does not exist: {html_path}")
    return _review_source(html_path.as_uri(), spec, evidence_dir, widths=widths)


def review_url(
    url: str,
    spec: ReviewSpec,
    evidence_dir: Path,
    *,
    allowed_origin: str | None,
    allowed_routes: list[str],
    widths: list[int] | None = None,
) -> ReviewOutcome:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if allowed_origin is None or origin != allowed_origin:
        raise CutlineError("TARGET_DENIED", "The review URL is not the configured target origin.")
    if parsed.path not in allowed_routes:
        raise CutlineError("TARGET_DENIED", "The review route is not allowed for this target.")
    return _review_source(url, spec, evidence_dir, widths=widths, allowed_origin=allowed_origin, allowed_routes=allowed_routes)


def _review_source(
    source: str,
    spec: ReviewSpec,
    evidence_dir: Path,
    *,
    widths: list[int] | None = None,
    allowed_origin: str | None = None,
    allowed_routes: list[str] | None = None,
) -> ReviewOutcome:
    widths = widths or spec.widths
    findings: list[Finding] = []
    notes: list[str] = []
    counter = [0]

    def guard(route: Any, request: Any) -> None:
        from urllib.parse import urlparse

        parsed = urlparse(request.url)
        request_origin = f"{parsed.scheme}://{parsed.netloc}"
        if parsed.scheme in {"data", "blob"} or request_origin == allowed_origin:
            if request.is_navigation_request() and parsed.path not in (allowed_routes or ["/"]):
                route.abort()
                return
            route.continue_()
        else:
            route.abort()

    user_agent = ""
    with chromium_browser() as browser:
        for width in widths:
            with browser_page(browser, viewport={"width": width, "height": 900}) as page:
                if allowed_origin:
                    page.route("**/*", guard)
                errors: list[str] = []
                page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
                page.on("console", lambda message, errors=errors: errors.append(message.text) if message.type == "error" else None)
                page.add_init_script(_primary_probe_script(spec.primary_action_label))
                page.goto(source, wait_until="load")
                page.wait_for_timeout(350)
                if not user_agent:
                    try:
                        user_agent = page.evaluate("() => navigator.userAgent")
                    except Exception:
                        user_agent = "Chromium (local Playwright)"
                findings.extend(
                    [
                        _overflow(page, width, "initial"),
                        _probe_action(page, spec, width, "initial", evidence_dir, counter),
                        _timing(page, spec, width, "initial", evidence_dir, counter),
                        *_truth(page, spec, width, "initial", evidence_dir, counter),
                        _hierarchy(page, width, "initial"),
                        _contrast(page, width, "initial"),
                        *_keyboard(page, spec, width, "initial", evidence_dir, counter),
                        _drift(width, "initial"),
                    ]
                )
                error_finding = _errors(errors, width, "initial")
                if error_finding:
                    findings.append(error_finding)
        with browser_page(browser, viewport={"width": widths[0], "height": 900}, reduced_motion=True) as page:
            page.goto(source, wait_until="load")
            page.wait_for_timeout(300)
            findings.append(_reduced(spec, widths[0], "reduced", page, evidence_dir, counter))
        with browser_page(browser, viewport={"width": widths[0], "height": 900}, java_script_enabled=False) as page:
            page.goto(source, wait_until="load")
            page.wait_for_timeout(150)
            findings.append(_static_review(page, widths[0], "no-js", spec.strict_static))
        with browser_page(browser, viewport={"width": widths[0], "height": 900}) as page:
            page.goto(source, wait_until="load")
            page.wait_for_timeout(200)
            page.emulate_media(reduced_motion="reduce")
            page.wait_for_timeout(350)
            findings.append(_reduced(spec, widths[0], "toggle", page, evidence_dir, counter))
    unique: dict[tuple[str, str, str | None], Finding] = {}
    for finding in findings:
        key = (finding.rule, json.dumps(finding.scope, sort_keys=True), finding.target)
        unique.setdefault(key, finding)
    if not any(f.rule == "VISUAL.DRIFT" for f in unique.values()):
        unique[("VISUAL.DRIFT", "{}", "page")] = _drift(widths[0], "initial")
    return ReviewOutcome(list(unique.values()), notes, user_agent or "Chromium (local Playwright)")


def build_report(
    *,
    job_id: str,
    project_id: str,
    revision: int,
    spec: ReviewSpec,
    outcome: ReviewOutcome,
    user_agent: str | None = None,
    generated_at: datetime | None = None,
) -> ReviewReport:
    statuses = {finding.status for finding in outcome.findings}
    status = "partial" if FindingStatus.unknown in statuses else "complete"
    if any((finding.status == FindingStatus.fail and finding.severity == "blocker") for finding in outcome.findings):
        status = status  # blocking findings do not hide the report; the CLI exits 4
    return ReviewReport(
        job_id=job_id,
        project_id=project_id,
        revision=revision,
        build_digest=spec.build_digest,
        plan_digest=spec.plan_digest,
        context=BrowserContext(
            browser="Chromium",
            browser_version=(user_agent or outcome.user_agent or "Chromium")[:120],
            viewports=spec.widths,
            route=spec.route,
        ),
        generated_at=generated_at or datetime.now(UTC),
        status=status,
        findings=sorted(outcome.findings, key=lambda f: (f.rule, json.dumps(f.scope, sort_keys=True), f.target or "")),
        subjective=[],
        notes=outcome.notes,
    )


def report_counts(report: ReviewReport) -> dict[str, int]:
    counts: dict[str, int] = {"blocker": 0, "major": 0, "minor": 0, "advisory": 0, "pass": 0, "unknown": 0, "fail": 0}
    for finding in report.findings:
        if finding.status == FindingStatus.pass_:
            counts["pass"] += 1
        elif finding.status == FindingStatus.unknown:
            counts["unknown"] += 1
        elif finding.status == FindingStatus.fail:
            counts["fail"] += 1
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def render_review_md(report: ReviewReport) -> str:
    counts = report_counts(report)
    lines = [
        f"# Review / {report.project_id}",
        f"Revision {report.revision} · job `{report.job_id}` · status **{report.status}**",
        f"Plan `{report.plan_digest[:16]}` · build `{report.build_digest[:16]}` · {report.context.browser} {report.context.browser_version[:70]}",
        "",
        f"Counts: {', '.join(f'{key} {value}' for key, value in counts.items() if value)}",
        "",
        "## Findings",
    ]
    for finding in report.findings:
        lines.extend(
            [
                f"### {finding.rule} · {finding.status.value} · {finding.severity}",
                f"- Scope: {json.dumps(finding.scope, sort_keys=True)}",
                f"- Target: {finding.target or 'document'}",
                f"- Expected: {finding.expected}",
                f"- Observed: {finding.observed}",
                f"- Basis: {finding.basis.value}",
                f"- Evidence: {', '.join(finding.evidence) or 'none'}",
                f"- Fix: {finding.fix or 'none'}",
                "",
            ]
        )
    lines.extend(["## Limits", "Automated browser checks do not certify accessibility or taste. Missing measurements stay unknown.", ""])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Bounded job manager
# ---------------------------------------------------------------------------

JOB_ID_RE = re.compile(r"^job-[a-z0-9-]{6,60}$")
ACTIVE_STATUSES = {"queued", "running"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _job_dir(store: Any, project_id: str, job_id: str) -> Path:
    if not JOB_ID_RE.fullmatch(job_id):
        raise CutlineError("INVALID_INPUT", "Invalid job ID.", recovery="Use the job ID returned by review_build.")
    from cutline.paths import safe_join

    return safe_join(store.project_dir(project_id), "jobs", job_id)


def _job_status(job_dir: Path) -> dict[str, Any]:
    path = job_dir / "status.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _write_job_status(job_dir: Path, payload: dict[str, Any]) -> None:
    from cutline.paths import atomic_write_text

    atomic_write_text(job_dir / "status.json", json.dumps(payload, indent=2) + "\n")


def review_project(
    service: Any,
    *,
    project_id: str,
    revision: int | None = None,
    target_id: str | None = None,
    routes: list[str] | None = None,
    viewports: list[int] | None = None,
    mode: str = "start",
    job_id: str | None = None,
) -> dict[str, Any]:
    store = service.store
    if not store.exists(project_id):
        raise CutlineError("NO_MATCH", f"Unknown project {project_id}.", recovery="Compose studies first.")
    revision = revision or store.latest_revision(project_id)
    if revision < 1:
        raise CutlineError("NO_MATCH", "The project has no revisions yet.")
    if mode not in {"start", "status", "cancel"}:
        raise CutlineError("INVALID_INPUT", "mode must be start, status or cancel")
    if mode == "start" and job_id:
        raise CutlineError("INVALID_INPUT", "job_id is only valid with mode=status or mode=cancel")
    if mode in {"status", "cancel"} and not job_id:
        raise CutlineError("INVALID_INPUT", "job_id is required with mode=status or mode=cancel")

    if mode == "start":
        for name in ("preview.html", "timeline.json", "brief.json"):
            if not store.has_artifact(project_id, revision, name):
                raise CutlineError(
                    "NO_MATCH",
                    f"Revision {revision} has no {name}; select a direction before reviewing.",
                    current_revision=store.latest_revision(project_id),
                    recovery="Run select_direction, then review_build again.",
                )
        active = []
        for child in (store.project_dir(project_id) / "jobs").iterdir():
            if not child.is_dir():
                continue
            status = _job_status(child).get("status")
            if status in ACTIVE_STATUSES:
                active.append(child.name)
        if active:
            raise CutlineError(
                "BUDGET_EXCEEDED",
                "One browser job is already active for this project.",
                recovery=f"Poll job {active[0]} with mode=status, or cancel it first.",
            )
        target = target_id or "demo"
        allowed_origin = None
        allowed_routes = ["/"]
        if target not in {"demo", "local", "project"}:
            targets = store.targets(project_id)
            if target not in targets:
                raise CutlineError(
                    "TARGET_DENIED",
                    f"Target {target} is not configured for this project.",
                    recovery="An administrator must bind the target ID to an exact allowed origin first.",
                )
            allowed_origin = targets[target]["origin"]
            allowed_routes = targets[target].get("routes", ["/"])
        widths = sorted({int(width) for width in (viewports or DEFAULT_VIEWPORTS)})
        if any(width < 240 or width > 4320 for width in widths):
            raise CutlineError("INVALID_INPUT", "Viewport widths must be between 240 and 4320.")
        for route in routes or ["/"]:
            if route not in allowed_routes:
                raise CutlineError("TARGET_DENIED", f"Route {route} is not allowed for target {target}.")
        job = f"job-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}"
        directory = _job_dir(store, project_id, job)
        directory.mkdir(parents=True, mode=0o700)
        request = {
            "schema_version": "1.0",
            "job_id": job,
            "project_id": project_id,
            "revision": revision,
            "target_id": target,
            "allowed_origin": allowed_origin,
            "routes": routes or ["/"],
            "allowed_routes": allowed_routes,
            "viewports": widths,
            "store_base": str(store.base),
            "created_at": _now(),
        }
        from cutline.paths import atomic_write_text

        atomic_write_text(directory / "request.json", json.dumps(request, indent=2) + "\n")
        _write_job_status(directory, {"status": "queued", "updated_at": _now()})
        with open(directory / "worker.log", "ab") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "cutline.adapters.review_worker", str(directory)],
                stdout=log,
                stderr=log,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
        atomic_write_text(directory / "process.json", json.dumps({"pid": process.pid, "started_at": _now()}, indent=2) + "\n")
        return {
            "job_id": job,
            "status": "queued",
            "mode": "start",
            "project_id": project_id,
            "revision": revision,
            "target_id": target,
            "viewports": widths,
            "routes": routes or ["/"],
            "poll": f"review_build mode=status job_id={job}",
            "expires_at": (datetime.now(UTC) + timedelta(days=7)).isoformat(timespec="seconds"),
        }

    directory = _job_dir(store, project_id, job_id or "")
    if not directory.exists():
        raise CutlineError("ARTIFACT_EXPIRED", "That review job does not exist or has expired.", recovery="Start a new review job.")
    status = _job_status(directory)
    process_info: dict[str, Any] = {}
    if (directory / "process.json").exists():
        try:
            process_info = json.loads((directory / "process.json").read_text())
        except json.JSONDecodeError:
            process_info = {}
    if mode == "cancel":
        pid = process_info.get("pid")
        if isinstance(pid, int):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(os.getpgid(pid), 15)
        _write_job_status(directory, {**status, "status": "cancelled", "updated_at": _now()})
        return {"job_id": job_id, "mode": "cancel", "status": "cancelled"}

    started = status.get("started_at") or process_info.get("started_at")
    if started and status.get("status") in ACTIVE_STATUSES:
        try:
            age = (datetime.now(UTC) - datetime.fromisoformat(started)).total_seconds()
        except ValueError:
            age = 0
        if age > JOB_TIMEOUT_S:
            pid = process_info.get("pid")
            if isinstance(pid, int):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(os.getpgid(pid), 9)
            _write_job_status(directory, {"status": "failed", "error": "Job exceeded its 180-second budget.", "updated_at": _now()})
            status = _job_status(directory)
    report_path = directory / "report.json"
    if report_path.exists():
        completed_at = status.get("completed_at")
        if completed_at:
            try:
                if datetime.now(UTC) - datetime.fromisoformat(completed_at) > timedelta(days=7):
                    raise CutlineError("ARTIFACT_EXPIRED", "That review report has expired.", recovery="Start a new review job.")
            except ValueError:
                pass
        report = ReviewReport.model_validate_json(report_path.read_text(encoding="utf-8"))
        counts = report_counts(report)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for finding in report.findings:
            grouped.setdefault(finding.rule, []).append(
                {
                    "status": finding.status.value,
                    "severity": finding.severity,
                    "scope": finding.scope,
                    "target": finding.target,
                    "expected": finding.expected,
                    "observed": finding.observed,
                    "units": finding.units,
                    "basis": finding.basis.value,
                    "evidence": finding.evidence,
                    "fix": finding.fix,
                    "retest": finding.retest,
                }
            )
        return {
            "job_id": job_id,
            "mode": "status",
            "status": report.status,
            "revision": report.revision,
            "counts": counts,
            "findings_by_rule": grouped,
            "context": report.context.model_dump(mode="json"),
            "generated_at": report.generated_at.isoformat(),
            "report_files": ["report.json", "REVIEW.md"],
            "limits": "Automated checks do not certify accessibility or taste. Unknown values are not passes.",
        }
    return {
        "job_id": job_id,
        "mode": "status",
        "status": status.get("status", "unknown"),
        "progress": status.get("progress"),
        "updated_at": status.get("updated_at"),
        "error": status.get("error"),
        "poll": f"review_build mode=status job_id={job_id}",
    }
