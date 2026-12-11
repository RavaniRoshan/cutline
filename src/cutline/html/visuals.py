"""Original SVG visual treatments rendered on the server.

Every renderer returns a settled illustration plus an authored scene graph. The
same scene drives the client runtime, the filmstrip and the numeric tests. No
renderer interpolates between screenshots.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from cutline.domain.models import (
    DirectionRecord,
    Purpose,
    Scene,
    StudyCandidate,
    StudyDefinition,
)
from cutline.domain.motion import evaluate_scene

NS = "http://www.w3.org/2000/svg"
FONT_SANS = "var(--ct-font, Arial, sans-serif)"
FONT_MONO = "var(--ct-font-label, 'Courier New', monospace)"
FONT_DISPLAY = "var(--ct-font-display, Georgia, serif)"


@dataclass(frozen=True, slots=True)
class RenderedVisual:
    svg: str
    scene: Scene | None
    alt: str
    note: str
    treatment: str
    caption: str


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _n(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".")


def _state_at(scene: Scene | None, time_ms: float) -> dict[str, dict[str, float]]:
    if scene is None:
        return {}
    return evaluate_scene(scene, time_ms)


def value(state: dict[str, dict[str, float]], target: str, prop: str, default: float = 0.0) -> float:
    return state.get(target, {}).get(prop, default)


def _translate(state: dict[str, dict[str, float]], target: str) -> str:
    x = value(state, target, "translate_x")
    y = value(state, target, "translate_y")
    if x == 0 and y == 0:
        return ""
    return f' transform="translate({_n(x)} {_n(y)})"'


def _opacity(state: dict[str, dict[str, float]], target: str, default: float = 1.0) -> str:
    v = value(state, target, "opacity", default)
    return f' opacity="{_n(v)}"' if v != 1 else ""


def _dash(state: dict[str, dict[str, float]], target: str, default: float = 1.0) -> str:
    p = value(state, target, "path_progress", default)
    return f' pathLength="1" stroke-dasharray="1 1" stroke-dashoffset="{_n(1 - p)}"'


def _emphasis(state: dict[str, dict[str, float]], target: str, default: float = 1.0) -> str:
    v = value(state, target, "emphasis", default)
    return f' opacity="{_n(v)}"' if v != 1 else ""


def _wrap(text: str, width: int, max_lines: int = 3) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        if len(candidate) > width and current:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
        if len(lines) == max_lines - 1 and len(current) > width:
            break
    if current and len(lines) < max_lines:
        lines.append(" ".join(current))
    if not lines:
        lines = [""]
    if len(lines) == max_lines and " ".join(lines) != text:
        lines[-1] = lines[-1].rstrip(" .,;:") + "…"
    return lines


def _text_lines(
    lines: list[str],
    x: float,
    y: float,
    *,
    size: float = 14,
    fill: str = "var(--ct-body)",
    family: str = FONT_SANS,
    weight: int = 400,
    spacing: float = 0,
    leading: float = 1.45,
    anchor: str = "start",
    extra: str = "",
) -> str:
    spans = "".join(
        f'<tspan x="{_n(x)}" dy="{0 if index == 0 else _n(size * leading)}">{esc(line)}</tspan>'
        for index, line in enumerate(lines)
    )
    return (
        f'<text x="{_n(x)}" y="{_n(y)}" font-family="{family}" font-size="{_n(size)}" '
        f'font-weight="{weight}" letter-spacing="{_n(spacing)}" fill="{fill}" text-anchor="{anchor}"{extra}>'
        f"{spans}</text>"
    )


def _label(text: str, x: float, y: float, *, size: float = 11, fill: str = "var(--ct-muted)", anchor: str = "start") -> str:
    return (
        f'<text x="{_n(x)}" y="{_n(y)}" font-family="{FONT_MONO}" font-size="{_n(size)}" '
        f'letter-spacing="1.1" fill="{fill}" text-anchor="{anchor}">{esc(text.upper())}</text>'
    )


def _base_grid(label: str) -> str:
    dots = "".join(
        f'<circle cx="{20 + 28 * i}" cy="{30 + 26 * j}" r="1.1" fill="var(--ct-border)" opacity=".55"/>'
        for i in range(19)
        for j in range(11)
    )
    return f'<g aria-hidden="true">{dots}{_label(label, 20, 22)}</g>'


# ---------------------------------------------------------------------------
# Scenes
# ---------------------------------------------------------------------------


def _scene(
    treatment: str,
    study: StudyDefinition,
    direction: DirectionRecord,
) -> Scene | None:
    if treatment == "boundary-trace":
        return Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "limit",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.35, "once": True},
                "clock": "time_ms",
                "duration_ms": 2000,
                "tracks": [
                    {"target": "trace", "property": "path_progress", "from": 0, "to": 1, "start_ms": 180, "duration_ms": 900, "ease": "out_cubic", "focus": "request"},
                    {"target": "stop", "property": "emphasis", "from": 0, "to": 1, "start_ms": 1080, "duration_ms": 180, "ease": "linear", "focus": "request"},
                ],
                "persistent": ["headline", "primary-action", "boundary", "outcome-label"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "mobile": {"route_count": 4},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 720, 1080, 1260, 2000],
                "reason": "A moving route that stops at a fixed boundary explains a hard limit without a numeric animation.",
                "description": "Request routes advance in parallel and stop at one boundary. The boundary never moves and the result holds.",
            }
        )
    if treatment == "instrument-scale":
        return Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "limit",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.35, "once": True},
                "clock": "time_ms",
                "duration_ms": 2000,
                "tracks": [
                    {"target": "pointer", "property": "rotate", "from": -108, "to": 108, "start_ms": 280, "duration_ms": 1150, "ease": "in_out_cosine", "focus": "request"},
                    {"target": "annotation", "property": "path_progress", "from": 0, "to": 1, "start_ms": 1430, "duration_ms": 350, "ease": "linear", "focus": "request"},
                    {"target": "stop", "property": "emphasis", "from": 0, "to": 1, "start_ms": 1430, "duration_ms": 180, "ease": "linear", "focus": "request"},
                ],
                "persistent": ["headline", "primary-action", "gauge", "outcome-label"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "mobile": {"travel_scale": 1.0},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 280, 720, 1430, 1780, 2000],
                "reason": "The slowly turning pointer shows that the limit is a threshold, not an alarm.",
                "description": "An engraved gauge turns from its resting position to the limit. A red annotation is drawn at the exact stop and the label remains.",
            }
        )
    if treatment == "aligned-diff":
        scene = Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "compare",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.4, "once": True},
                "clock": "time_ms",
                "duration_ms": 1200,
                "tracks": [
                    {"target": "changed", "property": "emphasis", "from": 0, "to": 1, "start_ms": 200, "duration_ms": 340, "ease": "out_cubic", "focus": "change"},
                    {"target": "check", "property": "opacity", "from": 0, "to": 1, "start_ms": 650, "duration_ms": 220, "ease": "linear", "focus": "change"},
                ],
                "persistent": ["headline", "primary-action", "before-heading", "after-heading", "line-number"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 200, 540, 870, 1200],
                "reason": "Highlighting one changed line on a shared baseline keeps both states comparable.",
                "description": "Both versions sit on the same baseline. One changed line is marked and its failing check is named.",
            }
        )
        return _scale_simple(scene, direction.motion_speed)
    if treatment == "paired-columns":
        scene = Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "compare",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.4, "once": True},
                "clock": "time_ms",
                "duration_ms": 1400,
                "tracks": [
                    {"target": "changed", "property": "emphasis", "from": 0, "to": 1, "start_ms": 260, "duration_ms": 320, "ease": "out_cubic", "focus": "change"},
                    {"target": "annotation", "property": "path_progress", "from": 0, "to": 1, "start_ms": 620, "duration_ms": 400, "ease": "linear", "focus": "change"},
                    {"target": "notes", "property": "opacity", "from": 0, "to": 1, "start_ms": 1040, "duration_ms": 220, "ease": "linear", "focus": "change"},
                ],
                "persistent": ["headline", "primary-action", "before-heading", "after-heading"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 260, 620, 1020, 1400],
                "reason": "Two annotated columns make the changed state and its explanation simultaneous.",
                "description": "Two state columns share a baseline. An annotation line connects the changed state to its consequence.",
            }
        )
        return _scale_simple(scene, direction.motion_speed)
    if treatment == "anchored-edit":
        scene = Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "transform",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.4, "once": True},
                "clock": "time_ms",
                "duration_ms": 1600,
                "tracks": [
                    {"target": "changed", "property": "emphasis", "from": 0, "to": 1, "start_ms": 180, "duration_ms": 300, "ease": "out_cubic", "focus": "edit"},
                    {"target": "result", "property": "opacity", "from": 0, "to": 1, "start_ms": 520, "duration_ms": 500, "ease": "in_out_cosine", "focus": "edit"},
                    {"target": "note", "property": "opacity", "from": 0, "to": 1, "start_ms": 1050, "duration_ms": 220, "ease": "linear", "focus": "edit"},
                ],
                "persistent": ["headline", "primary-action", "source"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 480, 1020, 1600],
                "reason": "Keeping the source sentence in place while the result arrives preserves the reader's anchor.",
                "description": "A source sentence stays visible while one edited sentence fades in below it. A note names the changed phrase.",
            }
        )
        return _scale_simple(scene, direction.motion_speed)
    if treatment == "split-reveal":
        scene = Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "transform",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.4, "once": True},
                "clock": "time_ms",
                "duration_ms": 1500,
                "tracks": [
                    {"target": "connector", "property": "path_progress", "from": 0, "to": 1, "start_ms": 200, "duration_ms": 320, "ease": "out_cubic", "focus": "edit"},
                    {"target": "changed", "property": "emphasis", "from": 0, "to": 1, "start_ms": 320, "duration_ms": 260, "ease": "out_cubic", "focus": "edit"},
                    {"target": "result", "property": "opacity", "from": 0.28, "to": 1, "start_ms": 560, "duration_ms": 420, "ease": "in_out_cosine", "focus": "edit"},
                ],
                "persistent": ["headline", "primary-action", "source-heading", "result-heading"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 200, 520, 980, 1500],
                "reason": "Showing source and result together lets a reader verify which part changed.",
                "description": "The source and result panels sit side by side. A connector is drawn as the changed region becomes fully visible.",
            }
        )
        return _scale_simple(scene, direction.motion_speed)
    if treatment == "step-flow":
        steps = _steps(study)
        halted = _halted_index(study)
        end_index = len(steps) - 1 if halted is None else halted
        start_x = 80
        end_x = 80 + 124 * end_index
        tracks = [
            {"target": "flow-token", "property": "translate_x", "from": 0, "to": end_x - start_x, "start_ms": 180, "duration_ms": 1150, "ease": "out_cubic", "focus": "sequence"},
        ]
        for index in range(len(steps)):
            delay = 180 + index * 240
            tracks.append({"target": f"step-{index + 1}", "property": "emphasis", "from": 0.25, "to": 1, "start_ms": delay, "duration_ms": 160, "ease": "linear", "focus": "sequence"})
        if halted is not None:
            tracks.append({"target": "blocked", "property": "opacity", "from": 0, "to": 1, "start_ms": 1300, "duration_ms": 220, "ease": "linear", "focus": "sequence"})
        scene = Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "sequence",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.4, "once": True},
                "clock": "time_ms",
                "duration_ms": 1800,
                "tracks": tracks,
                "persistent": ["headline", "primary-action", "step-labels"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "mobile": {"travel_scale": 0.85},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 400, 900, 1300, 1800],
                "reason": "A token traversing ordered stages shows where a failing test halts the line.",
                "description": "A token moves through ordered stages. When a stage fails, every later stage is labeled blocked.",
            }
        )
        return _scale_simple(scene, direction.motion_speed)
    if treatment == "chapter-rail":
        steps = _steps(study)
        current = _current_index(study)
        positions = [70 + index * 60 for index in range(len(steps))]
        tracks = [
            {"target": "rail", "property": "path_progress", "from": 0, "to": 1, "start_ms": 260, "duration_ms": 1400, "ease": "in_out_cosine", "focus": "sequence"},
            {"target": "marker", "property": "translate_y", "from": 0, "to": positions[current] - positions[0], "start_ms": 260, "duration_ms": 1400, "ease": "in_out_cosine", "focus": "sequence"},
        ]
        for index in range(len(steps)):
            delay = 260 + index * 220
            tracks.append({"target": f"step-{index + 1}", "property": "emphasis", "from": 0.3, "to": 1, "start_ms": delay, "duration_ms": 180, "ease": "linear", "focus": "sequence"})
        scene = Scene.model_validate(
            {
                "schema_version": "1.0",
                "id": f"hero-{treatment}",
                "section_id": "hero",
                "purpose": "sequence",
                "basis": "authored",
                "trigger": {"kind": "enter", "visible_fraction": 0.4, "once": True},
                "clock": "time_ms",
                "duration_ms": 2200,
                "tracks": tracks,
                "persistent": ["headline", "primary-action", "chapter-labels"],
                "reduced": {"mode": "settled", "travel_px": 0},
                "mobile": {"travel_scale": 0.9},
                "interruption": "settle_on_exit",
                "replay": "explicit",
                "sample_ms": [0, 500, 1200, 1800, 2200],
                "reason": "A numbered rail lets a reader see every step at once and return to the current one.",
                "description": "A numbered rail advances a marker through the steps while the illustration stays in a fixed frame.",
            }
        )
        return _scale_simple(scene, direction.motion_speed)
    # Static treatments have no timeline. They are compared as stills.
    return None


def _scale_simple(scene: Scene, speed: float) -> Scene:
    if speed == 1:
        return scene
    from cutline.domain.motion import scale_scene

    return scale_scene(scene, speed)


def _steps(study: StudyDefinition) -> list[str]:
    raw = study.fixture.get("steps")
    if isinstance(raw, list) and raw and all(isinstance(step, str) for step in raw):
        return [str(step) for step in raw][:6]
    return ["Start", "Inspect", "Change", "Result"]


def _halted_index(study: StudyDefinition) -> int | None:
    raw = study.fixture.get("halted_index")
    if isinstance(raw, int) and 0 <= raw < len(_steps(study)):
        return raw
    return None


def _current_index(study: StudyDefinition) -> int:
    raw = study.fixture.get("current")
    steps = _steps(study)
    if isinstance(raw, int):
        return max(0, min(raw, len(steps) - 1))
    return len(steps) - 1


# ---------------------------------------------------------------------------
# Treatments
# ---------------------------------------------------------------------------


def _boundary_trace(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    base = _base_grid("Request trace / one boundary")
    routes = study.fixture.get("routes", 9)
    route_count = routes if isinstance(routes, int) and 3 <= routes <= 12 else 9
    boundary_x = 443
    paths: list[str] = []
    active: list[str] = []
    for index in range(route_count):
        y = 42 + (route_count - 1 - index) * (250 / max(1, route_count - 1))
        end_y = 64 + index * (218 / max(1, route_count - 1))
        bend = 90 + index * 12
        d = f"M30 {_n(y)} H{bend} C265 {_n(y)} 220 {_n(end_y)} 355 {_n(end_y)} H{boundary_x}"
        extra = ' class="route-extra"' if index >= 4 else ""
        paths.append(f'<path{extra} d="{d}" fill="none" stroke="var(--ct-border)" stroke-width="1.2"/>')
        paths.append(f'<circle cx="30" cy="{_n(y)}" r="3.4" fill="var(--ct-action)"{extra}/>')
        active.append(
            f'<path{extra} data-cutline-path d="{d}" fill="none" stroke="var(--ct-action)" stroke-width="2"'
            f'{_dash(state, "trace")}/>'
        )
    boundary_opacity = value(state, "stop", "emphasis", 1.0)
    limit = study.fixture.get("limit")
    spent = study.fixture.get("spent")
    readout = ""
    if isinstance(limit, int) and isinstance(spent, int):
        readout = (
            f'<g opacity=".9">{_label(f"Limit {limit} / spent {spent}", 20, 328, size=12)}'
            f'{_label(f"Remaining {limit - spent}", 20, 314, size=12)}</g>'
        )
    stop = (
        f'<g data-cutline-id="stop" opacity="{_n(max(boundary_opacity, 0.22))}">'
        f'<line x1="{boundary_x}" y1="36" x2="{boundary_x}" y2="304" stroke="var(--ct-action)" stroke-width="{2 + 3 * boundary_opacity:.2f}"/>'
        f"{''.join(f'<circle cx="{boundary_x}" cy="{_n(64 + i * (218 / max(1, route_count - 1)))}" r="3.4" fill="var(--ct-action)"/>' for i in range(route_count))}"
        f"{''.join(f'<line x1="451" y1="{_n(53 + i * 12)}" x2="465" y2="{_n(39 + i * 12)}" stroke="var(--ct-action)" stroke-width="1.5"/>' for i in range(21))}"
        f"</g>"
    )
    cap = (
        f'<g>{_label("Boundary", boundary_x + 10, 28, size=12, anchor="start")}'
        f'<line x1="431" y1="36" x2="455" y2="36" stroke="var(--ct-action)" stroke-width="1.5"/>'
        f'<line x1="431" y1="304" x2="455" y2="304" stroke="var(--ct-action)" stroke-width="1.5"/></g>'
    )
    return (
        f"{base}<g>{''.join(paths)}</g><g data-cutline-id=\"trace\">{''.join(active)}</g>{stop}{cap}"
        f'<g data-cutline-id="boundary">{readout}</g>'
        f'<g data-cutline-id="outcome-label">{_label("Budget reached", boundary_x - 10, 316, size=12, fill="var(--ct-action)", anchor="end")}</g>'
    )


def _instrument_scale(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    rotation = value(state, "pointer", "rotate", 108.0)
    stop = value(state, "stop", "emphasis", 1.0)
    rings = "".join(
        f'<circle r="{radius}" fill="none" stroke="var(--ct-body)" stroke-width=".8" opacity=".72"/>'
        for radius in (55, 94, 142, 150)
    )
    ticks = "".join(
        f'<g transform="rotate({index * 3})"><line y1="-143" y2="{'-134' if index % 10 else '-119'}" stroke="var(--ct-body)" stroke-width="{1 if index % 10 else 2}" opacity=".78"/></g>'
        for index in range(120)
    )
    inner_ticks = "".join(
        f'<g transform="rotate({120 + index * 7.2})"><line y1="-62" y2="-90" stroke="var(--ct-muted)" stroke-width=".8"/></g>'
        for index in range(31)
    )
    tip_x, tip_y = 402.0, 217.0
    needle = (
        '<g transform="translate(269 174)">'
        f"{rings}{ticks}{inner_ticks}"
        f'<g data-cutline-id="pointer" transform="rotate({_n(rotation)})">'
        '<path d="M-6 24L0 -140L6 24Z" fill="var(--ct-explanatory)"/>'
        '<circle r="15" fill="var(--ct-body)"/><circle r="6" fill="var(--ct-surface)"/>'
        "</g>"
        "</g>"
        f'<g data-cutline-id="stop" opacity="{_n(max(stop, 0.25))}"><circle cx="{tip_x}" cy="{tip_y}" r="7" fill="var(--ct-explanatory)" stroke="var(--ct-surface)" stroke-width="3"/></g>'
        f'<path data-cutline-id="annotation" data-cutline-path d="M{tip_x} {tip_y} L452 248 H505" fill="none" stroke="var(--ct-explanatory)" stroke-width="2"{_dash(state, "annotation")}/>'
    )
    used = study.fixture.get("used_gib")
    capacity = study.fixture.get("capacity_gib")
    readout = ""
    if isinstance(used, int) and isinstance(capacity, int):
        readout = _label(f"{used} / {capacity} GiB used", 20, 26, size=9)
    return (
        f"{readout}{needle}"
        f'<g data-cutline-id="outcome-label">{_text_lines(_wrap(study.after, 22, 2), 505, 272, size=15, family=FONT_SANS, weight=700, anchor="end")}</g>'
        f'<g data-cutline-id="gauge">{_label("limit", 470, 204, size=12, anchor="end")}</g>'
        f'{_label("Fig. 02 / threshold", 20, 328, size=12)}'
    )


def _aligned_diff(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    before = str(study.fixture.get("before_line", study.before))
    after = str(study.fixture.get("after_line", study.after))
    rows = study.fixture.get("rows")
    rows = rows if isinstance(rows, list) else [before, after]
    rows = [str(row)[:30] for row in rows[:5]]
    changed_index = study.fixture.get("changed_index")
    changed_index = changed_index if isinstance(changed_index, int) else 2
    check_name = str(study.fixture.get("check_name", "the check"))
    emphasis = value(state, "changed", "emphasis", 1.0)
    check_opacity = value(state, "check", "opacity", 1.0)

    def panel(x: float, title: str, line: str, active: bool) -> str:
        body = []
        body.append(_label(title, x, 42, size=12, fill="var(--ct-body)" if active else "var(--ct-muted)"))
        for row_index in range(5):
            y = 74 + row_index * 38
            body.append(f'<line x1="{x}" y1="{y + 12}" x2="{x + 230}" y2="{y + 12}" stroke="var(--ct-border)" stroke-width="1"/>')
            body.append(_label(f"{row_index + 1:02d}", x, y, size=11, fill="var(--ct-muted)"))
            if row_index == changed_index and active:
                body.append(
                    f'<g data-cutline-id="changed" opacity="{_n(emphasis)}"><rect x="{x + 26}" y="{y - 16}" width="210" height="24" fill="var(--ct-action)" opacity=".16" rx="2"/>'
                    f'<line x1="{x + 24}" y1="{y - 3}" x2="{x + 24}" y2="{y + 8}" stroke="var(--ct-action)" stroke-width="3"/></g>'
                )
            text = line if row_index == changed_index else _code_line(rows, row_index, study)
            body.append(
                f'<text x="{x + 36}" y="{y + 4}" font-family="{FONT_MONO}" font-size="15" fill="var(--ct-body)" opacity="{0.4 if row_index == changed_index and not active else 1}">{esc(text)}</text>'
            )
        return "".join(body)

    return (
        f'<g data-cutline-id="before-heading">{panel(18, "Before / failing", before, False)}</g>'
        f'<g data-cutline-id="after-heading">{panel(296, "After / corrected", after, True)}</g>'
        f'<line x1="284" y1="20" x2="284" y2="314" stroke="var(--ct-border)" stroke-width="1"/>'
        f'<g data-cutline-id="check" opacity="{_n(check_opacity)}"><rect x="18" y="284" width="524" height="30" fill="var(--ct-raised)" stroke="var(--ct-border)" rx="2"/>'
        f'<line x1="18" y1="284" x2="18" y2="314" stroke="var(--ct-action)" stroke-width="4"/>'
        f'<text x="30" y="303" font-family="{FONT_MONO}" font-size="12" fill="var(--ct-body)">{esc(check_name)}</text>'
        f'<text x="534" y="303" font-family="{FONT_MONO}" font-size="12" fill="var(--ct-action)" text-anchor="end">changed line {changed_index + 1}</text></g>'
    )


def _code_line(rows: list[str], index: int, study: StudyDefinition) -> str:
    if index < len(rows):
        return rows[index]
    return ""


def _paired_columns(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    emphasis = value(state, "changed", "emphasis", 1.0)
    notes = value(state, "notes", "opacity", 1.0)
    before_lines = _wrap(study.before, 22, 3)
    after_lines = _wrap(study.after, 22, 3)
    caption = study.captions[0] if study.captions else study.summary
    notes_lines = _wrap(caption, 34, 2)
    return (
        f'<g data-cutline-id="before-heading">{_label("Before", 24, 38, size=10)}</g>'
        f'<g data-cutline-id="after-heading">{_label("After", 314, 38, size=10)}</g>'
        f'<line x1="24" y1="52" x2="536" y2="52" stroke="var(--ct-border)"/>'
        f'<line x1="280" y1="52" x2="280" y2="252" stroke="var(--ct-border)"/>'
        f'<g opacity=".55">{_text_lines(before_lines, 24, 104, size=25, family=FONT_DISPLAY, weight=400)}</g>'
        f'<g><rect x="302" y="58" width="236" height="174" fill="var(--ct-raised)" stroke="var(--ct-border)" rx="2"/>'
        f'<g opacity="{_n(0.35 + 0.65 * emphasis)}">{_text_lines(after_lines, 318, 104, size=25, family=FONT_DISPLAY, weight=400)}</g>'
        f'<g data-cutline-id="changed" opacity="{_n(emphasis)}"><line x1="318" y1="148" x2="520" y2="148" stroke="var(--ct-explanatory)" stroke-width="2"/></g></g>'
        f'<path data-cutline-id="annotation" data-cutline-path d="M180 198 C240 198 242 226 280 226 H314" fill="none" stroke="var(--ct-explanatory)" stroke-width="1.6"{_dash(state, "annotation")}/>'
        f'<g data-cutline-id="notes" opacity="{_n(notes)}">{_text_lines(notes_lines, 24, 284, size=12.5, family=FONT_MONO, fill="var(--ct-muted)")}'
        f'<text x="536" y="284" font-family="{FONT_MONO}" font-size="12" fill="var(--ct-explanatory)" text-anchor="end">01 / changed state</text></g>'
    )


def _anchored_edit(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    emphasis = value(state, "changed", "emphasis", 1.0)
    result_opacity = value(state, "result", "opacity", 1.0)
    note_opacity = value(state, "note", "opacity", 1.0)
    source = str(study.fixture.get("source", study.before))
    result = str(study.fixture.get("result", study.after))
    changed = str(study.fixture.get("changed", "the edited phrase"))
    note = str(study.fixture.get("note", study.captions[0] if study.captions else "The unchanged words stay recognizable."))
    return (
        f'<g data-cutline-id="source">{_label("Source", 44, 36, size=9)}'
        f'{_text_lines(_wrap(source, 42, 3), 44, 82, size=23, family=FONT_DISPLAY, weight=400)}</g>'
        f'<line x1="28" y1="52" x2="28" y2="288" stroke="var(--ct-border)" stroke-width="1"/>'
        f'<circle cx="28" cy="78" r="4" fill="var(--ct-explanatory)"/>'
        f'<g data-cutline-id="changed" opacity="{_n(emphasis)}"><line x1="28" y1="178" x2="532" y2="178" stroke="var(--ct-explanatory)" stroke-width="1" stroke-dasharray="4 5"/></g>'
        f'<g data-cutline-id="result" opacity="{_n(result_opacity)}">'
        f'{_label("Edited", 44, 214, size=9, fill="var(--ct-explanatory)")}'
        f'{_text_lines(_wrap(result, 42, 3), 44, 250, size=23, family=FONT_DISPLAY, weight=400)}'
        f'<line x1="44" y1="264" x2="300" y2="264" stroke="var(--ct-explanatory)" stroke-width="2"/>'
        f"</g>"
        f'<g data-cutline-id="note" opacity="{_n(note_opacity)}">{_text_lines(_wrap(f"Changed: {changed}", 44, 2), 330, 246, size=10, family=FONT_MONO, fill="var(--ct-muted)")}'
        f'{_text_lines(_wrap(note, 28, 2), 330, 300, size=12, family=FONT_SANS, fill="var(--ct-body)")}</g>'
    )


def _split_reveal(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    emphasis = value(state, "changed", "emphasis", 1.0)
    result_opacity = value(state, "result", "opacity", 1.0)
    source = str(study.fixture.get("source", study.before))
    result = str(study.fixture.get("result", study.after))
    changed = str(study.fixture.get("changed", "the changed phrase"))
    return (
        f'<g data-cutline-id="source-heading">{_label("Source", 20, 34, size=9)}</g>'
        f'<g data-cutline-id="result-heading">{_label("Result", 326, 34, size=9, fill="var(--ct-explanatory)")}</g>'
        f'<line x1="20" y1="48" x2="540" y2="48" stroke="var(--ct-border)"/>'
        f'<rect x="20" y="62" width="250" height="196" fill="var(--ct-surface)" stroke="var(--ct-border)" rx="2"/>'
        f'<rect x="296" y="62" width="244" height="196" fill="var(--ct-raised)" stroke="var(--ct-border)" rx="2"/>'
        f'<g opacity=".62">{_text_lines(_wrap(source, 26, 4), 36, 98, size=18, family=FONT_DISPLAY)}</g>'
        f'<g data-cutline-id="result" opacity="{_n(result_opacity)}">{_text_lines(_wrap(result, 25, 4), 312, 98, size=18, family=FONT_DISPLAY, weight=400)}</g>'
        f'<g data-cutline-id="changed" opacity="{_n(emphasis)}"><rect x="308" y="82" width="216" height="30" fill="var(--ct-action)" opacity=".15"/>'
        f'<line x1="308" y1="112" x2="524" y2="112" stroke="var(--ct-explanatory)" stroke-width="2"/></g>'
        f'<path data-cutline-id="connector" data-cutline-path d="M270 160 H296" fill="none" stroke="var(--ct-explanatory)" stroke-width="2"{_dash(state, "connector")}/>'
        f'<g>{_label("01 / " + changed, 36, 294, size=11, fill="var(--ct-muted)")}</g>'
        f'<g>{_label("02 / unchanged frame", 312, 294, size=11, fill="var(--ct-muted)")}</g>'
    )


def _step_flow(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    steps = _steps(study)
    halted = _halted_index(study)
    label_passed = str(study.fixture.get("passed_label", "Passed"))
    label_blocked = str(study.fixture.get("blocked_label", "Blocked"))
    positions = [78 + index * 128 for index in range(len(steps))]
    shift = value(state, "flow-token", "translate_x", 0.0)
    blocks: list[str] = []
    for index, step in enumerate(steps):
        emph = value(state, f"step-{index + 1}", "emphasis", 1.0)
        blocked = halted is not None and index > halted
        failed = halted is not None and index == halted
        fill = "var(--ct-surface)" if not blocked else "var(--ct-raised)"
        stroke = "var(--ct-error)" if failed else "var(--ct-border)" if not blocked else "var(--ct-muted)"
        text_fill = "var(--ct-muted)" if blocked else "var(--ct-body)"
        status = label_blocked if blocked else ("Failed" if failed else label_passed)
        blocks.append(
            f'<g data-cutline-id="step-{index + 1}" transform="translate({positions[index] - 54} 98)" opacity="{_n(0.35 + 0.65 * emph)}">'
            f'<rect width="108" height="110" fill="{fill}" stroke="{stroke}" stroke-width="{2 if failed else 1}" rx="0"/>'
            f'{_label(f"0{index + 1}", 12, 24, size=12, fill="var(--ct-muted)")}'
            f'{_text_lines(_wrap(step, 12, 2), 12, 52, size=17, family=FONT_SANS, weight=700, fill=text_fill)}'
            f'{_label(status, 12, 96, size=11, fill="var(--ct-error)" if failed else "var(--ct-muted)")}'
            f"</g>"
        )
        if index < len(steps) - 1:
            broken = halted is not None and index >= halted
            blocks.append(
                f'<line x1="{positions[index] + 54}" y1="153" x2="{positions[index + 1] - 54}" y2="153" '
                f'stroke="var(--ct-border)" stroke-width="2" stroke-dasharray="{'3 5' if broken else '0'}" opacity=".8"/>'
            )
    token = (
        f'<g data-cutline-id="flow-token" transform="translate({_n(shift)} 0)">'
        f'<circle cx="{positions[0]}" cy="250" r="9" fill="var(--ct-action)" stroke="var(--ct-surface)" stroke-width="3"/>'
        f'</g>'
    )
    blocked_label = ""
    if halted is not None:
        blocked_label = (
            f'<g data-cutline-id="blocked" opacity="{_n(value(state, "blocked", "opacity", 1.0))}">'
            f'{_text_lines(_wrap(_blocked_text(study), 38, 2), 78, 292, size=13, family=FONT_MONO, fill="var(--ct-error)")}'
            f"</g>"
        )
    return "".join(blocks) + token + blocked_label


def _blocked_text(study: StudyDefinition) -> str:
    steps = _steps(study)
    halted = _halted_index(study)
    if halted is None:
        return study.after
    blocked = steps[halted + 1 :]
    return f"{steps[halted]} failed. {', '.join(blocked)} stayed blocked."


def _chapter_rail(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    steps = _steps(study)
    current = _current_index(study)
    positions = [70 + index * 60 for index in range(len(steps))]
    marker_y = value(state, "marker", "translate_y", positions[current] - positions[0])
    rows = []
    for index, step in enumerate(steps):
        emph = value(state, f"step-{index + 1}", "emphasis", 1.0)
        active = index == current
        rows.append(
            f'<g data-cutline-id="step-{index + 1}" opacity="{_n(0.32 + 0.68 * emph)}">'
            f'<circle cx="50" cy="{positions[index]}" r="{10 if active else 7}" fill="{"var(--ct-action)" if active else "var(--ct-surface)"}" stroke="var(--ct-body)" stroke-width="1.4"/>'
            f'{_label(f"0{index + 1}", 78, positions[index] + 5, size=11)}'
            f'{_text_lines(_wrap(step, 28, 1), 112, positions[index] + 6, size=17, family=FONT_SANS, weight=700 if active else 400)}'
            f"</g>"
        )
    return (
        f'<path data-cutline-id="rail" d="M50 70 V{positions[-1]}" fill="none" stroke="var(--ct-border)" stroke-width="1"/>'
        f'<path data-cutline-path d="M50 70 V{positions[-1]}" fill="none" stroke="var(--ct-explanatory)" stroke-width="2"{_dash(state, "rail")}/>'
        f'<g data-cutline-id="marker" transform="translate(0 {_n(marker_y)})"><circle cx="50" cy="{positions[0]}" r="14" fill="var(--ct-explanatory)" opacity=".2"/><circle cx="50" cy="{positions[0]}" r="4" fill="var(--ct-explanatory)"/></g>'
        + "".join(rows)
        + f'<g>{_label(f"Chapter {current + 1} of {len(steps)}", 340, 48, size=12, fill="var(--ct-explanatory)")}</g>'
        + '<rect x="310" y="66" width="224" height="224" fill="var(--ct-raised)" stroke="var(--ct-border)" rx="8"/>'
        + _small_object(study, 422, 174)
    )


def _small_object(study: StudyDefinition, cx: float, cy: float) -> str:
    if study.purpose == Purpose.static:
        return "".join(
            f'<circle cx="{cx}" cy="{cy}" r="{24 + index * 18}" fill="none" stroke="var(--ct-explanatory)" stroke-width="1" opacity="{0.9 - index * 0.18}"/>'
            for index in range(4)
        )
    return (
        f'<g transform="translate({cx} {cy})">'
        '<circle r="72" fill="none" stroke="var(--ct-body)" stroke-width="1" opacity=".35"/>'
        '<circle r="44" fill="none" stroke="var(--ct-body)" stroke-width="1" opacity=".5"/>'
        '<path d="M-64 30 C-20 -44 42 -16 72 22" fill="none" stroke="var(--ct-explanatory)" stroke-width="2"/>'
        '<circle cx="0" cy="0" r="10" fill="var(--ct-action)"/>'
        f'{_label("current step", -62, 94, size=8)}'
        "</g>"
    )


def _image_led(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    projects = study.fixture.get("projects")
    projects = projects if isinstance(projects, list) else []
    if not projects:
        return _workshop_panels(study)
    posters = ""
    positions = [(24, 26, 306, 224), (346, 26, 190, 108), (346, 146, 190, 104)]
    for index, (x, y, w, h) in enumerate(positions):
        posters += f'<g transform="translate({x} {y})">{poster(index, w, h)}</g>'
        title = ""
        if index < len(projects) and isinstance(projects[index], dict):
            title = str(projects[index].get("title", ""))[:40]
        posters += _label(f"0{index + 1} / {title}", x, y + h + 20, size=11)
    return posters


def _workshop_panels(study: StudyDefinition) -> str:
    """An original workshop illustration: wall, drawing and fitted shelf."""
    surface = "var(--ct-surface)"
    raised = "var(--ct-raised)"
    body = "var(--ct-body)"
    accent = "var(--ct-explanatory)"
    lead = (
        '<g transform="translate(24 26)">'
        f'<rect width="306" height="224" fill="{raised}" stroke="{body}" stroke-width="1"/>'
        f'<line x1="0" y1="166" x2="306" y2="166" stroke="{body}" stroke-width="1.4"/>'
        + "".join(f'<line x1="{12 + i * 28}" y1="166" x2="{20 + i * 28}" y2="224" stroke="{body}" opacity=".14"/>' for i in range(11))
        + f'<rect x="42" y="124" width="220" height="15" fill="{body}"/>'
        + f'<path d="M64 139 L64 166 L84 166 L84 139 Z" fill="none" stroke="{accent}" stroke-width="2"/>'
        + f'<path d="M220 139 L220 166 L240 166 L240 139 Z" fill="none" stroke="{accent}" stroke-width="2"/>'
        + f'<line x1="42" y1="104" x2="262" y2="104" stroke="{accent}" stroke-width="1" stroke-dasharray="5 5"/>'
        + f'<line x1="42" y1="98" x2="42" y2="110" stroke="{accent}"/><line x1="262" y1="98" x2="262" y2="110" stroke="{accent}"/>'
        + _label("measured opening", 152, 96, size=11, fill=accent, anchor="middle")
        + _label("01 / the wall", 12, 20, size=11)
        + "</g>"
    )
    top = (
        '<g transform="translate(346 26)">'
        f'<rect width="190" height="108" fill="{surface}" stroke="{body}" stroke-width="1"/>'
        f'<path d="M24 78 H166 M24 78 V34 H166 V78" fill="none" stroke="{body}" stroke-width="1.4"/>'
        f'<path d="M36 78 V56 H154 V78" fill="none" stroke="{accent}" stroke-width="2"/>'
        + "".join(f'<line x1="{40 + i * 12}" y1="34" x2="{40 + i * 12}" y2="42" stroke="{body}"/>' for i in range(11))
        + _label("02 / the drawing", 12, 100, size=11)
        + "</g>"
    )
    bottom = (
        '<g transform="translate(346 146)">'
        f'<rect width="190" height="104" fill="{body}"/>'
        + "".join(f'<circle cx="{26 + (i % 5) * 34}" cy="{28 + (i // 5) * 30}" r="4" fill="{surface}" opacity=".85"/>' for i in range(15))
        + f'<path d="M18 82 L88 82 M18 76 L18 88 M88 76 L88 88" stroke="{accent}" stroke-width="2"/>'
        + f'<path d="M116 88 L166 38" stroke="{surface}" stroke-width="3"/>'
        + _label("03 / fitted", 12, 100, size=11, fill=surface)
        + "</g>"
    )
    return lead + top + bottom


def poster(index: int, w: float, h: float) -> str:
    accent = "var(--ct-explanatory)"
    body = "var(--ct-body)"
    surface = "var(--ct-surface)"
    raised = "var(--ct-raised)"
    if index == 0:
        return (
            f'<rect width="{w}" height="{h}" fill="{body}"/>'
            f'<circle cx="{w * 0.66}" cy="{h * 0.44}" r="{w * 0.23}" fill="none" stroke="{accent}" stroke-width="2"/>'
            f'<circle cx="{w * 0.66}" cy="{h * 0.44}" r="{w * 0.14}" fill="none" stroke="{surface}" stroke-width="1" opacity=".6"/>'
            f'<line x1="{w * 0.08}" y1="{h * 0.78}" x2="{w * 0.92}" y2="{h * 0.78}" stroke="{surface}" stroke-width="1" opacity=".5"/>'
            f'<rect x="{w * 0.08}" y="{h * 0.12}" width="{w * 0.12}" height="{h * 0.06}" fill="{accent}"/>'
            f'<text x="{w * 0.08}" y="{h * 0.9}" font-family="{FONT_MONO}" font-size="10" fill="{surface}">RIVER / 01</text>'
        )
    if index == 1:
        return (
            f'<rect width="{w}" height="{h}" fill="{raised}" stroke="{body}" stroke-width="1"/>'
            f'<rect x="{w * 0.12}" y="{h * 0.18}" width="{w * 0.34}" height="{h * 0.64}" fill="{accent}" opacity=".86"/>'
            f'<circle cx="{w * 0.68}" cy="{h * 0.5}" r="{h * 0.3}" fill="none" stroke="{body}" stroke-width="1"/>'
            f'<line x1="{w * 0.1}" y1="{h * 0.82}" x2="{w * 0.9}" y2="{h * 0.18}" stroke="{body}" stroke-width="1"/>'
        )
    return (
        f'<rect width="{w}" height="{h}" fill="{accent}"/>'
        + "".join(
            f'<circle cx="{w * 0.14 + col * w * 0.12}" cy="{h * 0.24 + row * h * 0.12}" r="2.5" fill="{surface}"/>'
            for col in range(6)
            for row in range(4)
        )
        + f'<rect x="{w * 0.18}" y="{h * 0.72}" width="{w * 0.64}" height="4" fill="{body}"/>'
        + f'<path d="M{w * 0.12} {h * 0.62} L{w * 0.46} {h * 0.28} L{w * 0.7} {h * 0.66} Z" fill="none" stroke="{body}" stroke-width="1.4"/>'
    )


def _type_index(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    projects = study.fixture.get("projects")
    values = study.fixture.get("values")
    rows: list[tuple[str, str]] = []
    if isinstance(projects, list):
        for item in projects[:5]:
            if isinstance(item, dict):
                rows.append((str(item.get("title", ""))[:36], str(item.get("caption", ""))[:52]))
    elif isinstance(values, list):
        unit = str(study.fixture.get("unit", ""))
        for item in values[:6]:
            if isinstance(item, dict):
                rows.append((str(item.get("label", "")), f"{item.get('value', '')} {unit}".strip()))
    if not rows:
        rows = [(study.before, "before"), (study.after, "after")]
    line = ""
    y = 64
    for index, (title, caption) in enumerate(rows):
        line += f'<line x1="24" y1="{y + 6}" x2="536" y2="{y + 6}" stroke="var(--ct-border)"/>'
        line += f'<text x="24" y="{y + 34}" font-family="{FONT_MONO}" font-size="12" fill="var(--ct-muted)">0{index + 1}</text>'
        line += f'<text x="66" y="{y + 34}" font-family="{FONT_DISPLAY}" font-size="26" fill="var(--ct-body)">{esc(title)}</text>'
        line += f'<text x="536" y="{y + 34}" font-family="{FONT_SANS}" font-size="12.5" fill="var(--ct-muted)" text-anchor="end">{esc(caption)}</text>'
        y += 52
    source = study.fixture.get("source")
    source_line = _label(str(source)[:60], 24, 328, size=11) if source else _label(study.before + " → " + study.after, 24, 328, size=11)
    return f'<g data-cutline-id="index">{line}</g>{source_line}'


def _annotated_chart(study: StudyDefinition, state: dict[str, dict[str, float]]) -> str:
    values = study.fixture.get("values")
    values = values if isinstance(values, list) else []
    unit = str(study.fixture.get("unit", ""))
    source = str(study.fixture.get("source", "Illustrative dataset"))
    max_value = max((float(item.get("value", 0)) for item in values if isinstance(item, dict)), default=1.0)
    bars = ""
    base_y = 250
    for index, item in enumerate(values[:6]):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", ""))[:20]
        numeric = float(item.get("value", 0))
        height = 0 if max_value <= 0 else (numeric / max_value) * 150
        x = 52 + index * 82
        bars += f'<line x1="{x}" y1="{base_y}" x2="{x}" y2="{base_y - height}" stroke="var(--ct-explanatory)" stroke-width="40" opacity=".85"/>'
        bars += _label(f"{numeric:g}", x + 20, base_y - height - 12, size=14, anchor="middle", fill="var(--ct-body)")
        bars += _label(label, x + 20, base_y + 22, size=11, anchor="middle")
    annotation = (
        f'<line x1="330" y1="76" x2="374" y2="118" stroke="var(--ct-explanatory)" stroke-width="1.4"/>'
        f'<circle cx="330" cy="76" r="4" fill="var(--ct-explanatory)"/>'
        f'{_text_lines(_wrap(study.captions[0] if study.captions else study.after, 24, 3), 32, 56, size=12, family=FONT_MONO, fill="var(--ct-muted)")}'
    )
    axis = f'<line x1="32" y1="{base_y}" x2="548" y2="{base_y}" stroke="var(--ct-border)"/>{_label(unit[:50], 32, 292, size=11)}{_label(source[:50], 548, 292, size=11, anchor="end")}'
    return f'<g data-cutline-id="chart">{bars}</g>{axis}{annotation}'


TREATMENTS = {
    "boundary-trace": ("boundary trace", _boundary_trace),
    "instrument-scale": ("instrument scale", _instrument_scale),
    "aligned-diff": ("aligned line diff", _aligned_diff),
    "paired-columns": ("paired columns", _paired_columns),
    "anchored-edit": ("anchored edit", _anchored_edit),
    "split-reveal": ("split reveal", _split_reveal),
    "step-flow": ("step flow", _step_flow),
    "chapter-rail": ("chapter rail", _chapter_rail),
    "image-led": ("image-led spread", _image_led),
    "type-index": ("type-led index", _type_index),
    "annotated-chart": ("annotated chart", _annotated_chart),
}


def render_visual(
    study: StudyDefinition,
    candidate: StudyCandidate,
    direction: DirectionRecord,
    time_ms: float | None = None,
) -> RenderedVisual:
    try:
        label, renderer = TREATMENTS[candidate.treatment_id]
    except KeyError as error:
        raise ValueError(f"unknown treatment '{candidate.treatment_id}'") from error
    scene = _scene(candidate.treatment_id, study, direction)
    settled_time = scene.duration_ms if scene else 0
    at = settled_time if time_ms is None else max(0, min(time_ms, settled_time))
    state = _state_at(scene, at)
    if scene is None:
        state = {}
    svg = renderer(study, state)
    alt = _alt_text(study, candidate, label)
    note = _note(study, direction)
    captions = " ".join(study.captions)
    caption = captions
    return RenderedVisual(svg=svg, scene=scene, alt=alt, note=note, treatment=label, caption=caption)


def _alt_text(study: StudyDefinition, candidate: StudyCandidate, label: str) -> str:
    return (
        f"Original {label} illustration for {study.product}. "
        f"{study.before} becomes {study.after}. "
        f"{candidate.label}. {study.captions[0] if study.captions else study.summary}"
    )


def _note(study: StudyDefinition, direction: DirectionRecord) -> str:
    return (
        f"Authored geometry in the {direction.name} direction. "
        f"{study.captions[-1] if study.captions else study.summary}"
    )


def validate_visual_targets(visual: RenderedVisual) -> list[str]:
    """Check that every scene target has a corresponding element."""
    errors: list[str] = []
    targets = set(re.findall(r'data-cutline-id="([a-z0-9-]+)"', visual.svg))
    if visual.scene:
        for track in visual.scene.tracks:
            if track.target not in targets:
                errors.append(f"scene target '{track.target}' is missing from the illustration")
    return errors

