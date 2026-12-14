"""Rights-safe Reference DNA browser extractor with SSRF protection.

Collects ONLY computed numeric geometry, colors, font metadata, border radii,
and CSS transition timings. Never reads innerText/innerHTML or downloads images.
"""

from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cutline.adapters.browser import browser_page, chromium_browser
from cutline.adapters.catalog import save_custom_direction
from cutline.domain.dna import direction_record_from_dna, normalize_dna_measurements
from cutline.domain.models import CutlineError

_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")
_BLOCKED_HOSTS = {"localhost", "ip6-localhost", "ip6-loopback"}

# Strictly read-only geometry/style probe: ZERO innerText, textContent, innerHTML, or src reads.
_DNA_PROBE_SCRIPT = """
() => {
  const isVisible = (el) => {
    if (!el) return false;
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0;
  };
  const isOpaque = (color) => {
    if (!color || color === 'transparent') return false;
    const m = color.match(/rgba\\([^,]+,[^,]+,[^,]+,\\s*([0-9.]+)\\)/);
    return !m || parseFloat(m[1]) > 0.1;
  };
  const parsePx = (value) => {
    const n = parseFloat(value);
    return Number.isFinite(n) ? n : null;
  };
  const parseDurationMs = (raw) => {
    if (!raw) return [];
    return raw.split(',').map((part) => {
      const s = part.trim();
      if (s.endsWith('ms')) return parseFloat(s);
      if (s.endsWith('s')) return parseFloat(s) * 1000;
      return NaN;
    }).filter((n) => Number.isFinite(n) && n > 0);
  };

  const body = document.body;
  const html = document.documentElement;
  const bodyStyle = getComputedStyle(body);
  const htmlStyle = getComputedStyle(html);
  const surfaceRgb = isOpaque(bodyStyle.backgroundColor)
    ? bodyStyle.backgroundColor
    : (isOpaque(htmlStyle.backgroundColor) ? htmlStyle.backgroundColor : 'rgb(255, 255, 255)');

  const h1 = Array.from(document.querySelectorAll('h1')).find(isVisible) || document.querySelector('h1');
  const h1Style = h1 ? getComputedStyle(h1) : bodyStyle;
  const para = Array.from(document.querySelectorAll('main p, article p, p')).find(isVisible);
  const paraStyle = para ? getComputedStyle(para) : bodyStyle;
  const paraRect = para ? para.getBoundingClientRect() : body.getBoundingClientRect();

  const mono = Array.from(document.querySelectorAll('code, pre, kbd')).find(isVisible);
  const monoStyle = mono ? getComputedStyle(mono) : null;

  // Raised surface & border from first visible card/container with distinct background or border
  let raisedRgb = null;
  let borderRgb = null;
  let surfaceRadiusPx = null;
  const containers = Array.from(document.querySelectorAll('section, article, aside, main > div, [class*="card"], [class*="panel"]')).slice(0, 40);
  for (const el of containers) {
    if (!isVisible(el)) continue;
    const st = getComputedStyle(el);
    if (!raisedRgb && isOpaque(st.backgroundColor) && st.backgroundColor !== surfaceRgb) {
      raisedRgb = st.backgroundColor;
    }
    if (!borderRgb && parsePx(st.borderTopWidth) > 0 && isOpaque(st.borderTopColor)) {
      borderRgb = st.borderTopColor;
    }
    const r = parsePx(st.borderTopLeftRadius);
    if (surfaceRadiusPx === null && r !== null && r > 0) {
      surfaceRadiusPx = r;
    }
  }

  // Action button / primary CTA styles
  let actionRgb = null;
  let onActionRgb = null;
  let controlRadiusPx = null;
  const controls = Array.from(document.querySelectorAll('button, a[class*="cta"], a[class*="btn"], a[class*="button"], [role="button"], a[href]')).slice(0, 40);
  for (const el of controls) {
    if (!isVisible(el)) continue;
    const st = getComputedStyle(el);
    if (isOpaque(st.backgroundColor) && st.backgroundColor !== surfaceRgb && st.backgroundColor !== raisedRgb) {
      actionRgb = st.backgroundColor;
      onActionRgb = st.color;
      controlRadiusPx = parsePx(st.borderTopLeftRadius);
      break;
    }
  }
  if (!actionRgb) {
    const firstLink = Array.from(document.querySelectorAll('a[href]')).find(isVisible);
    if (firstLink) {
      const st = getComputedStyle(firstLink);
      actionRgb = st.color;
      controlRadiusPx = parsePx(st.borderTopLeftRadius);
    }
  }

  // Muted ink color from secondary text elements with distinct color
  let mutedRgb = null;
  const textEls = Array.from(document.querySelectorAll('small, figcaption, [class*="muted"], [class*="meta"], p, span')).slice(0, 50);
  for (const el of textEls) {
    if (!isVisible(el)) continue;
    const st = getComputedStyle(el);
    if (st.color && st.color !== bodyStyle.color && st.color !== actionRgb && st.color !== onActionRgb) {
      mutedRgb = st.color;
      break;
    }
  }

  // Container width and section vertical padding
  const mainEl = document.querySelector('main') || body;
  const mainRect = mainEl.getBoundingClientRect();
  const maxContainerWidth = Math.round(mainRect.width);
  const sectionPaddings = [];
  for (const sec of Array.from(document.querySelectorAll('section, main > div')).slice(0, 24)) {
    if (!isVisible(sec)) continue;
    const st = getComputedStyle(sec);
    const pt = parsePx(st.paddingTop) || 0;
    const pb = parsePx(st.paddingBottom) || 0;
    const avg = (pt + pb) / 2;
    if (avg >= 8) sectionPaddings.push(Math.round(avg));
  }

  // Observed CSS transition durations and easings
  const durations = [];
  const easings = [];
  const allEls = Array.from(document.querySelectorAll('a, button, section, div, article, input')).slice(0, 80);
  for (const el of allEls) {
    const st = getComputedStyle(el);
    const durs = parseDurationMs(st.transitionDuration);
    if (durs.length) {
      durations.push(...durs);
      if (st.transitionTimingFunction) {
        for (const fn of st.transitionTimingFunction.split(/,(?![^(]*\\))/)) {
          const trimmed = fn.trim();
          if (trimmed) easings.push(trimmed);
        }
      }
    }
  }

  return {
    h1_font_size_px: parsePx(h1Style.fontSize),
    h1_font_family: h1Style.fontFamily,
    h1_font_weight: parseInt(h1Style.fontWeight, 10) || 700,
    h1_line_height_px: parsePx(h1Style.lineHeight),
    body_font_size_px: parsePx(paraStyle.fontSize),
    body_font_family: paraStyle.fontFamily,
    body_font_weight: parseInt(paraStyle.fontWeight, 10) || 400,
    body_line_height_px: parsePx(paraStyle.lineHeight),
    body_width_px: Math.round(paraRect.width),
    mono_font_family: monoStyle ? monoStyle.fontFamily : null,
    mono_font_size_px: monoStyle ? parsePx(monoStyle.fontSize) : null,
    surface_rgb: surfaceRgb,
    raised_rgb: raisedRgb,
    body_rgb: bodyStyle.color,
    muted_rgb: mutedRgb,
    action_rgb: actionRgb,
    on_action_rgb: onActionRgb,
    border_rgb: borderRgb,
    max_container_width_px: maxContainerWidth,
    section_paddings_y_px: sectionPaddings,
    control_radius_px: controlRadiusPx,
    surface_radius_px: surfaceRadiusPx,
    transition_durations_ms: durations,
    transition_easings: easings,
  };
}
"""


