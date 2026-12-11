from __future__ import annotations

import json
from pathlib import Path

import pytest

from cutline.adapters.evidence import import_evidence
from cutline.application.projects import ProjectStore
from cutline.domain.models import CutlineError

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "evidence"


def manifest(**overrides):
    payload = {
        "schema_version": "1.0",
        "project_id": "evidence-example",
        "source_kind": "frame_sequence",
        "duration_ms": 2000,
        "frames": [
            {"path": "frame-a.png", "timestamp_ms": 0, "caption": "start"},
            {"path": "frame-b.png", "timestamp_ms": 720, "caption": "mid"},
            {"path": "frame-a.png", "timestamp_ms": 900, "caption": "duplicate"},
        ],
        "rights": {
            "metadata": "original",
            "media": "original",
            "credit": "Cutline examples",
            "permitted_uses": ["inspect", "cache", "display", "redistribute", "derive"],
        },
        "notes": "Authored frame sequence for tests.",
    }
    payload.update(overrides)
    return payload


def write(path: Path, payload: dict) -> Path:
    target = path / "manifest.json"
    target.write_text(json.dumps(payload))
    return target


def test_import_frame_sequence(tmp_path: Path):
    store = ProjectStore(tmp_path)
    path = write(FIXTURES, manifest())
    result = import_evidence(store, path, project_id="evidence-example")
    assert result["frames"] == 2
    assert result["private"] is True
    assert any("Duplicate" in warning for warning in result["warnings"])
    stored = store.project_dir("evidence-example") / result["path"]
    assert stored.exists()
    normalized = json.loads(stored.read_text())
    assert [frame["timestamp_ms"] for frame in normalized["frames"]] == [0, 720]
    assert all((stored.parent / frame["stored_name"]).exists() for frame in normalized["frames"])
    assert str(tmp_path) not in stored.read_text()


def test_project_mismatch_rejected(tmp_path: Path):
    store = ProjectStore(tmp_path)
    path = write(FIXTURES, manifest(project_id="other-project"))
    with pytest.raises(CutlineError):
        import_evidence(store, path, project_id="evidence-example")


def test_traversal_frame_rejected(tmp_path: Path):
    store = ProjectStore(tmp_path)
    path = write(FIXTURES, manifest(frames=[{"path": "../frame-a.png", "timestamp_ms": 0}]))
    with pytest.raises(CutlineError):
        import_evidence(store, path, project_id="evidence-example")


def test_non_image_rejected(tmp_path: Path):
    store = ProjectStore(tmp_path)
    path = write(FIXTURES, manifest(frames=[{"path": "not-an-image.txt", "timestamp_ms": 0}]))
    with pytest.raises(CutlineError):
        import_evidence(store, path, project_id="evidence-example")


def test_oversized_image_rejected(tmp_path: Path):
    store = ProjectStore(tmp_path)
    path = write(FIXTURES, manifest(frames=[{"path": "huge.png", "timestamp_ms": 0}]))
    with pytest.raises(CutlineError) as error:
        import_evidence(store, path, project_id="evidence-example")
    assert "megapixels" in str(error.value)


def test_duplicate_timestamps_rejected(tmp_path: Path):
    store = ProjectStore(tmp_path)
    path = write(
        FIXTURES,
        manifest(frames=[{"path": "frame-a.png", "timestamp_ms": 10}, {"path": "frame-b.png", "timestamp_ms": 10}]),
    )
    with pytest.raises(CutlineError):
        import_evidence(store, path, project_id="evidence-example")


def test_short_manifest_is_private_and_not_shareable(tmp_path: Path):
    store = ProjectStore(tmp_path)
    path = write(
        FIXTURES,
        manifest(
            rights={
                "metadata": "unknown",
                "media": "unknown",
                "credit": "Unknown",
                "permitted_uses": ["inspect"],
            }
        ),
    )
    result = import_evidence(store, path, project_id="evidence-example")
    assert result["share_allowed"] is False
    assert result["private"] is True
