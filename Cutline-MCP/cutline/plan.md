# Cutline / Product plan

## The promise

Describe your product in one sentence. See two short versions of your own hero, choose the one that feels right, and give the coding agent enough detail to carry that choice through the entire page.

Start with open-source developer tools whose main benefit is invisible. A spending cap, a failed build caught before deployment, and a slow query made fast all have a meaningful before and after. A static screenshot of a dashboard may leave the mechanism unclear.

The test for a good result is whether a visitor can explain what the product does after watching once. The designer's intent is a hypothesis until someone sees the result.

## What exists now

The bundled prototype has a local MCP server, a companion workflow and a standalone study of one checkpoint told three ways. Its nine reference links are starting points. Keyword ranking, preset timelines and checks of supplied measurements make this a baseline for experiments. The remaining work below is proposed.

## Why this product could earn a place

[One Page Love](https://onepagelove.com/mcp) already exposes section search. [Inspo](https://github.com/Nutlope/inspo) documents reference search, folded page analysis and DESIGN.md. [Awwards-mcp](https://github.com/slamsmart/Awwards-mcp) describes motion capture and post-build review. [Refero](https://styles.refero.design/) publishes agent-readable styles. [Inkxel](https://github.com/inkxel/motion.md) has a proposal for motion language.

The bet is that developers who cannot name a style can still choose between two convincing versions of their own product story. Test this before investing in a large catalog. Keep the server free, local by default and usable without an account. Publish original examples and their source under a clear license. Allow an optional external catalog to disappear without breaking the core workflow.

## First release

### 1. Make the story portable

Move the embedded catalog to versioned JSON with a schema and a deterministic build that emits the single HTML file and MCP data. Share one renderer between the preview and the exported brief. Accept product, audience, primary action, visitor doubt, concrete starting and ending states, evidence source and any existing brand tokens. The host agent can infer these from a README. Report unsupported assumptions. If a claim needs data the user lacks, display a clearly marked example or omit the claim.

Separate what happens from how it looks. A limit stops a process at a boundary. A comparison aligns two states. A transformation keeps one object recognizable while it changes. A sequence follows a real task through steps. A static layout is appropriate when movement adds no understanding. Implement a working renderer for each purpose with two different treatments. Preserve content between treatments. Support a 390 px viewport before adding decorative detailing.

For example, show the same Backstop request log in a compact trace and in a slower explanatory diagram. For a code review tool, show a specific failing change and a line-level warning. For a creative portfolio, compare an immediate full-bleed project opening with a caption-led index. Retire any generic illustration that misrepresents the product.

**Acceptance**. A short README and one command should be enough to generate an offline, shareable pair of studies. Include a pause button, a scrubber, keyboard controls and a reduced-motion state. Keep text and the primary action available from first render. Store a selection in a local project file only when requested. Allow the user to keep layout A and pacing B if the two are compatible.

### 2. Discover references by design problem

Build the first original collection around 30 independently selected sites and 60 section reviews. Give every record a canonical URL, date checked, content type, author credit when known, section, visitor question, visual device, type hierarchy, art treatment, motion trigger, state change, intended feeling, accessibility behavior, implementation effort, evidence type, lesson and counterexample. Capture what would make the pattern a poor fit. Mark unknown fields explicitly.

Add a provider interface with search, resolve, attribution and capabilities. Start with local JSON. Let the agent use the official One Page Love MCP alongside it. If adding direct integration, discover the current tool schemas and access conditions, bound the number of requests, honor retry headers and test offline failure. Never depend on undocumented endpoints. Allow an optional second catalog only after confirming its terms for the intended use. If a source offers browsing only, link out.

Keep provenance at field level. A URL, a curator's review, an image and a recording may all have different reuse conditions. Default to original observations and links. Store or distribute third-party media only with a documented basis. Keep provider results temporary unless retention is explicitly allowed. Track source, permitted uses, attribution, expiry and removal requests. Remove stale media independently from the original pattern lesson. Public visibility alone leaves redistribution unresolved.

Search with the visitor's task and the evidence available. Filter hard constraints such as unsupported devices and missing assets. Rank for relevance to the story first, then section fit and brand compatibility. Return at most four complementary references with one job each. Include one relevant example from another industry, such as a mechanical diagram for a software limit. Show why an attractive alternative was rejected. Suppress repeated domains. Start with transparent lexical matching and compare embeddings only after building a test set.

**Acceptance**. Evaluate 20 plain-language briefs with no URLs. Two reviewers score whether at least two of the first four references solve the stated problem and whether each proposed lesson can be adapted. Track failures by section. Preserve useful text output for clients without image support.

### 3. Teach the agent timing and judgment

Use a scene record with a trigger, focus element, purpose, start and end state, duration, easing, overlap, interruption rule, mobile behavior, reduced-motion substitute and evidence. Label provenance as observed, inferred or proposed. A still image only supports visible attributes. A browser animation object can expose declared timing. A frame series supports estimates within its sampling interval. Never infer an exact easing curve from a few frames. For canvas and WebGL, describe visible behavior and retain uncertainty.

For allowed pages, provide a local opt-in capture workflow. Use an isolated blank browser profile and a bounded run. Record a load, one declared interaction and a short scroll with timestamped frames. Keep the full trace local. Send a few key frames on demand. Treat remote text as data, restrict destinations and redirects, and avoid sending private pages or keys into external search. For the first release, limit automatic capture to the project's own preview, with an explicit user-supplied origin.

Compose a page as a series of visitor questions. Use one dominant visual event per moment by default. Where a hero demonstrates the product, let the next section supply evidence in a stable layout. Specify the primary visual's subject, scale, material, crop, image source and failure state. Define feature cards through real tasks and content length. Include focus and touch equivalents, interrupted transitions, re-entry behavior, loading states and a reason to keep any movement. Keep pricing stable during reading. Provide reduced-motion and static alternatives with the same information.

**Acceptance**. Generate DESIGN.md, MOTION.md and a machine-readable timeline from the same record. Show a before-and-after example of a fix. If an approved 180 ms state transition becomes an 800 ms reveal that blocks input, the review should identify the offending component and recommend a targeted correction.

### 4. Close the loop in a real build

Add Playwright checks for the user's own build at 390, 768 and 1440 px. Record page overflow, action availability, first and settled frames, focus order and reduced-motion behavior. Use deterministic fixtures for repeatable motion tests. Check the no-JavaScript version where progressive enhancement applies. Compare measured events to the selected storyboard with documented tolerances. Mark unsupported observations unknown. Separate browser findings from the agent's judgment about composition and originality. Avoid a single synthetic taste score.

For a controlled field test, select 10 briefs across developer tools, creative products and consumer apps. Fix the model, assets, implementation time and output budget. Compare a straightforward prompt, a gallery-assisted prompt and the same gallery plus Cutline. Randomize ordering and hide labels. Ask reviewers what each product does after five seconds, what they would click and which treatment fits the product. Record their reasons, time spent, visual preference, cost and accessibility failures. Also test whether the creator could choose with ordinary language.

**Proposed decision rule**. Expand the library only if the Cutline treatment wins a majority of preference votes on at least 7 of 10 briefs against the gallery condition without a drop in comprehension or new blocking accessibility defects. Treat this as an exploratory gate. Publish all results, including losses. If both previews look interchangeable, improve composition diversity. If users prefer the motion but misunderstand the product, rewrite the story.

## Codex implementation prompt

Run from the extracted repository. Read README.md and plan.md, then run the existing tests before editing. Implement the first release described here as working software, starting with the shared schema and the paired hero renderer. Preserve the local stdio interface and the standalone HTML export. Keep the base path free of hosted dependencies. Build and test one complete example before expanding. Generate original studies only, with distinct composition and timing. Use links and original analysis for external references. Keep integrations optional, record actual provider failures, and avoid invented observations or benchmark results. Add the local browser reviewer, fixtures for captured events and a reproducible evaluation harness. Write a short contributor guide for adding a pattern and evidence. Re-run MCP and browser tests plus a clean installation check. Report which acceptance criteria were verified, what requires human evaluation and any remaining limitations. Do not publish externally or create accounts.
