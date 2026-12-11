"""Conflict-safe DESIGN.md merging.

A generated design is never allowed to silently replace a user-edited file.
The caller writes a candidate and a diff first; an explicit merge preserves
custom prose and records every token conflict.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Any

import yaml

CANONICAL = [
    "Overview",
    "Colors",
    "Typography",
    "Layout",
    "Elevation & Depth",
    "Shapes",
    "Motion & Micro-interaction",
    "Voice & Content Strategy",
    "Components",
    "Do's and Don'ts",
]


@dataclass(slots=True)
class ParsedDesign:
    front: dict[str, Any]
    sections: list[tuple[str, str]]
    preamble: str = ""


def parse_design(text: str) -> ParsedDesign:
    if not text.startswith("---\n"):
        raise ValueError("DESIGN.md must start with YAML front matter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError("DESIGN.md front matter is not closed")
    front = yaml.safe_load(text[4:end]) or {}
    if not isinstance(front, dict):
        raise ValueError("DESIGN.md front matter must be a mapping")
    rest = text[end + 5 :]
    sections: list[tuple[str, str]] = []
    current: str | None = None
    buffer: list[str] = []
    for line in rest.splitlines():
        if line.startswith("## "):
            if current is not None:
                sections.append((current, "\n".join(buffer).strip()))
            current = line[3:].strip()
            buffer = []
        else:
            buffer.append(line)
    if current is not None:
        sections.append((current, "\n".join(buffer).strip()))
    return ParsedDesign(front=front, sections=sections)


def _merge_dict(base: dict[str, Any], existing: dict[str, Any], path: str, decisions: list[dict[str, Any]]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in existing.items():
        location = f"{path}.{key}" if path else key
        if key not in merged:
            merged[key] = value
            decisions.append({"path": location, "decision": "preserved-existing", "value": value})
        elif isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _merge_dict(merged[key], value, location, decisions)
        elif merged[key] != value:
            decisions.append(
                {
                    "path": location,
                    "decision": "kept-existing",
                    "generated": merged[key],
                    "existing": value,
                }
            )
        # Equal values need no decision.
    return merged


def merge_design(generated: str, existing: str) -> tuple[str, list[dict[str, Any]]]:
    new = parse_design(generated)
    old = parse_design(existing)
    decisions: list[dict[str, Any]] = []
    front = _merge_dict(new.front, old.front, "", decisions)
    new_map = dict(new.sections)
    old_map = dict(old.sections)
    ordered: list[tuple[str, str]] = []
    for heading, body in new.sections:
        if heading in old_map and old_map[heading].strip() != body.strip():
            decisions.append({"path": f"section:{heading}", "decision": "combined-prose"})
            ordered.append(
                (
                    heading,
                    body.rstrip() + "\n\n<!-- Preserved from the existing DESIGN.md -->\n\n" + old_map[heading].strip(),
                )
            )
        else:
            ordered.append((heading, body))
    for heading, body in old.sections:
        if heading not in new_map:
            ordered.append((heading, body))
            decisions.append({"path": f"section:{heading}", "decision": "preserved-custom-section"})
    yaml_text = yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=100).strip()
    text = "---\n" + yaml_text + "\n---\n\n" + "\n\n".join(f"## {heading}\n\n{body}" for heading, body in ordered) + "\n"
    return text, decisions


def design_diff(generated: str, existing: str) -> str:
    return "".join(
        difflib.unified_diff(
            existing.splitlines(keepends=True),
            generated.splitlines(keepends=True),
            fromfile="existing DESIGN.md",
            tofile="generated DESIGN.md",
        )
    )
