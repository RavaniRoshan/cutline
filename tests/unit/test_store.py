from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from cutline.application.projects import ProjectStore, short_project_id
from cutline.data import backstop_brief
from cutline.domain.models import CutlineError
from cutline.paths import safe_join


@pytest.fixture()
def store(tmp_path: Path) -> ProjectStore:
    return ProjectStore(tmp_path)


def test_revisions_are_immutable_and_numbered(store: ProjectStore):
    brief = backstop_brief()
    assert store.save_revision(brief.project_id, brief, {"a.txt": "one"}) == 1
    assert store.save_revision(brief.project_id, brief, {"a.txt": "two"}) == 2
    assert store.read(brief.project_id, 1, "a.txt") == b"one"
    assert store.read(brief.project_id, 2, "a.txt") == b"two"
    assert store.read(brief.project_id, None, "a.txt") == b"two"
    assert store.latest_revision(brief.project_id) == 2


def test_expected_revision_conflict_reports_current(store: ProjectStore):
    brief = backstop_brief()
    store.save_revision(brief.project_id, brief, {"a.txt": "one"})
    with pytest.raises(CutlineError) as error:
        store.save_revision(brief.project_id, brief, {"a.txt": "two"}, expected_revision=0)
    assert error.value.code == "REVISION_CONFLICT"
    assert error.value.current_revision == 1


def test_missing_artifact_is_expired(store: ProjectStore):
    brief = backstop_brief()
    store.save_revision(brief.project_id, brief, {"a.txt": "one"})
    with pytest.raises(CutlineError) as error:
        store.read(brief.project_id, 1, "missing.txt")
    assert error.value.code == "ARTIFACT_EXPIRED"


@pytest.mark.parametrize("name", ["../escape", "a/b", "..", ".hidden", "a\\b"])
def test_artifact_names_cannot_escape(store: ProjectStore, name: str):
    brief = backstop_brief()
    with pytest.raises(ValueError):
        store.save_revision(brief.project_id, brief, {name: "x"})


def test_brief_json_is_reserved(store: ProjectStore):
    brief = backstop_brief()
    with pytest.raises(ValueError):
        store.save_revision(brief.project_id, brief, {"brief.json": "{}"})


def test_safe_join_rejects_traversal_absolute_and_null(tmp_path: Path):
    for part in ("../x", "/etc/passwd", "a\x00b", "a/../../b"):
        with pytest.raises(ValueError):
            safe_join(tmp_path, part)


def test_safe_join_rejects_symlink_destination(tmp_path: Path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        safe_join(root, "link", "file.txt")


def test_cleanup_dry_run_then_apply(store: ProjectStore, tmp_path: Path):
    brief = backstop_brief()
    store.save_revision(brief.project_id, brief, {"a.txt": "one"})
    export = store.project_dir(brief.project_id) / "exports" / "1" / "old.txt"
    export.parent.mkdir(parents=True)
    export.write_text("old")
    old = time.time() - 30 * 86400
    os.utime(export, (old, old))
    plan = store.cleanup(brief.project_id, dry_run=True)
    assert any(row["path"].endswith("old.txt") for row in plan)
    assert export.exists()
    store.cleanup(brief.project_id, dry_run=False)
    assert not export.exists()
    assert store.artifact_names(brief.project_id, 1) == ["a.txt", "brief.json"]


def test_concurrent_writers_serialize(store: ProjectStore):
    brief = backstop_brief()

    def write(index: int) -> int:
        return store.save_revision(brief.project_id, brief, {f"file-{index}.txt": str(index)})

    with ThreadPoolExecutor(max_workers=4) as pool:
        revisions = list(pool.map(write, range(4)))
    assert sorted(revisions) == [1, 2, 3, 4]
    assert store.latest_revision(brief.project_id) == 4


def test_idempotency_keys(store: ProjectStore):
    brief = backstop_brief()
    assert store.idempotent_revision(brief.project_id, "key-1", "hash-a") is None
    store.save_revision(brief.project_id, brief, {"a.txt": "one"})
    store.remember_idempotency(brief.project_id, "key-1", "hash-a", 1)
    assert store.idempotent_revision(brief.project_id, "key-1", "hash-a") == 1
    with pytest.raises(CutlineError):
        store.idempotent_revision(brief.project_id, "key-1", "hash-b")


def test_project_ids_are_validated(store: ProjectStore):
    with pytest.raises(CutlineError):
        store.create("../escape")
    with pytest.raises(CutlineError):
        store.create("Upper Case")


def test_nonexistent_root_rejected(tmp_path: Path):
    with pytest.raises(CutlineError):
        ProjectStore(tmp_path / "missing")


def test_short_project_id_is_stable_and_nonpersonal():
    a = short_project_id("A private product idea")
    b = short_project_id("A private product idea")
    assert a == b
    assert a.startswith("draft-a-private-product")
    assert "shiva" not in a
