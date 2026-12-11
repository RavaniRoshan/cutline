#!/usr/bin/env python3
"""Copy runtime, catalogue and evaluation sources into the wheel's asset tree."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "cutline" / "assets"


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name in ("cutline-runtime.js", "cutline-page.js", "cutline-catalog.js"):
        source = ROOT / "studio" / "dist" / name
        if not source.exists():
            raise SystemExit(f"missing studio build: {source}; run pnpm --dir studio build")
        shutil.copyfile(source, ASSETS / name)
    catalog_target = ASSETS / "catalog"
    if catalog_target.exists():
        shutil.rmtree(catalog_target)
    for kind in ("directions", "studies", "sections", "sites", "recipes", "licenses"):
        source = ROOT / "catalog" / kind
        if not source.exists():
            continue
        destination = catalog_target / kind
        destination.mkdir(parents=True, exist_ok=True)
        for path in sorted(source.glob("*.json")):
            shutil.copyfile(path, destination / path.name)
    eval_target = ASSETS / "eval"
    eval_target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "eval" / "prompts.json", eval_target / "prompts.json")
    print(f"synced packaged assets to {ASSETS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
