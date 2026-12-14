"""Isolated browser adapter: bounded screenshots and measurements.

The browser is optional. Text search, composition and exports work without it.
Every run uses a fresh context, no stored cookies and a hard timeout.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from cutline.domain.models import CutlineError


def _playwright_cache() -> Path:
    env_cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_cache and env_cache != "0":
        return Path(env_cache).expanduser()
    if sys.platform.startswith("win"):
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ms-playwright"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ms-playwright"
    return Path.home() / ".cache" / "ms-playwright"


def find_chromium() -> Path | None:
    override = os.environ.get("CHROMIUM_PATH")
    if override:
        path = Path(override).expanduser()
        if path.exists():
            return path
    cache = _playwright_cache()
    if not cache.exists():
        return None
    candidates: list[Path] = []
    for directory in sorted(cache.glob("chromium-*"), reverse=True):
        for pattern in (
            "chrome-linux*/chrome",
            "chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
            "chrome-win*/chrome.exe",
            "chrome-headless-shell*/chrome-headless-shell",
        ):
            candidates.extend(directory.glob(pattern))
    for directory in sorted(cache.glob("chromium_headless_shell-*"), reverse=True):
        for pattern in ("chrome-headless-shell-linux*/chrome-headless-shell", "chrome-headless-shell-win*/chrome-headless-shell.exe"):
            candidates.extend(directory.glob(pattern))
    return candidates[0] if candidates else None


def browser_error() -> CutlineError:
    return CutlineError(
        "MISSING_BROWSER",
        "No Chromium browser is available for local capture.",
        recovery="Run: uv run playwright install chromium (or set CHROMIUM_PATH to an installed Chromium).",
    )


@contextmanager
def chromium_browser() -> Iterator[Any]:
    """Launch one isolated Chromium instance for a bounded group of contexts."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:  # pragma: no cover - optional dependency
        raise browser_error() from error
    with sync_playwright() as playwright:
        executable = find_chromium()
        launch_kwargs: dict[str, Any] = {"headless": True, "args": ["--no-sandbox"]}
        if executable:
            launch_kwargs["executable_path"] = str(executable)
        try:
            browser = playwright.chromium.launch(**launch_kwargs)
        except Exception as error:
            raise browser_error() from error
        try:
            yield browser
        finally:
            browser.close()


@contextmanager
def browser_page(
    browser: Any,
    *,
    viewport: dict[str, int] | None = None,
    reduced_motion: bool = False,
    java_script_enabled: bool = True,
    has_touch: bool = False,
    color_scheme: str = "light",
) -> Iterator[Any]:
    context = browser.new_context(
        viewport=viewport or {"width": 1440, "height": 900},
        device_scale_factor=1,
        locale="en-US",
        color_scheme=color_scheme,
        reduced_motion="reduce" if reduced_motion else "no-preference",
        java_script_enabled=java_script_enabled,
        has_touch=has_touch,
        service_workers="block",
        accept_downloads=False,
    )
    page = context.new_page()
    page.set_default_timeout(15_000)
    try:
        yield page
    finally:
        context.close()


@contextmanager
def chromium_page(
    *,
    viewport: dict[str, int] | None = None,
    reduced_motion: bool = False,
    java_script_enabled: bool = True,
    has_touch: bool = False,
    color_scheme: str = "light",
) -> Iterator[Any]:
    with chromium_browser() as browser, browser_page(
        browser,
        viewport=viewport,
        reduced_motion=reduced_motion,
        java_script_enabled=java_script_enabled,
        has_touch=has_touch,
        color_scheme=color_scheme,
    ) as page:
        yield page


def screenshot_element(html: str, selector: str, *, viewport: dict[str, int] | None = None) -> bytes:
    return screenshot_frames([html], selector, viewport=viewport)[0]


def screenshot_frames(html_frames: list[str], selector: str, *, viewport: dict[str, int] | None = None) -> list[bytes]:
    """Capture several deterministic states in one bounded browser session."""
    if not html_frames:
        return []
    if len(html_frames) > 12:
        raise ValueError("at most 12 frames may be captured in one session")

    def _capture() -> list[bytes]:
        shots: list[bytes] = []
        with chromium_page(viewport=viewport) as page:
            for markup in html_frames:
                page.set_content(markup, wait_until="load")
                page.wait_for_timeout(80)
                element = page.locator(selector).first
                if element.count() == 0:
                    raise ValueError(f"selector not found: {selector}")
                shots.append(element.screenshot(type="png", animations="disabled"))
        return shots

    # MCP tools run inside an asyncio loop; Playwright's sync API refuses that.
    # A short-lived worker thread keeps the browser isolated and the server loop
    # untouched.
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _capture()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="cutline-browser") as pool:
        return pool.submit(_capture).result(timeout=120)
