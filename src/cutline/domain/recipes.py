"""Treatment registry metadata and direction affinities."""

from __future__ import annotations

from cutline.domain.models import DirectionId, Purpose

TREATMENTS_BY_PURPOSE: dict[Purpose, tuple[str, ...]] = {
    Purpose.limit: ("boundary-trace", "instrument-scale"),
    Purpose.compare: ("aligned-diff", "paired-columns"),
    Purpose.transform: ("anchored-edit", "split-reveal"),
    Purpose.sequence: ("step-flow", "chapter-rail"),
    Purpose.static: ("image-led", "type-index", "annotated-chart"),
}

DIRECTION_AFFINITY: dict[DirectionId, tuple[str, ...]] = {
    DirectionId.signal: ("boundary-trace", "chapter-rail", "aligned-diff", "split-reveal", "type-index"),
    DirectionId.plate: ("instrument-scale", "paired-columns", "anchored-edit", "chapter-rail", "annotated-chart"),
    DirectionId.press: ("boundary-trace", "step-flow", "aligned-diff", "split-reveal", "image-led"),
    DirectionId.atelier: ("instrument-scale", "paired-columns", "anchored-edit", "chapter-rail", "image-led"),
    DirectionId.workbench: ("boundary-trace", "aligned-diff", "split-reveal", "step-flow", "type-index"),
    DirectionId.story: ("instrument-scale", "paired-columns", "anchored-edit", "chapter-rail", "image-led"),
}


def treatments_for(purpose: Purpose) -> tuple[str, ...]:
    return TREATMENTS_BY_PURPOSE[purpose]


def choose_treatment(direction: DirectionId, purpose: Purpose, used: set[str] | None = None) -> str:
    used = used or set()
    compatible = treatments_for(purpose)
    for treatment in DIRECTION_AFFINITY[direction]:
        if treatment in compatible and treatment not in used:
            return treatment
    for treatment in compatible:
        if treatment not in used:
            return treatment
    return compatible[0]


def treatment_supports(treatment: str, purpose: Purpose) -> bool:
    return treatment in treatments_for(purpose)