def _is_forbidden_ip(ip_text: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_text)
    except ValueError:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def _check_public_host(hostname: str, port: int | None) -> None:
    lower = hostname.strip().lower().rstrip(".")
    if not lower or lower in _BLOCKED_HOSTS or any(lower.endswith(s) for s in _BLOCKED_HOST_SUFFIXES):
        raise CutlineError("TARGET_DENIED", f"Host {hostname!r} is a local or internal address and is blocked.")
    # Reject IP literals pointing to private/loopback/link-local ranges directly
    try:
        ipaddress.ip_address(lower)
    except ValueError:
        pass
    else:
        if _is_forbidden_ip(lower):
            raise CutlineError("TARGET_DENIED", f"IP address {hostname!r} is in a blocked private or loopback range.")
        return
    # Resolve DNS and check every returned address
    try:
        infos = socket.getaddrinfo(lower, port or 443, type=socket.SOCK_STREAM)
    except OSError as error:
        raise CutlineError("TARGET_DENIED", f"Could not resolve host {hostname!r}: {error}") from error
    if not infos:
        raise CutlineError("TARGET_DENIED", f"Host {hostname!r} resolved to no addresses.")
    for info in infos:
        ip_str = str(info[4][0])
        if _is_forbidden_ip(ip_str):
            raise CutlineError("TARGET_DENIED", f"Host {hostname!r} resolves to blocked address {ip_str}.")


