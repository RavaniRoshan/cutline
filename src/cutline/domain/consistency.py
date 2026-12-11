"""Cross-file verification for an exported bundle.

Markdown prose is never compared as numbers. Structured fields (DESIGN.md front
matter, tokens.css custom properties, timeline.json) are the sources checked.
"""

from __future__ import annotations

import json
import re
from typing import Any

import yaml

from cutline.domain.compiler import css_name, validate_design_md
from cutline.domain.models import Brief, DirectionRecord, ResolvedPlan

CSS_VAR_RE = re.compile(r"--([a-z0-9-]+)\s*:\s*([^;]+);")
FRAGMENT_RE = re.compile(r'href="(#[^"]+)"')
PATH_RE = re.compile(r"(/home/[a-z0-9_./-]+|[A-Za-z]:\\\\Users\\\\[^\"' ]+)")


def _flatten(value: Any, path: list[str] | None = None) -> dict[str, str]:
    path = path or []
    if isinstance(value, dict):
        result: dict[str, str] = {}
        for key, child in value.items():
            result.update(_flatten(child, [*path, str(key)]))
        return result
    if isinstance(value, list):
        return {".".join(path): ", ".join(str(item) for item in value)}
    return {".".join(path): str(value)}


def check_bundle(
    plan: ResolvedPlan,
    brief: Brief,
    direction: DirectionRecord,
    artifacts: dict[str, str],
    *,
    manifest: dict[str, Any] | None = None,
) -> list[str]:
    errors: list[str] = []
    design = artifacts.get("DESIGN.md")
    if design is not None:
        errors.extend(validate_design_md(design))
        if design.startswith("---\n"):
            end = design.find("\n---\n", 4)
            front = yaml.safe_load(design[4:end]) or {}
            flat = _flatten(front)
            for key, value in plan.tokens.items():
                if key in flat and flat[key] != value:
                    errors.append(f"DESIGN.md token {key} is {flat[key]!r}, plan says {value!r}")
    css = artifacts.get("tokens.css")
    if css is not None:
        variables = {name: value.strip() for name, value in CSS_VAR_RE.findall(css)}
        for key, value in plan.tokens.items():
            expected_name = css_name(key.split("."))[2:]
            if expected_name in variables and variables[expected_name] != value:
                errors.append(f"tokens.css {expected_name} is {variables[expected_name]!r}, plan says {value!r}")
    timeline = artifacts.get("timeline.json")
    if timeline is not None:
        try:
            parsed = json.loads(timeline)
        except json.JSONDecodeError as error:
            errors.append(f"timeline.json is not valid JSON: {error}")
        else:
            expected = [scene.model_dump(mode="json", by_alias=True) for scene in plan.scenes]
            if parsed.get("scenes") != expected:
                errors.append("timeline.json scenes do not match the resolved plan")
            if parsed.get("duration_ms") != max((scene.duration_ms for scene in plan.scenes), default=0):
                errors.append("timeline.json duration does not match the resolved plan")
    page_md = artifacts.get("PAGE.md")
    if page_md is not None:
        for section in plan.sections:
            if not re.search(rf"^## \d+\. .+ / `{re.escape(section.id)}`$", page_md, re.MULTILINE):
                errors.append(f"PAGE.md omits section {section.id}")
        for scene in plan.scenes:
            if scene.id not in page_md:
                errors.append(f"PAGE.md omits scene {scene.id}")
    motion_md = artifacts.get("MOTION.md")
    if motion_md is not None:
        for scene in plan.scenes:
            if scene.id not in motion_md:
                errors.append(f"MOTION.md omits scene {scene.id}")
    preview = artifacts.get("preview.html")
    if preview is not None:
        ids = set(re.findall(r'id="([^"]+)"', preview))
        for section in plan.sections:
            if section.id not in ids:
                errors.append(f"preview.html omits section root #{section.id}")
        for fragment in FRAGMENT_RE.findall(preview):
            target = fragment[1:]
            if target and target not in ids:
                errors.append(f"preview.html has a dead fragment link {fragment}")
        for path in PATH_RE.findall(preview):
            errors.append(f"preview.html leaks a machine path: {path}")
    for name, text in artifacts.items():
        for path in PATH_RE.findall(text):
            errors.append(f"{name} leaks a machine path: {path}")
    manifest = manifest or (json.loads(artifacts["manifest.json"]) if "manifest.json" in artifacts else None)
    if manifest:
        entries = manifest.get("artifacts") or manifest.get("files") or []
        for entry in entries:
            name = entry.get("path")
            if not name or name not in artifacts:
                continue
            content = artifacts[name].encode("utf-8")
            import hashlib

            if entry.get("sha256") and entry["sha256"] != hashlib.sha256(content).hexdigest():
                errors.append(f"manifest hash does not match {name}")
            if entry.get("bytes") is not None and int(entry["bytes"]) != len(content):
                errors.append(f"manifest size does not match {name}")
    return sorted(set(errors))
