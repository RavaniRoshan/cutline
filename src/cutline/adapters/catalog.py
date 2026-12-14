"""Local catalogue: reviewable JSON records, a disposable FTS index and a fallback."""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from cutline.data import catalog_dir, catalog_version
from cutline.domain.models import (
    CutlineError,
    DirectionRecord,
    LicenseRecord,
    Purpose,
    RecipeRecord,
    ReferenceRecord,
    SectionRole,
    SiteRecord,
    StudyDefinition,
)
from cutline.domain.ranking import RankedReference, rank_references
from cutline.domain.vocabulary import QueryIntent

PUBLIC_SECTION_GATE = 8
PUBLIC_DOMAIN_GATE = 30
PUBLIC_LESSON_GATE = 60
PUBLIC_MOTION_GATE = 12


@dataclass(slots=True)
class CatalogCounts:
    original_studies: int = 0
    original_recipes: int = 0
    live_domains: int = 0
    live_lessons: int = 0
    visual_evidence: int = 0
    motion_observations: int = 0
    section_roles: int = 0
    offline_section_roles: int = 0
    industries: int = 0
    total_reference_records: int = 0
    original_lessons: int = 0
    directions: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "original_studies": self.original_studies,
            "original_recipes": self.original_recipes,
            "live_domains": self.live_domains,
            "live_lessons": self.live_lessons,
            "visual_evidence": self.visual_evidence,
            "motion_observations": self.motion_observations,
            "section_roles": self.section_roles,
            "offline_section_roles": self.offline_section_roles,
            "industries": self.industries,
            "total_reference_records": self.total_reference_records,
            "original_lessons": self.original_lessons,
            "directions": self.directions,
        }


@dataclass(slots=True)
class CatalogData:
    sites: dict[str, SiteRecord]
    sections: dict[str, ReferenceRecord]
    directions: dict[str, DirectionRecord]
    recipes: dict[str, RecipeRecord]
    licenses: dict[str, LicenseRecord]
    studies: dict[str, StudyDefinition]
    version: str
    custom_directions: dict[str, DirectionRecord] = field(default_factory=dict)

    def counts(self) -> CatalogCounts:
        live_sites = {
            site.id
            for site in self.sites.values()
            if site.source_kind.value in {"live_link", "provider_record"} and site.active
        }
        live_sections = [
            record
            for record in self.sections.values()
            if record.active and record.source.kind.value in {"live_link", "provider_record"}
        ]
        originals = [
            record
            for record in self.sections.values()
            if record.active and record.source.kind.value == "original"
        ]
        motion = [
            record
            for record in live_sections
            if record.motion.evidence.value in {"observed_dom", "observed_event", "sampled_frames"}
        ]
        return CatalogCounts(
            original_studies=len(self.studies),
            original_recipes=len(self.recipes),
            live_domains=len(live_sites),
            live_lessons=len(live_sections),
            visual_evidence=sum(1 for record in live_sections if record.rights.media in {"permitted", "original"}),
            motion_observations=len(motion),
            section_roles=len({record.section for record in live_sections}),
            offline_section_roles=len({record.section for record in originals}),
            industries=len(
                {
                    str(record.extensions.get("industry"))
                    for record in live_sections
                    if record.extensions.get("industry")
                }
            ),
            total_reference_records=len(self.sections),
            original_lessons=len(originals),
            directions=len(self.directions),
        )

    def public_collection_gate(self) -> dict[str, Any]:
        counts = self.counts()
        checks = {
            "live domains": (counts.live_domains, PUBLIC_DOMAIN_GATE),
            "live section lessons": (counts.live_lessons, PUBLIC_LESSON_GATE),
            "section roles": (counts.section_roles, PUBLIC_SECTION_GATE),
            "motion observations": (counts.motion_observations, PUBLIC_MOTION_GATE),
        }
        open_items = [f"{name}: {have}/{need}" for name, (have, need) in checks.items() if have < need]
        return {
            "status": "open" if open_items else "met",
            "open": open_items,
            "note": (
                "The offline original collection is complete and counted separately. "
                "The public live-reference collection is a development build until the listed gates are met."
            ),
        }


def _read_json_files(directory: Path) -> list[tuple[Path, dict[str, Any]]]:
    rows = []
    if not directory.exists():
        return rows
    for path in sorted(directory.glob("*.json")):
        try:
            rows.append((path, json.loads(path.read_text(encoding="utf-8"))))
        except json.JSONDecodeError as error:
            raise CutlineError("INVALID_INPUT", f"Malformed catalogue JSON in {path.name}: {error}") from error
    return rows


