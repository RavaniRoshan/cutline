"""Optional reference providers.

Remote discovery is disabled by default. A provider receives only a
``PublicQuery``: normalized category, section, style, language and filter
values. It never receives the brief, repository content, code or user identity.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlparse

from cutline.domain.models import (
    Attribution,
    CutlineError,
    ProviderCapabilities,
    PublicQuery,
    SearchPage,
    SearchResult,
)

MAX_PROVIDERS = 2
MAX_CANDIDATES = 10
OVERALL_BUDGET_S = 8.0


class ReferenceProvider(Protocol):
    async def capabilities(self) -> ProviderCapabilities: ...
    async def search(self, query: PublicQuery, limit: int) -> SearchPage: ...
    async def resolve(self, external_id: str) -> dict[str, Any]: ...
    async def attribution(self, external_id: str) -> Attribution: ...


@dataclass(slots=True)
class ProviderConfig:
    provider_id: str = "onepagelove"
    endpoint: str = "https://api.onepagelove.com/mcp"
    enabled: bool = False
    timeout_s: float = OVERALL_BUDGET_S
    allowed_origins: tuple[str, ...] = ("https://api.onepagelove.com",)


def _origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def _validate_endpoint(endpoint: str, allowed: tuple[str, ...]) -> None:
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.hostname:
        raise CutlineError("SOURCE_UNAVAILABLE", "Provider endpoint must be an https origin.")
    if _origin(endpoint) not in {origin.lower() for origin in allowed}:
        raise CutlineError("TARGET_DENIED", "Provider origin is not in the configured allowlist.")
    host = parsed.hostname
    if host in {"localhost", "127.0.0.1", "::1"} or host.startswith("169.254."):
        raise CutlineError("TARGET_DENIED", "Provider endpoints cannot target private or link-local hosts.")


class OnePageLoveProvider:
    """Capability-checked adapter for the official One Page Love MCP.

    The remote tool name is discovered from the server's live tool list and
    schema. Nothing undocumented is hard-coded. Returned assets stay transient;
    only links, titles and attribution are retained.
    """

    def __init__(
        self,
        config: ProviderConfig | None = None,
        *,
        transport: Any = None,
    ) -> None:
        self.config = config or ProviderConfig()
        _validate_endpoint(self.config.endpoint, self.config.allowed_origins)
        self._transport = transport
        self._tools: list[dict[str, Any]] | None = None

    async def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.config.provider_id,
            name="One Page Love",
            search=True,
            resolve=False,
            attribution=True,
            retention="transient",
            notes="Official third-party MCP. Queries are logged by the provider. Returned media is not retained.",
        )

    async def _list_tools(self) -> list[dict[str, Any]]:
        if self._tools is not None:
            return self._tools
        response = await self._call("tools/list", {})
        tools = response.get("tools", []) if isinstance(response, dict) else []
        if not isinstance(tools, list):
            raise CutlineError("SOURCE_UNAVAILABLE", "Provider returned a malformed tool list.")
        self._tools = [tool for tool in tools if isinstance(tool, dict)]
        return self._tools

    async def _select_tool(self, query: PublicQuery) -> tuple[str, set[str]]:
        for tool in await self._list_tools():
            name = tool.get("name")
            schema = tool.get("inputSchema") or tool.get("input_schema") or {}
            properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
            required = set(schema.get("required", [])) if isinstance(schema, dict) else set()
            if not isinstance(name, str) or "query" not in properties:
                continue
            safe = {"query", "section", "style", "language", "limit", "category", "color", "platform", "typeface", "technology", "page", "filters", "image_mode"}
            if not required <= safe:
                continue
            return name, set(properties)
        raise CutlineError("SOURCE_UNAVAILABLE", "The provider exposes no compatible search tool; local results are kept.")

    async def search(self, query: PublicQuery, limit: int) -> SearchPage:
        if self._transport is None:
            return await self._live_search(query, limit)
        tool_name, supported = await self._select_tool(query)
        arguments: dict[str, Any] = {"query": query.query[:300], "limit": min(MAX_CANDIDATES, max(1, limit))}
        if query.section and "section" in supported:
            arguments["section"] = query.section.value
        if query.style and "style" in supported:
            arguments["style"] = list(query.style)
        if query.language and "language" in supported:
            arguments["language"] = query.language
        if "image_mode" in supported:
            # Never retain third-party media by default.
            arguments["image_mode"] = "none"
        started = time.monotonic()
        attempts = 0
        while True:
            attempts += 1
            try:
                response = await asyncio.wait_for(
                    self._call("tools/call", {"name": tool_name, "arguments": arguments}),
                    timeout=max(0.5, self.config.timeout_s - (time.monotonic() - started)),
                )
                break
            except TimeoutError as error:
                raise CutlineError("TIMEOUT", "The provider did not answer within the local budget.") from error
            except ProviderTransientError as error:
                if attempts >= 2 or time.monotonic() - started > self.config.timeout_s - 0.5:
                    raise CutlineError("SOURCE_UNAVAILABLE", "The provider is temporarily unavailable.") from error
                await asyncio.sleep(random.uniform(0.05, 0.2))
            except ProviderAuthError as error:
                raise CutlineError("SOURCE_UNAVAILABLE", "The provider rejected this client (authentication or permission).") from error
        results = self._parse(response, limit)
        return SearchPage(
            provider_id=self.config.provider_id,
            results=results,
            warning=None if results else "The provider returned no usable references.",
        )

    async def _live_search(self, query: PublicQuery, limit: int) -> SearchPage:
        """One bounded MCP session: list tools, select, call, parse."""
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        async def attempt() -> SearchPage:
            async with (
                streamable_http_client(self.config.endpoint) as (read, write, _),
                ClientSession(read, write) as session,
            ):
                await session.initialize()
                listed = await session.list_tools()
                tools = [tool.model_dump(mode="json", by_alias=True) for tool in listed.tools]
                tool_name, supported = _select_tool_from(tools, query)
                result = await session.call_tool(tool_name, _arguments_for(query, limit, supported))
                payload = result.model_dump(mode="json", by_alias=True)
                results = self._parse(payload, limit)
                return SearchPage(
                    provider_id=self.config.provider_id,
                    results=results,
                    warning=None if results else "The provider returned no usable references.",
                )

        try:
            return await asyncio.wait_for(attempt(), timeout=self.config.timeout_s)
        except TimeoutError as error:
            raise CutlineError("TIMEOUT", "The provider did not answer within the local budget.") from error
        except Exception as error:
            text = str(error).lower()
            if any(marker in text for marker in ("401", "403", "unauthorized", "forbidden")):
                raise CutlineError("SOURCE_UNAVAILABLE", "The provider rejected this client (authentication or permission).") from error
            try:
                await asyncio.sleep(random.uniform(0.05, 0.2))
                return await asyncio.wait_for(attempt(), timeout=max(1.0, self.config.timeout_s - 1.0))
            except Exception as retry_error:
                raise CutlineError("SOURCE_UNAVAILABLE", "The provider is temporarily unavailable.") from retry_error

    async def resolve(self, external_id: str) -> dict[str, Any]:
        raise CutlineError("SOURCE_UNAVAILABLE", "Resolve is not supported by this adapter; use the provider's own tools.")

    async def attribution(self, external_id: str) -> Attribution:
        return Attribution(
            provider_id=self.config.provider_id,
            text="Reference discovered with One Page Love. Media remains subject to the original site's terms.",
            url="https://onepagelove.com/",
        )

    async def _call(self, method: str, params: dict[str, Any]) -> Any:
        if self._transport is not None:
            return await self._transport(method, params)
        return await _mcp_http_call(self.config.endpoint, method, params, self.config.timeout_s)

    def _parse(self, response: Any, limit: int) -> list[SearchResult]:
        payloads: list[Any] = []
        if isinstance(response, dict):
            structured = response.get("structuredContent")
            if structured is not None:
                payloads.append(structured)
            for item in response.get("content", []) or []:
                if isinstance(item, dict) and item.get("type") == "text":
                    text = item.get("text", "")
                    try:
                        payloads.append(json.loads(text))
                    except (json.JSONDecodeError, TypeError):
                        payloads.append(text)
        results: list[SearchResult] = []
        for payload in payloads:
            rows: Any = payload
            if isinstance(payload, dict):
                rows = payload.get("results") or payload.get("items") or payload.get("data") or payload.get("references") or []
            if isinstance(rows, str):
                rows = _rows_from_text(rows)
            if not isinstance(rows, list):
                continue
            for row in rows:
                if len(results) >= min(limit, MAX_CANDIDATES):
                    break
                if not isinstance(row, dict):
                    continue
                url = row.get("url") or row.get("link") or row.get("source_url")
                if url and not str(url).startswith("https://"):
                    continue
                title = str(row.get("title") or row.get("name") or row.get("site") or "Untitled reference")[:160]
                external = str(row.get("id") or row.get("slug") or url or title)
                results.append(
                    SearchResult(
                        id=f"onepagelove:{external}"[:120],
                        title=title,
                        url=str(url) if url else None,
                        section=None,
                        provenance="onepagelove (host_supplied)",
                        job="Discover a visual reference",
                        limitation="Third-party gallery result. It is link-only unless the provider permits retention; verify the original source.",
                        availability="link-only",
                    )
                )
        return results


def _select_tool_from(tools: list[dict[str, Any]], query: PublicQuery) -> tuple[str, set[str]]:
    for tool in tools:
        name = tool.get("name")
        schema = tool.get("inputSchema") or tool.get("input_schema") or {}
        properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
        required = set(schema.get("required", [])) if isinstance(schema, dict) else set()
        if not isinstance(name, str) or "query" not in properties:
            continue
        safe = {"query", "section", "style", "language", "limit", "category", "color", "platform", "typeface", "technology", "page", "filters", "image_mode"}
        if not required <= safe:
            continue
        return name, set(properties)
    raise CutlineError("SOURCE_UNAVAILABLE", "The provider exposes no compatible search tool; local results are kept.")


def _arguments_for(query: PublicQuery, limit: int, supported: set[str] | None) -> dict[str, Any]:
    arguments: dict[str, Any] = {"query": query.query[:300], "limit": min(MAX_CANDIDATES, max(1, limit))}
    supported = supported or {"query", "limit"}
    if query.section and "section" in supported:
        arguments["section"] = query.section.value
    if query.style and "style" in supported:
        arguments["style"] = list(query.style)
    if query.language and "language" in supported:
        arguments["language"] = query.language
    if "image_mode" in supported:
        arguments["image_mode"] = "none"
    return arguments


def _rows_from_text(text: str) -> list[dict[str, Any]]:
    """Recover link-only rows from a provider's Markdown text, never assets."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in re.finditer(r"\*\*([^*]+)\*\*\s*·\s*(https://[^\s·<>]+)", text):
        title, url = match.group(1).strip(), match.group(2).strip()
        if url not in seen:
            seen.add(url)
            rows.append({"title": title[:160], "url": url})
    if not rows:
        for url in re.findall(r"https://[^\s<>()]+", text):
            if url not in seen:
                seen.add(url)
                rows.append({"title": urlparse(url).hostname or "Reference", "url": url})
    return rows


