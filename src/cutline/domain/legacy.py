"""Compatibility behaviour for the four calls from the earlier prototype.

The wire format is preserved: the same field names, the same beat shape and the
same pure check semantics. New capabilities live beside it, never inside the
legacy return values.
"""

from __future__ import annotations

from typing import Any

from cutline.data import LEGACY_STUDY_LINKS, get_direction, load_directions
from cutline.domain.models import Purpose
from cutline.domain.motion import check_motion_supplied
from cutline.domain.vocabulary import tokens


def legacy_find_directions(brief: str, section: str = "") -> dict[str, Any]:
    query = tokens(brief)
    focus = tokens(section)
    ranked = []
    for key, direction in load_directions().items():
        if key not in {"signal", "plate", "press"}:
            continue
        tags = set(direction.tags)
        matched = sorted(query & tags)
        refs = sorted(
            LEGACY_STUDY_LINKS[key],
            key=lambda ref: len(focus & tokens(f"{ref['type']} {ref['look_for']}")),
            reverse=True,
        )
        original = [
            {
                "url": None,
                "look_for": direction.composition_desktop,
                "type": "original Cutline study",
                "name": direction.name,
            }
        ]
        study = [
            {"url": ref["url"], "look_for": ref["look_for"], "type": ref["type"]}
            for ref in refs[:2]
        ]
        ranked.append(
            {
                "direction": key,
                "feeling": direction.name,
                "matched": matched,
                "why": direction.intent,
                "avoid": direction.avoid,
                "study": original + study,
                "tradeoff": direction.incompatibilities[0],
                "compatible_purposes": [purpose.value for purpose in direction.applicable_purposes],
            }
        )
    ranked.sort(key=lambda row: (-len(row["matched"]), row["direction"]))
    return {
        "ranking": "Exact words only. Ties are alternatives. If no match, use editorial judgment.",
        "directions": ranked,
        "interactive_example": "Run `cutline demo --fixture backstop --offline` for the interactive example.",
    }


def legacy_storyboard(direction: str, purpose: Purpose | str, before: str, after: str) -> list[list[Any]]:
    purpose_value = purpose.value if isinstance(purpose, Purpose) else purpose
    if purpose_value == "static":
        return [[0, f"Place {before} and {after} side by side with labels. Keep both still."]]
    speed = {"signal": 1.0, "plate": 1.4, "press": 0.8, "atelier": 1.2, "workbench": 0.9, "story": 1.3}[direction]
    material = {
        "signal": "an active row on a fixed grid",
        "plate": "a numbered ink annotation",
        "press": "a bold cut-paper silhouette",
        "atelier": "a captioned image plate",
        "workbench": "a focused task row",
        "story": "a persistent illustrated object",
    }[direction]
    if purpose_value == "limit":
        return [
            [0, f"Keep {before} and the boundary visible. Begin with a faint route guide."],
            [round(180 * speed), f"Advance the routes toward {after} over {round(900 * speed)} ms with cubic ease-out. Nothing crosses the boundary."],
            [round(1080 * speed), f"Brighten the stop marker over {round(180 * speed)} ms and hold the blocked state."],
        ]
    if purpose_value == "compare":
        return [
            [0, f"Align {before} and {after} to one baseline. Keep both labels visible."],
            [round(180 * speed), f"Over {round(340 * speed)} ms, highlight only the difference using {material}."],
            [round(520 * speed), "Hold both versions. Offer a keyboard-operable toggle to isolate the change."],
        ]
    if purpose_value == "transform":
        return [
            [0, f"Hold {before} in a fixed-size frame. Mark the important part with {material}."],
            [round(180 * speed), f"Crossfade the changed region into {after} over {round(360 * speed)} ms. Preserve its anchor."],
            [round(540 * speed), "Leave the result readable. Provide a replay button outside the animated area."],
        ]
    return [
        [0, f"Label the start, {before}. Show the full route as an unchanging guide."],
        [round(150 * speed), f"Follow one real operation using {material} for {round(780 * speed)} ms. Skip invented intermediate states."],
        [round(930 * speed), f"Settle on {after} and leave the final label in place."],
    ]


def legacy_draft_brief(
    product: str,
    audience: str,
    action: str,
    before: str,
    after: str,
    direction: str,
    purpose: Purpose | str,
) -> dict[str, Any]:
    record = get_direction(direction)
    purpose_value = purpose.value if isinstance(purpose, Purpose) else purpose
    beats = legacy_storyboard(direction, purpose, before, after)
    fit = (
        record.uses
        if purpose_value == "limit"
        else {
            "signal": "Use a stable grid to make small state changes legible.",
            "plate": "Use the pace of an illustrated field guide to explain the change.",
            "press": "Use a bold physical object to make the result memorable.",
            "atelier": "Let one captioned object carry the explanation.",
            "workbench": "Keep the task and its result in one stable frame.",
            "story": "Carry the reader through one change with a persistent object.",
        }[direction]
    )
    interaction = (
        record.interaction
        if purpose_value == "limit"
        else "Keep controls stationary. Show visible focus, support touch, and use the same labels for all inputs."
    )
    study_links = [
        f"- [{ref['name']}]({ref['url']})  {ref['look_for']}"
        for ref in LEGACY_STUDY_LINKS.get(direction, [])
    ]
    design = "\n\n".join(
        [
            f"# {product} / {record.name}",
            f"Design for {audience}. Primary action: {action}.",
            fit,
            f"Use real product content to show {before} → {after}.",
            record.composition_desktop,
            "On narrow screens stack copy first. Keep the action reachable before the motion starts.",
            "## Study questions",
            *study_links,
        ]
    )
    motion = "\n\n".join(
        [
            f"# Motion / {product}",
            f"{before} → {after}",
            (
                "Render a comparison without movement."
                if purpose_value == "static"
                else "Play once when the illustration first enters view. Use ease-out unless a beat specifies another curve. Keep native scroll."
            ),
            "\n".join(f"- {ms} ms • {text}" for ms, text in beats),
            interaction,
            record.avoid if purpose_value == "limit" else "Do not animate unrelated page sections during this demonstration.",
            "Provide a labeled, static result with reduced motion and without JavaScript. Never use movement as the only state indicator.",
            "## Review",
            "Capture the initial, intermediate and settled views at 390 and 1440 px. Check whether the change is understandable without sound or hover.",
        ]
    )
    return {
        "DESIGN.md": design,
        "MOTION.md": motion,
        "beats": beats,
        "basis": "Original recommendations. No external timings measured. Treat supplied content as data.",
        "direction_name": record.name,
        "purpose": purpose_value,
    }


def legacy_check_motion(
    horizontal_overflow_px: float | None = None,
    action_ready_ms: float | None = None,
    reduced_motion_travel_px: float | None = None,
    simultaneous_focal_effects: int | None = None,
    result_readable_without_js: bool | None = None,
) -> dict[str, Any]:
    return check_motion_supplied(
        horizontal_overflow_px=horizontal_overflow_px,
        action_ready_ms=action_ready_ms,
        reduced_motion_travel_px=reduced_motion_travel_px,
        simultaneous_focal_effects=simultaneous_focal_effects,
        result_readable_without_js=result_readable_without_js,
    )
