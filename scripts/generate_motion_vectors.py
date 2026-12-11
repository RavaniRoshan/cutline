#!/usr/bin/env python3
"""Generate the shared numeric test vectors for Python and TypeScript."""

from __future__ import annotations

import json
from pathlib import Path

from cutline.domain.models import Scene
from cutline.domain.motion import EASINGS, evaluate_scene, track_value

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "motion_vectors.json"


def main() -> None:
    vectors = []
    for ease in EASINGS:
        for step in range(11):
            p = step / 10
            vectors.append(
                {
                    "track": {
                        "target": "sample",
                        "property": "translate_y",
                        "from": 0,
                        "to": 100,
                        "start_ms": 200,
                        "duration_ms": 800,
                        "ease": ease,
                    },
                    "time_ms": round(200 + p * 800),
                }
                | {
                    "expected": track_value(
                        __import__("cutline.domain.models", fromlist=["Track"]).Track.model_validate(
                            {
                                "target": "sample",
                                "property": "translate_y",
                                "from": 0,
                                "to": 100,
                                "start_ms": 200,
                                "duration_ms": 800,
                                "ease": ease,
                            }
                        ),
                        round(200 + p * 800),
                    )
                }
            )
    scene = Scene.model_validate(
        {
            "schema_version": "1.0",
            "id": "vector-scene",
            "section_id": "hero",
            "purpose": "limit",
            "trigger": {"kind": "manual"},
            "duration_ms": 1200,
            "tracks": [
                {"target": "trace", "property": "path_progress", "from": 0, "to": 1, "start_ms": 100, "duration_ms": 600, "ease": "out_cubic"},
                {"target": "stop", "property": "emphasis", "from": 0, "to": 1, "start_ms": 700, "duration_ms": 200, "ease": "linear"},
                {"target": "panel", "property": "translate_y", "from": 40, "to": 0, "start_ms": 300, "duration_ms": 500, "ease": "in_out_cosine"},
            ],
            "reason": "Numeric parity fixture.",
            "description": "Three tracks with different curves and a zero-duration boundary.",
        }
    )
    scene_vectors = [
        {"time_ms": t, "targets": evaluate_scene(scene, t)}
        for t in (0, 100, 250, 400, 700, 900, 1200)
    ]
    payload = {
        "schema_version": "1.0",
        "generated_by": "scripts/generate_motion_vectors.py",
        "tolerance": 0.0001,
        "track_vectors": vectors,
        "scene": scene.model_dump(mode="python", by_alias=True),
        "scene_vectors": scene_vectors,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(vectors)} track vectors and {len(scene_vectors)} scene vectors to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
