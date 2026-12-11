from __future__ import annotations

import json
from pathlib import Path

import pytest

from cutline.adapters.catalog import load_catalog
from cutline.application.projects import ProjectStore
from cutline.application.service import CutlineService
from cutline.data import backstop_brief
from cutline.domain.models import Brief, ReferenceRecord


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


@pytest.fixture()
def brief() -> Brief:
    return backstop_brief()


@pytest.fixture(scope="session")
def catalog():
    return load_catalog()


@pytest.fixture()
def service(tmp_path: Path, catalog) -> CutlineService:
    return CutlineService(ProjectStore(tmp_path), catalog)


@pytest.fixture(scope="session")
def reference_fixture() -> ReferenceRecord:
    payload = json.loads((Path(__file__).parent / "fixtures" / "reference_fixture.json").read_text())
    return ReferenceRecord.model_validate(payload)


@pytest.fixture(scope="session")
def chromium_path() -> Path:
    from cutline.adapters.browser import find_chromium

    path = find_chromium()
    if path is None:
        pytest.skip("Chromium is not installed; run: uv run playwright install chromium")
    return path


@pytest.fixture(scope="session")
def browser(chromium_path):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(executable_path=str(chromium_path))
        yield instance
        instance.close()


@pytest.fixture(scope="session")
def axe_script(repo_root: Path) -> str:
    path = repo_root / "studio" / "node_modules" / "axe-core" / "axe.min.js"
    if not path.exists():
        pytest.skip("axe-core is not installed; run: pnpm --dir studio install")
    return path.read_text(encoding="utf-8")
