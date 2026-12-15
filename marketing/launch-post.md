# Launch essay

## Your coding agent can write CSS. It still can't choose a direction.

A coding agent is good at producing a page. Ask one for a landing page and you get something competent: a headline, a hero, three feature cards, a gradient, a button. It will be responsive. It will probably pass a basic contrast check. It will also look like the average of every landing page the model has seen.

The missing step is not code. It is the decision before code: what should this page feel like, and which of several credible answers should win?

Designers make that decision with references, constraints and taste. Most developers do not have a designer beside them and do not want a homework assignment in typography. They want to point at an outcome and say "the second one, but faster."

Cutline is built around that moment.

You give it one sentence about the product. It extracts the facts, the visitor's doubt and an observable state change. It ranks local references and gives each one a job rather than dumping a gallery. Then it composes two studies of the same story. Not two colorways: two mechanisms. In the Backstop example, one direction is a request trace that stops at a fixed boundary; the other is an instrument that turns to a threshold. They use the same words and the same call to action.

The choice is the product. Cutline records it and compiles it into one resolved plan. From that plan you get a portable HTML comparison, a complete page preview, DESIGN.md, MOTION.md, PAGE.md, tokens.css, timeline.json and a manifest. Every artifact is downstream of the same decision, so the motion instructions cannot quietly disagree with the design tokens.

It is local-first on purpose. The catalogue, ranking and compilation run on your machine. The core makes no model call. Remote reference discovery is off by default, and when enabled it sends normalized filters, never your brief or repository. There is no account, no paid gallery and no hosted database.

It is also honest about what it is not. The offline collection is 12 original studies across 6 direction families and 5 story purposes. The public live-reference collection is open, with zero reviewed sources so far. Human preference and comprehension have not been measured. Every timing is authored by us, not observed on somebody else's site. Missing measurements stay unknown instead of becoming a green check.

If you use Astro and shadcn, the plan can export the shadcn variable contract plus the Tailwind v4 `@theme inline` bridge. Keep your blocks; change the argument.

The invitation is not "use our AI design tool." It is: start with one sentence, look at two real answers, and choose.

Try the two studies at https://ravaniroshan.github.io/cutline/demo/studies.html

---

## Short version (200 words)

Coding agents can produce a page. They are bad at choosing a direction.

Cutline is a local-first art direction assistant for coding agents. One product sentence becomes two materially different studies of the same story: identical product facts, copy and CTA; different composition, visual device and motion sequence. You choose one (or record the recommendation), and it compiles the choice into a page plan, portable HTML preview, DESIGN.md, MOTION.md, PAGE.md, tokens and timeline.

It runs on your machine. No account, paid gallery or hidden model call. Fourteen MCP tools plus a full CLI. The offline catalogue is 12 original studies across 6 directions and 5 story purposes. The live-reference collection is explicitly open at zero reviewed sources, and human preference results do not exist yet; they are not claimed.

Motion has a reason, a trigger, curves, an interruption rule, a reduced-motion result and a fallback. Timings are authored, never presented as measurements.

For Astro + shadcn projects it exports the shadcn variable contract and the Tailwind v4 theme bridge.

Try the studies: https://ravaniroshan.github.io/cutline/demo/studies.html
Code: https://github.com/RavaniRoshan/cutline
