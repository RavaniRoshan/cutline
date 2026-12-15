# Show HN

## Title (80 chars or fewer)

Show HN: Cutline – local-first art direction for coding agents

## Body

Hi HN,

I built Cutline because my coding agent can write CSS but still picks the same average direction every time.

Cutline takes one sentence about a product and composes two materially different studies of the same story: same product facts, same copy and CTA, different composition, visual device and motion sequence. You choose a direction (or record the recommendation), and it compiles that choice into a complete page plan, portable HTML preview, DESIGN.md, MOTION.md, PAGE.md, tokens.css, timeline.json and a manifest.

A few deliberate choices:

- Local-first. The catalogue, ranking, compilation and review run on your machine. No model call is hidden in the core and no repository content is sent for ranking.
- Original evidence. The offline collection is 12 original studies across 6 direction families and 5 story purposes. The public live-reference collection is explicitly open at 0 reviewed sources; I did not invent any.
- Motion has a contract. Each scene names its reason, trigger, tracks, curves, interruption, reduced-motion result and fallback. All timings are authored, not measured from a reference site.
- It works with text-only clients. Fourteen MCP tools preserve the four calls from the earlier prototype, and the CLI can do everything without MCP.
- shadcn/Astro users can export a Tailwind v4-compatible shadcn token file.

Try the studies in a browser: https://ravaniroshan.github.io/cutline/demo/studies.html
Product site: https://ravaniroshan.github.io/cutline/
Code: https://github.com/RavaniRoshan/cutline

Install from source: `git clone https://github.com/RavaniRoshan/cutline && cd cutline && uv sync --all-extras --frozen && pnpm --dir studio install --frozen-lockfile && pnpm --dir studio build && uv run cutline demo --fixture backstop --offline`

I would value feedback on the two studies (do they feel materially different?), the first-run path and anything that reads as design slop rather than a decision.