def validate_dna_url(
    url: str,
    *,
    allow_file: bool = False,
    allowed_origin: str | None = None,
    allowed_routes: list[str] | None = None,
) -> tuple[str, str | None]:
    """Validate URL safety and SSRF constraints for Reference DNA extraction."""
    if not isinstance(url, str) or not url.strip() or len(url) > 2048:
        raise CutlineError("INVALID_INPUT", "URL must be a non-empty string up to 2048 characters.")
    parsed = urlparse(url.strip())
    if parsed.scheme == "file":
        if not allow_file:
            raise CutlineError("TARGET_DENIED", "file:// URLs are not permitted through this entry point.")
        return url.strip(), None

    if allowed_origin is not None:
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin != allowed_origin:
            raise CutlineError("TARGET_DENIED", "URL does not match the configured project target origin.")
        if allowed_routes and parsed.path not in allowed_routes:
            raise CutlineError("TARGET_DENIED", f"Route {parsed.path} is not allowed for this target.")
        return url.strip(), allowed_origin

    if parsed.scheme != "https" or not parsed.hostname:
        raise CutlineError("TARGET_DENIED", "External DNA extraction requires an https:// URL.")
    if parsed.username or parsed.password:
        raise CutlineError("TARGET_DENIED", "Credentials in URLs are not allowed.")
    if os.environ.get("CUTLINE_DNA_ALLOW_URL", "").strip().lower() not in {"1", "true", "yes"}:
        raise CutlineError(
            "TARGET_DENIED",
            "External HTTPS DNA extraction is disabled by default.",
            recovery="Set CUTLINE_DNA_ALLOW_URL=1 or inspect a configured local project target instead.",
        )
    _check_public_host(parsed.hostname, parsed.port)
    return url.strip(), None


def _run_dna_probe(
    source_url: str,
    *,
    allowed_origin: str | None = None,
    allowed_routes: list[str] | None = None,
    external_https: bool = False,
) -> dict[str, Any]:
    def _probe() -> dict[str, Any]:
        with chromium_browser() as browser, browser_page(
            browser, viewport={"width": 1280, "height": 900}, java_script_enabled=False
        ) as page:
            def guard(route: Any, request: Any) -> None:
                # Never download third-party images or media assets
                if request.resource_type in {"image", "media"}:
                    route.abort()
                    return
                parsed = urlparse(request.url)
                if allowed_origin is not None:
                    req_origin = f"{parsed.scheme}://{parsed.netloc}"
                    if parsed.scheme in {"data", "blob"} or req_origin == allowed_origin:
                        if request.is_navigation_request() and allowed_routes and parsed.path not in allowed_routes:
                            route.abort()
                            return
                        route.continue_()
                    else:
                        route.abort()
                    return
                if external_https:
                    if parsed.scheme == "https" and parsed.hostname:
                        try:
                            _check_public_host(parsed.hostname, parsed.port)
                        except CutlineError:
                            route.abort()
                            return
                        route.continue_()
                    else:
                        route.abort()
                    return
                # Local file mode: allow only file:// document and local stylesheets
                if parsed.scheme == "file":
                    route.continue_()
                else:
                    route.abort()

            page.route("**/*", guard)
            page.goto(source_url, wait_until="load")
            return page.evaluate(_DNA_PROBE_SCRIPT)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _probe()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="cutline-dna") as pool:
        return pool.submit(_probe).result(timeout=90)


