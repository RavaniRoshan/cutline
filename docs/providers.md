# Providers and remote research

Local search is the default and never needs the network. Remote discovery is optional, explicitly enabled, and can disappear without breaking composition.

## What is sent

Only a `PublicQuery` crosses the provider boundary: normalized category, section, style terms, language and permitted filter values, plus a short normalized query built from those facet values. The brief, repository content, code, user identity and private observations are never sent. The query text is assembled from controlled vocabulary values, not copied from the user's sentence.

## One Page Love

One Page Love publishes an official MCP at `https://api.onepagelove.com/mcp`. At the time this was written (11 December 2026) it was free during beta, required no One Page Love account or API key, was rate-limited, returned up to 10 references per search, and logged search queries, filters, result counts, request metadata and IP addresses. Its results can include screenshots, source links and reviews; media use remains subject to the original site's terms. Verify the current terms at <https://onepagelove.com/mcp> before relying on them.

Cutline never hard-codes an undocumented remote tool name. The adapter lists the live tools, checks their input schemas, sends only fields the schema declares safe, and rejects unknown actions. If the provider is unavailable, the local results remain.

Enable the optional adapter explicitly:

```bash
export CUTLINE_ONEPAGELOVE_ENABLED=1
# Optional, only if the documented endpoint changes:
# export CUTLINE_ONEPAGELOVE_ENDPOINT=https://api.onepagelove.com/mcp
```

The endpoint must be an exact allowlisted HTTPS origin. There is no API key requirement in the current beta; if that changes, configure the credential through your environment or OS credential store, never in an artifact.

## Limits

- Two providers maximum per run.
- Two requests in flight.
- Eight seconds overall.
- At most ten candidates per provider before local reranking.
- One retry for a transient error with jitter, within the budget.
- No automatic retry for authentication or permission failures.
- `Retry-After` is honored only if it fits the budget; otherwise local results are returned.

## Retention

Provider results are transient by default. Cutline keeps links, titles and attribution, not third-party screenshots or media, unless the provider expressly permits retention and the user requests it. A link does not establish rights to its media.

## Without a provider

`find_directions` and `search_references` still work offline. Search returns original Cutline studies, a limitation and an optional retry time. The UI and CLI never block on remote discovery.

## Configuration summary

| Variable | Purpose | Default |
|---|---|---|
| `CUTLINE_DATA_DIR` | Private state and index location | Platform data directory |
| `CUTLINE_PROJECT_ROOT` | Optional project root used by the CLI/service | none |
| `CUTLINE_ONEPAGELOVE_ENABLED` | Enable the optional adapter | off |
| `CUTLINE_ONEPAGELOVE_ENDPOINT` | Exact allowlisted endpoint | documented endpoint |
| `CHROMIUM_PATH` | Existing Chromium executable for previews/review | Playwright cache |
