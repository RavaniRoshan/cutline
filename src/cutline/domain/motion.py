"""The small numeric motion model shared by Python and the TypeScript runtime.

The evaluator is deliberately tiny: clamped progress, five named easing curves
and linear interpolation. Both implementations are checked against the same
JSON vectors in ``tests/fixtures/motion_vectors.json`` to within 0.0001.
"""

from __future__ import annotations

import math
from typing import Any

from cutline.domain.models import Scene, Track

EASINGS = ("linear", "out_cubic", "in_out_cosine", "out_quad", "in_out_cubic")


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def linear(p: float) -> float:
    return p


def out_cubic(p: float) -> float:
    return 1 - (1 - p) ** 3


def in_out_cosine(p: float) -> float:
    return (1 - math.cos(math.pi * p)) / 2


def out_quad(p: float) -> float:
    return 1 - (1 - p) * (1 - p)


def in_out_cubic(p: float) -> float:
    if p < 0.5:
        return 4 * p * p * p
    return 1 - ((-2 * p + 2) ** 3) / 2


EASE_FUNCTIONS = {
    "linear": linear,
    "out_cubic": out_cubic,
    "in_out_cosine": in_out_cosine,
    "out_quad": out_quad,
    "in_out_cubic": in_out_cubic,
}


def ease(name: str, progress: float) -> float:
    try:
        function = EASE_FUNCTIONS[name]
    except KeyError as error:
        raise ValueError(f"unknown easing '{name}'") from error
    return function(clamp(progress))


def track_progress(track: Track, time_ms: float) -> float:
    if track.duration_ms == 0:
        return 1.0 if time_ms >= track.start_ms else 0.0
    return clamp((time_ms - track.start_ms) / track.duration_ms)


def track_value(track: Track, time_ms: float) -> float:
    p = track_progress(track, time_ms)
    return track.from_ + (track.to - track.from_) * ease(track.ease, p)


def evaluate_scene(scene: Scene, time_ms: float, *, properties: set[str] | None = None) -> dict[str, dict[str, float]]:
    """Return ``target -> property -> value`` at a given clock time."""
    states: dict[str, dict[str, float]] = {}
    for track in scene.tracks:
        if properties is not None and track.property not in properties:
            continue
        states.setdefault(track.target, {})[track.property] = track_value(track, time_ms)
    return states


def settled_scene(scene: Scene) -> dict[str, dict[str, float]]:
    return evaluate_scene(scene, scene.duration_ms)


def sample_scene(scene: Scene, samples: list[int] | None = None) -> list[dict[str, Any]]:
    times = samples if samples is not None else scene.sample_ms
    return [
        {"time_ms": t, "targets": evaluate_scene(scene, t)}
        for t in times
    ]


def scale_scene(scene: Scene, factor: float) -> Scene:
    """Rescale a scene's relative beat times for a timing-profile mix."""
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError("timing factor must be a positive finite number")
    payload = scene.model_dump(mode="python", by_alias=True)
    payload["duration_ms"] = max(1, round(scene.duration_ms * factor))
    for track in payload["tracks"]:
        track["start_ms"] = max(0, round(track["start_ms"] * factor))
        track["duration_ms"] = max(0, round(track["duration_ms"] * factor))
        end = track["start_ms"] + track["duration_ms"]
        if end > payload["duration_ms"]:
            track["start_ms"] = max(0, payload["duration_ms"] - track["duration_ms"])
    payload["sample_ms"] = sorted({min(payload["duration_ms"], round(ms * factor)) for ms in scene.sample_ms})
    return Scene.model_validate(payload)


def backstop_signal_scene() -> Scene:
    """The authored reference scene from the specification."""
    return Scene.model_validate(
        {
            "schema_version": "1.0",
            "id": "hero-limit",
            "section_id": "hero",
            "purpose": "limit",
            "basis": "authored",
            "trigger": {"kind": "enter", "visible_fraction": 0.35, "once": True},
            "clock": "time_ms",
            "duration_ms": 2000,
            "tracks": [
                {
                    "target": "trace",
                    "property": "path_progress",
                    "from": 0,
                    "to": 1,
                    "start_ms": 180,
                    "duration_ms": 900,
                    "ease": "out_cubic",
                    "focus": "request",
                },
                {
                    "target": "stop",
                    "property": "emphasis",
                    "from": 0,
                    "to": 1,
                    "start_ms": 1080,
                    "duration_ms": 180,
                    "ease": "linear",
                    "focus": "request",
                },
            ],
            "persistent": ["headline", "primary-action", "boundary", "outcome-label"],
            "reduced": {"mode": "settled", "travel_px": 0},
            "mobile": {"route_count": 4},
            "interruption": "settle_on_exit",
            "replay": "explicit",
            "sample_ms": [0, 720, 1080, 1260, 2000],
            "reason": "A moving route stopping at a fixed boundary explains a hard budget limit.",
            "description": "Nine request routes advance towards one visible boundary. Nothing crosses it. The stop brightens and the result holds.",
        }
    )


def check_motion_supplied(
    horizontal_overflow_px: float | None = None,
    action_ready_ms: float | None = None,
    reduced_motion_travel_px: float | None = None,
    simultaneous_focal_effects: int | None = None,
    result_readable_without_js: bool | None = None,
) -> dict[str, Any]:
    """Legacy, pure validation of measurements supplied by the caller.

    Omitted values remain unmeasured. This function does not open a browser,
    does not infer a value and does not judge taste.
    """
    checks = [
        ("overflow", horizontal_overflow_px, 0, "Constrain the art to its column and wrap long labels."),
        ("action delay", action_ready_ms, 0, "Remove the animation gate on the primary action."),
        ("reduced motion travel", reduced_motion_travel_px, 0, "Render the final illustration without travel in reduced mode."),
        ("focal effects", simultaneous_focal_effects, 1, "Move the secondary effect after the explanation, or remove it."),
    ]
    fixes: list[str] = []
    unknown: list[str] = []
    for name, raw, cap, fix in checks:
        if raw is None:
            unknown.append(name)
            continue
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError("Measurements must be finite")
        if value < 0:
            raise ValueError("Measurements cannot be negative")
        if value > cap:
            fixes.append(f"{name} ({raw}) • {fix}")
    if result_readable_without_js is None:
        unknown.append("static fallback")
    elif not result_readable_without_js:
        fixes.append("Render the labeled result in the initial HTML.")
    return {
        "fixes": fixes,
        "unmeasured": unknown,
        "status": "revise" if fixes else "incomplete" if unknown else "supplied checks passed",
    }
