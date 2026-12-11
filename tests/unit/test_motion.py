from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from cutline.domain.models import Scene, Track
from cutline.domain.motion import (
    EASE_FUNCTIONS,
    check_motion_supplied,
    evaluate_scene,
    scale_scene,
    track_value,
)

VECTORS = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "motion_vectors.json").read_text())


def test_python_agrees_with_shared_vectors():
    tolerance = VECTORS["tolerance"]
    for vector in VECTORS["track_vectors"]:
        track = Track.model_validate(vector["track"])
        assert abs(track_value(track, vector["time_ms"]) - vector["expected"]) <= tolerance


def test_scene_vectors_match():
    scene = Scene.model_validate(VECTORS["scene"])
    for vector in VECTORS["scene_vectors"]:
        state = evaluate_scene(scene, vector["time_ms"])
        for target, properties in vector["targets"].items():
            for prop, expected in properties.items():
                assert abs(state[target][prop] - expected) <= VECTORS["tolerance"]


def test_generator_is_reproducible(repo_root):
    target = repo_root / "tests" / "fixtures" / "motion_vectors.json"
    before = target.read_bytes()
    env = {"PYTHONPATH": str(repo_root / "src"), "PATH": "/usr/bin:/bin"}
    subprocess.run([sys.executable, str(repo_root / "scripts" / "generate_motion_vectors.py")], cwd=repo_root, env=env, check=True, capture_output=True)
    assert target.read_bytes() == before


@given(
    start=st.integers(min_value=0, max_value=5000),
    duration=st.integers(min_value=0, max_value=5000),
    time=st.integers(min_value=-1000, max_value=12000),
    low=st.floats(min_value=-100, max_value=100, allow_nan=False, allow_infinity=False),
    high=st.floats(min_value=-100, max_value=100, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=120, deadline=None)
def test_track_value_is_bounded_and_deterministic(start, duration, time, low, high):
    track = Track(
        target="sample",
        property="translate_x",
        **{"from": low, "to": high},
        start_ms=start,
        duration_ms=duration,
        ease="out_cubic",
    )
    value = track_value(track, time)
    assert math.isfinite(value)
    assert min(low, high) - 1e-9 <= value <= max(low, high) + 1e-9
    assert value == track_value(track, time)


def test_every_easing_starts_and_ends_exactly():
    for name, ease in EASE_FUNCTIONS.items():
        assert ease(0) == pytest.approx(0, abs=1e-12), name
        assert ease(1) == pytest.approx(1, abs=1e-12), name


def test_scale_scene_preserves_bounds_and_dependencies():
    scene = Scene.model_validate(VECTORS["scene"])
    for factor in (0.5, 0.8, 1.25, 2.0):
        scaled = scale_scene(scene, factor)
        assert scaled.duration_ms > 0
        for track in scaled.tracks:
            assert track.start_ms + track.duration_ms <= scaled.duration_ms
        assert scaled.model_dump()["tracks"][0]["target"] == scene.tracks[0].target
    with pytest.raises(ValueError):
        scale_scene(scene, 0)
    with pytest.raises(ValueError):
        scale_scene(scene, float("nan"))


def test_check_motion_legacy_semantics():
    assert check_motion_supplied()["status"] == "incomplete"
    revise = check_motion_supplied(horizontal_overflow_px=10)
    assert revise["status"] == "revise" and revise["fixes"]
    passed = check_motion_supplied(
        horizontal_overflow_px=0,
        action_ready_ms=0,
        reduced_motion_travel_px=0,
        simultaneous_focal_effects=1,
        result_readable_without_js=True,
    )
    assert passed["status"] == "supplied checks passed"
    assert "static fallback" in check_motion_supplied(result_readable_without_js=None)["unmeasured"]
    with pytest.raises(ValueError):
        check_motion_supplied(horizontal_overflow_px=-1)
    with pytest.raises(ValueError):
        check_motion_supplied(action_ready_ms=float("inf"))
