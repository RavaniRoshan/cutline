from __future__ import annotations

import json
import shutil
from pathlib import Path

from cutline.adapters.cli import main


def run_json(capsys, args: list[str]) -> tuple[int, dict]:
    code = main(args)
    output = capsys.readouterr().out
    return code, json.loads(output)


def test_init_doctor_and_catalog(tmp_path: Path, capsys):
    code, _payload = run_json(capsys, ["--json", "--root", str(tmp_path), "init", "--root", str(tmp_path)])
    assert code == 0
    assert (tmp_path / ".cutline").exists()
    code, doctor = run_json(capsys, ["--json", "doctor"])
    assert code == 0
    assert doctor["cutline_version"]
    assert doctor["catalog_counts"]["original_studies"] == 12
    code, manifest = run_json(capsys, ["--json", "catalog", "validate"])
    assert code == 0
    assert manifest["public_collection_gate"]["status"] == "open"
    code, built = run_json(capsys, ["--json", "--root", str(tmp_path), "catalog", "build", "--output", str(tmp_path / "index.sqlite")])
    assert code == 0
    assert built["sections"] == 12
    assert (tmp_path / "index.sqlite").exists()


def test_search_and_demo(tmp_path: Path, capsys):
    code, result = run_json(capsys, ["--json", "search", "budget limiter", "--limit", "2"])
    assert code == 0
    assert result["results"][0]["id"] == "ref-s01-request-budget-v1"
    code, _demo = run_json(capsys, ["--json", "--root", str(tmp_path), "demo", "--fixture", "backstop", "--offline", "--out", str(tmp_path / "demo")])
    assert code == 0
    for name in ("studies.html", "preview.html", "DESIGN.md", "MOTION.md", "PAGE.md", "tokens.css", "timeline.json", "brief.json", "manifest.json"):
        assert (tmp_path / "demo" / name).exists(), name


def test_compose_select_export_cleanup(tmp_path: Path, capsys):
    brief = json.loads((Path("examples") / "backstop" / "brief.json").read_text())
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief))
    code, composed = run_json(capsys, ["--json", "--root", str(tmp_path), "compose", "--brief", str(brief_path), "--pair", "signal,plate"])
    assert code == 0
    revision = composed["revision"]
    candidate = composed["candidates"][0]["candidate_id"]
    code, selected = run_json(capsys, ["--json", "--root", str(tmp_path), "select", "--project", brief["project_id"], "--revision", str(revision), "--candidate", candidate])
    assert code == 0
    assert selected["selection"]["candidate_id"] == candidate
    code, drafted = run_json(capsys, ["--json", "--root", str(tmp_path), "draft", "--project", brief["project_id"], "--revision", str(selected["revision"])])
    assert code == 0
    assert "DESIGN.md" in drafted and "MOTION.md" in drafted
    code, exported = run_json(capsys, ["--json", "--root", str(tmp_path), "export", "--project", brief["project_id"], "--revision", str(selected["revision"]), "--profile", "share"])
    assert code == 0
    assert exported["files"]
    selection_file = tmp_path / "selection.json"
    selection_file.write_text((tmp_path / ".cutline" / "projects" / brief["project_id"] / "revisions" / str(selected["revision"]) / "selection.json").read_text())
    code, imported = run_json(capsys, ["--json", "--root", str(tmp_path), "import", "selection", "--file", str(selection_file)])
    assert code == 0
    assert imported["revision"] == selected["revision"] + 1
    stale = json.loads(selection_file.read_text())
    stale["plan_hash"] = "0" * 64
    selection_file.write_text(json.dumps(stale))
    code, conflict = run_json(capsys, ["--json", "--root", str(tmp_path), "import", "selection", "--file", str(selection_file)])
    assert code == 2
    assert conflict["code"] == "REVISION_CONFLICT"
    code, cleanup = run_json(capsys, ["--json", "--root", str(tmp_path), "cleanup", "--project", brief["project_id"], "--dry-run"])
    assert code == 0
    assert cleanup["dry_run"] is True


def test_invalid_inputs_exit_2(tmp_path: Path, capsys):
    code = main(["--json", "--root", str(tmp_path), "compose", "--brief", str(tmp_path / "missing.json")])
    assert code == 2
    capsys.readouterr()
    code = main(["--json", "--root", str(tmp_path), "select", "--project", "missing", "--revision", "1", "--candidate", "nope"])
    assert code == 2
    capsys.readouterr()


def test_catalog_add_and_remove_dry_run(tmp_path: Path, capsys, monkeypatch):
    catalog_copy = tmp_path / "catalog"
    shutil.copytree("catalog", catalog_copy, ignore=shutil.ignore_patterns("staging"))
    monkeypatch.setenv("CUTLINE_CATALOG_DIR", str(catalog_copy))
    source = json.loads((catalog_copy / "sections" / "ref-s01-request-budget-v1.json").read_text())
    source["id"] = "ref-contributed-example-v1"
    source["source"]["kind"] = "original"
    source["review"] = {"state": "reviewed", "checked_at": "2026-12-11", "reviewer_type": "curator"}
    record_path = tmp_path / "contributed.json"
    record_path.write_text(json.dumps(source))
    code, added = run_json(capsys, ["--json", "--root", str(tmp_path), "catalog", "add", "--file", str(record_path)])
    assert code == 0
    assert added["review_state"] == "pending"
    assert (catalog_copy / "staging" / "ref-contributed-example-v1.json").exists()
    code, plan = run_json(capsys, ["--json", "catalog", "remove", "--id", "ref-s01-request-budget-v1", "--dry-run"])
    assert code == 0
    assert plan["dry_run"] is True
    assert plan["id"] == "ref-s01-request-budget-v1"


