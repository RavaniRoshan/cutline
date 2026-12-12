"""Command-line adapter. Every essential operation works without a chat client."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import Any

from cutline import __version__
from cutline.adapters.catalog import (
    CatalogIndex,
    catalog_manifest,
    load_catalog,
    removal_plan,
    request_removal,
)
from cutline.adapters.providers import ProviderRegistry
from cutline.application.projects import ProjectStore
from cutline.application.service import CutlineService
from cutline.data import (
    backstop_brief,
    catalog_dir,
    catalog_version,
    get_direction,
    get_study,
    package_assets_dir,
)
from cutline.domain.compiler import compose_full_page, compose_study_pair, shadcn_tokens_css
from cutline.domain.models import Brief, CutlineError
from cutline.paths import default_data_dir

EXIT_OK = 0
EXIT_INVALID = 2
EXIT_UNAVAILABLE = 3
EXIT_REVIEW = 4
EXIT_INTERNAL = 5


def _store(args: argparse.Namespace) -> ProjectStore:
    root = getattr(args, "root", None)
    return ProjectStore(Path(root) if root else None)


def _service(args: argparse.Namespace) -> CutlineService:
    catalog = load_catalog()
    index_path = default_data_dir() / "catalog" / "catalog.sqlite"
    index = CatalogIndex(catalog, index_path)
    return CutlineService(_store(args), catalog, index, ProviderRegistry.from_env())


def _authorized(path: str | Path, root: str | Path | None = None) -> Path:
    base = (Path(root) if root else Path.cwd()).expanduser().resolve()
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = Path.cwd() / target
    resolved = target.resolve()
    if resolved != base and base not in resolved.parents:
        raise CutlineError(
            "INVALID_INPUT",
            f"Path is outside the authorized root: {resolved}",
            recovery=f"Pass a path under {base} or set --root explicitly.",
        )
    return resolved


def _emit(args: argparse.Namespace, payload: Any, text: str | None = None) -> None:
    if getattr(args, "json", False):
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    else:
        print(text if text is not None else json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def _error(args: argparse.Namespace, error: Exception) -> int:
    if isinstance(error, CutlineError):
        payload = error.to_dict()
        code = EXIT_INVALID
        if error.code == "MISSING_BROWSER":
            code = EXIT_UNAVAILABLE
        elif error.code in {"TIMEOUT", "TARGET_DENIED", "BUDGET_EXCEEDED"}:
            code = EXIT_REVIEW
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"error [{error.code}]: {error.message}", file=sys.stderr)
            if error.recovery:
                print(f"recovery: {error.recovery}", file=sys.stderr)
        return code
    if isinstance(error, (ValueError, FileNotFoundError)):
        if getattr(args, "json", False):
            print(json.dumps({"code": "INVALID_INPUT", "message": str(error), "retryable": False}, indent=2))
        else:
            print(f"error: {error}", file=sys.stderr)
        return EXIT_INVALID
    if getattr(args, "debug", False):
        raise error
    print(f"error: {error}", file=sys.stderr)
    return EXIT_INTERNAL


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    store = ProjectStore(root)
    payload = {
        "root": str(root),
        "state_directory": str(store.base.relative_to(root)) if store.base.is_relative_to(root) else str(store.base),
        "project_id_hint": "Pass a brief with a stable project_id, for example backstop-example.",
    }
    _emit(args, payload, f"Initialized Cutline state at {payload['state_directory']} (private, git-ignorable).")
    return EXIT_OK


def cmd_search(args: argparse.Namespace) -> int:
    service = _service(args)
    outcome = service.search_references(
        args.query,
        section=args.section,
        purpose=args.purpose,
        limit=args.limit,
        providers=["local"] if args.offline else None,
        debug=args.debug_ranking,
    )
    payload = outcome.as_dict(debug=args.debug_ranking)
    if args.strict and payload["warnings"]:
        _emit(args, payload)
        return EXIT_REVIEW
    lines = []
    for result in payload["results"]:
        lines.append(f"{result['id']}  [{result['job']}]  {result['title']}")
        lines.append(f"  fit: {result['fit']}")
        lines.append(f"  limit: {result['limitation']}")
    if payload["warnings"]:
        lines.append("warnings: " + "; ".join(payload["warnings"]))
    _emit(args, payload, "\n".join(lines) or "No matches. Use an original local recipe.")
    return EXIT_OK


def cmd_compose(args: argparse.Namespace) -> int:
    service = _service(args)
    brief_path = _authorized(args.brief, args.root)
    brief = Brief.model_validate_json(brief_path.read_text(encoding="utf-8"))
    directions = [item.strip() for item in args.pair.split(",") if item.strip()] if args.pair else None
    result = service.compose_studies(
        brief,
        mode=args.mode,
        direction_ids=directions,
        expected_revision=args.expected_revision,
        idempotency_key=args.idempotency_key,
    )
    text = (
        f"revision {result['revision']}\n"
        + "\n".join(f"  {row['candidate_id']}  {row['direction_name']}  {row['plan_hash'][:12]}" for row in result.get("candidates", []))
        + f"\nhandle {result.get('artifact_handle')}"
    )
    _emit(args, result, text)
    return EXIT_OK


def cmd_select(args: argparse.Namespace) -> int:
    service = _service(args)
    mix = {}
    if args.timing:
        mix["timing_profile"] = args.timing
    if args.motion:
        mix["motion_mode"] = args.motion
    result = service.select_direction(args.project, args.revision, args.candidate, mix or None, args.reason)
    _emit(args, result, f"selected {args.candidate} at revision {result['revision']} (plan {result['plan_hash'][:12]})")
    return EXIT_OK


def cmd_export(args: argparse.Namespace) -> int:
    service = _service(args)
    formats = [item.strip() for item in args.formats.split(",") if item.strip()]
    if args.merge_design and not args.out_dir:
        raise CutlineError("INVALID_INPUT", "--merge-design requires --out-dir.")
    if args.out_dir and "zip" in formats:
        formats = [item for item in formats if item != "zip"] or ["html", "md", "json", "css"]
    result = service.export_bundle(args.project, args.revision, args.profile, formats)
    conflicts: list[str] = []
    if args.out_dir:
        from cutline.domain.design_merge import design_diff, merge_design

        out = _authorized(args.out_dir, args.root)
        out.mkdir(parents=True, exist_ok=True)
        for handle in result["files"]:
            source = service.store.project_dir(args.project) / handle
            if not source.exists():
                continue
            name = source.name
            content = source.read_bytes()
            destination = out / name
            if destination.exists() and destination.read_bytes() != content:
                if name == "DESIGN.md":
                    candidate = out / "DESIGN.candidate.md"
                    candidate.write_bytes(content)
                    (out / "DESIGN.diff").write_text(design_diff(content.decode("utf-8"), destination.read_text(encoding="utf-8")), encoding="utf-8")
                    if args.merge_design:
                        merged, decisions = merge_design(content.decode("utf-8"), destination.read_text(encoding="utf-8"))
                        destination.write_text(merged, encoding="utf-8")
                        (out / "DESIGN.merge.json").write_text(json.dumps(decisions, indent=2) + "\n", encoding="utf-8")
                        conflicts.append("DESIGN.md merged explicitly; token conflicts are recorded in DESIGN.merge.json.")
                    else:
                        conflicts.append("DESIGN.md already exists. Wrote DESIGN.candidate.md and DESIGN.diff; re-run with --merge-design to merge.")
                else:
                    candidate = out / f"{destination.stem}.candidate{destination.suffix}"
                    candidate.write_bytes(content)
                    conflicts.append(f"{name} already exists with different content; wrote {candidate.name}.")
            else:
                destination.write_bytes(content)
        result["out_dir"] = str(out)
        result["conflicts"] = conflicts
    _emit(args, result, "\n".join([*result["files"], *conflicts]))
    if args.strict and conflicts:
        return EXIT_REVIEW
    return EXIT_OK


def cmd_catalog_validate(args: argparse.Namespace) -> int:
    data = load_catalog()
    manifest = catalog_manifest(data)
    from cutline.adapters.catalog import validate_catalog

    warnings = validate_catalog(data)
    payload = {**manifest, "warnings": warnings}
    text = (
        f"catalogue {data.version}: {manifest['counts']}\n"
        f"public collection gate: {manifest['public_collection_gate']['status']}\n"
        + ("\n".join(f"  open: {item}" for item in manifest["public_collection_gate"]["open"]))
        + ("\n" + "\n".join(f"warning: {item}" for item in warnings) if warnings else "")
    )
    _emit(args, payload, text)
    if args.strict and warnings:
        return EXIT_REVIEW
    return EXIT_OK


def cmd_catalog_build(args: argparse.Namespace) -> int:
    data = load_catalog()
    destination = Path(args.output).expanduser().resolve() if args.output else default_data_dir() / "catalog" / "catalog.sqlite"
    if args.output:
        base = (Path(args.root) if args.root else Path.cwd()).resolve()
        if base not in destination.parents and destination != base:
            raise CutlineError("INVALID_INPUT", "Output must be under the authorized root.")
    info = CatalogIndex.build(data, destination)
    manifest_path = destination.parent / "catalog-manifest.json"
    manifest_path.write_text(json.dumps(catalog_manifest(data), indent=2) + "\n", encoding="utf-8")
    payload = {**info, "manifest": str(manifest_path)}
    _emit(args, payload, f"built {info['sections']} sections at {info['path']} (FTS5: {info['fts5']})")
    return EXIT_OK


def cmd_catalog_add(args: argparse.Namespace) -> int:
    from cutline.domain.models import ReferenceRecord, ReviewState

    path = _authorized(args.file, args.root)
    payload = json.loads(path.read_text(encoding="utf-8"))
    record = ReferenceRecord.model_validate(payload)
    existing = load_catalog()
    conflicts = []
    if record.id in existing.sections:
        conflicts.append(f"ID {record.id} already exists in the reviewed catalogue")
    staging = catalog_dir() / "staging"
    try:
        staging.mkdir(parents=True, exist_ok=True)
        writable = True
    except OSError:
        staging = default_data_dir() / "catalog" / "staging"
        staging.mkdir(parents=True, exist_ok=True)
        writable = False
    if (staging / f"{record.id}.json").exists():
        conflicts.append(f"ID {record.id} already exists in staging")
    pending = record.model_copy(update={"review": record.review.model_copy(update={"state": ReviewState.pending, "checked_at": None})})
    target = staging / f"{record.id}.json"
    target.write_text(pending.model_dump_json(indent=2) + "\n", encoding="utf-8")
    result = {
        "staged": str(target),
        "id": record.id,
        "conflicts": conflicts,
        "review_state": "pending",
        "source_writable": writable,
        "next": "A curator reviews the record before it moves into catalog/sections.",
    }
    _emit(args, result, f"staged {record.id} as pending review" + (f" with conflicts: {conflicts}" if conflicts else ""))
    return EXIT_OK


def cmd_catalog_remove(args: argparse.Namespace) -> int:
    data = load_catalog()
    plan = removal_plan(data, args.id)
    if args.dry_run or not args.yes:
        plan["dry_run"] = True
        plan["apply"] = "Re-run with --yes to write the local tombstone."
        _emit(args, plan)
        return EXIT_OK
    result = request_removal(args.id, apply=True)
    plan["removal"] = result
    _emit(args, plan, f"tombstoned {args.id}. Existing exports are unchanged; rebuild the index before searching.")
    return EXIT_OK


def cmd_doctor(args: argparse.Namespace) -> int:
    data = load_catalog()
    counts = data.counts().as_dict()
    runtime = package_assets_dir() / "cutline-runtime.js"
    studio_built = runtime.exists()
    browser = None
    browser_error = None
    try:
        import playwright  # noqa: F401

        from cutline.adapters.browser import find_chromium

        found = find_chromium()
        browser = str(found) if found else None
        if browser is None:
            browser_error = "Chromium is not installed; run: uv run playwright install chromium"
    except ImportError:
        browser_error = "Playwright is not installed (optional extra: cutline[browser])"
    except Exception as error:
        browser_error = str(error)
    payload = {
        "cutline_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "mcp_sdk": _mcp_version(),
        "data_directory": str(default_data_dir()),
        "catalog_directory": str(catalog_dir()),
        "catalog_version": catalog_version(),
        "catalog_counts": counts,
        "public_collection_gate": data.public_collection_gate(),
        "studio_build": {"built": studio_built, "path": str(runtime) if studio_built else None},
        "browser": {"available": browser is not None, "executable": browser, "reason": browser_error},
        "providers": {"remote_research_default": False, "configured": []},
        "troubleshooting": [
            "If the studio is missing, run: pnpm --dir studio build (source checkout only).",
            "If the browser is missing, run: uv run playwright install chromium.",
            "No API key is required for local use. Remote providers are optional and disabled by default.",
        ],
    }
    text = (
        f"Cutline {__version__} · Python {payload['python']} · MCP SDK {payload['mcp_sdk']}\n"
        f"data: {payload['data_directory']}\n"
        f"catalogue: {payload['catalog_version']} · {counts}\n"
        f"studio build: {'yes' if studio_built else 'no'}\n"
        f"browser: {browser or 'missing (' + str(browser_error) + ')'}\n"
        f"public collection gate: {payload['public_collection_gate']['status']} ({', '.join(payload['public_collection_gate']['open']) or 'met'})"
    )
    _emit(args, payload, text)
    return EXIT_OK


def _mcp_version() -> str:
    try:
        import importlib.metadata

        return importlib.metadata.version("mcp")
    except Exception:
        return "unknown"


def cmd_demo(args: argparse.Namespace) -> int:
    fixture = args.fixture
    if fixture == "backstop":
        brief = backstop_brief()
        study = get_study("s01-request-budget")
    else:
        study = get_study(fixture)
        brief = __import__("cutline.data", fromlist=["study_brief"]).study_brief(study)
    out_dir = _authorized(args.out, args.root) if args.out else (Path.cwd() / "artifacts" / f"demo-{fixture}")
    out_dir.mkdir(parents=True, exist_ok=True)
    pair = compose_study_pair(brief, study, catalog_version=catalog_version(), revision=brief.revision)
    first = study.candidates[0]
    full = compose_full_page(
        brief,
        study,
        first,
        get_direction(first.direction_id),
        catalog_version=catalog_version(),
        revision=brief.revision,
    )
    files = {
        "studies.html": pair.page.html,
        "preview.html": full.preview_html,
        "DESIGN.md": full.design_md,
        "MOTION.md": full.motion_md,
        "PAGE.md": full.page_md,
        "tokens.css": full.tokens_css,
        "tokens-shadcn.css": shadcn_tokens_css(get_direction(first.direction_id), brief),
        "timeline.json": json.dumps(full.timeline, indent=2) + "\n",
        "brief.json": brief.model_dump_json(indent=2) + "\n",
    }
    manifest = {
        "schema_version": "1.0",
        "project_id": brief.project_id,
        "revision": brief.revision,
        "catalog_version": catalog_version(),
        "files": [],
        "note": "Demo artifacts generated locally. No external site was captured.",
    }
    import hashlib

    for name, text in files.items():
        (out_dir / name).write_text(text, encoding="utf-8")
        manifest["files"].append(
            {"path": name, "sha256": hashlib.sha256(text.encode()).hexdigest(), "bytes": len(text.encode())}
        )
    from cutline.html.catalog_page import build_catalog_pages

    catalog_files = build_catalog_pages(load_catalog(), out_dir / "catalog")
    for name in catalog_files:
        path = out_dir / "catalog" / name
        content = path.read_bytes()
        manifest["files"].append(
            {"path": f"catalog/{name}", "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
        )
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    payload = {"out": str(out_dir), "files": sorted(files), "catalog": "catalog/index.html", "manifest": str(out_dir / "manifest.json")}
    _emit(args, payload, f"wrote {len(files)} files to {out_dir}\nopen: {out_dir / 'studies.html'}")
    return EXIT_OK


def cmd_cleanup(args: argparse.Namespace) -> int:
    store = _store(args)
    rows = store.cleanup(args.project, min_age_days=args.age, dry_run=not args.yes)
    _emit(args, {"dry_run": not args.yes, "rows": rows, "total_bytes": sum(row["bytes"] for row in rows)})
    return EXIT_OK


def cmd_draft(args: argparse.Namespace) -> int:
    service = _service(args)
    result = service.draft_brief(
        product=args.product,
        audience=args.audience,
        action=args.action,
        before=args.before_state,
        after=args.after_state,
        direction=args.direction,
        purpose=args.purpose,
        project_id=args.project,
        revision=args.revision,
        include=args.include.split(",") if args.include else None,
    )
    _emit(args, result)
    return EXIT_OK


def cmd_serve(args: argparse.Namespace) -> int:
    from cutline.adapters.mcp_server import run_stdio

    run_stdio(root=args.root)
    return EXIT_OK


def cmd_import_selection(args: argparse.Namespace) -> int:
    service = _service(args)
    path = _authorized(args.file, args.root)
    payload = json.loads(path.read_text(encoding="utf-8"))
    project_id = payload.get("project_id")
    if not project_id:
        raise CutlineError("INVALID_INPUT", "The selection has no project_id.")
    try:
        revision = int(payload.get("revision", 0))
    except (TypeError, ValueError) as error:
        raise CutlineError("INVALID_INPUT", "The selection revision is not an integer.") from error
    options = service.store.read_json(project_id, revision, "selection-options.json")
    candidate = next((row for row in options["candidates"] if row["candidate_id"] == payload.get("candidate_id")), None)
    if not candidate:
        raise CutlineError("NO_MATCH", "The selected candidate is not in that revision.", recovery="Reload the latest candidates.")
    if candidate["plan_hash"] != payload.get("plan_hash"):
        raise CutlineError(
            "REVISION_CONFLICT",
            "The imported selection was made against a different plan.",
            current_revision=service.store.latest_revision(project_id),
            recovery="Reload the latest candidates and select again.",
        )
    result = service.select_direction(
        project_id,
        service.store.latest_revision(project_id),
        candidate["candidate_id"],
        {
            "timing_profile": payload.get("timing_profile", "authored"),
            "motion_mode": payload.get("motion_mode", "auto"),
        },
        payload.get("reason"),
    )
    result["imported_edits"] = payload.get("edits", {})
    result["note"] = (
        "Copy edits were validated as data. To make them authoritative, apply them to the brief and compose a new revision."
        if payload.get("edits")
        else "Selection imported and recompiled."
    )
    _emit(args, result, f"imported selection into revision {result['revision']}")
    return EXIT_OK


def cmd_eval_prepare(args: argparse.Namespace) -> int:
    from cutline.eval_harness import prepare_eval

    result = prepare_eval(_service(args), offline=args.offline, out=Path(args.out) if args.out else Path.cwd() / "artifacts" / "eval")
    _emit(args, result, f"evaluation viewer: {result['viewer']}\nempty scoring sheet: {result['scoring_sheet']}")
    return EXIT_OK


def cmd_import_evidence(args: argparse.Namespace) -> int:
    from cutline.adapters.evidence import import_evidence

    store = _store(args)
    path = _authorized(args.manifest, args.root)
    result = import_evidence(store, path, project_id=args.project)
    _emit(args, result, f"imported evidence {result['evidence_id']} ({result['frames']} frames)")
    return EXIT_OK


def cmd_review(args: argparse.Namespace) -> int:
    from cutline.adapters.review import review_project

    service = _service(args)
    result = review_project(service, project_id=args.project, revision=args.revision, target_id=args.target, mode=args.mode)
    _emit(args, result, f"review {result.get('status')}: {result.get('counts')}")
    if result.get("status") == "blocked" or result.get("counts", {}).get("blocker", 0):
        return EXIT_REVIEW
    return EXIT_OK


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cutline",
        description="Local-first art direction and motion design for coding agents.",
    )
    parser.add_argument("--version", action="version", version=f"cutline {__version__}")
    parser.add_argument("--json", action="store_true", help="emit parseable JSON on stdout")
    parser.add_argument("--debug", action="store_true", help="re-raise internal errors with a traceback")
    parser.add_argument("--root", help="authorized project root for state and relative files")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="initialize project state")
    init.add_argument("--root", default=".")
    init.set_defaults(func=cmd_init)

    search = sub.add_parser("search", help="search the local reference collection")
    search.add_argument("query")
    search.add_argument("--section")
    search.add_argument("--purpose")
    search.add_argument("--limit", type=int, default=4)
    search.add_argument("--offline", action="store_true", default=True)
    search.add_argument("--strict", action="store_true")
    search.add_argument("--debug-ranking", action="store_true")
    search.set_defaults(func=cmd_search)

    compose = sub.add_parser("compose", help="compose two studies for a brief")
    compose.add_argument("--brief", required=True)
    compose.add_argument("--pair", help="two direction IDs, for example signal,plate")
    compose.add_argument("--mode", choices=["guided", "autonomous"], default="guided")
    compose.add_argument("--expected-revision", type=int)
    compose.add_argument("--idempotency-key")
    compose.set_defaults(func=cmd_compose)

    select = sub.add_parser("select", help="select a candidate and record the decision")
    select.add_argument("--project", required=True)
    select.add_argument("--revision", type=int, required=True)
    select.add_argument("--candidate", required=True)
    select.add_argument("--timing", choices=["authored", "brisk", "considered"])
    select.add_argument("--motion", choices=["auto", "static", "reduced"])
    select.add_argument("--reason")
    select.set_defaults(func=cmd_select)

    export = sub.add_parser("export", help="export a controlled bundle")
    export.add_argument("--project", required=True)
    export.add_argument("--revision", type=int, required=True)
    export.add_argument("--profile", choices=["share", "private"], default="share")
    export.add_argument("--formats", default="html,md,json,css,zip")
    export.add_argument("--out-dir", help="copy exported files into this authorized directory")
    export.add_argument("--merge-design", action="store_true", help="explicitly merge an existing DESIGN.md")
    export.add_argument("--strict", action="store_true", help="exit 4 when a file conflict was left unresolved")
    export.set_defaults(func=cmd_export)

    catalog = sub.add_parser("catalog", help="catalogue maintenance")
    catalog_sub = catalog.add_subparsers(dest="catalog_command", required=True)
    cat_validate = catalog_sub.add_parser("validate", help="validate source records and report counts")
    cat_validate.add_argument("--strict", action="store_true")
    cat_validate.set_defaults(func=cmd_catalog_validate)
    cat_build = catalog_sub.add_parser("build", help="build the disposable search index")
    cat_build.add_argument("--output")
    cat_build.set_defaults(func=cmd_catalog_build)
    cat_add = catalog_sub.add_parser("add", help="stage a contributed record for review")
    cat_add.add_argument("--file", required=True)
    cat_add.set_defaults(func=cmd_catalog_add)
    cat_remove = catalog_sub.add_parser("remove", help="plan or apply a local removal tombstone")
    cat_remove.add_argument("--id", required=True)
    cat_remove.add_argument("--dry-run", action="store_true")
    cat_remove.add_argument("--yes", action="store_true")
    cat_remove.set_defaults(func=cmd_catalog_remove)

    demo = sub.add_parser("demo", help="generate the portable comparison and Markdown")
    demo.add_argument("--fixture", default="backstop")
    demo.add_argument("--offline", action="store_true", default=True)
    demo.add_argument("--out")
    demo.set_defaults(func=cmd_demo)

    doctor = sub.add_parser("doctor", help="describe the local installation")
    doctor.set_defaults(func=cmd_doctor)

    draft = sub.add_parser("draft", help="build DESIGN.md and MOTION.md for a selected plan or legacy arguments")
    draft.add_argument("--project")
    draft.add_argument("--revision", type=int)
    draft.add_argument("--include")
    draft.add_argument("--product")
    draft.add_argument("--audience")
    draft.add_argument("--action")
    draft.add_argument("--before", dest="before_state")
    draft.add_argument("--after", dest="after_state")
    draft.add_argument("--direction")
    draft.add_argument("--purpose")
    draft.set_defaults(func=cmd_draft)

    serve = sub.add_parser("serve", help="run the MCP server")
    serve.add_argument("--stdio", action="store_true", default=True)
    serve.set_defaults(func=cmd_serve)

    cleanup = sub.add_parser("cleanup", help="list or remove old exports, evidence and jobs")
    cleanup.add_argument("--project")
    cleanup.add_argument("--age", type=int, default=7)
    cleanup.add_argument("--dry-run", action="store_true", default=True)
    cleanup.add_argument("--yes", action="store_true")
    cleanup.set_defaults(func=cmd_cleanup)

    import_cmd = sub.add_parser("import", help="import evidence or a portable selection")
    import_sub = import_cmd.add_subparsers(dest="import_command", required=True)
    imp_sel = import_sub.add_parser("selection")
    imp_sel.add_argument("--file", required=True)
    imp_sel.set_defaults(func=cmd_import_selection)
    imp_ev = import_sub.add_parser("evidence")
    imp_ev.add_argument("--manifest", required=True)
    imp_ev.add_argument("--project", required=True)
    imp_ev.set_defaults(func=cmd_import_evidence)

    review = sub.add_parser("review", help="run a bounded local browser review")
    review.add_argument("--project", required=True)
    review.add_argument("--revision", type=int)
    review.add_argument("--target", default="demo")
    review.add_argument("--mode", choices=["start", "status", "cancel"], default="start")
    review.set_defaults(func=cmd_review)

    eval_cmd = sub.add_parser("eval", help="evaluation harness")
    eval_sub = eval_cmd.add_subparsers(dest="eval_command", required=True)
    eval_prepare = eval_sub.add_parser("prepare")
    eval_prepare.add_argument("--offline", action="store_true")
    eval_prepare.add_argument("--out")
    eval_prepare.set_defaults(func=cmd_eval_prepare)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (CutlineError, ValueError, FileNotFoundError) as error:
        return _error(args, error)
    except Exception as error:
        return _error(args, error)


if __name__ == "__main__":
    raise SystemExit(main())