def load_catalog(directory: Path | None = None) -> CatalogData:
    base = directory or catalog_dir()
    sites: dict[str, SiteRecord] = {}
    for path, payload in _read_json_files(base / "sites"):
        try:
            site = SiteRecord.model_validate(payload)
        except Exception as error:
            raise CutlineError("INVALID_INPUT", f"Invalid site record {path.name}: {error}") from error
        if site.id in sites:
            raise CutlineError("INVALID_INPUT", f"Duplicate site ID {site.id}")
        sites[site.id] = site
    sections: dict[str, ReferenceRecord] = {}
    for path, payload in _read_json_files(base / "sections"):
        try:
            record = ReferenceRecord.model_validate(payload)
        except Exception as error:
            raise CutlineError("INVALID_INPUT", f"Invalid section record {path.name}: {error}") from error
        if record.id in sections:
            raise CutlineError("INVALID_INPUT", f"Duplicate section ID {record.id}")
        sections[record.id] = record
    directions: dict[str, DirectionRecord] = {}
    for path, payload in _read_json_files(base / "directions"):
        try:
            direction = DirectionRecord.model_validate(payload)
        except Exception as error:
            raise CutlineError("INVALID_INPUT", f"Invalid direction record {path.name}: {error}") from error
        directions[direction.id.value] = direction
    recipes: dict[str, RecipeRecord] = {}
    for path, payload in _read_json_files(base / "recipes"):
        try:
            recipe = RecipeRecord.model_validate(payload)
        except Exception as error:
            raise CutlineError("INVALID_INPUT", f"Invalid recipe record {path.name}: {error}") from error
        recipes[recipe.id] = recipe
    licenses: dict[str, LicenseRecord] = {}
    for path, payload in _read_json_files(base / "licenses"):
        try:
            license_record = LicenseRecord.model_validate(payload)
        except Exception as error:
            raise CutlineError("INVALID_INPUT", f"Invalid licence record {path.name}: {error}") from error
        licenses[license_record.id] = license_record
    studies: dict[str, StudyDefinition] = {}
    for path, payload in _read_json_files(base / "studies"):
        try:
            study = StudyDefinition.model_validate(payload)
        except Exception as error:
            raise CutlineError("INVALID_INPUT", f"Invalid study record {path.name}: {error}") from error
        studies[study.id] = study
    custom_directions: dict[str, DirectionRecord] = {}
    for path, payload in _read_json_files(custom_directions_dir()):
        try:
            custom_direction = DirectionRecord.model_validate(payload)
        except Exception as error:
            raise CutlineError("INVALID_INPUT", f"Invalid custom direction record {path.name}: {error}") from error
        slug = str(custom_direction.extensions.get("cutline.custom-slug") or path.stem)
        custom_directions[slug] = custom_direction
    data = CatalogData(
        sites,
        sections,
        directions,
        recipes,
        licenses,
        studies,
        catalog_version(),
        custom_directions=custom_directions,
    )
    validate_catalog(data)
    return data


def custom_directions_dir() -> Path:
    from cutline.paths import default_data_dir

    return default_data_dir() / "catalog" / "custom_directions"


def save_custom_direction(slug: str, record: DirectionRecord) -> Path:
    from cutline.paths import atomic_write_text, private_dir, safe_join

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", slug):
        raise CutlineError(
            "INVALID_INPUT",
            "Custom direction slug must be lowercase alphanumeric and hyphens (1-64 chars).",
        )
    directory = private_dir(custom_directions_dir())
    path = safe_join(directory, f"{slug}.json")
    atomic_write_text(path, record.model_dump_json(indent=2) + "\n")
    return path