def _finalize_dna_result(name: str, raw_measurements: dict[str, Any], save_as: str | None) -> dict[str, Any]:
    dna = normalize_dna_measurements(name, raw_measurements)
    slug = save_as or "extracted-dna-preview"
    record = direction_record_from_dna(slug, name, dna)
    saved_slug: str | None = None
    saved_handle: str | None = None
    if save_as:
        save_custom_direction(save_as, record)
        saved_slug = save_as
        saved_handle = f"catalog/custom_directions/{save_as}.json"
    return {
        "name": dna["name"],
        "dna": dna,
        "direction_record": record.model_dump(mode="json"),
        "saved_slug": saved_slug,
        "saved_handle": saved_handle,
        "rights_note": "Extracted numeric typography, surface contrast, rhythm, and transition timings only. Zero third-party text, HTML, or raster assets were stored.",
    }


def extract_dna_from_html(html_path: Path, *, name: str, save_as: str | None = None) -> dict[str, Any]:
    """Extract rights-safe DNA from an authorized local HTML file (CLI/tests)."""
    resolved = html_path.expanduser().resolve()
    if not resolved.exists() or not resolved.is_file():
        raise CutlineError("INVALID_INPUT", f"HTML file does not exist: {resolved}")
    validated_url, _ = validate_dna_url(resolved.as_uri(), allow_file=True)
    raw = _run_dna_probe(validated_url)
    return _finalize_dna_result(name, raw, save_as)


def extract_dna_from_url(
    url: str,
    *,
    name: str,
    save_as: str | None = None,
    allowed_origin: str | None = None,
    allowed_routes: list[str] | None = None,
) -> dict[str, Any]:
    """Extract rights-safe DNA from a validated HTTPS URL or configured project target."""
    validated_url, guarded_origin = validate_dna_url(
        url,
        allow_file=False,
        allowed_origin=allowed_origin,
        allowed_routes=allowed_routes,
    )
    raw = _run_dna_probe(
        validated_url,
        allowed_origin=guarded_origin,
        allowed_routes=allowed_routes,
        external_https=(guarded_origin is None),
    )
    return _finalize_dna_result(name, raw, save_as)


def extract_dna_for_project(
    service: Any,
    *,
    name: str,
    project_id: str | None = None,
    revision: int | None = None,
    target_id: str | None = None,
    route: str = "/",
    url: str | None = None,
    save_as: str | None = None,
) -> dict[str, Any]:
    """Shared MCP/CLI entry point for Reference DNA extraction."""
    if url and project_id:
        raise CutlineError("INVALID_INPUT", "Pass either project_id or url, not both.")
    if not url and not project_id:
        raise CutlineError("INVALID_INPUT", "Pass either a configured project_id or an external https:// url.")

    if url:
        return extract_dna_from_url(url, name=name, save_as=save_as)

    assert project_id is not None
    store = service.store
    if not store.exists(project_id):
        raise CutlineError("NO_MATCH", f"Unknown project {project_id}.")
    rev = revision or store.latest_revision(project_id)
    target = target_id or "demo"
    if target in {"demo", "local", "project"}:
        if route != "/":
            raise CutlineError("TARGET_DENIED", f"Route {route} is not allowed for local demo target.")
        if not store.has_artifact(project_id, rev, "preview.html"):
            raise CutlineError("NO_MATCH", f"Revision {rev} has no preview.html; select a direction first.")
        preview = store.revision_dir(project_id, rev) / "preview.html"
        return extract_dna_from_html(preview, name=name, save_as=save_as)

    targets = store.targets(project_id)
    if target not in targets:
        raise CutlineError("TARGET_DENIED", f"Target {target} is not configured for project {project_id}.")
    origin = targets[target]["origin"]
    allowed_routes = targets[target].get("routes", ["/"])
    if route not in allowed_routes:
        raise CutlineError("TARGET_DENIED", f"Route {route} is not allowed for target {target}.")
    return extract_dna_from_url(
        origin.rstrip("/") + route,
        name=name,
        save_as=save_as,
        allowed_origin=origin,
        allowed_routes=allowed_routes,
    )
