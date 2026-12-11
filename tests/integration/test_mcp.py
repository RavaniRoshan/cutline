from __future__ import annotations

import asyncio
import os
import sys
import threading
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from cutline.data import backstop_brief

pytestmark = pytest.mark.integration


def _params(tmp_path: Path, repo: Path) -> StdioServerParameters:
    env = dict(os.environ)
    env.update(
        {
            "CUTLINE_DATA_DIR": str(tmp_path / "data"),
            "PYTHONPATH": str(repo / "src"),
            "CUTLINE_CATALOG_DIR": str(repo / "catalog"),
        }
    )
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "cutline", "serve", "--stdio"],
        cwd=str(tmp_path),
        env=env,
    )


def _run(tmp_path: Path, repo: Path, body) -> None:
    async def main() -> None:
        async with stdio_client(_params(tmp_path, repo)) as (read, write), ClientSession(read, write) as client:
            await client.initialize()
            await body(client)

    # A sync Playwright fixture may already have installed an event loop in the
    # main thread. Run the async MCP client in a clean thread so the two
    # browser-driving mechanisms never share a loop.
    outcome: dict[str, BaseException | None] = {"error": None}

    def runner() -> None:
        try:
            asyncio.run(main())
        except BaseException as error:
            outcome["error"] = error

    thread = threading.Thread(target=runner, name="cutline-mcp-test")
    thread.start()
    thread.join()
    if outcome["error"]:
        raise outcome["error"]


def test_server_surface_and_legacy_four(tmp_path: Path, repo_root: Path):
    async def body(client: ClientSession) -> None:
        tools = (await client.list_tools()).tools
        names = {tool.name for tool in tools}
        required = {"find_directions", "preview_direction", "draft_brief", "check_motion"}
        assert required <= names
        assert len(tools) == 10
        assert len(tools) <= 12
        for key, query in [("plate", "editorial education"), ("press", "bold launch"), ("signal", "api budget")]:
            result = await client.call_tool("find_directions", {"brief": query})
            assert not result.isError, result
            assert result.structuredContent["directions"][0]["direction"] == key
            for goal in ("limit", "sequence", "compare", "transform", "static"):
                brief = (
                    await client.call_tool(
                        "draft_brief",
                        {
                            "product": "Backstop",
                            "audience": "Developers",
                            "before": "Open",
                            "after": "Closed",
                            "action": "Read docs",
                            "purpose": goal,
                            "direction": key,
                        },
                    )
                ).structuredContent
                assert "reduced motion" in brief["MOTION.md"]
                assert "Read docs" in brief["DESIGN.md"]
                assert len(brief["beats"]) == (1 if goal == "static" else 3)
        incomplete = (await client.call_tool("check_motion", {})).structuredContent
        assert incomplete["status"] == "incomplete"
        revise = (await client.call_tool("check_motion", {"horizontal_overflow_px": 10})).structuredContent
        assert revise["fixes"]
        passed = (
            await client.call_tool(
                "check_motion",
                {
                    "horizontal_overflow_px": 0,
                    "action_ready_ms": 0,
                    "reduced_motion_travel_px": 0,
                    "simultaneous_focal_effects": 1,
                    "result_readable_without_js": True,
                },
            )
        ).structuredContent
        assert passed["status"] == "supplied checks passed"
        invalid = await client.call_tool("preview_direction", {"direction": "../../"})
        assert invalid.isError
        negative = await client.call_tool("check_motion", {"horizontal_overflow_px": -1})
        assert negative.isError

    _run(tmp_path, repo_root, body)


@pytest.mark.browser
def test_preview_returns_three_labeled_pngs(tmp_path: Path, repo_root: Path, chromium_path: Path):
    async def body(client: ClientSession) -> None:
        result = await client.call_tool("preview_direction", {"direction": "plate", "timeline": True})
        assert not result.isError, result
        images = [item for item in result.content if item.type == "image" and item.mimeType == "image/png"]
        texts = [item for item in result.content if item.type == "text"]
        assert len(images) == 3
        assert any("720" in item.text for item in texts)
        assert any("2,000" in item.text or "2000" in item.text for item in texts)

    _run(tmp_path, repo_root, body)


def test_project_flow_selection_export_and_isolation(tmp_path: Path, repo_root: Path):
    brief = backstop_brief().model_dump(mode="json")

    async def body(client: ClientSession) -> None:
        composed = await client.call_tool(
            "compose_studies",
            {"brief": brief, "mode": "guided", "direction_ids": ["signal", "plate"]},
        )
        assert not composed.isError, composed
        payload = composed.structuredContent
        revision = payload["revision"]
        candidate = payload["candidates"][0]["candidate_id"]
        stale = await client.call_tool(
            "select_direction",
            {"project_id": brief["project_id"], "expected_revision": revision + 10, "candidate_id": candidate},
        )
        assert stale.isError
        selected = await client.call_tool(
            "select_direction",
            {
                "project_id": brief["project_id"],
                "expected_revision": revision,
                "candidate_id": candidate,
                "mix": {"timing_profile": "brisk", "motion_mode": "auto"},
                "reason": "Integration choice",
            },
        )
        assert not selected.isError, selected
        selection = selected.structuredContent
        assert selection["selection"]["timing_profile"] == "brisk"
        # A different project in the same store stays untouched.
        other = backstop_brief().model_dump(mode="json")
        other["project_id"] = "other-example"
        other_composed = await client.call_tool("compose_studies", {"brief": other, "direction_ids": ["press", "workbench"]})
        assert not other_composed.isError
        other_revision = other_composed.structuredContent["revision"]
        assert other_revision == 1
        exported = await client.call_tool(
            "export_bundle",
            {
                "project_id": brief["project_id"],
                "revision": selection["revision"],
                "profile": "share",
                "formats": ["html", "md", "json", "css", "zip"],
            },
        )
        assert not exported.isError, exported
        assert exported.structuredContent["files"]
        draft = await client.call_tool(
            "draft_brief", {"project_id": brief["project_id"], "revision": selection["revision"]}
        )
        assert not draft.isError
        assert "MOTION.md" in draft.structuredContent
        resource = await client.read_resource(f"cutline://projects/{brief['project_id']}/selection")
        assert resource.contents
        assert "candidate_id" in resource.contents[0].text

    _run(tmp_path, repo_root, body)


def test_malformed_request_is_an_error_not_a_crash(tmp_path: Path, repo_root: Path):
    async def body(client: ClientSession) -> None:
        result = await client.call_tool("select_direction", {"project_id": "missing"})
        assert result.isError
        after = await client.call_tool("check_motion", {})
        assert not after.isError

    _run(tmp_path, repo_root, body)


def test_concurrent_calls_and_clean_shutdown(tmp_path: Path, repo_root: Path):
    async def body(client: ClientSession) -> None:
        first, second = await asyncio.gather(
            client.call_tool("search_references", {"query": "budget limiter", "limit": 2}),
            client.call_tool("check_motion", {"horizontal_overflow_px": 0, "result_readable_without_js": True}),
        )
        assert not first.isError
        assert not second.isError

    _run(tmp_path, repo_root, body)
