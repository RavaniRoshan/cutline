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
        "providers": {"remote_research_default": False, "configured": ProviderRegistry.from_env().names()},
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

    if not args.project:
        raise CutlineError("INVALID_INPUT", "--project is required for cutline review.")
    service = _service(args)
    routes = [item.strip() for item in args.routes.split(",") if item.strip()] if args.routes else None
    viewports = [int(item.strip()) for item in args.viewports.split(",") if item.strip()] if args.viewports else None
    result = review_project(
        service,
        project_id=args.project,
        revision=args.revision,
        target_id=args.target,
        routes=routes,
        viewports=viewports,
        mode=args.mode,
        job_id=args.job_id,
    )
    _emit(args, result, f"review {result.get('status') or result.get('mode')}: {result.get('counts') or result.get('approved_count', '')}")
    if result.get("status") == "blocked" or result.get("counts", {}).get("blocker", 0):
        return EXIT_REVIEW
    return EXIT_OK


def cmd_review_baseline_approve(args: argparse.Namespace) -> int:
    from cutline.adapters.review import approve_review_baseline

    store = _store(args)
    result = approve_review_baseline(store, args.project, args.job_id)
    _emit(args, result, f"approved {result['approved_count']} baseline(s) from {args.job_id}")
    return EXIT_OK


def cmd_review_baseline_list(args: argparse.Namespace) -> int:
    store = _store(args)
    baselines = store.list_baselines(args.project)
    payload = {"project_id": args.project, "baselines": baselines, "count": len(baselines)}
    lines = [f"{b['route']} @ {b['width']}px ({b['platform']} · {b['sha256'][:10]})" for b in baselines]
    _emit(args, payload, "\n".join(lines) or "No approved baselines.")
    return EXIT_OK


def cmd_review_baseline_clear(args: argparse.Namespace) -> int:
    store = _store(args)
    cleared = store.clear_baselines(args.project)
    payload = {"project_id": args.project, "cleared": cleared}
    _emit(args, payload, f"cleared {cleared} baseline(s) for {args.project}")
    return EXIT_OK


def cmd_target_add(args: argparse.Namespace) -> int:
    store = _store(args)
    routes = [item.strip() for item in args.routes.split(",") if item.strip()] if args.routes else ["/"]
    configured = store.configure_target(args.project, args.id, args.origin, routes)
    payload = {"project_id": args.project, "target_id": args.id, **configured}
    _emit(args, payload, f"configured target {args.id} -> {configured['origin']} ({', '.join(configured['routes'])})")
    return EXIT_OK


def cmd_target_list(args: argparse.Namespace) -> int:
    store = _store(args)
    if not store.exists(args.project):
        raise CutlineError("NO_MATCH", f"Unknown project {args.project}.")
    targets = store.targets(args.project)
    payload = {"project_id": args.project, "targets": targets}
    lines = [f"{tid}  {info['origin']}  {', '.join(info.get('routes', ['/']))}" for tid, info in sorted(targets.items())]
    _emit(args, payload, "\n".join(lines) or "No targets configured.")
    return EXIT_OK


def cmd_target_remove(args: argparse.Namespace) -> int:
    store = _store(args)
    removed = store.remove_target(args.project, args.id)
    if not removed:
        raise CutlineError("NO_MATCH", f"Target {args.id} is not configured for project {args.project}.")
    payload = {"project_id": args.project, "target_id": args.id, "removed": True}
    _emit(args, payload, f"removed target {args.id} from {args.project}")
    return EXIT_OK


def cmd_motion_inspect(args: argparse.Namespace) -> int:
    from cutline.adapters.motion_lab import inspect_motion_project
    from cutline.paths import atomic_write

    service = _service(args)
    samples = [int(item.strip()) for item in args.samples.split(",") if item.strip()] if args.samples else None
    result = inspect_motion_project(
        service,
        project_id=args.project,
        revision=args.revision,
        target_id=args.target,
        route=args.route,
        trigger=args.trigger,
        selector=args.selector,
        sample_ms=samples,
        viewport=args.viewport,
    )
    out_file: str | None = None
    if args.out:
        out_path = _authorized(args.out, args.root)
        atomic_write(out_path, result["contact_sheet_png"])
        out_file = str(out_path)
    payload = {
        "project_id": result["project_id"],
        "revision": result["revision"],
        "target_id": result["target_id"],
        "frame_timestamps_ms": result["frame_timestamps_ms"],
        "summary_text": result["summary_text"],
        "telemetry": result["telemetry"],
        "findings": result["findings"],
        "contact_sheet_bytes": len(result["contact_sheet_png"]),
        "out": out_file,
    }
    text = result["summary_text"] + (f"\ncontact sheet: {out_file}" if out_file else "")
    _emit(args, payload, text)
    if any(f["status"] == "fail" for f in result["findings"]):
        return EXIT_REVIEW
    return EXIT_OK