class ProviderTransientError(Exception):
    pass


class ProviderAuthError(Exception):
    pass


async def _mcp_http_call(endpoint: str, method: str, params: dict[str, Any], timeout_s: float) -> Any:
    """Call the documented MCP endpoint over streamable HTTP.

    The SDK handles the wire envelope. We keep the call bounded and do not log
    its payloads.
    """
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async def run() -> Any:
        async with (
            streamable_http_client(endpoint) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            if method == "tools/list":
                listed = await session.list_tools()
                return {"tools": [tool.model_dump(mode="json", by_alias=True) for tool in listed.tools]}
            if method == "tools/call":
                result = await session.call_tool(params["name"], params.get("arguments", {}))
                return result.model_dump(mode="json", by_alias=True)
            raise CutlineError("INVALID_INPUT", f"Unsupported MCP method {method}")

    try:
        return await asyncio.wait_for(run(), timeout=timeout_s)
    except TimeoutError as error:
        raise ProviderTransientError("provider timed out") from error
    except Exception as error:
        text = str(error).lower()
        if any(marker in text for marker in ("401", "403", "unauthorized", "forbidden")):
            raise ProviderAuthError(text) from error
        raise ProviderTransientError(text) from error


@dataclass(slots=True)
class ProviderRegistry:
    providers: dict[str, ReferenceProvider] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> ProviderRegistry:
        registry = cls()
        if os.environ.get("CUTLINE_ONEPAGELOVE_ENABLED", "").lower() in {"1", "true", "yes"}:
            endpoint = os.environ.get("CUTLINE_ONEPAGELOVE_ENDPOINT", "https://api.onepagelove.com/mcp")
            config = ProviderConfig(endpoint=endpoint, enabled=True)
            try:
                _validate_endpoint(endpoint, config.allowed_origins)
            except CutlineError:
                return registry
            registry.providers["onepagelove"] = OnePageLoveProvider(config)
        return registry

    def get(self, provider_id: str) -> ReferenceProvider | None:
        return self.providers.get(provider_id)

    def names(self) -> list[str]:
        return sorted(self.providers)


def run_coroutine(coro: Any, *, timeout: float = OVERALL_BUDGET_S) -> Any:
    """Run an async provider call from sync code, even inside an asyncio loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(asyncio.wait_for(coro, timeout=timeout))
    outcome: dict[str, Any] = {}

    def runner() -> None:
        try:
            outcome["value"] = asyncio.run(asyncio.wait_for(coro, timeout=timeout))
        except BaseException as error:
            outcome["error"] = error

    thread = threading.Thread(target=runner, name="cutline-provider", daemon=True)
    thread.start()
    thread.join(timeout + 1.0)
    if "error" in outcome:
        raise outcome["error"]
    if "value" not in outcome:
        raise CutlineError("TIMEOUT", "The provider call exceeded its local budget.")
    return outcome["value"]