def test_import_evidence_and_eval_prepare(tmp_path: Path, capsys):
    manifest = json.loads((Path("tests/fixtures/evidence") / "manifest-template.json").read_text()) if (Path("tests/fixtures/evidence") / "manifest-template.json").exists() else None
    if manifest is None:
        import base64

        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        (tmp_path / "frame.png").write_bytes(png)
        manifest = {
            "schema_version": "1.0",
            "project_id": "cli-evidence",
            "source_kind": "frame_sequence",
            "duration_ms": 1000,
            "frames": [{"path": "frame.png", "timestamp_ms": 0}],
            "rights": {"metadata": "original", "media": "original", "credit": "Test", "permitted_uses": ["inspect"]},
        }
        (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    code, imported = run_json(capsys, ["--json", "--root", str(tmp_path), "import", "evidence", "--manifest", str(tmp_path / "manifest.json"), "--project", "cli-evidence"])
    assert code == 0
    assert imported["frames"] == 1
    code, prepared = run_json(capsys, ["--json", "--root", str(tmp_path), "eval", "prepare", "--offline", "--out", str(tmp_path / "eval")])
    assert code == 0
    assert prepared["human_reviews"] == 0
    assert (tmp_path / "eval" / "viewer.html").exists()


def test_export_out_dir_never_silently_replaces_design(tmp_path: Path, capsys):
    brief = json.loads((Path("examples") / "backstop" / "brief.json").read_text())
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief))
    _, composed = run_json(capsys, ["--json", "--root", str(tmp_path), "compose", "--brief", str(brief_path)])
    _, selected = run_json(capsys, ["--json", "--root", str(tmp_path), "select", "--project", brief["project_id"], "--revision", str(composed["revision"]), "--candidate", composed["candidates"][0]["candidate_id"]])
    out_dir = tmp_path / "handoff"
    code, _first = run_json(capsys, ["--json", "--root", str(tmp_path), "export", "--project", brief["project_id"], "--revision", str(selected["revision"]), "--profile", "share", "--formats", "md", "--out-dir", str(out_dir)])
    assert code == 0
    design = out_dir / "DESIGN.md"
    assert design.exists()
    original = design.read_text()
    edited = original.replace("## Do's and Don'ts", "## Studio Notes\n\nKeep the handmade grid.\n\n## Do's and Don'ts")
    edited = edited.replace("  surface: '#101414'", "  surface: '#000000'", 1)
    design.write_text(edited)
    before = design.read_text()
    code, second = run_json(capsys, ["--json", "--root", str(tmp_path), "export", "--project", brief["project_id"], "--revision", str(selected["revision"]), "--profile", "share", "--formats", "md", "--out-dir", str(out_dir)])
    assert code == 0
    assert design.read_text() == before
    assert (out_dir / "DESIGN.candidate.md").exists()
    assert (out_dir / "DESIGN.diff").exists()
    assert second["conflicts"]
    code, _third = run_json(capsys, ["--json", "--root", str(tmp_path), "export", "--project", brief["project_id"], "--revision", str(selected["revision"]), "--profile", "share", "--formats", "md", "--out-dir", str(out_dir), "--merge-design"])
    assert code == 0
    merged = design.read_text()
    assert "## Studio Notes" in merged
    assert "Keep the handmade grid." in merged
    decisions = json.loads((out_dir / "DESIGN.merge.json").read_text())
    assert any(row["path"] == "colors.surface" and row["decision"] == "kept-existing" for row in decisions)


def test_target_baseline_and_doctor_providers_cli(tmp_path: Path, capsys, monkeypatch):
    # Doctor reports configured providers dynamically
    monkeypatch.setenv("CUTLINE_ONEPAGELOVE_ENABLED", "1")
    code, doc = run_json(capsys, ["--json", "doctor"])
    assert code == 0
    assert doc["providers"]["configured"] == ["onepagelove"]

    # Target add / list / remove
    code, added = run_json(
        capsys,
        [
            "--json",
            "--root",
            str(tmp_path),
            "target",
            "add",
            "--project",
            "cli-demo",
            "--id",
            "localapp",
            "--origin",
            "http://127.0.0.1:4321",
            "--routes",
            "/,/pricing",
        ],
    )
    assert code == 0
    assert added["origin"] == "http://127.0.0.1:4321"
    assert added["routes"] == ["/", "/pricing"]

    code, listed = run_json(capsys, ["--json", "--root", str(tmp_path), "target", "list", "--project", "cli-demo"])
    assert code == 0
    assert "localapp" in listed["targets"]

    code, removed = run_json(
        capsys,
        ["--json", "--root", str(tmp_path), "target", "remove", "--project", "cli-demo", "--id", "localapp"],
    )
    assert code == 0
    assert removed["removed"] is True

    # Review baseline list & clear
    code, bl_list = run_json(
        capsys,
        ["--json", "--root", str(tmp_path), "review", "baseline", "list", "--project", "cli-demo"],
    )
    assert code == 0
    assert bl_list["count"] == 0

    code, bl_clear = run_json(
        capsys,
        ["--json", "--root", str(tmp_path), "review", "baseline", "clear", "--project", "cli-demo"],
    )
    assert code == 0
    assert bl_clear["cleared"] == 0
