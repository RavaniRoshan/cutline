"""Application use cases shared by MCP and the CLI."""

from __future__ import annotations

import contextlib
import hashlib
import json
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from cutline.adapters.catalog import CatalogData, CatalogIndex, catalog_manifest, search_catalog
from cutline.application.projects import ProjectStore
from cutline.data import LEGACY_STUDY_LINKS, get_direction, get_study, load_directions, load_studies
from cutline.domain.briefs import brief_from_summary
from cutline.domain.compiler import (
    CompileError,
    compile_design_md,
    compile_motion_md,
    compile_page_md,
    compile_study_plan,
    compile_timeline,
    compose_study_pair,
    shadcn_tokens_css,
    tokens_css,
)
from cutline.domain.legacy import legacy_check_motion, legacy_draft_brief, legacy_find_directions
from cutline.domain.models import (
    Brief,
    CutlineError,
    Purpose,
    ReferenceRecord,
    SectionRole,
    SourceKind,
    StudyCandidate,
    StudyDefinition,
    canonical_hash,
)
from cutline.domain.recipes import choose_treatment
from cutline.domain.vocabulary import QueryIntent, normalize_facets, parse_query
from cutline.html.visuals import render_visual

SHARE_ALLOWLIST = {
    "studies.html",
    "preview.html",
    "DESIGN.md",
    "MOTION.md",
    "PAGE.md",
    "REVIEW.md",
    "tokens.css",
    "timeline.json",
    "catalog.html",
}
PRIVATE_NAMES = {"brief.json", "plan.json", "references.json", "selection.json", "selection-options.json", "manifest.json", "request.json"}


@dataclass(slots=True)
class SearchOutcome:
    results: list[Any]
    warnings: list[str]
    providers: list[str]
    attribution: list[dict[str, str]]
    remote_results: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self, *, debug: bool = False) -> dict[str, Any]:
        rows = []
        for item in self.results:
            record: ReferenceRecord = item.record
            rows.append(
                {
                    "id": record.id,
                    "title": record.question,
                    "section": record.section.value,
                    "purpose": [purpose.value for purpose in record.purpose],
                    "job": item.job,
                    "fit": item.positive_match,
                    "adaptation": item.adaptation,
                    "rejected_alternative": item.reject_alternative,
                    "limitation": record.avoid_when,
                    "availability": "available" if record.rights.metadata in {"original", "permitted"} else "link-only",
                    "provenance": {
                        "source_kind": record.source.kind.value,
                        "url": record.source.url,
                        "creator": record.source.creator,
                        "rights": record.rights.model_dump(mode="json"),
                    },
                    "confidence": item.confidence,
                    **({"debug": item.debug} if debug else {}),
                }
            )
        return {
            "results": rows,
            "warnings": self.warnings,
            "providers_used": self.providers,
            "attribution": self.attribution,
            "remote_results": self.remote_results,
        }


