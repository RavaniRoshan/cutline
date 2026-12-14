"""Live Motion Oscilloscope: frame contact sheets and layout-thrash telemetry."""

from __future__ import annotations

import asyncio
import math
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cutline.adapters.browser import browser_page, chromium_browser
from cutline.domain.models import CutlineError, EvidenceBasis, Finding, FindingStatus
from cutline.domain.png_codec import stitch_contact_sheet

DEFAULT_SAMPLE_MS = [0, 150, 350, 700, 1200]
DEFAULT_VIEWPORT = {"width": 640, "height": 480}
VALID_TRIGGERS = {"load", "click", "hover", "scroll"}
MAX_FRAMES = 5
MAX_SAMPLE_MS = 10_000
CLS_LIMIT = 0.05
REDUCED_TRAVEL_LIMIT_PX = 2.0
MAX_CONCURRENT_FOCAL = 2
LARGE_ELEMENT_MIN_AREA = 4_000

LAYOUT_THRASH_PROPERTIES = frozenset(
    {
        "width",
        "height",
        "top",
        "left",
        "right",
        "bottom",
        "margin",
        "margin-top",
        "margin-right",
        "margin-bottom",
        "margin-left",
        "margintop",
        "marginright",
        "marginbottom",
        "marginleft",
        "padding",
        "padding-top",
        "padding-right",
        "padding-bottom",
        "padding-left",
        "paddingtop",
        "paddingright",
        "paddingbottom",
        "paddingleft",
    }
)

_OBSERVER_INIT_SCRIPT = """
(() => {
  const lab = { cls: 0, shifts: [] };
  window.__cutlineMotionLab = lab;
  if (typeof PerformanceObserver !== 'undefined') {
    try {
      const obs = new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput && typeof entry.value === 'number') {
            lab.cls += entry.value;
            lab.shifts.push({
              value: Math.round(entry.value * 10000) / 10000,
              startTime: Math.round(entry.startTime),
            });
          }
        }
      });
      obs.observe({ type: 'layout-shift', buffered: true });
    } catch (_) {
      // layout-shift observer not supported in this context
    }
  }
  const cssSelector = (el) => {
    if (!el || el.nodeType !== 1) return 'unknown';
    if (el.id) return '#' + CSS.escape(el.id);
    const cutId = el.getAttribute('data-cutline-id');
    if (cutId) return '[data-cutline-id="' + CSS.escape(cutId) + '"]';
    const parts = [];
    let cur = el;
    for (let depth = 0; cur && cur.nodeType === 1 && depth < 4; depth++) {
      let part = cur.tagName.toLowerCase();
      if (cur.id) {
        parts.unshift('#' + CSS.escape(cur.id));
        break;
      }
      const parent = cur.parentElement;
      if (parent) {
        const siblings = Array.from(parent.children).filter((s) => s.tagName === cur.tagName);
        if (siblings.length > 1) {
          part += ':nth-of-type(' + (siblings.indexOf(cur) + 1) + ')';
        }
      }
      parts.unshift(part);
      cur = parent;
    }
    return parts.join(' > ');
  };
  const META_KEYS = new Set(['offset', 'computedOffset', 'easing', 'composite']);
  lab.snapshot = () => {
    const animations = [];
    for (const anim of document.getAnimations()) {
      const effect = anim.effect;
      if (!effect || !effect.target) continue;
      const target = effect.target;
      const selector = cssSelector(target);
      const timing = effect.getComputedTiming ? effect.getComputedTiming() : {};
      let keyframes = [];
      try {
        keyframes = effect.getKeyframes ? effect.getKeyframes() : [];
      } catch (_) {
        keyframes = [];
      }
      const props = new Set();
      let easing = 'linear';
      for (const kf of keyframes) {
        if (kf && typeof kf === 'object') {
          if (kf.easing && kf.easing !== 'linear') easing = String(kf.easing);
          for (const key of Object.keys(kf)) {
            if (!META_KEYS.has(key) && kf[key] !== undefined && kf[key] !== null) {
              props.add(key);
            }
          }
        }
      }
      const rect = target.getBoundingClientRect ? target.getBoundingClientRect() : { left: 0, top: 0, width: 0, height: 0 };
      const style = getComputedStyle(target);
      animations.push({
        selector,
        properties: Array.from(props).sort(),
        delay: Number(timing.delay || 0),
        duration: typeof timing.duration === 'number' ? Number(timing.duration) : 0,
        easing: String(timing.easing || easing || 'linear'),
        playState: String(anim.playState || 'idle'),
        rect: {
          left: Math.round(rect.left * 100) / 100,
          top: Math.round(rect.top * 100) / 100,
          width: Math.round(rect.width * 100) / 100,
          height: Math.round(rect.height * 100) / 100,
        },
        visible: rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && parseFloat(style.opacity || '1') > 0.05,
      });
    }
    return {
      cls: Math.round(lab.cls * 10000) / 10000,
      shifts: lab.shifts.slice(0, 20),
      animations,
    };
  };
  lab.measureSelectors = (selectors) => {
    const out = {};
    for (const sel of selectors) {
      let el = null;
      try {
        el = document.querySelector(sel);
      } catch (_) {
        el = null;
      }
      if (!el) continue;
      const rect = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      out[sel] = {
        left: rect.left,
        top: rect.top,
        width: rect.width,
        height: rect.height,
        visible: rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && parseFloat(style.opacity || '1') > 0.05,
      };
    }
    return out;
  };
})();
"""


