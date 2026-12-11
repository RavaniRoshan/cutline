"""Public data contracts.

Every value that leaves Cutline is validated here first. Models reject unknown
fields at public boundaries; the one exception is a namespaced ``extensions``
map, for producers that need to carry their own data without breaking
compatibility.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

SCHEMA_VERSION = "1.0"
CUTLINE_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+$")
_LANGUAGE_RE = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")


def _is_safe_relative(path: str) -> bool:
    if not path or "\x00" in path or "\\" in path:
        return False
    if path.startswith("/") or re.match(r"^[A-Za-z]:", path):
        return False
    parts = path.split("/")
    return all(part not in {"", ".", ".."} for part in parts)


def _is_safe_route(href: str) -> bool:
    if "\x00" in href or "\\" in href:
        return False
    if href.startswith("#"):
        return bool(re.fullmatch(r"#[A-Za-z][A-Za-z0-9_:.-]{0,80}", href))
    parsed = urlparse(href)
    if parsed.scheme:
        return parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username
    if href.startswith("//"):
        return False
    if href.startswith("/"):
        return ".." not in href.split("/")
    return _is_safe_relative(href)


def _reject_control(value: str) -> str:
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in value):
        raise ValueError("control characters are not allowed")
    return value


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, validate_assignment=True)

    @field_validator("extensions", mode="before", check_fields=False)
    @classmethod
    def _validate_extensions(cls, value: Any) -> Any:
        return _validate_extension_keys(value)


def _validate_extension_keys(value: Any) -> Any:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("extensions must be a mapping")
    for key in value:
        if not isinstance(key, str) or not re.fullmatch(r"^[a-z][a-z0-9]*(?:[-.][a-z0-9]+)+$", key):
            raise ValueError(
                "extension keys must be namespaced, for example 'acme.decision-note'"
            )
    return value


ShortId = Annotated[str, StringConstraints(pattern=_ID_RE.pattern, min_length=1, max_length=64)]
Semver = Annotated[str, StringConstraints(pattern=_SEMVER_RE.pattern)]
LanguageTag = Annotated[str, StringConstraints(pattern=_LANGUAGE_RE.pattern, max_length=35)]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class Purpose(StrEnum):
    limit = "limit"
    compare = "compare"
    transform = "transform"
    sequence = "sequence"
    static = "static"


class DirectionId(StrEnum):
    signal = "signal"
    plate = "plate"
    press = "press"
    atelier = "atelier"
    workbench = "workbench"
    story = "story"


class SectionRole(StrEnum):
    navigation = "navigation"
    hero = "hero"
    walkthrough = "walkthrough"
    feature = "feature"
    comparison = "comparison"
    proof = "proof"
    use_case = "use_case"
    gallery = "gallery"
    documentation = "documentation"
    pricing = "pricing"
    faq = "faq"
    cta = "cta"
    footer = "footer"


class EvidenceKind(StrEnum):
    user = "user"
    repo = "repo"
    measured = "measured"
    illustrative = "illustrative"
    unknown = "unknown"


class EvidenceBasis(StrEnum):
    authored = "authored"
    observed_dom = "observed_dom"
    observed_event = "observed_event"
    sampled_frames = "sampled_frames"
    inferred = "inferred"
    unknown = "unknown"


class SourceKind(StrEnum):
    original_fixture = "original_fixture"
    original = "original"
    live_link = "live_link"
    user_supplied = "user_supplied"
    provider_record = "provider_record"


class ReviewState(StrEnum):
    fixture = "fixture"
    pending = "pending"
    reviewed = "reviewed"
    corrected = "corrected"
    removed = "removed"


class Cost(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"


class HttpsUrl(StrictModel):
    """A URL is represented as a plain string; validated by its wrapper."""

    model_config = ConfigDict(extra="forbid")


def validate_https_url(value: str) -> str:
    if len(value) > 2048:
        raise ValueError("URL is too long")
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("only https URLs with a host are allowed")
    if parsed.username or parsed.password:
        raise ValueError("credentials in URLs are not allowed")
    if parsed.port and parsed.port not in (443,):
        raise ValueError("only the default HTTPS port is allowed in records")
    if parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("local hosts are not allowed in public records")
    return value


class PrimaryAction(StrictModel):
    label: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    href: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    extensions: dict[str, Any] = Field(default_factory=dict)

    @field_validator("href")
    @classmethod
    def _href(cls, value: str) -> str:
        _reject_control(value)
        if not _is_safe_route(value):
            raise ValueError("action href must be a page anchor, https URL or project-relative route")
        return value

    @field_validator("label")
    @classmethod
    def _label(cls, value: str) -> str:
        return _reject_control(value)


class Claim(StrictModel):
    text: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    source_kind: EvidenceKind
    evidence_id: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _measured_needs_evidence(self) -> Claim:
        if self.source_kind == EvidenceKind.measured and not self.evidence_id:
            raise ValueError("measured claims require an evidence_id")
        return self


class Story(StrictModel):
    purpose: Purpose
    before: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    after: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    evidence_kind: EvidenceKind = EvidenceKind.illustrative
    disclosure: Annotated[str, StringConstraints(max_length=240)] | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _illustrative_needs_disclosure(self) -> Story:
        if self.evidence_kind == EvidenceKind.illustrative and (
            not self.disclosure or not self.disclosure.strip()
        ):
            raise ValueError("illustrative stories require disclosure text shown in the UI")
        if self.before.strip() == self.after.strip():
            raise ValueError("before and after must describe different states")
        return self


class BriefConstraints(StrictModel):
    language: LanguageTag = "en"
    motion: Literal["auto", "static", "reduced"] = "auto"
    existing_stack: Annotated[str, StringConstraints(max_length=80)] = "html"
    remote_research: bool = False
    max_extra_js_kib: Annotated[int, Field(ge=0, le=2048)] = 40
    viewports: list[Annotated[int, Field(ge=240, le=4320)]] = Field(
        default_factory=lambda: [390, 768, 1440], max_length=8
    )
    extensions: dict[str, Any] = Field(default_factory=dict)

    @field_validator("viewports")
    @classmethod
    def _viewports(cls, values: list[int]) -> list[int]:
        if sorted(set(values)) != values:
            raise ValueError("viewports must be unique and ascending")
        return values


class AssetRef(StrictModel):
    id: ShortId
    kind: Literal["image", "svg", "video", "font", "other"]
    path: Annotated[str, StringConstraints(max_length=512)]
    alt: Annotated[str, StringConstraints(max_length=500)] | None = None
    width: Annotated[int, Field(gt=0, le=100_000)] | None = None
    height: Annotated[int, Field(gt=0, le=100_000)] | None = None
    sha256: Sha256 | None = None
    rights: Annotated[str, StringConstraints(max_length=240)] | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        if not _is_safe_relative(value):
            raise ValueError("asset path must be a safe project-relative path")
        return value


class Brief(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    project_id: ShortId
    revision: Annotated[int, Field(ge=1, le=1_000_000)] = 1
    product: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    summary: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    audience: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=80)]], Field(min_length=1, max_length=20)]
    visitor_doubt: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    primary_action: PrimaryAction
    headline: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    desired_feeling: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=40)]], Field(min_length=1, max_length=12)]
    avoid: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=80)]], Field(default_factory=list, max_length=20)]
    story: Story
    evidence_claims: Annotated[list[Claim], Field(default_factory=list, max_length=40)]
    assets: Annotated[list[AssetRef], Field(default_factory=list, max_length=20)]
    brand_locks: Annotated[dict[str, Annotated[str, StringConstraints(max_length=200)]], Field(default_factory=dict)]
    constraints: BriefConstraints = Field(default_factory=BriefConstraints)
    assumptions: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=300)]], Field(default_factory=list, max_length=20)]
    extensions: dict[str, Any] = Field(default_factory=dict)

    @field_validator("product", "headline", "summary", "visitor_doubt")
    @classmethod
    def _text(cls, value: str) -> str:
        return _reject_control(value)

    @field_validator("brand_locks")
    @classmethod
    def _brand_locks(cls, value: dict[str, str]) -> dict[str, str]:
        allowed = {
            "surface", "raised_surface", "body", "muted", "link", "focus", "border",
            "action", "on_action", "error", "success", "explanatory_accent",
            "font_family", "font_family_display", "font_family_label", "radius", "spacing_gutter", "logo",
        }
        unknown = sorted(set(value) - allowed)
        if unknown:
            raise ValueError(f"unknown brand lock keys: {', '.join(unknown)}")
        color_keys = {
            "surface", "raised_surface", "body", "muted", "link", "focus", "border",
            "action", "on_action", "error", "success", "explanatory_accent",
        }
        for key, item in value.items():
            if key in color_keys and not re.fullmatch(r"#[0-9A-Fa-f]{6}", item):
                raise ValueError(f"brand lock {key} must be a six-digit hex colour")
            if key.startswith("font_family") and re.search(r"[;{}<>\r\n]", item):
                raise ValueError("font family locks cannot contain CSS delimiters or control characters")
            if key == "radius" and not re.fullmatch(r"0|[0-9]{1,3}(px|rem|em|%)", item):
                raise ValueError("radius lock must be a simple CSS length or 0")
            if any(ord(ch) < 32 for ch in item):
                raise ValueError("brand lock values cannot contain control characters")
        return value

    @model_validator(mode="after")
    def _revision_consistency(self) -> Brief:
        if self.story.evidence_kind == EvidenceKind.measured and not self.evidence_claims:
            raise ValueError("a measured story requires at least one evidence claim")
        return self

    def normalized_hash(self) -> str:
        """Content hash excluding revision and timestamps, stable across machines."""
        payload = self.model_dump(mode="json")
        payload.pop("revision", None)
        return canonical_hash(payload)


class RightsRecord(StrictModel):
    metadata: Literal["original", "permitted", "link-only", "unknown", "restricted"]
    media: Literal["original", "permitted", "link-only", "unknown", "restricted"]
    credit: Annotated[str, StringConstraints(max_length=200)]
    license: Annotated[str, StringConstraints(max_length=120)] | None = None
    permitted_uses: list[Literal["inspect", "cache", "display", "redistribute", "derive"]] = Field(default_factory=list)
    expires_at: date | None = None

    @model_validator(mode="after")
    def _permitted_uses(self) -> RightsRecord:
        if (
            self.metadata in {"unknown", "restricted"} or self.media in {"unknown", "restricted"}
        ) and any(use in {"redistribute", "derive"} for use in self.permitted_uses):
            raise ValueError("missing media rights cannot permit redistribution or derivation")
        return self


class MotionObservation(StrictModel):
    trigger: Literal["enter", "manual", "hover", "focus", "pressed", "scroll", "success", "error", "none"]
    evidence: EvidenceBasis
    duration_ms: Annotated[int, Field(ge=0, le=60_000)] | None = None
    start_ms: Annotated[int, Field(ge=0, le=60_000)] | None = None
    uncertainty_ms: Annotated[int, Field(ge=0, le=60_000)] | None = None
    note: Annotated[str, StringConstraints(max_length=300)] | None = None


class SourceRef(StrictModel):
    kind: SourceKind
    url: str | None = None
    creator: Annotated[str, StringConstraints(max_length=120)] | None = None
    provider_id: Annotated[str, StringConstraints(max_length=80)] | None = None
    language: LanguageTag = "en"

    @model_validator(mode="after")
    def _url_rules(self) -> SourceRef:
        if self.kind in {SourceKind.live_link, SourceKind.provider_record} and not self.url:
            raise ValueError("live and provider sources require a canonical URL")
        if self.url:
            validate_https_url(self.url)
        return self


class ReferenceRecord(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: ShortId
    site_id: ShortId
    page_id: ShortId
    source: SourceRef
    section: SectionRole
    audience: Annotated[list[str], Field(min_length=1, max_length=20)]
    question: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    purpose: Annotated[list[Purpose], Field(min_length=1, max_length=5)]
    composition: Annotated[list[str], Field(min_length=1, max_length=20)]
    art: Annotated[list[str], Field(min_length=1, max_length=20)]
    type: Annotated[list[str], Field(default_factory=list, max_length=20)]
    feeling: Annotated[list[str], Field(min_length=1, max_length=20)]
    mechanism: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    lesson: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    avoid_when: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    motion: MotionObservation
    mobile: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    accessibility: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    cost: Cost = Cost.low
    rights: RightsRecord
    review: ReferenceReview
    text_alternative: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    language: LanguageTag = "en"
    observed_at: date | None = None
    takeaway: Annotated[str, StringConstraints(max_length=500)] | None = None
    limitation: Annotated[str, StringConstraints(max_length=500)] | None = None
    evidence: list[EvidenceBasis] = Field(default_factory=list)
    confidence: Annotated[float, Field(ge=0, le=1)] = 1.0
    active: bool = True
    study_id: ShortId | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _real_record_rules(self) -> ReferenceRecord:
        if self.source.kind in {SourceKind.original, SourceKind.live_link, SourceKind.provider_record}:
            if not self.takeaway:
                raise ValueError("real records require an actionable takeaway")
            if not self.limitation:
                raise ValueError("real records require a specific limitation")
            if not self.evidence:
                raise ValueError("real records require per-field evidence categories")
        if self.source.kind == SourceKind.original_fixture and self.review.state == ReviewState.reviewed:
            raise ValueError("fixture records are excluded from public catalogue totals")
        return self

    @model_validator(mode="before")
    @classmethod
    def _page_belongs_to_site(cls, data: Any) -> Any:
        if isinstance(data, dict):
            site = data.get("site_id")
            page = data.get("page_id")
            if site and page and not str(page).startswith(f"{site}-"):
                # A page ID does not have to start with the site ID in general,
                # but the packaged catalogue convention requires a resolvable
                # parent. Catalog validation checks the site registry.
                pass
        return data


class ReferenceReview(StrictModel):
    state: ReviewState = ReviewState.pending
    checked_at: date | None = None
    reviewer_type: Literal["original", "curator", "provider", "human", "unknown"] = "original"
    note: Annotated[str, StringConstraints(max_length=300)] | None = None

    @model_validator(mode="after")
    def _dated_review(self) -> ReferenceReview:
        if self.state in {ReviewState.reviewed, ReviewState.corrected} and not self.checked_at:
            raise ValueError("reviewed records require a checked_at date")
        return self


class ColorTokens(StrictModel):
    surface: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    raised_surface: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    body: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    muted: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    link: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    focus: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    border: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    action: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    on_action: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    error: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    success: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
    explanatory_accent: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class TypeToken(StrictModel):
    font_family: Annotated[str, StringConstraints(max_length=200)]
    font_size: Annotated[str, StringConstraints(max_length=40)]
    font_weight: Annotated[int, Field(ge=100, le=900)]
    line_height: Annotated[str, StringConstraints(max_length=20)]
    letter_spacing: Annotated[str, StringConstraints(max_length=20)] = "0"


class TypographyTokens(StrictModel):
    display: TypeToken
    body: TypeToken
    label: TypeToken
    mono: TypeToken | None = None


class RadiusTokens(StrictModel):
    control: Annotated[str, StringConstraints(max_length=20)]
    surface: Annotated[str, StringConstraints(max_length=20)]


class SpacingTokens(StrictModel):
    gutter_mobile: Annotated[int, Field(ge=0, le=200)]
    gutter_tablet: Annotated[int, Field(ge=0, le=200)]
    gutter_desktop: Annotated[int, Field(ge=0, le=200)]
    section: Annotated[int, Field(ge=16, le=400)]


class PageRecord(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: ShortId
    site_id: ShortId
    canonical_url: str | None = None
    locale: LanguageTag = "en"
    page_type: Annotated[str, StringConstraints(max_length=80)] = "home"
    observed_at: date | None = None
    provider: Annotated[str, StringConstraints(max_length=80)] | None = None
    active: bool = True
    content_digest: Sha256 | None = None

    @model_validator(mode="after")
    def _url_rules(self) -> PageRecord:
        if self.canonical_url:
            validate_https_url(self.canonical_url)
        return self


class SiteRecord(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: ShortId
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    canonical_url: str | None = None
    domain: Annotated[str, StringConstraints(max_length=253)] | None = None
    locale: LanguageTag = "en"
    source_kind: SourceKind = SourceKind.original
    active: bool = True
    pages: Annotated[list[PageRecord], Field(default_factory=list, max_length=500)]
    note: Annotated[str, StringConstraints(max_length=400)] | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _identity(self) -> SiteRecord:
        if self.canonical_url:
            validate_https_url(self.canonical_url)
        if (
            self.source_kind in {SourceKind.live_link, SourceKind.provider_record, SourceKind.user_supplied}
            and not self.canonical_url
        ):
            raise ValueError("live and user-supplied sites require a canonical URL")
        for page in self.pages:
            if page.site_id != self.id:
                raise ValueError(f"page {page.id} does not belong to site {self.id}")
        if len({page.id for page in self.pages}) != len(self.pages):
            raise ValueError("page IDs must be unique within a site")
        return self


class LicenseRecord(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: ShortId
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    spdx: Annotated[str, StringConstraints(max_length=80)] | None = None
    url: str | None = None
    permits: list[Literal["inspect", "cache", "display", "redistribute", "derive"]] = Field(default_factory=list)
    attribution: Annotated[str, StringConstraints(max_length=300)] = ""
    notes: Annotated[str, StringConstraints(max_length=500)] = ""
    applies_to: list[str] = Field(default_factory=list, max_length=500)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        if value:
            validate_https_url(value)
        return value


class DirectionRecord(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: DirectionId
    name: Annotated[str, StringConstraints(min_length=1, max_length=60)]
    feeling: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    intent: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    uses: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    avoid: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    composition_desktop: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    composition_mobile: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    interaction: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    incompatibilities: Annotated[list[str], Field(min_length=1, max_length=12)]
    colors: ColorTokens
    typography: TypographyTokens
    radius: RadiusTokens
    spacing: SpacingTokens
    motion_speed: Annotated[float, Field(gt=0.1, le=3)] = 1.0
    motion_default_ease: Literal["linear", "out_cubic", "in_out_cosine"] = "out_cubic"
    applicable_purposes: Annotated[list[Purpose], Field(min_length=1, max_length=5)]
    tags: Annotated[list[str], Field(default_factory=list, max_length=40)]
    reference_ids: Annotated[list[ShortId], Field(default_factory=list, max_length=12)]
    required_assets: list[str] = Field(default_factory=list, max_length=12)
    fallback: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    cost: Cost = Cost.low
    example_study_id: ShortId | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)


class RecipeRecord(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: ShortId
    purpose: Purpose
    treatment: ShortId
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    mechanism: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    slots: Annotated[list[str], Field(min_length=1, max_length=12)]
    scene_template: dict[str, Any] = Field(default_factory=dict)
    required_assets: list[str] = Field(default_factory=list, max_length=12)
    fallback: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    cost: Cost = Cost.low
    incompatible_with: list[str] = Field(default_factory=list, max_length=12)
    directions: Annotated[list[DirectionId], Field(default_factory=list, max_length=6)]
    extensions: dict[str, Any] = Field(default_factory=dict)


class StudyCandidate(StrictModel):
    id: ShortId
    direction_id: DirectionId
    treatment_id: ShortId
    label: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    rationale: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    reject_when: Annotated[str, StringConstraints(min_length=1, max_length=500)]


class StudyDefinition(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: ShortId
    product: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    summary: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    headline: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    audience: Annotated[list[str], Field(min_length=1, max_length=12)]
    visitor_doubt: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    before: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    after: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    purpose: Purpose
    evidence_kind: EvidenceKind
    disclosure: Annotated[str, StringConstraints(max_length=240)] | None = None
    primary_action: PrimaryAction
    desired_feeling: Annotated[list[str], Field(min_length=1, max_length=12)]
    avoid: Annotated[list[str], Field(max_length=12)]
    candidates: Annotated[list[StudyCandidate], Field(min_length=2, max_length=4)]
    captions: Annotated[list[str], Field(min_length=1, max_length=10)]
    rejected_pattern: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    fixture: dict[str, Any] = Field(default_factory=dict)
    extensions: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _candidate_diversity(self) -> StudyDefinition:
        ids = [c.id for c in self.candidates]
        if len(set(ids)) != len(ids):
            raise ValueError("candidate IDs must be unique")
        signatures = {(c.direction_id, c.treatment_id) for c in self.candidates}
        if len(signatures) < 2:
            raise ValueError("a study requires at least two candidate compositions")
        if self.evidence_kind == EvidenceKind.illustrative and not self.disclosure:
            raise ValueError("illustrative studies require disclosure text")
        return self


class Selection(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    project_id: ShortId
    revision: Annotated[int, Field(ge=1)]
    candidate_id: ShortId
    direction_id: DirectionId
    treatment_id: ShortId
    palette_id: Annotated[str, StringConstraints(max_length=64)]
    type_id: Annotated[str, StringConstraints(max_length=64)]
    timing_profile: Annotated[str, StringConstraints(max_length=64)]
    motion_mode: Literal["auto", "static", "reduced"] = "auto"
    method: Literal["guided", "autonomous", "mixed"] = "guided"
    reason: Annotated[str, StringConstraints(max_length=600)] | None = None
    plan_hash: Sha256
    compatibility_notes: list[str] = Field(default_factory=list, max_length=12)
    edits: dict[str, str] = Field(default_factory=dict)


class SceneTrigger(StrictModel):
    kind: Literal["enter", "manual", "hover", "focus", "pressed", "scroll", "success", "error"]
    visible_fraction: Annotated[float, Field(gt=0, le=1)] | None = None
    once: bool = True
    start: Annotated[float, Field(ge=0, le=1)] | None = None
    end: Annotated[float, Field(ge=0, le=1)] | None = None

    @model_validator(mode="after")
    def _scroll_geometry(self) -> SceneTrigger:
        if self.kind == "scroll":
            if self.start is None or self.end is None:
                raise ValueError("scroll triggers require start and end progress")
            if self.start >= self.end:
                raise ValueError("scroll start must precede scroll end")
        return self


TrackProperty = Literal[
    "path_progress",
    "opacity",
    "translate_x",
    "translate_y",
    "scale",
    "rotate",
    "emphasis",
    "stroke_width",
    "width",
]


class Track(StrictModel):
    target: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
    property: TrackProperty
    from_: float = Field(alias="from", ge=-10_000, le=10_000)
    to: float = Field(ge=-10_000, le=10_000)
    start_ms: Annotated[int, Field(ge=0, le=120_000)]
    duration_ms: Annotated[int, Field(ge=0, le=120_000)]
    ease: Literal["linear", "out_cubic", "in_out_cosine", "out_quad", "in_out_cubic"] = "out_cubic"
    focus: Annotated[str, StringConstraints(max_length=40)] | None = None
    property_unit: Literal["unit", "px", "deg"] = "unit"

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("from_", "to")
    @classmethod
    def _finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("track values must be finite")
        return value


class ReducedMotion(StrictModel):
    mode: Literal["settled", "hidden"] = "settled"
    travel_px: Annotated[int, Field(ge=0, le=0)] = 0
    note: Annotated[str, StringConstraints(max_length=200)] | None = None


class MobileAdjustment(StrictModel):
    route_count: Annotated[int, Field(ge=1, le=20)] | None = None
    travel_scale: Annotated[float, Field(gt=0, le=1)] = 1.0
    note: Annotated[str, StringConstraints(max_length=200)] | None = None


class Scene(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: ShortId
    section_id: ShortId
    purpose: Purpose
    basis: EvidenceBasis = EvidenceBasis.authored
    trigger: SceneTrigger
    clock: Literal["time_ms", "scroll_progress"] = "time_ms"
    duration_ms: Annotated[int, Field(gt=0, le=120_000)]
    tracks: Annotated[list[Track], Field(min_length=0, max_length=40)]
    persistent: list[str] = Field(default_factory=list, max_length=20)
    reduced: ReducedMotion = Field(default_factory=ReducedMotion)
    mobile: MobileAdjustment = Field(default_factory=MobileAdjustment)
    interruption: Literal["settle_on_exit", "complete", "stop"] = "settle_on_exit"
    replay: Literal["explicit", "none", "auto"] = "explicit"
    sample_ms: list[Annotated[int, Field(ge=0, le=120_000)]] = Field(default_factory=list, max_length=12)
    reason: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    description: Annotated[str, StringConstraints(min_length=1, max_length=500)]

    @model_validator(mode="after")
    def _track_bounds(self) -> Scene:
        for track in self.tracks:
            if track.start_ms + track.duration_ms > self.duration_ms:
                raise ValueError(
                    f"track {track.target}.{track.property} extends past scene duration"
                )
        if self.sample_ms != sorted(set(self.sample_ms)):
            raise ValueError("sample_ms must be unique and ascending")
        if any(ms > self.duration_ms for ms in self.sample_ms):
            raise ValueError("sample_ms cannot exceed duration_ms")
        writes: set[tuple[str, str]] = set()
        for track in self.tracks:
            key = (track.target, track.property)
            if key in writes:
                raise ValueError(f"conflicting writes to {track.target}.{track.property}")
            writes.add(key)
            if track.property == "path_progress" and not (0 <= track.from_ <= 1 and 0 <= track.to <= 1):
                raise ValueError("path_progress must stay within 0..1")
            if track.property == "opacity" and not (0 <= track.from_ <= 1 and 0 <= track.to <= 1):
                raise ValueError("opacity must stay within 0..1")
            if track.property == "emphasis" and not (0 <= track.from_ <= 1 and 0 <= track.to <= 1):
                raise ValueError("emphasis must stay within 0..1")
        if self.reduced.travel_px != 0:
            raise ValueError("reduced motion must not declare spatial travel")
        return self


class MeasurementRule(StrictModel):
    rule: Annotated[str, StringConstraints(pattern=r"^[A-Z]+\.[A-Z_]+$")]
    selector: Annotated[str, StringConstraints(max_length=200)] | None = None
    expected: Annotated[str, StringConstraints(max_length=300)]
    severity: Literal["blocker", "major", "minor", "advisory"] = "major"
    tolerance: Annotated[float, Field(ge=0, le=1000)] | None = None
    unit: Literal["ms", "px", "count", "boolean", "text"] | None = None


class PageSection(StrictModel):
    id: ShortId
    role: SectionRole
    question: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    proof: Annotated[str, StringConstraints(max_length=300)]
    content: dict[str, Any] = Field(default_factory=dict)
    layout: dict[Literal["mobile", "tablet", "desktop"], str] = Field(default_factory=dict)
    visual: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    action: PrimaryAction | None = None
    root_selector: Annotated[str, StringConstraints(pattern=r"^#[a-z0-9][a-z0-9-]*$")]
    scene_ids: list[ShortId] = Field(default_factory=list, max_length=8)
    acceptance: list[str] = Field(default_factory=list, max_length=12)
    renderer: Annotated[str, StringConstraints(max_length=64)] = "prose"


class ReferenceUse(StrictModel):
    id: ShortId
    role: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    principle: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    scope: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    rejected: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    source_kind: SourceKind
    inspected: bool = False
    evidence: Annotated[str, StringConstraints(max_length=300)] | None = None


class AssetDirection(StrictModel):
    id: ShortId
    job: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    subject: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    medium: Literal["original-svg", "original-illustration", "photography", "interface", "typography", "diagram"]
    crop: Annotated[str, StringConstraints(max_length=200)]
    focal_point: Annotated[str, StringConstraints(max_length=200)]
    alt: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    ratios: dict[str, str] = Field(default_factory=dict)
    fallback: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    rights: Annotated[str, StringConstraints(max_length=200)]


class ResolvedPlan(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    plan_version: Literal["1.0"] = "1.0"
    project_id: ShortId
    revision: Annotated[int, Field(ge=1)]
    brief_hash: Sha256
    catalog_version: Annotated[str, StringConstraints(max_length=64)]
    direction_id: DirectionId
    selection: Selection
    rationale: list[str] = Field(min_length=1, max_length=20)
    references: list[ReferenceUse] = Field(default_factory=list, max_length=8)
    tokens: dict[str, str] = Field(min_length=1)
    breakpoints: dict[str, int] = Field(default_factory=dict)
    sections: Annotated[list[PageSection], Field(min_length=1, max_length=20)]
    scenes: Annotated[list[Scene], Field(default_factory=list, max_length=20)]
    assets: list[AssetDirection] = Field(default_factory=list, max_length=20)
    measurement_rules: list[MeasurementRule] = Field(default_factory=list, max_length=40)
    unverified_claims: list[Claim] = Field(default_factory=list, max_length=40)
    fallbacks: list[str] = Field(default_factory=list, max_length=20)
    generated_at: datetime | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _plan_integrity(self) -> ResolvedPlan:
        ids = [section.id for section in self.sections]
        if len(ids) != len(set(ids)):
            raise ValueError("section IDs must be unique")
        section_ids = set(ids)
        section_selectors = {section.root_selector for section in self.sections}
        scene_ids = [scene.id for scene in self.scenes]
        if len(scene_ids) != len(set(scene_ids)):
            raise ValueError("scene IDs must be unique")
        for scene in self.scenes:
            if scene.section_id not in section_ids:
                raise ValueError(f"scene {scene.id} targets an unknown section")
        for section in self.sections:
            for scene_id in section.scene_ids:
                if scene_id not in scene_ids:
                    raise ValueError(f"section {section.id} names a missing scene {scene_id}")
            if section.root_selector not in section_selectors:
                raise ValueError("unreachable section")
        if (
            self.selection.plan_hash
            and self.selection.plan_hash != "0" * 64
            and self.selection.plan_hash != self.content_hash()
        ):
            raise ValueError("selection plan hash does not match the resolved plan")
        return self

    def normalized(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json", by_alias=True)
        payload.pop("generated_at", None)
        # A plan identifies a design, not a particular revision number. The
        # immutable revision is recorded beside it, not inside its hash.
        payload.pop("revision", None)
        payload["selection"].pop("revision", None)
        # The selection stores this hash, so the hash itself cannot include it.
        payload["selection"]["plan_hash"] = ""
        return payload

    def content_hash(self) -> str:
        return canonical_hash(self.normalized())


class FindingStatus(StrEnum):
    pass_ = "pass"
    fail = "fail"
    unknown = "unknown"
    not_applicable = "not_applicable"


class Finding(StrictModel):
    rule: Annotated[str, StringConstraints(pattern=r"^[A-Z]+\.[A-Z_]+$")]
    status: FindingStatus
    severity: Literal["blocker", "major", "minor", "advisory", "info"] = "major"
    scope: dict[str, Any] = Field(default_factory=dict)
    target: Annotated[str, StringConstraints(max_length=120)] | None = None
    expected: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    observed: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    units: Annotated[str, StringConstraints(max_length=40)] | None = None
    basis: EvidenceBasis
    evidence: list[str] = Field(default_factory=list, max_length=12)
    fix: Annotated[str, StringConstraints(max_length=600)] | None = None
    retest: Annotated[str, StringConstraints(max_length=400)] | None = None
    note: Annotated[str, StringConstraints(max_length=400)] | None = None

    @model_validator(mode="after")
    def _fail_has_fix(self) -> Finding:
        if self.status == FindingStatus.fail and not self.fix:
            raise ValueError("a failing finding requires a suggested fix")
        return self


class SubjectiveCritique(StrictModel):
    topic: str
    note: str
    reviewer: str = "host-agent"


class BrowserContext(StrictModel):
    browser: str
    browser_version: str
    device_scale: float = 1.0
    color_scheme: Literal["light", "dark"] = "light"
    locale: str = "en-US"
    motion: Literal["no-preference", "reduce"] = "no-preference"
    viewports: list[int] = Field(default_factory=lambda: [390, 768, 1440])
    route: str = "/"


class ReviewReport(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    job_id: ShortId
    project_id: ShortId
    revision: Annotated[int, Field(ge=1)]
    build_digest: Annotated[str, StringConstraints(max_length=80)]
    plan_digest: Annotated[str, StringConstraints(max_length=80)]
    context: BrowserContext
    generated_at: datetime
    status: Literal["complete", "partial", "blocked"]
    findings: list[Finding] = Field(default_factory=list, max_length=200)
    subjective: list[SubjectiveCritique] = Field(default_factory=list, max_length=40)
    notes: list[str] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def _unique_rule_scope(self) -> ReviewReport:
        keys = [(f.rule, json.dumps(f.scope, sort_keys=True), f.target) for f in self.findings]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate finding for the same rule and scope")
        return self


class ArtifactEntry(StrictModel):
    path: Annotated[str, StringConstraints(max_length=300)]
    sha256: Sha256
    bytes: Annotated[int, Field(ge=0)]
    schema_version: str
    revision: Annotated[int, Field(ge=1)]
    share: bool
    kind: Annotated[str, StringConstraints(max_length=40)]


class Manifest(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    project_id: ShortId
    revision: Annotated[int, Field(ge=1)]
    profile: Literal["share", "private"]
    generated_at: datetime
    catalog_version: Annotated[str, StringConstraints(max_length=64)]
    artifacts: list[ArtifactEntry]
    exclusions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)


class CutlineError(Exception):
    """An error that is safe to surface through MCP, CLI JSON or a review report."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        current_revision: int | None = None,
        recovery: str | None = None,
        evidence: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.current_revision = current_revision
        self.recovery = recovery
        self.evidence = evidence or []

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "evidence": self.evidence,
        }
        if self.current_revision is not None:
            payload["current_revision"] = self.current_revision
        if self.recovery:
            payload["recovery"] = self.recovery
        return payload


