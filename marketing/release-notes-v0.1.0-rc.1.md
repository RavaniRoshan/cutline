# Cutline v0.1.0-rc.1

A development pre-release. It is installable and useful, but it is not a general-availability claim.

## What works

- Two-study portable studio for the same brief, with linked or independent clocks, playback, scrubbing, still mode, copy edits and plan-hash-validated selection import/export.
- Six direction families, five story purposes and 12 original studies, with a filterable reference catalogue.
- Full-page compiler for four distinct examples, including a working local budget example, with DESIGN.md, MOTION.md, PAGE.md, tokens.css, tokens-shadcn.css, timeline.json, preview.html and studies.html from one resolved plan.
- Fourteen MCP tools over stdio (the four legacy calls preserved) and a complete CLI.
- Bounded local browser review with seeded defect detection and explicit unknown states.
- Astro + shadcn token export and guide.

## Install this pre-release

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .\.venv\Scripts\Activate.ps1
pip install cutline-0.1.0-py3-none-any.whl
cutline doctor
cutline demo --fixture backstop --offline
```

Open `artifacts/demo-backstop/studies.html` and `preview.html`.

## MCP

```bash
codex mcp add cutline -- cutline serve --stdio
claude mcp add --transport stdio cutline -- cutline serve --stdio
```

## Verification in this build

- 197 Python tests pass, 1 optional live-provider test is skipped unless enabled; 6 studio tests pass.
- Fresh wheel install and a real stdio MCP client were exercised outside the repository.
- Axe and overflow checks pass across the site and generated pages at tested widths.
- Performance on the documented machine: local search p95 65.5 ms on 10,000 synthetic records; two-study composition median 15.51 ms.

## Open gates

- Public live-reference collection: 0/30 domains, 0/60 lessons, 0/8 live section roles, 0/12 live motion observations.
- Human reference-quality review and the controlled A/B/C comparison: not run.
- Firefox/WebKit and Windows/macOS: not exercised locally.
- Visual-drift baseline: not created.
- Video evidence decoding: not enabled.

Details: https://ravaniroshan.github.io/cutline/docs/release.html

## License

Apache-2.0 for original implementation, geometry and writing. External sites and media keep their own terms.
