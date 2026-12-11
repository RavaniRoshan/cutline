"""Read-only access to packaged and repository catalogue data."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from cutline.domain.models import (
    Brief,
    DirectionId,
    DirectionRecord,
    RecipeRecord,
    ReferenceRecord,
    StudyDefinition,
    canonical_hash,
)


def package_assets_dir() -> Path:
    return Path(__file__).resolve().parent / "assets"


def repository_root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").exists() and (parent / "catalog").exists():
            return parent
    return None


def catalog_dir() -> Path:
    override = os.environ.get("CUTLINE_CATALOG_DIR")
    if override:
        path = Path(override).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"CUTLINE_CATALOG_DIR does not exist: {path}")
        return path
    repo = repository_root()
    if repo and (repo / "catalog" / "directions").exists():
        return repo / "catalog"
    packaged = package_assets_dir() / "catalog"
    if (packaged / "directions").exists():
        return packaged
    raise FileNotFoundError("No Cutline catalogue found")


@lru_cache(maxsize=1)
def load_directions() -> dict[str, DirectionRecord]:
    directions: dict[str, DirectionRecord] = {}
    for path in sorted((catalog_dir() / "directions").glob("*.json")):
        record = DirectionRecord.model_validate_json(path.read_text(encoding="utf-8"))
        directions[record.id.value] = record
    if len(directions) != 6:
        raise ValueError(f"expected six directions, found {len(directions)}")
    return directions


def get_direction(direction_id: str | DirectionId) -> DirectionRecord:
    key = direction_id.value if isinstance(direction_id, DirectionId) else direction_id
    try:
        return load_directions()[key]
    except KeyError as error:
        raise ValueError(f"unknown direction '{key}'") from error


@lru_cache(maxsize=1)
def load_studies() -> dict[str, StudyDefinition]:
    studies: dict[str, StudyDefinition] = {}
    for path in sorted((catalog_dir() / "studies").glob("*.json")):
        study = StudyDefinition.model_validate_json(path.read_text(encoding="utf-8"))
        studies[study.id] = study
    if not studies:
        raise ValueError("catalogue contains no original studies")
    return studies


def get_study(study_id: str) -> StudyDefinition:
    try:
        return load_studies()[study_id]
    except KeyError as error:
        raise ValueError(f"unknown study '{study_id}'") from error


@lru_cache(maxsize=1)
def load_recipes() -> dict[str, RecipeRecord]:
    directory = catalog_dir() / "recipes"
    recipes: dict[str, RecipeRecord] = {}
    if not directory.exists():
        return recipes
    for path in sorted(directory.glob("*.json")):
        recipe = RecipeRecord.model_validate_json(path.read_text(encoding="utf-8"))
        recipes[recipe.id] = recipe
    return recipes


@lru_cache(maxsize=1)
def load_references() -> dict[str, ReferenceRecord]:
    references: dict[str, ReferenceRecord] = {}
    directory = catalog_dir() / "sections"
    if not directory.exists():
        return references
    for path in sorted(directory.glob("*.json")):
        record = ReferenceRecord.model_validate_json(path.read_text(encoding="utf-8"))
        references[record.id] = record
    return references


@lru_cache(maxsize=1)
def catalog_version() -> str:
    """Hash only reviewed source data, not timestamps or machine paths."""
    payload: list[dict[str, Any]] = []
    for kind in ("directions", "studies", "recipes", "sections"):
        for path in sorted((catalog_dir() / kind).glob("*.json")):
            try:
                payload.append(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                payload.append({"path": path.name, "invalid": True})
    return canonical_hash(payload)[:16]


LEGACY_STUDY_LINKS: dict[str, list[dict[str, str]]] = {
    "signal": [
        {"url": "https://resend.com/", "look_for": "Pair a developer promise with a direct setup action.", "type": "hero developer onboarding", "name": "Resend"},
        {"url": "https://www.raycast.com/", "look_for": "Turn a familiar input device into a feature explanation.", "type": "feature interaction keyboard", "name": "Raycast"},
        {"url": "https://linear.app/", "look_for": "Use real work states to explain the product.", "type": "product workflow demo", "name": "Linear"},
    ],
    "plate": [
        {"url": "https://ciechanow.ski/mechanical-watch/", "look_for": "Connect one manipulation to one mechanical insight.", "type": "feature interactive diagram explainer", "name": "Mechanical Watch"},
        {"url": "https://pudding.cool/", "look_for": "Label each story by its subject so the visual has a clear purpose.", "type": "index editorial storytelling", "name": "The Pudding"},
        {"url": "https://stripe.com/", "look_for": "Consider how a scale indicator can frame an infrastructure story. Use verified figures only.", "type": "hero proof finance", "name": "Stripe"},
    ],
    "press": [
        {"url": "https://www.craft.do/", "look_for": "Show the same product applied to different everyday tasks.", "type": "feature gallery consumer", "name": "Craft"},
        {"url": "https://www.framer.com/", "look_for": "Put a working canvas beside the value proposition.", "type": "hero demo creative", "name": "Framer"},
        {"url": "https://www.tines.com/", "look_for": "Use a single product story to connect related capabilities.", "type": "product story workflow video", "name": "Tines"},
    ],
}


def study_brief(study: StudyDefinition, *, project_id: str | None = None, revision: int = 1) -> Brief:
    """Construct a validated brief from an authored study fixture."""
    return Brief.model_validate(
        {
            "schema_version": "1.0",
            "project_id": project_id or study.id,
            "revision": revision,
            "product": study.product,
            "summary": study.summary,
            "audience": study.audience,
            "visitor_doubt": study.visitor_doubt,
            "primary_action": study.primary_action.model_dump(),
            "headline": study.headline,
            "desired_feeling": study.desired_feeling,
            "avoid": study.avoid,
            "story": {
                "purpose": study.purpose.value,
                "before": study.before,
                "after": study.after,
                "evidence_kind": study.evidence_kind.value,
                "disclosure": study.disclosure,
            },
            "assets": [],
            "brand_locks": {},
            "constraints": {
                "language": "en",
                "motion": "auto",
                "existing_stack": "html",
                "remote_research": False,
                "max_extra_js_kib": 40,
            },
            "assumptions": ["Authored study fixture. Not evidence about a real product."],
        }
    )


BACKSTOP_BRIEF: dict[str, Any] = {
    "schema_version": "1.0",
    "project_id": "backstop-example",
    "revision": 1,
    "product": "Backstop",
    "summary": "Set an AI spending cap and explain when requests stop.",
    "audience": ["backend engineers", "platform teams"],
    "visitor_doubt": "Will another request cross the budget boundary?",
    "primary_action": {"label": "Read the example", "href": "#example"},
    "headline": "Put a ceiling on AI spend.",
    "desired_feeling": ["precise", "dependable"],
    "avoid": ["hype", "ambient movement"],
    "story": {
        "purpose": "limit",
        "before": "Agent requests",
        "after": "Budget reached",
        "evidence_kind": "illustrative",
        "disclosure": "Illustrative request sequence",
    },
    "assets": [],
    "brand_locks": {},
    "constraints": {
        "language": "en",
        "motion": "auto",
        "existing_stack": "html",
        "remote_research": False,
        "max_extra_js_kib": 40,
    },
    "assumptions": ["Use the inline example as the primary destination."],
}


def backstop_brief() -> Brief:
    return Brief.model_validate(BACKSTOP_BRIEF)