def cmd_dna_extract(args: argparse.Namespace) -> int:
    from cutline.adapters.dna_extractor import extract_dna_for_project, extract_dna_from_html

    if args.file:
        if args.url or args.project:
            raise CutlineError("INVALID_INPUT", "Pass only one of --file, --url, or --project.")
        path = _authorized(args.file, args.root)
        result = extract_dna_from_html(path, name=args.name, save_as=args.save_as)
    else:
        service = _service(args)
        result = extract_dna_for_project(
            service,
            name=args.name,
            project_id=args.project,
            revision=args.revision,
            target_id=args.target,
            route=args.route,
            url=args.url,
            save_as=args.save_as,
        )
    dna = result["dna"]
    lines = [
        f"DNA {result['name']}: ratio {dna['typography']['h1_to_body_ratio']}x · surface {dna['surface_architecture']['surface']} · action {dna['surface_architecture']['action']}",
        f"motion: {dna['motion_signature']['mode']} ({dna['motion_signature']['durations_ms']} ms)",
    ]
    if result.get("saved_handle"):
        lines.append(f"saved: {result['saved_handle']}")
    _emit(args, result, "\n".join(lines))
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

    review = sub.add_parser("review", help="run a bounded local browser review or manage visual baselines")
    review.add_argument("--project")
    review.add_argument("--revision", type=int)
    review.add_argument("--target", default="demo")
    review.add_argument("--routes", help="comma-separated routes, e.g. /,/pricing")
    review.add_argument("--viewports", help="comma-separated widths, e.g. 390,768,1440")
    review.add_argument("--job-id", help="job ID for status, cancel, or approve_baseline")
    review.add_argument("--mode", choices=["start", "status", "cancel", "approve_baseline"], default="start")
    review.set_defaults(func=cmd_review)
    review_sub = review.add_subparsers(dest="review_command", required=False)
    rev_baseline = review_sub.add_parser("baseline", help="manage approved visual baselines")
    rev_baseline_sub = rev_baseline.add_subparsers(dest="baseline_command", required=True)
    bl_approve = rev_baseline_sub.add_parser("approve", help="approve screenshots from a completed review job")
    bl_approve.add_argument("--project", required=True)
    bl_approve.add_argument("--job-id", required=True)
    bl_approve.set_defaults(func=cmd_review_baseline_approve)
    bl_list = rev_baseline_sub.add_parser("list", help="list approved visual baselines")
    bl_list.add_argument("--project", required=True)
    bl_list.set_defaults(func=cmd_review_baseline_list)
    bl_clear = rev_baseline_sub.add_parser("clear", help="clear approved visual baselines")
    bl_clear.add_argument("--project", required=True)
    bl_clear.set_defaults(func=cmd_review_baseline_clear)

    target_cmd = sub.add_parser("target", help="manage configured local review targets")
    target_sub = target_cmd.add_subparsers(dest="target_command", required=True)
    target_add = target_sub.add_parser("add", help="bind a target ID to an exact origin and routes")
    target_add.add_argument("--project", required=True)
    target_add.add_argument("--id", required=True)
    target_add.add_argument("--origin", required=True)
    target_add.add_argument("--routes", default="/", help="comma-separated allowed routes, e.g. /,/pricing")
    target_add.set_defaults(func=cmd_target_add)
    target_list = target_sub.add_parser("list", help="list configured targets for a project")
    target_list.add_argument("--project", required=True)
    target_list.set_defaults(func=cmd_target_list)
    target_remove = target_sub.add_parser("remove", help="remove a configured target")
    target_remove.add_argument("--project", required=True)
    target_remove.add_argument("--id", required=True)
    target_remove.set_defaults(func=cmd_target_remove)

    eval_cmd = sub.add_parser("eval", help="evaluation harness")
    eval_sub = eval_cmd.add_subparsers(dest="eval_command", required=True)
    eval_prepare = eval_sub.add_parser("prepare")
    eval_prepare.add_argument("--offline", action="store_true")
    eval_prepare.add_argument("--out")
    eval_prepare.set_defaults(func=cmd_eval_prepare)

    motion_cmd = sub.add_parser("motion", help="live motion oscilloscope")
    motion_sub = motion_cmd.add_subparsers(dest="motion_command", required=True)
    motion_inspect = motion_sub.add_parser("inspect", help="inspect live motion and stitch a filmstrip")
    motion_inspect.add_argument("--project", required=True)
    motion_inspect.add_argument("--revision", type=int)
    motion_inspect.add_argument("--target", default="demo")
    motion_inspect.add_argument("--route", default="/")
    motion_inspect.add_argument("--trigger", choices=["load", "click", "hover", "scroll"], default="load")
    motion_inspect.add_argument("--selector")
    motion_inspect.add_argument("--samples", help="comma-separated timestamps in ms, e.g. 0,150,350,700,1200")
    motion_inspect.add_argument("--viewport", help="WIDTHxHEIGHT, e.g. 640x480")
    motion_inspect.add_argument("--out", help="write stitched PNG contact sheet to this authorized path")
    motion_inspect.set_defaults(func=cmd_motion_inspect)

    dna_cmd = sub.add_parser("dna", help="rights-safe reference DNA decompiler")
    dna_sub = dna_cmd.add_subparsers(dest="dna_command", required=True)
    dna_extract = dna_sub.add_parser("extract", help="extract mathematical typography, surface, rhythm, and motion tokens")
    dna_extract.add_argument("--name", required=True, help="human-readable direction name")
    dna_extract.add_argument("--url", help="external https:// URL (requires CUTLINE_DNA_ALLOW_URL=1)")
    dna_extract.add_argument("--file", help="authorized local HTML file")
    dna_extract.add_argument("--project", help="configured project ID")
    dna_extract.add_argument("--revision", type=int)
    dna_extract.add_argument("--target", default="demo")
    dna_extract.add_argument("--route", default="/")
    dna_extract.add_argument("--save-as", help="save validated custom direction slug into local library")
    dna_extract.set_defaults(func=cmd_dna_extract)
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