def _normalize_samples(sample_ms: list[int] | None) -> list[int]:
    values = list(DEFAULT_SAMPLE_MS) if sample_ms is None else [int(v) for v in sample_ms]
    if not values:
        raise CutlineError("INVALID_INPUT", "sample_ms must contain at least one timestamp.")
    if len(values) > MAX_FRAMES:
        raise CutlineError("INVALID_INPUT", f"At most {MAX_FRAMES} frame timestamps are allowed.")
    if any(v < 0 or v > MAX_SAMPLE_MS for v in values):
        raise CutlineError("INVALID_INPUT", f"sample_ms values must be between 0 and {MAX_SAMPLE_MS}.")
    ordered = sorted(set(values))
    if len(ordered) != len(values):
        raise CutlineError("INVALID_INPUT", "sample_ms timestamps must be unique.")
    return ordered


def _parse_viewport(viewport: str | dict[str, int] | None) -> dict[str, int]:
    if viewport is None:
        return dict(DEFAULT_VIEWPORT)
    if isinstance(viewport, dict):
        w, h = int(viewport["width"]), int(viewport["height"])
    else:
        try:
            w_s, h_s = viewport.lower().split("x", 1)
            w, h = int(w_s), int(h_s)
        except ValueError as error:
            raise CutlineError("INVALID_INPUT", "viewport must look like 640x480") from error
    if not (240 <= w <= 2560 and 240 <= h <= 2560):
        raise CutlineError("INVALID_INPUT", "viewport dimensions must be between 240 and 2560")
    return {"width": w, "height": h}


def _apply_trigger(page: Any, trigger: str, selector: str | None) -> None:
    if trigger == "load":
        return
    if trigger == "scroll":
        page.evaluate("() => window.scrollBy(0, 600)")
        return
    assert selector is not None
    locator = page.locator(selector).first
    if locator.count() == 0:
        raise CutlineError("NO_MATCH", f"Trigger selector not found on page: {selector}")
    if trigger == "click":
        locator.click()
    elif trigger == "hover":
        locator.hover()


def _origin_guard(allowed_origin: str, allowed_routes: list[str] | None):
    def guard(route: Any, request: Any) -> None:
        parsed = urlparse(request.url)
        request_origin = f"{parsed.scheme}://{parsed.netloc}"
        if parsed.scheme in {"data", "blob"} or request_origin == allowed_origin:
            if request.is_navigation_request() and allowed_routes and parsed.path not in allowed_routes:
                route.abort()
                return
            route.continue_()
        else:
            route.abort()

    return guard


def _is_thrash_property(prop: str) -> bool:
    return prop.strip().lower() in LAYOUT_THRASH_PROPERTIES


def _make_finding(
    rule: str,
    status: FindingStatus,
    *,
    severity: str,
    expected: str,
    observed: str,
    basis: EvidenceBasis,
    width: int,
    route: str,
    fix: str | None = None,
    target: str | None = None,
    units: str | None = None,
) -> dict[str, Any]:
    return Finding(
        rule=rule,
        status=status,
        severity=severity,
        scope={"route": route, "width": width, "state": "motion-live"},
        target=target,
        expected=expected,
        observed=observed[:600],
        units=units,
        basis=basis,
        fix=fix,
    ).model_dump(mode="json")


