from __future__ import annotations

import itertools
import math
import re

from cutline.data import get_direction, load_studies
from cutline.domain.motion import evaluate_scene, track_value
from cutline.html.visuals import render_visual, validate_visual_targets


def test_every_candidate_renders_deterministically():
    for study in load_studies().values():
        for candidate in study.candidates:
            direction = get_direction(candidate.direction_id)
            first = render_visual(study, candidate, direction)
            second = render_visual(study, candidate, direction)
            assert first.svg == second.svg
            assert validate_visual_targets(first) == []
            assert "<script" not in first.svg.lower()
            assert "javascript:" not in first.svg.lower()


def test_boundary_routes_never_cross_the_stop():
    study = load_studies()["s01-request-budget"]
    candidate = next(item for item in study.candidates if item.treatment_id == "boundary-trace")
    visual = render_visual(study, candidate, get_direction(candidate.direction_id))
    horizontal = [int(value) for value in re.findall(r"H(\d+)", visual.svg)]
    assert horizontal
    assert max(horizontal) <= 443


def test_instrument_pointer_stays_inside_the_scale():
    study = load_studies()["s01-request-budget"]
    candidate = next(item for item in study.candidates if item.treatment_id == "instrument-scale")
    scene = render_visual(study, candidate, get_direction(candidate.direction_id)).scene
    assert scene is not None
    for time_ms in range(0, scene.duration_ms + 1, 25):
        rotation = evaluate_scene(scene, time_ms)["pointer"]["rotate"]
        x, y = 140 * math.sin(math.radians(rotation)), -140 * math.cos(math.radians(rotation))
        assert math.hypot(x, y) <= 150.0001


def test_progress_is_monotonic_and_bounded():
    for study in load_studies().values():
        for candidate in study.candidates:
            scene = render_visual(study, candidate, get_direction(candidate.direction_id)).scene
            if scene is None:
                continue
            for track in scene.tracks:
                if track.property != "path_progress":
                    continue
                values = [track_value(track, t) for t in range(0, scene.duration_ms + 1, 10)]
                assert all(0 <= value <= 1 for value in values)
                if track.to >= track.from_:
                    assert all(b >= a - 1e-12 for a, b in itertools.pairwise(values))


def test_backstop_landmarks_match_the_specification():
    study = load_studies()["s01-request-budget"]
    candidate = next(item for item in study.candidates if item.treatment_id == "boundary-trace")
    scene = render_visual(study, candidate, get_direction(candidate.direction_id)).scene
    assert scene is not None and scene.duration_ms == 2000
    at_720 = evaluate_scene(scene, 720)
    assert abs(at_720["trace"]["path_progress"] - 0.936) < 1e-9
    assert at_720["stop"]["emphasis"] == 0
    at_1080 = evaluate_scene(scene, 1080)
    assert at_1080["trace"]["path_progress"] == 1
    assert at_1080["stop"]["emphasis"] == 0
    at_1260 = evaluate_scene(scene, 1260)
    assert at_1260["stop"]["emphasis"] == 1
    assert scene.replay == "explicit"
