from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from cutline.adapters.catalog import load_catalog
from cutline.adapters.providers import ProviderRegistry
from cutline.application.projects import ProjectStore
from cutline.application.service import CutlineService

pytestmark = [
    pytest.mark.network,
    pytest.mark.skipif(
        os.environ.get("CUTLINE_ONEPAGELOVE_ENABLED", "").lower() not in {"1", "true", "yes"},
        reason="Live provider checks require CUTLINE_ONEPAGELOVE_ENABLED=1 and network access.",
    ),
]


def test_live_onepagelove_returns_link_only_results():
    registry = ProviderRegistry.from_env()
    assert "onepagelove" in registry.names()
    service = CutlineService(ProjectStore(Path(tempfile.mkdtemp())), load_catalog(), providers=registry)
    outcome = service.search_references("developer tool hero", providers=["local", "onepagelove"], limit=3)
    if "onepagelove" not in outcome.providers:
        pytest.skip("One Page Love was unavailable within the local budget: " + "; ".join(outcome.warnings))
    assert outcome.remote_results
    for row in outcome.remote_results:
        assert row["availability"] == "link-only"
        assert row["url"] is None or str(row["url"]).startswith("https://")
        assert row["provenance"]["rights"] == "link-only"
