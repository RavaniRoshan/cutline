from __future__ import annotations

import asyncio
import json
import zipfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from cutline.adapters.providers import (
    OnePageLoveProvider,
    ProviderAuthError,
    ProviderConfig,
    ProviderTransientError,
)
from cutline.data import backstop_brief, catalog_version
from cutline.domain.compiler import compose_study_pair
from cutline.domain.models import Brief, CutlineError, PublicQuery


def _tool_list() -> dict:
    return {
        "tools": [
            {
                "name": "search_pages",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "section": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["query"],
                },
            }
        ]
    }


def _search_response(count: int) -> dict:
    return {
        "structuredContent": {
            "results": [
                {"id": f"page-{index}", "title": f"Reference {index}", "url": f"https://example{index}.com/"}
                for index in range(count)
            ]
        }
    }


def test_provider_rejects_unallowlisted_and_private_origins():
    with pytest.raises(CutlineError) as error:
        OnePageLoveProvider(ProviderConfig(endpoint="https://evil.example/mcp"))
    assert error.value.code == "TARGET_DENIED"
    with pytest.raises(CutlineError):
        OnePageLoveProvider(
            ProviderConfig(endpoint="https://127.0.0.1/mcp", allowed_origins=("https://127.0.0.1",))
        )
    with pytest.raises(CutlineError):
        OnePageLoveProvider(ProviderConfig(endpoint="http://api.onepagelove.com/mcp"))


def test_provider_discovers_tool_and_bounds_results():
    calls = []

    async def transport(method, params):
        calls.append((method, params))
        if method == "tools/list":
            return _tool_list()
        assert params["arguments"]["limit"] <= 10
        return _search_response(40)

    provider = OnePageLoveProvider(transport=transport)
    page = asyncio.run(provider.search(PublicQuery(query="developer tool hero"), 10))
    assert len(page.results) == 10
    assert all(result.availability == "link-only" for result in page.results)
    assert all(result.url is None or result.url.startswith("https://") for result in page.results)
    assert calls[0][0] == "tools/list"


def test_provider_auth_failure_is_not_retried():
    attempts = 0

    async def transport(method, params):
        nonlocal attempts
        attempts += 1
        if method == "tools/list":
            return _tool_list()
        raise ProviderAuthError("401")

    provider = OnePageLoveProvider(transport=transport)
    with pytest.raises(CutlineError) as error:
        asyncio.run(provider.search(PublicQuery(query="hero"), 4))
    assert error.value.code == "SOURCE_UNAVAILABLE"
    assert attempts == 2  # list + one failed call, no retry


def test_provider_retries_one_transient_failure():
    attempts = 0

    async def transport(method, params):
        nonlocal attempts
        if method == "tools/list":
            return _tool_list()
        attempts += 1
        if attempts == 1:
            raise ProviderTransientError("503")
        return _search_response(2)

    provider = OnePageLoveProvider(transport=transport)
    page = asyncio.run(provider.search(PublicQuery(query="hero"), 4))
    assert len(page.results) == 2
    assert attempts == 2


def test_provider_malformed_response_is_a_warning_not_a_crash():
    async def transport(method, params):
        if method == "tools/list":
            return _tool_list()
        return {"content": [{"type": "text", "text": "not json"}]}

    provider = OnePageLoveProvider(transport=transport)
    page = asyncio.run(provider.search(PublicQuery(query="hero"), 4))
    assert page.results == []
    assert page.warning


def test_provider_timeout_is_bounded():
    async def transport(method, params):
        if method == "tools/list":
            return _tool_list()
        await asyncio.sleep(1.5)
        return _search_response(1)

    provider = OnePageLoveProvider(ProviderConfig(timeout_s=0.2), transport=transport)
    with pytest.raises(CutlineError) as error:
        asyncio.run(provider.search(PublicQuery(query="hero"), 4))
    assert error.value.code == "TIMEOUT"


