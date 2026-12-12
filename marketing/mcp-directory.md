# MCP directory listing

## Display name
Cutline

## Short description (one line)
Local-first art direction and motion design for coding agents: two studies, one recorded choice, and a compiled page plan.

## Long description
Cutline helps a coding agent make a design decision before it writes the page. Give it one sentence about a product and it ranks local references, composes two materially different studies with the same copy and CTA, records your choice, and compiles the result into a portable HTML preview, DESIGN.md, MOTION.md, PAGE.md, tokens.css, timeline.json and a page plan.

It is local-first: the catalogue, ranking and compilation run on the machine. Remote reference discovery is off by default and receives only normalized filters when enabled. No account, paid gallery or hidden model call is required.

Ten tools: find_directions, search_references, inspect_reference, compose_studies, preview_direction, select_direction, draft_brief, export_bundle, review_build and check_motion.

Read-only resources expose the latest selection, timeline and manifest with opaque `cutline://` URIs.

## Category
Design tools / Developer tools

## Tags
design, art direction, motion, mcp, coding agents, local-first, open source, shadcn, astro

## Install (stdio)
```json
{
  "mcpServers": {
    "cutline": {
      "command": "cutline",
      "args": ["serve", "--stdio"]
    }
  }
}
```

From a source checkout, use the absolute executable and project paths:
```json
{"mcpServers":{"cutline":{"command":"/path/to/.venv/bin/cutline","args":["serve","--stdio"]}}}
```

## Links
- Website: https://ravaniroshan.github.io/cutline/
- Demo: https://ravaniroshan.github.io/cutline/demo/studies.html
- Repository: https://github.com/RavaniRoshan/cutline
- License: Apache-2.0
- Docs: https://ravaniroshan.github.io/cutline/docs/mcp.html

## Privacy note
No analytics. Local state stays in the platform data directory or the configured project root. Remote providers are opt-in and never receive the brief, code or user identity. Provider results are link-only by default.
