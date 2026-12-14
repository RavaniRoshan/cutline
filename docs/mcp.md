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

## Tools (14)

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
| `review_build` | `project_id`, `revision`, configured `target_id`, optional `routes`, `viewports`, `mode` (`start`, `status`, `cancel`, `approve_baseline`), `job_id` | Job handle, status, grouped findings, retest details, or approved baseline metadata | Starts/polls a bounded local browser job or locks visual baselines |
| `check_motion` | `horizontal_overflow_px`, `action_ready_ms`, `reduced_motion_travel_px`, `simultaneous_focal_effects`, `result_readable_without_js` | Fixes, unmeasured checks, status | Pure validation |
| `inspect_motion_live` | `project_id`, optional `revision`, `target_id`, `route`, `trigger` (`load`, `click`, `hover`, `scroll`), `selector`, `sample_ms`, `viewport` | Structured CLS/layout-thrash/reduced-motion findings, text summary, and stitched contact-sheet PNG filmstrip | Local browser capture |
| `extract_reference_dna` | `name`, either `project_id` (+ optional `revision`, `target_id`, `route`) or external `https://` `url`, optional `save_as` | Rights-safe typography ratios, surface contrast, spacing rhythm, motion signature, and schema-valid custom `DirectionRecord` (zero copy/HTML/assets saved) | Local browser probe; optional private library save |
| `list_projects` | none | List of projects with current revisions, configured target IDs, and approved baseline counts | Read local |
| `verify_design_contract` | `project_id`, optional `revision`, `target_id`, `routes`, `viewports` | Live `CONTRACT.TOKENS`, `CONTRACT.STATES`, and `VISUAL.DRIFT` findings against the locked `ResolvedPlan` and approved baselines | Local browser check |

Every image result has a text alternative. Text-only clients can use the same tool sequence.

## Resources (6)

Optional read-only resources with opaque URIs:

- `cutline://projects` — list of projects in the configured store
- `cutline://projects/{project_id}/selection` — latest validated selection JSON
- `cutline://projects/{project_id}/timeline` — latest compiled timeline JSON
- `cutline://projects/{project_id}/manifest` — compact manifest of the latest revision
- `cutline://projects/{project_id}/revisions/{revision}` — artifact manifest for a specific immutable revision
- `cutline://projects/{project_id}/revisions/{revision}/{artifact}` — flat text artifact from a specific revision (rejects path traversal and hidden files)

Project scope is checked on every read. A client that cannot dereference resources can use `draft_brief` or `export_bundle` for compact text and file handles.

## Prompts (3)

Reusable agent workflow prompts exposed over MCP:

- `art_direct_page` (`brief`, optional `section="hero"`) — discover directions, gather references, compose two studies, and present tradeoffs
- `compare_and_select` (`project_id`, optional `revision`) — inspect composed candidates, preview both directions, and record a validated selection
- `review_and_repair` (`project_id`, optional `target_id="demo"`) — run contract verification, motion oscilloscope, and full browser review, then repair findings and approve baselines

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
- External URL DNA extraction requires `https://`, `CUTLINE_DNA_ALLOW_URL=1`, and blocks loopback, link-local, and RFC1918 addresses.
- One active browser review job per project.
- Review jobs expire after seven days and have a 180-second budget.
- `compose_studies` is idempotent when the same request uses the same idempotency key.