def test_provider_without_compatible_tool_keeps_local_flow():
    async def transport(method, params):
        return {"tools": [{"name": "unrelated", "inputSchema": {"type": "object", "properties": {"foo": {"type": "string"}}}}]}

    provider = OnePageLoveProvider(transport=transport)
    with pytest.raises(CutlineError) as error:
        asyncio.run(provider.search(PublicQuery(query="hero"), 4))
    assert error.value.code == "SOURCE_UNAVAILABLE"


def test_script_injection_is_escaped_in_studio():
    payload = backstop_brief().model_dump(mode="json")
    payload["headline"] = 'A ceiling</script><script>alert(1)</script>'
    payload["product"] = "Backstop"
    brief = Brief.model_validate(payload)
    from cutline.data import get_study


    pair = compose_study_pair(brief, get_study("s01-request-budget"), catalog_version=catalog_version(), revision=1)
    html = pair.page.html
    assert "</script><script>alert(1)</script>" not in html
    assert "&lt;/script&gt;" in html
    import re

    match = re.search(r'<script type="application/json" id="cutline-data">(.*?)</script>', html, re.S)
    assert match
    embedded = json.loads(match.group(1))
    assert embedded["project"]["headline"] == 'A ceiling</script><script>alert(1)</script>'


@pytest.mark.parametrize(
    "lock",
    [
        {"surface": "red"},
        {"surface": "javascript:alert(1)"},
        {"font_family": "x;}body{background:url(https://evil.example)}"},
        {"font_family": "</style><script>alert(1)</script>"},
        {"radius": "1px; color: red"},
    ],
)
def test_brand_locks_reject_css_injection(lock):
    payload = backstop_brief().model_dump(mode="json")
    payload["brand_locks"] = lock
    with pytest.raises(ValidationError):
        Brief.model_validate(payload)


def test_export_zip_has_no_traversal_and_extracts_inside(tmp_path: Path, service):
    brief = backstop_brief()
    composed = service.compose_studies(brief, direction_ids=["signal", "plate"])
    selected = service.select_direction(brief.project_id, composed["revision"], composed["candidates"][0]["candidate_id"])
    exported = service.export_bundle(brief.project_id, selected["revision"], "private", ["html", "md", "json", "css", "zip"])
    zip_handle = next(handle for handle in exported["files"] if handle.endswith(".zip"))
    archive_path = service.store.project_dir(brief.project_id) / zip_handle
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        assert names
        for name in names:
            assert not name.startswith("/")
            assert ".." not in Path(name).parts
            assert "\\" not in name
        destination = tmp_path / "extract"
        destination.mkdir()
        archive.extractall(destination)
        for path in destination.rglob("*"):
            if path.is_file():
                assert destination in path.parents


def test_share_export_excludes_private_brief_and_plan(service):
    brief = backstop_brief()
    composed = service.compose_studies(brief, direction_ids=["signal", "plate"])
    exported = service.export_bundle(brief.project_id, composed["revision"], "share", ["json"])
    names = {entry["path"] for entry in exported["manifest"]["artifacts"]}
    assert "brief.json" not in names
    assert not any(name.startswith("plan") for name in names)
    assert exported["manifest"]["exclusions"]


def test_removal_tombstone_excludes_search(monkeypatch, tmp_path: Path, catalog):
    monkeypatch.setenv("CUTLINE_DATA_DIR", str(tmp_path / "data"))
    from cutline.adapters.catalog import removals, request_removal, search_catalog
    from cutline.domain.vocabulary import parse_query

    record_id = "ref-s01-request-budget-v1"
    results, _ = search_catalog(catalog, parse_query("budget limiter"), limit=4)
    assert record_id in {result.record.id for result in results}
    request_removal(record_id, apply=True)
    assert record_id in removals()
    results, _ = search_catalog(catalog, parse_query("budget limiter"), limit=4)
    assert record_id not in {result.record.id for result in results}