def inspect_motion_target(
    *,
    html_path: Path | None = None,
    url: str | None = None,
    allowed_origin: str | None = None,
    allowed_routes: list[str] | None = None,
    route: str = "/",
    trigger: str = "load",
    selector: str | None = None,
    sample_ms: list[int] | None = None,
    viewport: str | dict[str, int] | None = None,
) -> dict[str, Any]:
    """Run the live motion oscilloscope on a local HTML file or configured origin/route."""
    if trigger not in VALID_TRIGGERS:
        raise CutlineError("INVALID_INPUT", f"trigger must be one of {sorted(VALID_TRIGGERS)}")
    if trigger in {"click", "hover"} and (not selector or not selector.strip()):
        raise CutlineError("INVALID_INPUT", f"trigger '{trigger}' requires a CSS selector.")
    if (html_path is None) == (url is None):
        raise CutlineError("INVALID_INPUT", "Provide exactly one of html_path or url.")

    if html_path is not None:
        resolved = html_path.expanduser().resolve()
        if not resolved.exists() or not resolved.is_file():
            raise CutlineError("INVALID_INPUT", f"HTML target does not exist: {resolved}")
        source = resolved.as_uri()
        origin_to_guard = None
    else:
        assert url is not None
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if allowed_origin is None or origin != allowed_origin:
            raise CutlineError("TARGET_DENIED", "Motion inspection URL is outside the configured target origin.")
        if allowed_routes and parsed.path not in allowed_routes:
            raise CutlineError("TARGET_DENIED", f"Route {parsed.path} is not allowed for this target.")
        source = url
        origin_to_guard = allowed_origin

    timestamps = _normalize_samples(sample_ms)
    vp = _parse_viewport(viewport)

    def _run_browser() -> dict[str, Any]:
        frames: list[tuple[int, bytes]] = []
        observed_animations: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}
        max_cls = 0.0
        max_concurrent_focal = 0
        final_visible_selectors: set[str] = set()
        animated_selectors: set[str] = set()

        with chromium_browser() as browser:
            # Pass 1: standard motion telemetry + filmstrip capture
            with browser_page(browser, viewport=vp, reduced_motion=False) as page:
                if origin_to_guard:
                    page.route("**/*", _origin_guard(origin_to_guard, allowed_routes))
                page.add_init_script(_OBSERVER_INIT_SCRIPT)
                page.goto(source, wait_until="load")
                _apply_trigger(page, trigger, selector)
                t0 = time.monotonic()

                for idx, target_ms in enumerate(timestamps):
                    elapsed_ms = (time.monotonic() - t0) * 1000.0
                    wait_ms = target_ms - elapsed_ms
                    if wait_ms > 1.0:
                        page.wait_for_timeout(wait_ms)
                    snap = page.evaluate("() => window.__cutlineMotionLab.snapshot()")
                    max_cls = max(max_cls, float(snap.get("cls", 0.0)))
                    active_large_targets: set[str] = set()
                    for anim in snap.get("animations", []):
                        sel = str(anim.get("selector", "unknown"))
                        props = tuple(str(p) for p in anim.get("properties", []))
                        animated_selectors.add(sel)
                        key = (sel, props)
                        observed_animations[key] = anim
                        rect = anim.get("rect") or {}
                        area = float(rect.get("width", 0.0)) * float(rect.get("height", 0.0))
                        if anim.get("playState") == "running" and area >= LARGE_ELEMENT_MIN_AREA:
                            active_large_targets.add(sel)
                        if idx == len(timestamps) - 1 and anim.get("visible"):
                            final_visible_selectors.add(sel)
                    max_concurrent_focal = max(max_concurrent_focal, len(active_large_targets))
                    shot = page.screenshot(type="png")
                    frames.append((target_ms, shot))

                # Collect any late CLS after final frame
                final_snap = page.evaluate("() => window.__cutlineMotionLab.snapshot()")
                max_cls = max(max_cls, float(final_snap.get("cls", 0.0)))
                for anim in final_snap.get("animations", []):
                    sel = str(anim.get("selector", "unknown"))
                    props = tuple(str(p) for p in anim.get("properties", []))
                    animated_selectors.add(sel)
                    observed_animations.setdefault((sel, props), anim)
                    if anim.get("visible"):
                        final_visible_selectors.add(sel)

            # Pass 2: reduced-motion verification
            max_travel_px = 0.0
            hidden_targets: list[str] = []
            with browser_page(browser, viewport=vp, reduced_motion=True) as page:
                if origin_to_guard:
                    page.route("**/*", _origin_guard(origin_to_guard, allowed_routes))
                page.add_init_script(_OBSERVER_INIT_SCRIPT)
                page.goto(source, wait_until="load")
                _apply_trigger(page, trigger, selector)
                reduced_snap_0 = page.evaluate("() => window.__cutlineMotionLab.snapshot()")
                for anim in reduced_snap_0.get("animations", []):
                    animated_selectors.add(str(anim.get("selector", "unknown")))
                selectors_list = sorted(s for s in animated_selectors if s and s != "unknown")
                initial_boxes = page.evaluate("(sels) => window.__cutlineMotionLab.measureSelectors(sels)", selectors_list)
                last_boxes = initial_boxes

                t1 = time.monotonic()
                for target_ms in timestamps[1:]:
                    elapsed_ms = (time.monotonic() - t1) * 1000.0
                    wait_ms = target_ms - elapsed_ms
                    if wait_ms > 1.0:
                        page.wait_for_timeout(wait_ms)
                    boxes = page.evaluate("(sels) => window.__cutlineMotionLab.measureSelectors(sels)", selectors_list)
                    last_boxes = boxes
                    for sel, box in boxes.items():
                        base = initial_boxes.get(sel)
                        if not base:
                            continue
                        dx = float(box["left"]) - float(base["left"])
                        dy = float(box["top"]) - float(base["top"])
                        travel = math.hypot(dx, dy)
                        if travel > max_travel_px:
                            max_travel_px = travel

                for sel in sorted(final_visible_selectors):
                    box = last_boxes.get(sel)
                    if box is not None and not box.get("visible", False):
                        hidden_targets.append(sel)

        contact_sheet_png = stitch_contact_sheet(frames, gap_px=8)

        animations_list = list(observed_animations.values())
        thrashing: list[dict[str, Any]] = []
        for anim in animations_list:
            bad_props = sorted({p for p in anim.get("properties", []) if _is_thrash_property(p)})
            if bad_props:
                thrashing.append({"selector": anim["selector"], "properties": bad_props})

        # Findings
        thrash_fail = bool(thrashing)
        cls_fail = max_cls > CLS_LIMIT
        concurrent_fail = max_concurrent_focal > MAX_CONCURRENT_FOCAL
        reduce_fail = max_travel_px > REDUCED_TRAVEL_LIMIT_PX or bool(hidden_targets)

        findings = [
            _make_finding(
                "MOTION.LAYOUT_THRASH",
                FindingStatus.fail if thrash_fail else FindingStatus.pass_,
                severity="major" if thrash_fail else "info",
                expected="Web Animations animate compositor-friendly properties (transform, opacity), never layout geometry",
                observed=(
                    f"Layout-thrashing animations detected: {thrashing}"
                    if thrash_fail
                    else f"0 layout-thrashing animations across {len(animations_list)} observed animation(s)."
                ),
                basis=EvidenceBasis.observed_dom,
                width=vp["width"],
                route=route,
                fix="Replace animated width/height/top/left/margin/padding with transform and opacity." if thrash_fail else None,
                target=thrashing[0]["selector"] if thrash_fail else "document",
            ),
            _make_finding(
                "MOTION.CLS",
                FindingStatus.fail if cls_fail else FindingStatus.pass_,
                severity="major" if cls_fail else "info",
                expected=f"Cumulative layout shift <= {CLS_LIMIT:.2f}",
                observed=f"CLS {max_cls:.4f}",
                basis=EvidenceBasis.observed_event,
                width=vp["width"],
                route=route,
                fix="Reserve explicit space for late-loading banners and avoid animating layout flow." if cls_fail else None,
                target="document",
                units="score",
            ),
            _make_finding(
                "MOTION.CONCURRENT_FOCAL",
                FindingStatus.fail if concurrent_fail else FindingStatus.pass_,
                severity="major" if concurrent_fail else "info",
                expected=f"At most {MAX_CONCURRENT_FOCAL} distinct large elements animate simultaneously",
                observed=f"Peak {max_concurrent_focal} concurrent large animated element(s)",
                basis=EvidenceBasis.sampled_frames,
                width=vp["width"],
                route=route,
                fix="Stagger or remove secondary simultaneous animations so one focal mechanism leads." if concurrent_fail else None,
                target="document",
                units="count",
            ),
            _make_finding(
                "MOTION.REDUCE_TRAVEL",
                FindingStatus.fail if reduce_fail else FindingStatus.pass_,
                severity="major" if reduce_fail else "info",
                expected=f"Under prefers-reduced-motion: reduce, animated targets translate <= {REDUCED_TRAVEL_LIMIT_PX:.0f} px and remain visible",
                observed=(
                    f"Max reduced-motion travel {max_travel_px:.1f} px; hidden targets: {hidden_targets or 'none'}"
                ),
                basis=EvidenceBasis.observed_dom,
                width=vp["width"],
                route=route,
                fix="Disable spatial translations under @media (prefers-reduced-motion: reduce) and keep settled elements visible."
                if reduce_fail
                else None,
                target=hidden_targets[0] if hidden_targets else "document",
                units="px",
            ),
        ]

        telemetry = {
            "cls": round(max_cls, 4),
            "animations": animations_list,
            "thrashing_properties": thrashing,
            "max_concurrent_focal": max_concurrent_focal,
            "reduced_motion_max_travel_px": round(max_travel_px, 2),
            "reduced_motion_hidden_targets": hidden_targets,
            "trigger": trigger,
            "selector": selector,
            "viewport": vp,
            "route": route,
        }
        failed_rules = [f["rule"] for f in findings if f["status"] == "fail"]
        summary_text = (
            f"Motion oscilloscope ({trigger}, frames {timestamps} ms, viewport {vp['width']}x{vp['height']}): "
            f"CLS={telemetry['cls']}, animations={len(animations_list)}, "
            f"peak_concurrent_focal={max_concurrent_focal}, reduced_travel={telemetry['reduced_motion_max_travel_px']}px. "
            + (f"Failed: {', '.join(failed_rules)}." if failed_rules else "All motion oscilloscope checks passed.")
        )
        return {
            "telemetry": telemetry,
            "findings": findings,
            "summary_text": summary_text,
            "contact_sheet_png": contact_sheet_png,
            "frame_timestamps_ms": timestamps,
        }

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _run_browser()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="cutline-motion") as pool:
        return pool.submit(_run_browser).result(timeout=120)