def validate_catalog(data: CatalogData) -> list[str]:
    warnings: list[str] = []
    pages = {page.id: page for site in data.sites.values() for page in site.pages}
    for record in data.sections.values():
        page = pages.get(record.page_id)
        if page is None:
            raise CutlineError("INVALID_INPUT", f"Section {record.id} references missing page {record.page_id}")
        if page.site_id != record.site_id:
            raise CutlineError("INVALID_INPUT", f"Section {record.id} page does not belong to site {record.site_id}")
        if record.source.url and page.canonical_url and record.source.url.split("#")[0].rstrip("/") != page.canonical_url.rstrip("/"):
            warnings.append(f"Section {record.id} URL differs from its page canonical URL")
        if record.rights.expires_at and record.rights.expires_at.isoformat() < date.today().isoformat():
            warnings.append(f"Section {record.id} has expired media rights")
    for site in data.sites.values():
        for page in site.pages:
            if page.canonical_url and site.canonical_url and not page.canonical_url.startswith(site.canonical_url.rstrip("/")):
                warnings.append(f"Page {page.id} is not under its site's canonical URL")
    for direction in data.directions.values():
        if direction.example_study_id and direction.example_study_id not in data.studies:
            warnings.append(f"Direction {direction.id.value} names a missing example study")
    if len(data.directions) != 6:
        warnings.append(f"Expected six direction families, found {len(data.directions)}")
    fixtures = [record.id for record in data.sections.values() if record.source.kind.value == "original_fixture"]
    if fixtures:
        warnings.append(f"{len(fixtures)} synthetic fixture record(s) are excluded from real catalogue totals.")
    purposes = {study.purpose for study in data.studies.values()}
    for purpose in Purpose:
        if purpose not in purposes:
            warnings.append(f"No original study covers purpose {purpose.value}")
    return warnings


def catalog_manifest(data: CatalogData) -> dict[str, Any]:
    counts = data.counts()
    return {
        "schema_version": "1.0",
        "catalog_version": data.version,
        "counts": counts.as_dict(),
        "public_collection_gate": data.public_collection_gate(),
        "sources": {
            "original_studies": "catalog/studies",
            "original_lessons": "catalog/sections (source kind original)",
            "live_references": "catalog/sections (source kind live_link/provider_record)",
            "directions": "catalog/directions",
            "recipes": "catalog/recipes",
        },
        "note": "Counts are actual records. Authored examples are never counted as live references; synthetic fixtures are excluded.",
    }


# ---------------------------------------------------------------------------
# SQLite index
# ---------------------------------------------------------------------------


