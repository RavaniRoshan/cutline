# MCP reference

Cutline uses the official Python SDK over stdio. Standard output is reserved for protocol messages; diagnostics go to stderr. Register it with the client:

```bash
codex mcp add cutline -- cutline serve --stdio
claude mcp add --transport stdio cutline -- cutline serve --stdio
```

Client-neutral configuration:

```json
{"mcpServers": {"cutline": {"command": "cutline", "args": ["serve", "--stdio"]}}}
```

Verify the current client syntax before release; client commands change.

## Tools (10)

| Tool | Inputs | Result | Effect |
|---|---|---|---|
| `find_directions` | `brief`, optional `section`, `facets`, `constraints` | 2–3 ranked directions with reason, tradeoff, linked studies and legacy fields | Read local |
| `search_references` | `query`, optional `section`, `purpose`, `filters`, `limit=4`, `providers=["local"]` | Results by job, provenance, fit, limitation, availability | Local; optional enabled provider |
| `inspect_reference` | `reference_id`, `detail=summary|full`, `include_image=false` | Observations, text alternative, rights, evidence, permitted image | Read |
| `compose_studies` | `brief` object or summary string, `mode`, optional `direction_ids`, `reference_ids`, `expected_revision`, `idempotency_key` | Revision, two candidate IDs, differences, recommendation, local handle | Creates a draft revision |
| `preview_direction` | `direction`, optional `timeline`, `project_id`, `revision`, `candidate_id`, `viewport` | One image or up to three ordered frames, each labeled with ms and alt text | Local render |
| `select_direction` | `project_id`, `expected_revision`, `candidate_id`, optional `mix`, `reason` | Validated choice, revision, incompatibilities, plan hash | Writes a selection |
| `draft_brief` | Legacy seven arguments **or** `project_id` + `revision`, optional `include` | DESIGN.md, MOTION.md, compact page outline, legacy beats or content handles | Compile in memory |
| `export_bundle` | `project_id`, `revision`, `profile`, `formats` | Manifest, relative handles, hashes, exclusions, warnings | Writes a controlled export |
| `review_build` | `project_id`, `revision`, configured `target_id`, optional `routes`, `viewports`, `mode`, `job_id` | Job handle, status, grouped findings, retest details | Starts or reads a bounded local browser job |
| `check_motion` | `horizontal_overflow_px`, `action_ready_ms`, `reduced_motion_travel_px`, `simultaneous_focal_effects`, `result_readable_without_js` | Fixes, unmeasured checks, status | Pure validation |

Every image result has a text alternative. Text-only clients can use the same tool sequence. Image output is capped at three frames by default.

## Resources

Optional read-only resources with opaque URIs:

- `cutline://projects/{project_id}/selection`
- `cutline://projects/{project_id}/timeline`
- `cutline://projects/{project_id}/manifest`

Project scope is checked on every read. A client that cannot dereference resources can use `draft_brief` or `export_bundle` for compact text and file handles.

## Error contract

Tool errors are structured JSON in the error content:

```json
{
  "code": "REVISION_CONFLICT",
  "message": "Selection refers to an older study.",
  "retryable": false,
  "current_revision": 3,
  "recovery": "Reload the latest candidates before selecting.",
  "evidence": []
}
```

Codes: `INVALID_INPUT`, `NO_MATCH`, `SOURCE_UNAVAILABLE`, `RIGHTS_RESTRICTED`, `INCOMPATIBLE_MIX`, `MISSING_BROWSER`, `TARGET_DENIED`, `TIMEOUT`, `BUDGET_EXCEEDED`, `REVISION_CONFLICT`, `ARTIFACT_EXPIRED`.

Protocol violations use SDK-native errors. A partial success with local fallback returns a normal result plus warnings. Stack traces, tokens and executable instructions from untrusted content are never returned.

## Limits

- No arbitrary absolute file destination is accepted through a tool argument.
- One active browser review job per project.
- Review jobs expire after seven days and have a 180-second budget.
- `compose_studies` is idempotent when the same request uses the same idempotency key.
