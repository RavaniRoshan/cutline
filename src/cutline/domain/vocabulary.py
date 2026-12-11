"""Controlled vocabulary and deterministic query parsing.

Search is lexical and explainable. A term either matches a facet value, a
synonym of one, or it contributes nothing. Negations become hard preferences
before ranking, never a hidden score adjustment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from cutline.domain.models import Purpose, SectionRole

FACETS: dict[str, dict[str, object]] = {
    "audience": {
        "label": "Audience",
        "values": [
            "developer",
            "designer",
            "operator",
            "buyer",
            "learner",
            "consumer",
            "visitor",
            "enterprise-evaluator",
        ],
    },
    "product": {
        "label": "Product",
        "values": [
            "developer-tool",
            "ai-infrastructure",
            "b2b-saas",
            "consumer-app",
            "publication",
            "studio",
            "e-commerce",
            "education",
            "professional-service",
        ],
    },
    "section": {
        "label": "Section",
        "values": [role.value for role in SectionRole],
    },
    "visitor_task": {
        "label": "Visitor task",
        "values": ["understand", "compare", "trust", "inspect", "calculate", "try", "buy", "contact", "explore"],
    },
    "purpose": {"label": "Purpose", "values": [purpose.value for purpose in Purpose]},
    "composition": {
        "label": "Composition",
        "values": [
            "split",
            "centered",
            "editorial-column",
            "full-bleed",
            "modular-grid",
            "annotated-object",
            "list-detail",
            "horizontal-bands",
        ],
    },
    "medium": {
        "label": "Visual medium",
        "values": [
            "real-interface",
            "original-illustration",
            "photo",
            "diagram",
            "code",
            "map",
            "chart",
            "typography",
            "video",
            "3d",
        ],
    },
    "feeling": {
        "label": "Feeling",
        "values": [
            "precise",
            "dependable",
            "calm",
            "curious",
            "playful",
            "bold",
            "intimate",
            "luxurious",
            "urgent",
            "contemplative",
        ],
    },
    "surface": {
        "label": "Surface",
        "values": ["matte", "high-contrast", "paper", "grain", "translucent", "flat-color", "photographic", "monochrome"],
    },
    "interaction": {
        "label": "Interaction",
        "values": ["reveal", "scrub", "state-swap", "disclosure", "hover", "focus", "drag", "stepper", "filter", "pointer-response", "none"],
    },
    "motion_role": {
        "label": "Motion role",
        "values": ["explain-cause", "orient", "acknowledge-input", "maintain-continuity", "create-anticipation", "decorate"],
    },
    "constraint": {
        "label": "Constraint",
        "values": ["mobile-first", "low-bandwidth", "no-js", "reduced-motion", "keyboard", "touch", "rtl", "limited-assets"],
    },
}

SYNONYMS: dict[str, set[str]] = {
    # Audience
    "backend": {"developer"},
    "backend-engineer": {"developer"},
    "engineer": {"developer"},
    "engineering": {"developer"},
    "programmer": {"developer"},
    "dev": {"developer"},
    "developer-tool": {"developer"},
    "designer": {"designer"},
    "design": {"designer"},
    "ops": {"operator"},
    "operator": {"operator"},
    "team-lead": {"buyer", "operator"},
    "manager": {"buyer"},
    "student": {"learner"},
    "beginner": {"learner"},
    "customer": {"consumer"},
    "shopper": {"consumer"},
    # Product
    "api": {"developer-tool"},
    "sdk": {"developer-tool"},
    "cli": {"developer-tool"},
    "terminal": {"developer-tool"},
    "open-source": {"developer-tool"},
    "ai": {"ai-infrastructure"},
    "llm": {"ai-infrastructure"},
    "saas": {"b2b-saas"},
    "app": {"consumer-app"},
    "mobile-app": {"consumer-app"},
    "magazine": {"publication"},
    "editorial": {"publication", "contemplative"},
    "agency": {"studio"},
    "portfolio": {"studio"},
    "shop": {"e-commerce"},
    "store": {"e-commerce"},
    "course": {"education"},
    "consultancy": {"professional-service"},
    "workshop": {"professional-service"},
    "restaurant": {"professional-service"},
    # Section
    "homepage": {"hero"},
    "landing": {"hero"},
    "above-the-fold": {"hero"},
    "header": {"navigation"},
    "menu": {"navigation"},
    "nav": {"navigation"},
    "demo": {"walkthrough"},
    "simulator": {"walkthrough"},
    "pricing-table": {"pricing"},
    "contact": {"cta"},
    "hero": {"hero"},
    "feature": {"feature"},
    "features": {"feature"},
    "proof": {"proof"},
    "testimonial": {"proof"},
    "gallery": {"gallery"},
    "docs": {"documentation"},
    "footer": {"footer"},
    "faq": {"faq"},
    "comparison": {"comparison"},
    "use-case": {"use_case"},
    # Visitor task
    "try": {"try"},
    "demo-it": {"try"},
    "evaluate": {"compare", "trust"},
    "understand": {"understand"},
    "learn": {"understand"},
    "verify": {"trust"},
    "calculate": {"calculate"},
    "buy": {"buy"},
    "purchase": {"buy"},
    "contact-us": {"contact"},
    # Purpose
    "budget": {"limit"},
    "cap": {"limit"},
    "ceiling": {"limit"},
    "throttle": {"limit"},
    "quota": {"limit"},
    "checkpoint": {"limit"},
    "spend": {"limit"},
    "spending": {"limit"},
    "stops": {"limit"},
    "stop": {"limit"},
    "stopping": {"limit"},
    "limits": {"limit"},
    "limited": {"limit"},
    "rate-limit": {"limit"},
    "privacy": {"trust"},
    "private": {"trust", "intimate"},
    "secure": {"trust"},
    "security": {"trust"},
    "diff": {"compare"},
    "versus": {"compare"},
    "before-after": {"compare"},
    "transform": {"transform"},
    "convert": {"transform"},
    "cleanup": {"transform"},
    "workflow": {"sequence"},
    "pipeline": {"sequence"},
    "steps": {"sequence", "stepper"},
    "onboarding": {"sequence"},
    "still": {"static"},
    "no-motion": {"static"},
    # Composition
    "two-column": {"split"},
    "side-by-side": {"split"},
    "centered": {"centered"},
    "column": {"editorial-column"},
    "full-width": {"full-bleed"},
    "grid": {"modular-grid"},
    "annotated": {"annotated-object"},
    "list-detail": {"list-detail"},
    "bands": {"horizontal-bands"},
    # Medium
    "screenshot": {"real-interface"},
    "ui": {"real-interface"},
    "interface": {"real-interface"},
    "illustration": {"original-illustration"},
    "drawing": {"original-illustration"},
    "photography": {"photo"},
    "picture": {"photo"},
    "diagram": {"diagram"},
    "schematic": {"diagram"},
    "code": {"code"},
    "chart": {"chart"},
    "graph": {"chart"},
    "type": {"typography"},
    "video": {"video"},
    "3d": {"3d"},
    # Feeling
    "serious": {"dependable"},
    "reliable": {"dependable"},
    "trustworthy": {"dependable"},
    "dependable": {"dependable"},
    "accurate": {"precise"},
    "precise": {"precise"},
    "technical": {"precise"},
    "quiet": {"calm"},
    "restrained": {"calm"},
    "warm": {"calm", "intimate"},
    "friendly": {"calm", "playful"},
    "curious": {"curious"},
    "explanatory": {"curious"},
    "playful": {"playful"},
    "fun": {"playful"},
    "energetic": {"bold", "playful"},
    "launch": {"bold"},
    "bold": {"bold"},
    "confident": {"bold"},
    "premium": {"luxurious"},
    "crafted": {"luxurious"},
    "luxury": {"luxurious"},
    "human": {"intimate"},
    "personal": {"intimate"},
    "urgent": {"urgent"},
    "operational": {"urgent"},
    "contemplative": {"contemplative"},
    # Surface
    "matte": {"matte"},
    "paper": {"paper"},
    "grain": {"grain"},
    "dark": {"high-contrast"},
    "neon": {"high-contrast"},
    "monochrome": {"monochrome"},
    "photo-led": {"photographic"},
    # Interaction
    "scrub": {"scrub"},
    "reveal": {"reveal"},
    "toggle": {"state-swap"},
    "tabs": {"state-swap"},
    "keyboard": {"keyboard"},
    "hover": {"hover"},
    "tap": {"touch"},
    # Constraints
    "no-animation": {"reduced-motion", "no-js"},
    "no-js": {"no-js"},
    "no-javascript": {"no-js"},
    "slow-phone": {"low-bandwidth", "mobile-first"},
    "low-bandwidth": {"low-bandwidth"},
    "reduced-motion": {"reduced-motion"},
    "rtl": {"rtl"},
    "mobile-first": {"mobile-first"},
}

NEGATION_PHRASES = {
    "no animation": {"reduced-motion"},
    "no animations": {"reduced-motion"},
    "less corporate": {"calm"},
    "without animation": {"reduced-motion"},
    "no neon": {"calm"},
    "no video": {"low-bandwidth"},
    "no javascript": {"no-js"},
    "hates animation": {"reduced-motion", "static"},
    "no photography": {"limited-assets"},
    "no stock photos": {"limited-assets"},
}

STOPWORDS = {
    "a", "an", "the", "this", "that", "these", "those", "for", "on", "of", "as", "to", "with",
    "or", "is", "and", "by", "it", "be", "we", "our", "your", "you", "i", "want", "make",
    "build", "need", "should", "can", "will", "its", "at", "in", "from", "about", "into",
    "their", "they", "them", "who", "what", "when", "where", "how", "why", "but", "not",
}

WORD_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def tokens(text: str) -> set[str]:
    return {token for token in WORD_RE.findall(text.lower()) if token not in STOPWORDS}


@dataclass(slots=True)
class QueryIntent:
    raw: str
    tokens: set[str] = field(default_factory=set)
    facets: dict[str, set[str]] = field(default_factory=dict)
    exclusions: set[str] = field(default_factory=set)
    constraints: set[str] = field(default_factory=set)
    sections: set[str] = field(default_factory=set)
    purposes: set[str] = field(default_factory=set)

    def add(self, facet: str, value: str) -> None:
        self.facets.setdefault(facet, set()).add(value)

    @property
    def confidence_hint(self) -> bool:
        return bool(self.facets)


def parse_query(text: str, *, section: str | None = None) -> QueryIntent:
    lowered = text.lower()
    intent = QueryIntent(raw=text, tokens=tokens(text))
    for phrase, constraints in NEGATION_PHRASES.items():
        if phrase in lowered:
            intent.constraints.update(constraints)
            for word in phrase.split():
                intent.tokens.discard(word)

    # Negation such as "no neon" is a preference, not a hard error.
    for match in re.finditer(r"\b(no|without|less|avoid|not)\s+([a-z0-9-]+)", lowered):
        word = match.group(2)
        if word in {"animation", "animations", "motion", "bounce", "movement"}:
            intent.constraints.add("reduced-motion")
            intent.constraints.add("static" if word in {"animation", "animations"} else "reduced-motion")
        else:
            intent.exclusions.add(word)
        intent.tokens.discard(word)

    if section:
        parsed = _facet_for_term(section.lower().strip())
        if "section" in parsed:
            intent.sections.add(section.lower().strip())

    _infer_purpose(lowered, intent)
    for token in sorted(intent.tokens):
        matches = _facet_for_term(token)
        for facet, value in matches.items():
            intent.add(facet, value)
            # A section term also narrows the expected job.
            if facet == "section":
                intent.sections.add(value)
            if facet == "purpose":
                intent.purposes.add(value)
            if facet == "constraint":
                intent.constraints.add(value)

    return intent


PURPOSE_HINTS: dict[str, tuple[str, ...]] = {
    "limit": ("budget", "cap", "ceiling", "quota", "rate limit", "spend", "stops", "stop", "boundary", "checkpoint", "limit"),
    "compare": ("compare", "versus", " vs ", "diff", "before and after", "before/after", "plans", "options", "tradeoff"),
    "transform": ("edit", "clean", "rewrite", "convert", "correct", "fix", "transform", "migrate", "summarize", "translate"),
    "sequence": ("onboarding", "workflow", "steps", "step ", "pipeline", "process", "build", "setup", "tutorial", "walkthrough"),
    "static": ("portfolio", "gallery", "photographer", "studio", "article", "publication", "editorial", "index", "catalog"),
}


def _infer_purpose(text: str, intent: QueryIntent) -> None:
    for purpose, hints in PURPOSE_HINTS.items():
        if any(re.search(rf"(?<![a-z0-9]){re.escape(hint.strip())}(?![a-z0-9])", text) for hint in hints):
            intent.purposes.add(purpose)
            intent.add("purpose", purpose)


def _facet_for_term(term: str) -> dict[str, str]:
    """Map one vocabulary term to at most one value per facet."""
    found: dict[str, str] = {}
    if term in SYNONYMS:
        for value in sorted(SYNONYMS[term]):
            facet = _facet_of_value(value)
            if facet:
                found.setdefault(facet, value)
    for facet, spec in FACETS.items():
        values = spec["values"]
        assert isinstance(values, list)
        if term in values:
            found.setdefault(facet, term)
            continue
        for value in values:
            if term.replace("_", "-") == value:
                found.setdefault(facet, value)
    return found


def _facet_of_value(value: str) -> str | None:
    for facet, spec in FACETS.items():
        values = spec["values"]
        assert isinstance(values, list)
        if value in values:
            return facet
    return None


def normalize_facets(raw: dict[str, list[str]] | None) -> dict[str, set[str]]:
    """Validate explicit facets from a host. Unknown values are rejected."""
    if not raw:
        return {}
    normalized: dict[str, set[str]] = {}
    for facet, values in raw.items():
        if facet not in FACETS:
            raise ValueError(f"unknown facet '{facet}'")
        allowed = set(FACETS[facet]["values"])  # type: ignore[arg-type]
        for value in values:
            if value not in allowed:
                raise ValueError(f"unknown value '{value}' for facet '{facet}'")
        if values:
            normalized[facet] = set(values)
    return normalized


def facet_index() -> dict[str, dict[str, str]]:
    """Invert synonyms once for the in-memory fallback index."""
    index: dict[str, dict[str, str]] = {}
    for facet, spec in FACETS.items():
        for value in spec["values"]:  # type: ignore[index]
            index.setdefault(value, {})[facet] = value
    for word, values in SYNONYMS.items():
        for value in values:
            facet = _facet_of_value(value)
            if facet:
                index.setdefault(word, {})[facet] = value
    return index