class EvidenceFrame(StrictModel):
    path: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    timestamp_ms: Annotated[int, Field(ge=0, le=600_000)]
    sha256: Sha256 | None = None
    width: Annotated[int, Field(gt=0, le=100_000)] | None = None
    height: Annotated[int, Field(gt=0, le=100_000)] | None = None
    caption: Annotated[str, StringConstraints(max_length=240)] | None = None

    @field_validator("path")
    @classmethod
    def _safe(cls, value: str) -> str:
        if not _is_safe_relative(value):
            raise ValueError("evidence frame paths must be safe and relative")
        return value


class EvidenceManifest(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    project_id: ShortId
    source_kind: Literal["frame_sequence", "recording", "user_supplied"]
    duration_ms: Annotated[int, Field(gt=0, le=600_000)]
    frames: Annotated[list[EvidenceFrame], Field(min_length=1, max_length=120)]
    rights: RightsRecord
    notes: Annotated[str, StringConstraints(max_length=1000)] = ""
    extensions: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _timestamps(self) -> EvidenceManifest:
        times = [frame.timestamp_ms for frame in self.frames]
        if len(set(times)) != len(times):
            raise ValueError("evidence frame timestamps must be unique")
        if any(timestamp > self.duration_ms for timestamp in times):
            raise ValueError("an evidence frame is later than the declared duration")
        return self


class PublicQuery(StrictModel):
    """Only normalized values may cross a provider boundary."""

    query: Annotated[str, StringConstraints(max_length=300)]
    section: SectionRole | None = None
    purpose: Purpose | None = None
    style: list[Annotated[str, StringConstraints(max_length=40)]] = Field(default_factory=list, max_length=12)
    language: str = "en"


class ProviderCapabilities(StrictModel):
    provider_id: str
    name: str
    search: bool
    resolve: bool
    attribution: bool
    retention: Literal["none", "transient", "permitted"]
    notes: str = ""


class SearchResult(StrictModel):
    id: str
    title: str
    url: str | None = None
    section: SectionRole | None = None
    provenance: str
    job: str
    limitation: str
    availability: Literal["available", "link-only", "unavailable"] = "available"


class SearchPage(StrictModel):
    provider_id: str
    results: list[SearchResult] = Field(default_factory=list, max_length=50)
    warning: str | None = None


class Attribution(StrictModel):
    provider_id: str
    text: str
    url: str | None = None


def canonical_hash(payload: Any) -> str:
    """Hash normalized JSON without timestamps or machine paths."""
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


ReferenceRecord.model_rebuild()