class CatalogIndex:
    """A disposable FTS5 index with a transparent in-memory fallback."""

    def __init__(self, data: CatalogData, path: Path | None = None) -> None:
        self.data = data
        self.path = path
        self.warning: str | None = None
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._removed = set(removals())
        if path and path.exists():
            try:
                self._conn = self._open_validated(path)
            except (sqlite3.Error, ValueError) as error:
                self.warning = f"Search index unavailable ({error}); using the deterministic in-memory fallback."
                self._conn = None

    def _open_validated(self, path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        conn.execute("PRAGMA foreign_keys = ON")
        meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
        if meta.get("catalog_version") != self.data.version:
            conn.close()
            raise ValueError("index is stale for this catalogue version")
        if int(meta.get("sections", -1)) + int(meta.get("removed", 0)) != len(self.data.sections):
            conn.close()
            raise ValueError("index record count does not match the catalogue")
        return conn

    @staticmethod
    def build(data: CatalogData, path: Path, *, removals_set: set[str] | None = None) -> dict[str, Any]:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_dir = Path(tempfile.mkdtemp(prefix=".cutline-index-", dir=path.parent))
        temp = temp_dir / "catalog.sqlite"
        removed = removals_set if removals_set is not None else set(removals())
        try:
            conn = sqlite3.connect(temp)
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript(
                """
                CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE sections (
                  id TEXT PRIMARY KEY, site_id TEXT NOT NULL, section TEXT NOT NULL,
                  active INTEGER NOT NULL, language TEXT NOT NULL, text TEXT NOT NULL
                );
                CREATE TABLE facets (facet TEXT NOT NULL, term TEXT NOT NULL, section_id TEXT NOT NULL,
                  FOREIGN KEY(section_id) REFERENCES sections(id));
                CREATE INDEX facets_lookup ON facets(facet, term, section_id);
                """
            )
            fts_available = True
            try:
                conn.execute("CREATE VIRTUAL TABLE fts_sections USING fts5(id UNINDEXED, text, tokenize='unicode61')")
            except sqlite3.OperationalError:
                fts_available = False
                conn.execute("CREATE TABLE fts_sections (id TEXT PRIMARY KEY, text TEXT NOT NULL)")
            count = 0
            for record in data.sections.values():
                if record.id in removed:
                    continue
                text = " ".join(
                    [
                        record.question,
                        record.lesson,
                        record.mechanism,
                        record.avoid_when,
                        record.takeaway or "",
                        " ".join(record.feeling),
                        " ".join(record.art),
                        " ".join(record.composition),
                        record.section.value,
                        " ".join(p.value for p in record.purpose),
                    ]
                )
                conn.execute(
                    "INSERT INTO sections VALUES (?,?,?,?,?,?)",
                    (record.id, record.site_id, record.section.value, int(record.active), record.language, text),
                )
                conn.execute("INSERT INTO fts_sections VALUES (?,?)", (record.id, text))
                facets = {
                    "audience": record.audience,
                    "purpose": [p.value for p in record.purpose],
                    "section": [record.section.value],
                    "composition": record.composition,
                    "medium": record.art,
                    "feeling": record.feeling,
                    "interaction": [record.motion.trigger],
                    "language": [record.language],
                }
                for facet, terms in facets.items():
                    for term in terms:
                        conn.execute("INSERT INTO facets VALUES (?,?,?)", (facet, term, record.id))
                count += 1
            conn.execute("INSERT INTO meta VALUES ('catalog_version', ?)", (data.version,))
            conn.execute("INSERT INTO meta VALUES ('sections', ?)", (str(count),))
            conn.execute("INSERT INTO meta VALUES ('removed', ?)", (str(len(removed)),))
            conn.execute("INSERT INTO meta VALUES ('fts5', ?)", ("1" if fts_available else "0",))
            conn.execute("INSERT INTO meta VALUES ('generated_by', 'cutline catalog build')")
            conn.commit()
            check = conn.execute("SELECT count(*) FROM sections").fetchone()[0]
            if check != count:
                raise ValueError("index count validation failed")
            conn.close()
            os.replace(temp, path)
            return {"path": str(path), "sections": count, "fts5": fts_available, "catalog_version": data.version}
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def candidate_ids(self, intent: QueryIntent, limit: int = 80) -> list[str] | None:
        if self._conn is None:
            return None
        safe = sorted(token for token in intent.tokens if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", token))
        if not safe:
            return None
        expression = " OR ".join(f'"{token}"' for token in safe[:12])
        try:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT id FROM fts_sections WHERE fts_sections MATCH ? LIMIT ?", (expression, limit)
                ).fetchall()
        except sqlite3.Error as error:
            self.warning = f"Search index query failed ({error}); using the deterministic fallback."
            return None
        return [row[0] for row in rows]

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None


def search_catalog(
    data: CatalogData,
    intent: QueryIntent,
    *,
    purpose: Purpose | None = None,
    section: SectionRole | None = None,
    limit: int = 4,
    index: CatalogIndex | None = None,
    debug: bool = False,
) -> tuple[list[RankedReference], list[str]]:
    removed = set(removals())
    records = [
        record
        for record in data.sections.values()
        if record.id not in removed and record.source.kind.value != "original_fixture"
    ]
    if index is not None:
        ids = index.candidate_ids(intent)
        if ids:
            shortlist = [record for record in records if record.id in set(ids)]
            # Always include one cross-industry original when the shortlist is thin.
            if len(shortlist) < max(4, limit):
                seen = {record.id for record in shortlist}
                shortlist.extend(record for record in records if record.id not in seen)
            records = shortlist
    results, warnings = rank_references(intent, records, purpose=purpose, section=section, limit=limit, debug=debug)
    if index and index.warning:
        warnings.append(index.warning)
    return results, warnings


# ---------------------------------------------------------------------------
# Removal workflow
# ---------------------------------------------------------------------------


def removals_path() -> Path:
    from cutline.paths import default_data_dir

    return default_data_dir() / "catalog" / "removals.json"


def removals() -> list[str]:
    path = removals_path()
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [str(item) for item in payload.get("removed", [])]
    except (json.JSONDecodeError, OSError):
        return []


def removal_plan(data: CatalogData, record_id: str) -> dict[str, Any]:
    record = data.sections.get(record_id)
    if not record:
        raise CutlineError("NO_MATCH", f"No catalogue record with ID {record_id}")
    dependents = sorted(
        name for name, study in data.studies.items() if record.study_id and record.study_id in name
    )
    index_entries = 1
    return {
        "id": record_id,
        "title": record.question,
        "source": record.source.url,
        "media_rights": record.rights.media,
        "dependent_studies": dependents,
        "index_entries": index_entries,
        "note": "Removal creates a local tombstone and excludes the record from search and new exports. Existing exported files are not modified.",
    }


def request_removal(record_id: str, *, apply: bool = False) -> dict[str, Any]:
    current = removals()
    if record_id not in current and apply:
        current.append(record_id)
        path = removals_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"removed": sorted(current)}, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
    return {"removed": sorted(current), "applied": apply and record_id in current}