class CutlineService:
    def __init__(
        self,
        store: ProjectStore,
        catalog: CatalogData,
        index: CatalogIndex | None = None,
        providers: Any = None,
    ) -> None:
        self.store = store
        self.catalog = catalog
        self.index = index
        self.providers = providers

    # -- discovery ---------------------------------------------------------
    def rank_directions(self, text: str, section: str = "", purpose: Purpose | None = None) -> list[dict[str, Any]]:
        query = parse_query(text, section=section or None)
        effective_purpose = purpose or (Purpose(next(iter(sorted(query.purposes)))) if query.purposes else None)
        rows = []
        for key, direction in load_directions().items():
            tags = set(direction.tags)
            matched = sorted(query.tokens & tags)
            section_overlap = len(parse_query(section).tokens & tags) if section else 0
            purpose_fit = 1.0 if effective_purpose and effective_purpose in direction.applicable_purposes else 0.0
            score = len(matched) + 0.75 * purpose_fit + 0.35 * section_overlap
            example = next(
                (study for study in load_studies().values() if study.id == direction.example_study_id),
                None,
            )
            studies = []
            if example:
                studies.append(
                    {
                        "url": None,
                        "look_for": example.captions[0],
                        "type": "original Cutline study",
                        "name": example.product,
                        "study_id": example.id,
                        "inspected": True,
                    }
                )
            for ref in LEGACY_STUDY_LINKS.get(key, []):
                studies.append(
                    {
                        "url": ref["url"],
                        "look_for": ref["look_for"],
                        "type": ref["type"],
                        "name": ref["name"],
                        "inspected": False,
                    }
                )
            rows.append(
                {
                    "direction": key,
                    "name": direction.name,
                    "feeling": direction.name,
                    "matched": matched,
                    "why": direction.intent,
                    "uses": direction.uses,
                    "avoid": direction.avoid,
                    "tradeoff": direction.incompatibilities[0],
                    "compatible_purposes": [item.value for item in direction.applicable_purposes],
                    "study": studies[:3],
                    "_score": score,
                }
            )
        rows.sort(key=lambda row: (-row["_score"], row["direction"]))
        for row in rows:
            row.pop("_score", None)
        return rows

    def discover(
        self,
        brief: Brief | str,
        section: str = "",
        facets: dict[str, list[str]] | None = None,
        constraints: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if isinstance(brief, str):
            text = brief
            parsed_brief = brief_from_summary(brief)
        else:
            text = " ".join([brief.summary, brief.headline, brief.visitor_doubt, *brief.desired_feeling, *brief.avoid])
            parsed_brief = brief
        explicit = normalize_facets(facets)
        intent = parse_query(text, section=section or None)
        for facet, values in explicit.items():
            intent.facets.setdefault(facet, set()).update(values)
        purpose_values = intent.facets.get("purpose", set())
        purpose = Purpose(next(iter(sorted(purpose_values)))) if purpose_values else parsed_brief.story.purpose
        rows = self.rank_directions(text, section, purpose)[:3]
        references, warnings = search_catalog(
            self.catalog,
            intent,
            purpose=purpose,
            section=SectionRole(section) if section in {role.value for role in SectionRole} else None,
            limit=3,
            index=self.index,
        )
        return {
            "directions": rows,
            "references": [
                {
                    "id": item.record.id,
                    "job": item.job,
                    "fit": item.positive_match,
                    "limitation": item.record.avoid_when,
                }
                for item in references
            ],
            "warnings": warnings,
            "catalog_version": self.catalog.version,
            "constraints_applied": constraints or {},
            "ranking": "Exact words and declared facets only. Ties are alternatives, not probabilities.",
        }

    def search_references(
        self,
        query: str,
        section: str | None = None,
        purpose: str | None = None,
        filters: dict[str, list[str]] | None = None,
        limit: int = 4,
        providers: list[str] | None = None,
        *,
        debug: bool = False,
    ) -> SearchOutcome:
        if not 1 <= limit <= 10:
            raise CutlineError("INVALID_INPUT", "limit must be between 1 and 10")
        intent = parse_query(query, section=section)
        for facet, values in normalize_facets(filters).items():
            intent.facets.setdefault(facet, set()).update(values)
        purpose_value = Purpose(purpose) if purpose else (Purpose(next(iter(sorted(intent.purposes)))) if intent.purposes else None)
        section_value = SectionRole(section) if section else (SectionRole(next(iter(sorted(intent.sections)))) if intent.sections else None)
        requested = providers or ["local"]
        warnings: list[str] = []
        results, local_warnings = search_catalog(
            self.catalog,
            intent,
            purpose=purpose_value,
            section=section_value,
            limit=limit,
            index=self.index,
            debug=debug,
        )
        warnings.extend(local_warnings)
        used = ["local"]
        attribution: list[dict[str, str]] = []
        remote = [provider for provider in requested if provider != "local"]
        remote_rows: list[dict[str, Any]] = []
        if remote:
            registry = self.providers
            configured = registry.names() if registry is not None else []
            available = [name for name in remote[:2] if name in configured]
            missing = [name for name in remote if name not in configured]
            if missing:
                warnings.append(
                    f"Provider(s) not configured: {', '.join(missing)}. Local results are returned."
                )
            if available:
                rows, remote_warnings, attributions, used_remote = self._remote_search(
                    available, intent, section_value, purpose_value, limit
                )
                remote_rows.extend(rows)
                warnings.extend(remote_warnings)
                attribution.extend(attributions)
                used.extend(used_remote)
        if not results and not remote_rows:
            warnings.append("No suitable catalogue match. Use an original local recipe and state the confidence limitation.")
        return SearchOutcome(results, warnings, used, attribution, remote_rows)

    def _remote_search(
        self,
        names: list[str],
        intent: QueryIntent,
        section: SectionRole | None,
        purpose: Purpose | None,
        limit: int,
    ) -> tuple[list[dict[str, Any]], list[str], list[dict[str, str]], list[str]]:
        from cutline.adapters.providers import OVERALL_BUDGET_S, run_coroutine
        from cutline.domain.models import PublicQuery

        registry = self.providers
        query = PublicQuery(
            query=_public_query_text(intent, section, purpose),
            section=section,
            purpose=purpose,
            style=sorted(intent.facets.get("feeling", set()) | intent.facets.get("composition", set()))[:12],
            language="en",
        )

        async def run_all() -> list[Any]:
            import asyncio

            semaphore = asyncio.Semaphore(2)

            async def one(name: str) -> Any:
                provider = registry.get(name)
                if provider is None:
                    return CutlineError("SOURCE_UNAVAILABLE", f"Provider {name} disappeared.")
                async with semaphore:
                    try:
                        return (name, await provider.search(query, limit))
                    except CutlineError as error:
                        return (name, error)
                    except Exception as error:
                        return (name, CutlineError("SOURCE_UNAVAILABLE", str(error)))

            return await asyncio.gather(*(one(name) for name in names))

        try:
            outcomes = run_coroutine(run_all(), timeout=OVERALL_BUDGET_S)
        except Exception as error:
            return [], [f"Remote discovery failed within its budget: {error}. Local results are kept."], [], []
        rows: list[dict[str, Any]] = []
        warnings: list[str] = []
        attributions: list[dict[str, str]] = []
        used: list[str] = []
        for name, outcome in outcomes:
            if isinstance(outcome, CutlineError):
                warnings.append(f"{name}: {outcome.message} Local results are kept.")
                continue
            used.append(name)
            for result in outcome.results:
                rows.append(
                    {
                        "id": result.id,
                        "title": result.title,
                        "url": result.url,
                        "section": result.section.value if result.section else None,
                        "job": result.job,
                        "fit": "Host-supplied external reference. Inspect the link before using it.",
                        "limitation": result.limitation,
                        "availability": result.availability,
                        "provenance": {"provider": name, "url": result.url, "creator": None, "rights": "link-only"},
                    }
                )
            attributions.append({"provider": name, "text": "Reference discovered with One Page Love. Media remains subject to the original site's terms.", "url": "https://onepagelove.com/"})
            if outcome.warning:
                warnings.append(f"{name}: {outcome.warning}")
        return rows, warnings, attributions, used

    def inspect_reference(self, reference_id: str, detail: str = "summary", include_image: bool = False) -> dict[str, Any]:
        record = self.catalog.sections.get(reference_id)
        if record is None:
            raise CutlineError("NO_MATCH", f"No reference with ID {reference_id}", recovery="Search first and use a returned ID.")
        if detail not in {"summary", "full"}:
            raise CutlineError("INVALID_INPUT", "detail must be 'summary' or 'full'")
        payload: dict[str, Any] = {
            "id": record.id,
            "section": record.section.value,
            "question": record.question,
            "lesson": record.lesson,
            "mechanism": record.mechanism,
            "avoid_when": record.avoid_when,
            "text_alternative": record.text_alternative,
            "motion": record.motion.model_dump(mode="json"),
            "rights": record.rights.model_dump(mode="json"),
            "source": record.source.model_dump(mode="json"),
            "provenance_note": "A link does not establish rights to its media.",
        }
        if detail == "full":
            payload.update(
                {
                    "record": record.model_dump(mode="json"),
                    "evidence": [basis.value for basis in record.evidence],
                    "confidence": record.confidence,
                    "limitation": record.limitation,
                }
            )
        payload["image"] = None
        if include_image:
            payload["image_note"] = (
                "No permitted raster asset is stored for this record. "
                "The original study's SVG is available in studies.html under the same licence."
                if record.source.kind in {SourceKind.original, SourceKind.original_fixture}
                else "Media is link-only or not permitted for local display."
            )
        return payload

    # -- composition -------------------------------------------------------
    def _resolve_brief(self, value: Brief | dict[str, Any] | str) -> Brief:
        if isinstance(value, Brief):
            return value
        if isinstance(value, str):
            return brief_from_summary(value)
        return Brief.model_validate(value)

    def _study_for_brief(self, brief: Brief, direction_ids: list[str]) -> StudyDefinition:
        directions = [get_direction(item) for item in direction_ids]
        candidates: list[StudyCandidate] = []
        used: set[str] = set()
        for direction in directions:
            treatment = choose_treatment(direction.id, brief.story.purpose, used)
            used.add(treatment)
            candidates.append(
                StudyCandidate(
                    id=f"c-{direction.id.value}-{treatment}",
                    direction_id=direction.id,
                    treatment_id=treatment,
                    label=f"{direction.name}: {treatment.replace('-', ' ')}",
                    rationale=direction.intent,
                    reject_when=direction.incompatibilities[0],
                )
            )
        fixture: dict[str, Any] = {}
        if brief.product.lower() == "backstop" and brief.story.purpose == Purpose.limit:
            fixture = load_studies()["s01-request-budget"].fixture
        disclosure = brief.story.disclosure or (
            "Illustrative example. The states are authored for this brief." if brief.story.evidence_kind.value == "illustrative" else None
        )
        return StudyDefinition.model_validate(
            {
                "schema_version": "1.0",
                "id": brief.project_id,
                "product": brief.product,
                "summary": brief.summary,
                "headline": brief.headline,
                "audience": brief.audience,
                "visitor_doubt": brief.visitor_doubt,
                "before": brief.story.before,
                "after": brief.story.after,
                "purpose": brief.story.purpose.value,
                "evidence_kind": brief.story.evidence_kind.value,
                "disclosure": disclosure,
                "primary_action": brief.primary_action.model_dump(),
                "desired_feeling": brief.desired_feeling,
                "avoid": brief.avoid,
                "candidates": [candidate.model_dump(mode="json") for candidate in candidates],
                "captions": [
                    f"{brief.story.before} → {brief.story.after}.",
                    brief.story.disclosure or "Authored example. No external site was measured.",
                ],
                "rejected_pattern": "A generic dashboard that hides the mechanism behind decoration.",
                "fixture": fixture,
                "extensions": {},
            }
        )

    def compose_studies(
        self,
        brief: Brief | dict[str, Any] | str,
        mode: str = "guided",
        direction_ids: list[str] | None = None,
        reference_ids: list[str] | None = None,
        expected_revision: int | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        if mode not in {"guided", "autonomous"}:
            raise CutlineError("INVALID_INPUT", "mode must be 'guided' or 'autonomous'")
        parsed = self._resolve_brief(brief)
        if expected_revision is not None and self.store.exists(parsed.project_id):
            current = self.store.latest_revision(parsed.project_id)
            if expected_revision != current:
                raise CutlineError(
                    "REVISION_CONFLICT",
                    "The project has a newer revision.",
                    current_revision=current,
                    recovery="Reload the latest studies before composing.",
                )
        request_payload = {
            "brief": parsed.model_dump(mode="json"),
            "mode": mode,
            "direction_ids": direction_ids or [],
            "reference_ids": reference_ids or [],
        }
        request_hash = canonical_hash(request_payload)
        if idempotency_key:
            existing = self.store.idempotent_revision(parsed.project_id, idempotency_key, request_hash)
            if existing:
                return {
                    "idempotent_replay": True,
                    "project_id": parsed.project_id,
                    "revision": existing,
                    "artifact_handle": f"cutline://projects/{parsed.project_id}/revisions/{existing}",
                }
        ranked = self.rank_directions(
            " ".join([parsed.summary, parsed.headline, *parsed.desired_feeling]), purpose=parsed.story.purpose
        )
        ordered = [row["direction"] for row in ranked]
        requested = [str(item) for item in (direction_ids or [])]
        if len(requested) > 2:
            raise CutlineError("INVALID_INPUT", "A comparison uses one or two directions.")
        for item in requested:
            if item not in ordered:
                raise CutlineError("NO_MATCH", f"Unknown direction '{item}'", recovery=f"Use one of: {', '.join(ordered)}")
        pair = requested[:]
        for item in ordered:
            if len(pair) >= 2:
                break
            if item not in pair:
                pair.append(item)
        final_pair = [pair[0]]
        for item in pair[1:]:
            if item != final_pair[0]:
                final_pair.append(item)
        for item in ordered:
            if len(final_pair) == 2:
                break
            if item not in final_pair:
                final_pair.append(item)
        for item in final_pair:
            direction = get_direction(item)
            if parsed.story.purpose not in direction.applicable_purposes:
                raise CutlineError(
                    "INCOMPATIBLE_MIX",
                    f"{direction.name} does not support the {parsed.story.purpose.value} story.",
                    recovery="Choose another direction or change the story purpose.",
                )
        study = self._study_for_brief(parsed, final_pair)
        revision = self.store.latest_revision(parsed.project_id) + 1 if self.store.exists(parsed.project_id) else 1
        compiled_brief = parsed.model_copy(update={"revision": revision})
        pair_result = compose_study_pair(
            compiled_brief,
            study,
            catalog_version=self.catalog.version,
            revision=revision,
        )
        if pair_result.design_validation:
            raise CompileError("Generated DESIGN.md failed validation: " + "; ".join(pair_result.design_validation))
        recommended = next((c.id for c in study.candidates if c.direction_id.value == ordered[0]), study.candidates[0].id)
        artifacts: dict[str, str] = {"studies.html": pair_result.page.html}
        options = []
        for plan, candidate, direction in zip(pair_result.plans, study.candidates, pair_result.directions, strict=True):
            suffix = candidate.id
            artifacts[f"plan-{suffix}.json"] = plan.model_dump_json(indent=2, by_alias=True) + "\n"
            artifacts[f"DESIGN-{suffix}.md"] = compile_design_md(plan, compiled_brief, direction)
            artifacts[f"MOTION-{suffix}.md"] = compile_motion_md(plan, compiled_brief, direction)
            artifacts[f"PAGE-{suffix}.md"] = compile_page_md(plan, compiled_brief)
            artifacts[f"timeline-{suffix}.json"] = json.dumps(compile_timeline(plan, compiled_brief), indent=2) + "\n"
            artifacts[f"tokens-{suffix}.css"] = tokens_css(direction, compiled_brief)
            artifacts[f"tokens-shadcn-{suffix}.css"] = shadcn_tokens_css(direction, compiled_brief)
            options.append(
                {
                    "candidate_id": candidate.id,
                    "direction_id": direction.id.value,
                    "direction_name": direction.name,
                    "treatment_id": candidate.treatment_id,
                    "plan_hash": plan.selection.plan_hash,
                    "label": candidate.label,
                    "rationale": candidate.rationale,
                    "reject_when": candidate.reject_when,
                }
            )
        selection_options = {
            "schema_version": "1.0",
            "project_id": parsed.project_id,
            "revision": revision,
            "catalog_version": self.catalog.version,
            "mode": mode,
            "recommended_candidate_id": recommended,
            "candidates": options,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        artifacts["selection-options.json"] = json.dumps(selection_options, indent=2) + "\n"
        artifacts["request.json"] = json.dumps(
            {"request_hash": request_hash, "idempotency_key": idempotency_key, "received_at": datetime.now(UTC).isoformat(timespec="seconds")},
            indent=2,
        ) + "\n"
        if mode == "autonomous":
            artifacts["recommendation.json"] = json.dumps(
                {"recommended_candidate_id": recommended, "rationale": next(row["why"] for row in ranked if row["direction"] == ordered[0])},
                indent=2,
            ) + "\n"
        saved = self.store.save_revision(parsed.project_id, compiled_brief, artifacts, expected_revision=expected_revision)
        if idempotency_key:
            self.store.remember_idempotency(parsed.project_id, idempotency_key, request_hash, saved)
        return {
            "project_id": parsed.project_id,
            "revision": saved,
            "candidates": options,
            "recommended_candidate_id": recommended,
            "differences": [
                "Composition changes with the direction family.",
                "The illustration device and motion treatment change per candidate.",
                "Copy, product facts and the primary action stay identical.",
            ],
            "artifact_handle": f"cutline://projects/{parsed.project_id}/revisions/{saved}",
            "local_files": [
                f"revisions/{saved}/studies.html",
                f"revisions/{saved}/selection-options.json",
            ],
            "warnings": [],
        }

    # -- selection ---------------------------------------------------------
    def select_direction(
        self,
        project_id: str,
        expected_revision: int,
        candidate_id: str,
        mix: dict[str, str] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        current = self.store.latest_revision(project_id)
        if expected_revision != current:
            raise CutlineError(
                "REVISION_CONFLICT",
                "Selection refers to an older study.",
                current_revision=current,
                recovery="Reload the latest candidates before selecting.",
            )
        options = self.store.read_json(project_id, current, "selection-options.json")
        brief = Brief.model_validate_json(self.store.read(project_id, current, "brief.json"))
        candidate_row = next((row for row in options["candidates"] if row["candidate_id"] == candidate_id), None)
        if candidate_row is None:
            raise CutlineError("NO_MATCH", f"Candidate {candidate_id} is not in revision {current}.", recovery="Use one of the returned candidate IDs.")
        mix = mix or {}
        allowed = {"layout_id", "treatment_id", "palette_id", "type_id", "timing_profile", "motion_mode"}
        unknown = set(mix) - allowed
        if unknown:
            raise CutlineError("INVALID_INPUT", f"Unknown mix fields: {', '.join(sorted(unknown))}")
        for field_name in ("layout_id", "treatment_id"):
            if field_name in mix and mix[field_name] != candidate_row["treatment_id"]:
                raise CutlineError(
                    "INCOMPATIBLE_MIX",
                    f"Cannot swap the {field_name} without regenerating the illustration.",
                    recovery="Use the candidate as authored, or compose again with the desired direction.",
                )
        for field_name in ("palette_id", "type_id"):
            if field_name in mix and mix[field_name] != candidate_row["direction_id"]:
                raise CutlineError(
                    "INCOMPATIBLE_MIX",
                    f"Cannot swap only the {field_name}; the direction owns its colour and type system.",
                    recovery=f"Keep {candidate_row['direction_id']} or compose anew.",
                )
        timing = mix.get("timing_profile", "authored")
        if timing not in {"authored", "brisk", "considered"}:
            raise CutlineError("INCOMPATIBLE_MIX", f"Unknown timing profile '{timing}'", recovery="Use authored, brisk or considered.")
        motion_mode = mix.get("motion_mode", "auto")
        if motion_mode not in {"auto", "static", "reduced"}:
            raise CutlineError("INVALID_INPUT", "motion_mode must be auto, static or reduced")
        direction = get_direction(candidate_row["direction_id"])
        study = self._study_for_brief(brief, [row["direction_id"] for row in options["candidates"]])
        candidate = next(item for item in study.candidates if item.id == candidate_id)
        factor = {"authored": 1.0, "brisk": 0.8, "considered": 1.25}[timing]
        new_revision = current + 1
        compiled_brief = brief.model_copy(update={"revision": new_revision})
        plan = compile_study_plan(
            compiled_brief,
            study,
            candidate,
            direction,
            catalog_version=self.catalog.version,
            revision=new_revision,
            timing_factor=factor,
        )
        selection = plan.selection.model_copy(
            update={
                "reason": reason or candidate.rationale,
                "timing_profile": timing,
                "motion_mode": motion_mode,
            }
        )
        plan = plan.model_copy(update={"selection": selection})
        digest = plan.content_hash()
        selection = selection.model_copy(update={"plan_hash": digest})
        plan = plan.model_copy(update={"selection": selection})
        plan = type(plan).model_validate(plan.model_dump(mode="python"))
        from cutline.domain.compiler import compose_full_page

        full = compose_full_page(
            compiled_brief,
            study,
            candidate,
            direction,
            catalog_version=self.catalog.version,
            revision=new_revision,
            timing_factor=factor,
        )
        artifacts = {
            "selection.json": selection.model_dump_json(indent=2) + "\n",
            "plan.json": plan.model_dump_json(indent=2, by_alias=True) + "\n",
            "full-plan.json": full.plan.model_dump_json(indent=2, by_alias=True) + "\n",
            "DESIGN.md": full.design_md,
            "MOTION.md": full.motion_md,
            "PAGE.md": full.page_md,
            "preview.html": full.preview_html,
            "tokens.css": full.tokens_css,
            "tokens-shadcn.css": shadcn_tokens_css(direction, compiled_brief),
            "timeline.json": json.dumps(full.timeline, indent=2) + "\n",
            "selection-options.json": json.dumps(options, indent=2) + "\n",
        }
        with contextlib.suppress(CutlineError):
            artifacts["studies.html"] = self.store.read(project_id, current, "studies.html").decode("utf-8")
        saved = self.store.save_revision(project_id, compiled_brief, artifacts, expected_revision=current)
        return {
            "project_id": project_id,
            "revision": saved,
            "selection": selection.model_dump(mode="json"),
            "incompatibilities": [],
            "plan_hash": selection.plan_hash,
            "warnings": [],
        }

    # -- exports -----------------------------------------------------------
    def export_bundle(
        self,
        project_id: str,
        revision: int,
        profile: str = "share",
        formats: list[str] | None = None,
    ) -> dict[str, Any]:
        if profile not in {"share", "private"}:
            raise CutlineError("INVALID_INPUT", "profile must be 'share' or 'private'")
        names = self.store.artifact_names(project_id, revision)
        if not names:
            raise CutlineError("ARTIFACT_EXPIRED", f"Revision {revision} has no artifacts.", current_revision=self.store.latest_revision(project_id))
        requested = formats or ["html", "md", "json", "css"]
        valid = {"html", "md", "json", "css", "png", "zip"}
        unknown = set(requested) - valid
        if unknown:
            raise CutlineError("INVALID_INPUT", f"Unknown export formats: {', '.join(sorted(unknown))}")
        extension_map = {"html": ".html", "md": ".md", "json": ".json", "css": ".css", "png": ".png"}
        wanted_ext = {extension_map[item] for item in requested if item in extension_map}
        if "zip" in requested and not wanted_ext:
            wanted_ext = {".html", ".md", ".json", ".css"}
        selected: list[tuple[str, bytes, bool]] = []
        exclusions: list[str] = []
        for name in names:
            if name == "manifest.json":
                continue
            shareable = _is_shareable(name)
            if profile == "share" and not shareable:
                exclusions.append(name)
                continue
            if wanted_ext and Path(name).suffix not in wanted_ext:
                continue
            selected.append((name, self.store.read(project_id, revision, name), shareable))
        if not selected:
            raise CutlineError("NO_MATCH", "No artifacts matched the requested formats and profile.")
        manifest_artifacts = []
        for name, content, shareable in selected:
            manifest_artifacts.append(
                {
                    "path": name,
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "bytes": len(content),
                    "schema_version": "1.0",
                    "revision": revision,
                    "share": shareable,
                    "kind": Path(name).suffix.lstrip(".") or "data",
                }
            )
        manifest = {
            "schema_version": "1.0",
            "project_id": project_id,
            "revision": revision,
            "profile": profile,
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "catalog_version": self.catalog.version,
            "artifacts": manifest_artifacts,
            "exclusions": sorted(set(exclusions)),
            "warnings": [
                "Raw captures, secrets, browser profiles, access tokens, private logs, local paths and disallowed media are never included."
            ],
            "counts": {"artifacts": len(manifest_artifacts), "excluded": len(set(exclusions))},
        }
        manifest_text = json.dumps(manifest, indent=2) + "\n"
        export_name = f"cutline-{project_id}-r{revision}-{profile}"
        handles: list[str] = []
        if "zip" in requested:
            buffer = BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, content, _ in selected:
                    if name.startswith("/") or ".." in Path(name).parts:
                        continue
                    archive.writestr(name, content)
                archive.writestr("manifest.json", manifest_text)
            path = self.store.save_export(project_id, revision, f"{export_name}.zip", buffer.getvalue())
            handles.append(f"exports/{revision}/{path.name}")
        else:
            for name, content, _ in selected:
                path = self.store.save_export(project_id, revision, name, content)
                handles.append(f"exports/{revision}/{path.name}")
            path = self.store.save_export(project_id, revision, "manifest.json", manifest_text.encode("utf-8"))
            handles.append(f"exports/{revision}/{path.name}")
        return {
            "manifest": manifest,
            "files": handles,
            "exclusions": sorted(set(exclusions)),
            "warnings": manifest["warnings"],
        }

    # -- previews ----------------------------------------------------------
    def preview_direction(
        self,
        direction: str | None = None,
        timeline: bool = False,
        project_id: str | None = None,
        revision: int | None = None,
        candidate_id: str | None = None,
        viewport: str | None = None,
    ) -> dict[str, Any]:
        from cutline.adapters.browser import screenshot_frames
        from cutline.html.frame import study_frame_html

        width, height = _viewport(viewport)
        if project_id:
            rev = revision or self.store.latest_revision(project_id)
            brief = Brief.model_validate_json(self.store.read(project_id, rev, "brief.json"))
            options = self.store.read_json(project_id, rev, "selection-options.json")
            rows = options["candidates"]
            if direction:
                rows = [row for row in rows if row["direction_id"] == direction]
            if candidate_id:
                rows = [row for row in rows if row["candidate_id"] == candidate_id]
            if not rows:
                raise CutlineError("NO_MATCH", "No matching candidate in that revision.", recovery="Use a returned candidate ID.")
            row = rows[0]
            study = self._study_for_brief(brief, [item["direction_id"] for item in options["candidates"]])
            candidate = next(item for item in study.candidates if item.id == row["candidate_id"])
            direction_record = get_direction(row["direction_id"])
            plan = self.store.read_json(project_id, rev, f"plan-{candidate.id}.json") if self.store.has_artifact(project_id, rev, f"plan-{candidate.id}.json") else None
            if plan and plan.get("scenes"):
                duration = int(plan["scenes"][0]["duration_ms"])
                samples = plan["scenes"][0].get("sample_ms") or [0, duration // 2, duration]
            else:
                duration = 2000
                samples = [0, 720, 2000]
        else:
            if not direction:
                raise CutlineError("INVALID_INPUT", "direction is required without a project context.")
            direction_record = get_direction(direction)
            study = get_study("s01-request-budget")
            treatment = choose_treatment(direction_record.id, Purpose.limit)
            candidate = StudyCandidate(
                id=f"legacy-{direction_record.id.value}",
                direction_id=direction_record.id,
                treatment_id=treatment,
                label=f"{direction_record.name}: {treatment.replace('-', ' ')}",
                rationale=direction_record.intent,
                reject_when=direction_record.incompatibilities[0],
            )
            duration = 2000
            samples = [0, 720, 2000]
        times = samples[:3] if timeline else [duration]
        times = sorted({max(0, min(duration, int(ms))) for ms in times})
        visuals = [render_visual(study, candidate, direction_record, time_ms=ms) for ms in times]
        html_frames = [
            study_frame_html(
                brief=None,
                study=study,
                candidate=candidate,
                direction=direction_record,
                visual=visual,
                time_ms=ms,
                width=width,
            )
            for ms, visual in zip(times, visuals, strict=True)
        ]
        shots = screenshot_frames(html_frames, ".study", viewport={"width": width, "height": height})
        return {
            "direction": direction_record.id.value,
            "direction_name": direction_record.name,
            "project_id": project_id,
            "revision": revision,
            "candidate_id": candidate.id,
            "viewport": {"width": width, "height": height},
            "frames": [
                {"ms": ms, "png": shot, "alt": visual.alt, "treatment": visual.treatment}
                for ms, shot, visual in zip(times, shots, visuals, strict=True)
            ],
            "text": [
                f"{direction_record.intent} Example only. These timings are authored.",
                *[f"{ms} ms · {visual.caption}" for ms, visual in zip(times, visuals, strict=True)],
            ],
        }

    # -- legacy and text workflow -----------------------------------------
    def draft_brief(
        self,
        *,
        product: str | None = None,
        audience: str | None = None,
        action: str | None = None,
        before: str | None = None,
        after: str | None = None,
        direction: str | None = None,
        purpose: str | None = None,
        project_id: str | None = None,
        revision: int | None = None,
        include: list[str] | None = None,
    ) -> dict[str, Any]:
        legacy_fields = [product, audience, action, before, after, direction, purpose]
        has_legacy = any(value is not None for value in legacy_fields)
        has_project = project_id is not None or revision is not None
        if has_legacy and has_project:
            raise CutlineError("INVALID_INPUT", "Pass either the legacy arguments or a project selection, never both.")
        if has_project:
            if not project_id:
                raise CutlineError("INVALID_INPUT", "project_id is required with revision.")
            names = set(self.store.artifact_names(project_id, revision or self.store.latest_revision(project_id)))
            files = sorted(name for name in names if name in {"DESIGN.md", "MOTION.md", "PAGE.md"})
            if not files:
                raise CutlineError("NO_MATCH", "That revision has no compiled design documents. Select a direction first.")
            include_set = set(include or ["DESIGN.md", "MOTION.md", "PAGE.md"])
            payload: dict[str, Any] = {}
            for name in files:
                if name in include_set:
                    text = self.store.read(project_id, revision, name).decode("utf-8")
                    if len(text) > 20_000:
                        payload[name] = {
                            "truncated": True,
                            "handle": f"cutline://projects/{project_id}/revisions/{revision}/{name}",
                            "excerpt": text[:4000],
                        }
                    else:
                        payload[name] = text
            return payload
        if not all(value is not None for value in legacy_fields):
            raise CutlineError(
                "INVALID_INPUT",
                "The legacy call needs product, audience, action, before, after, direction and purpose.",
                recovery="Or pass project_id and revision for a selected plan.",
            )
        assert product and audience and action and before and after and direction and purpose
        return legacy_draft_brief(product, audience, action, before, after, direction, purpose)

    def find_directions(self, brief: str, section: str = "") -> dict[str, Any]:
        return legacy_find_directions(brief, section)

    def check_motion(self, **measurements: Any) -> dict[str, Any]:
        return legacy_check_motion(**measurements)

    # -- manifest ----------------------------------------------------------
    def catalog_manifest(self) -> dict[str, Any]:
        return catalog_manifest(self.catalog)


def _viewport(value: str | None) -> tuple[int, int]:
    if not value:
        return 1440, 900
    try:
        width_text, height_text = value.lower().split("x", 1)
        width, height = int(width_text), int(height_text)
    except ValueError as error:
        raise CutlineError("INVALID_INPUT", "viewport must look like 390x844") from error
    if not (240 <= width <= 4320 and 240 <= height <= 4320):
        raise CutlineError("INVALID_INPUT", "viewport dimensions must be between 240 and 4320")
    return width, height


def _public_query_text(intent: QueryIntent, section: SectionRole | None, purpose: Purpose | None) -> str:
    """Only normalized facet values cross the provider boundary."""
    values: list[str] = []
    for facet in ("product", "audience", "visitor_task", "feeling", "composition", "medium", "interaction"):
        values.extend(sorted(intent.facets.get(facet, set())))
    if section:
        values.append(section.value)
    if purpose:
        values.append(purpose.value)
    text = " ".join(dict.fromkeys(values))[:300]
    return text or "design reference"


def _is_shareable(name: str) -> bool:
    if name in PRIVATE_NAMES:
        return False
    if name in SHARE_ALLOWLIST:
        return True
    return bool(
        __import__("re").fullmatch(
            r"(DESIGN|MOTION|PAGE)-[a-z0-9-]+\.md|timeline-[a-z0-9-]+\.json|tokens-[a-z0-9-]+\.css",
            name,
        )
    )