def inspect_motion_project(
    service: Any,
    *,
    project_id: str,
    revision: int | None = None,
    target_id: str | None = None,
    route: str = "/",
    trigger: str = "load",
    selector: str | None = None,
    sample_ms: list[int] | None = None,
    viewport: str | dict[str, int] | None = None,
) -> dict[str, Any]:
    """Inspect motion for a Cutline project revision's preview or configured target."""
    store = service.store
    if not store.exists(project_id):
        raise CutlineError("NO_MATCH", f"Unknown project {project_id}.", recovery="Compose studies first.")
    rev = revision or store.latest_revision(project_id)
    if rev < 1:
        raise CutlineError("NO_MATCH", "The project has no revisions yet.")

    target = target_id or "demo"
    if target in {"demo", "local", "project"}:
        if route != "/":
            raise CutlineError("TARGET_DENIED", f"Route {route} is not allowed for local demo target.")
        if not store.has_artifact(project_id, rev, "preview.html"):
            raise CutlineError(
                "NO_MATCH",
                f"Revision {rev} has no preview.html; select a direction first.",
                current_revision=store.latest_revision(project_id),
            )
        preview_path = store.revision_dir(project_id, rev) / "preview.html"
        result = inspect_motion_target(
            html_path=preview_path,
            route="/",
            trigger=trigger,
            selector=selector,
            sample_ms=sample_ms,
            viewport=viewport,
        )
    else:
        targets = store.targets(project_id)
        if target not in targets:
            raise CutlineError("TARGET_DENIED", f"Target {target} is not configured for project {project_id}.")
        origin = targets[target]["origin"]
        allowed_routes = targets[target].get("routes", ["/"])
        if route not in allowed_routes:
            raise CutlineError("TARGET_DENIED", f"Route {route} is not allowed for target {target}.")
        result = inspect_motion_target(
            url=origin.rstrip("/") + route,
            allowed_origin=origin,
            allowed_routes=allowed_routes,
            route=route,
            trigger=trigger,
            selector=selector,
            sample_ms=sample_ms,
            viewport=viewport,
        )
    result["project_id"] = project_id
    result["revision"] = rev
    result["target_id"] = target
    return result
