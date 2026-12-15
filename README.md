<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="Cutline: give your coding agent an art director. Two captioned studies of the same brief, a boundary trace and an instrument scale.">
</p>

**Give your coding agent an art director.**

Cutline is a free, open-source, local-first art direction and motion design assistant for coding agents. Start with one sentence about a product. It finds relevant references without asking for URLs, composes two materially different studies of the same story, records the direction you choose and compiles the choice into a complete page plan, portable HTML preview, design tokens and Markdown handoff.

`Python 3.12` · `TypeScript strict` · `Apache-2.0` · `no paid API required`

## The idea

The same facts should be able to look like two credible answers, not one template with a different accent color.

| Stays the same | Changes |
| --- | --- |
| Product facts, copy, evidence labels and primary action | Composition, visual device and motion sequence |
| The visitor's doubt and the destination | Typography, surface, rhythm and interaction |
| The disclosure that an example is illustrative | Which single event carries the explanation |

A pair is rejected if only colors or fonts differ. A selection is rejected if it was made against a different plan.

## How it works

<p align="center">
  <img src="./assets/readme/workflow.svg" width="100%" alt="The Cutline workflow: brief, ranked references, two studies, choice, one resolved plan, handoff, and review with a repair loop.">
</p>

1. **Extract** the product facts, the visitor's doubt and one observable state change.
2. **Find** local references and give each one a job: hierarchy, explanation, feature behavior or proof.
3. **Compose** two studies with identical copy and CTA, then a third time only if it adds a real alternative.
4. **Choose** a direction (guided) or record the recommendation (autonomous).
5. **Compile** one resolved plan into the preview, Markdown, tokens and timeline.
6. **Review** the rendered result. A value that was not measured stays unknown.

## Start it

From a source checkout:

```bash
uv sync --all-extras --frozen
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio build
uv run cutline demo --fixture backstop --offline
```

Open `artifacts/demo-backstop/studies.html` for the two studies, or `artifacts/demo-backstop/preview.html` for the complete page. Both work from `file://` with no network.

From an installed wheel:

```bash
pip install cutline-0.1.0-py3-none-any.whl
cutline demo --fixture backstop --offline
```

Check the environment without echoing secrets:

```bash
cutline doctor
```

## Use it with a coding agent

```bash
codex mcp add cutline -- cutline serve --stdio
claude mcp add --transport stdio cutline -- cutline serve --stdio
```

Client-neutral configuration:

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

The MCP surface is fourteen tools: `find_directions`, `search_references`, `inspect_reference`, `compose_studies`, `preview_direction`, `select_direction`, `draft_brief`, `export_bundle`, `review_build`, `check_motion`, `inspect_motion_live`, `extract_reference_dna`, `list_projects` and `review_and_repair`. Every image result has a text alternative. The companion workflow is [skills/cutline/SKILL.md](skills/cutline/SKILL.md); it also works through the CLI when the client has no MCP support.

## What is inside

| Surface | What you get |
| --- | --- |
| **Studio** | Two studies, linked or independent clocks, play/pause/replay/scrub/still, copy editing, plan-hash-validated selection import/export, a filterable reference catalogue |
| **Compiler** | `DESIGN.md`, `MOTION.md`, `PAGE.md`, `tokens.css`, `timeline.json`, `preview.html`, `studies.html`, `manifest.json` from one plan |
| **Directions** | Six families: signal, plate, press, atelier, workbench, story |
| **Stories** | Five purposes: limit, compare, transform, sequence, static |
| **Collection** | 12 original studies, 12 lessons, 11 recipes, FTS5 search with an in-memory fallback |
| **Review** | Bounded local browser job, exact-origin policy, evidence crops, stable rule IDs, unknowns preserved |
| **CLI** | Every essential operation, with `--json` output and documented exit codes |

## Honest status

| Verified in this build | Still open |
| --- | --- |
| 197 Python tests, including 30 browser tests; 6 studio tests | Public live-reference collection: 0/30 domains, 0/60 lessons, 0/8 live section roles, 0/12 motion observations |
| All five purposes, six directions and 12 studies with reproducible coverage | Human reference-quality review and the controlled A/B/C page comparison: **not run** |
| Fresh wheel install outside the repository; real stdio MCP client | Firefox and WebKit; Windows and macOS not exercised on this machine |
| Local search p95 65.5 ms on 10,000 synthetic records; page runtime 2.96 KiB gzip | Live One Page Love integration; approved visual-drift baseline; video evidence decoding |

The offline original collection is complete and counted separately. The public collection stays a development build until real reviewed sources exist. No live site, customer, benchmark, testimonial or human rating was invented to fill a gap.

## Documentation

- [Release report](docs/RELEASE.md) and [build status](docs/BUILD_STATUS.md)
- [Installation](docs/installation.md), [CLI](docs/cli.md), [MCP](docs/mcp.md)
- [Architecture](docs/architecture.md), [Astro + shadcn](docs/shadcn-astro.md), [providers](docs/providers.md), [privacy](docs/privacy.md)
- [Contributing](docs/contributing.md), [troubleshooting](docs/troubleshooting.md)
- The specification is [plan.md](plan.md).

## Develop

```bash
uv run pytest
pnpm --dir studio test
uv run python scripts/generate_schemas.py --check
uv run python site/build.py --check
npm --prefix site install
npm --prefix site run build
npm run dev
```

Synthetic benchmark records stay inside their process and never enter the public catalogue. All timing values in the studies are authored, never measurements of a reference site.

## License

Apache-2.0 for the original implementation, SVG geometry and writing. External sites and their assets keep their own terms. Cutline is a working title and is not affiliated with the products or studios named in its examples.
