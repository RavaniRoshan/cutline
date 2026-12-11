#!/usr/bin/env python3
"""Write the reviewable recipe records for each story treatment."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cutline.domain.recipes import TREATMENTS_BY_PURPOSE  # noqa: E402

META = {
    "boundary-trace": ("Boundary trace", "Paths advance toward one fixed boundary and stop. The stop brightens.", ["request-route", "boundary", "outcome-label"], "Render the labeled final trace without movement.", ["instrument-scale"]),
    "instrument-scale": ("Instrument scale", "A pointer turns from a resting position to a threshold; an annotation is drawn at the stop.", ["scale", "pointer", "annotation"], "Render the complete scale with the pointer at the limit.", ["boundary-trace"]),
    "aligned-diff": ("Aligned line diff", "Two code states share line numbers; one changed line is highlighted and its check named.", ["before-lines", "after-lines", "check-name"], "Show both panels with the changed line marked in text.", ["paired-columns"]),
    "paired-columns": ("Paired columns", "Two states share a baseline, with an annotation connecting the change to its consequence.", ["before-copy", "after-copy", "annotation"], "Stack the two states with visible labels and no annotation line.", ["aligned-diff"]),
    "anchored-edit": ("Anchored edit", "A source sentence stays in place while the edited result arrives below a persistent anchor.", ["source", "result", "changed-phrase"], "Show source and result as two labeled paragraphs.", ["split-reveal"]),
    "split-reveal": ("Split reveal", "Source and result sit side by side with a connector drawn between them.", ["source", "result", "connector"], "Show the two panels without the connector animation.", ["anchored-edit"]),
    "step-flow": ("Step flow", "A token traverses ordered stages. A failure blocks every later stage.", ["steps", "token", "statuses"], "List every stage and its status as text.", ["chapter-rail"]),
    "chapter-rail": ("Chapter rail", "A numbered vertical rail advances a marker while a fixed object stays in one frame.", ["chapters", "marker", "fixed-illustration"], "List the chapters with the current one named.", ["step-flow"]),
    "image-led": ("Image-led spread", "One captioned image leads; a small index follows. Captions never depend on hover.", ["lead-image", "index", "captions"], "Use a captioned type index with no images.", ["type-index"]),
    "type-index": ("Type-led index", "A strong typographic index carries titles, captions or a table without imagery.", ["rows", "index-numbers", "source-line"], "Use a plain definition list with the same rows.", ["image-led"]),
    "annotated-chart": ("Annotated chart", "A chart keeps labels, units and source visible, with one annotation tied to a mark.", ["values", "unit", "source", "annotation"], "Render an equivalent table with units and source.", ["type-index"]),
}


def main() -> None:
    target = ROOT / "catalog" / "recipes"
    target.mkdir(parents=True, exist_ok=True)
    written = 0
    for purpose, treatments in TREATMENTS_BY_PURPOSE.items():
        for treatment in treatments:
            name, mechanism, slots, fallback, incompatible = META[treatment]
            payload = {
                "schema_version": "1.0",
                "id": f"recipe-{treatment}",
                "purpose": purpose.value,
                "treatment": treatment,
                "name": name,
                "mechanism": mechanism,
                "slots": slots,
                "scene_template": {"clock": "time_ms", "trigger": "enter", "reduced": "settled", "interruption": "settle_on_exit"},
                "required_assets": ["SVG-capable browser"],
                "fallback": fallback,
                "cost": "low",
                "incompatible_with": incompatible,
                "directions": ["signal", "plate", "press", "atelier", "workbench", "story"],
                "extensions": {},
            }
            (target / f"{payload['id']}.json").write_text(json.dumps(payload, indent=2) + "\n")
            written += 1
    print(f"wrote {written} recipe records")


if __name__ == "__main__":
    main()
