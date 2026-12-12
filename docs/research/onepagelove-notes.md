# One Page Love research notes

Date: 2026-12-12. Endpoint: `https://api.onepagelove.com/mcp` (official MCP, free beta at the time, no API key). Client: the pinned MCP Python SDK, not Cursor. Two tools were listed: `search_inspiration` and `search_sections`.

These are our own observations from the returned screenshots and metadata. No One Page Love review text, screenshot or section crop is stored or redistributed in this repository. Links are kept as provenance; each site's media remains subject to its own terms.

## Queries sent

Only generic design filters were sent, never the Cutline brief or repository content:

- `search_inspiration(color=beige, genre=landing-page, limit=4)`
- `search_inspiration(style=editorial, genre=portfolio, limit=4)`
- `search_inspiration(genre=saas, style=minimal, limit=4)`
- `search_inspiration(tech=tailwind, limit=3)`
- `search_sections(section_type=how-it-works, limit=3)`
- `search_sections(section_type=cta, limit=3)`
- `search_sections(section_type=pricing-table, limit=3)`

## References inspected

| Reference | Link | What we took from the visible design |
|---|---|---|
| Manna | https://www.mannadesign.net | Warm paper ground, oversized editorial headline, compact mono metadata, numbered "how we work" columns. |
| Scout Graphics | https://scoutgraphics.com | A centered mark and a small three-image field; the work leads without a dashboard. |
| WeekSync | https://weeksync.app/ | Soft, large-radius cards on a pale warm surface; one muted accent instead of many. |
| Fonting | https://www.fonting.co | A minimal pricing card with one price, a short condition list and one soft CTA. |
| Hoy | https://gethoy.app/ | Pricing as plain typographic rows with a single dark pill action. |
| Pairio | https://pairio.app | A real product view in the hero, with one orange-red action. |
| Shelf | https://www.savetoshelf.com | Centered promise plus the actual interface; the headline highlight is restrained. |
| REBAR | https://www.rebarbizops.com | A CTA band that pairs a short claim with an original illustration and a pill action. |
| Port Research | https://portresearch.co | The CTA uses an oversized, playful type treatment rather than a stock card. |
| Pre-stealth | https://pre-stealth.com | A narrative timeline of small labels rather than a generic feature grid. |
| Solea | https://solea-dj.com/ | A dark technical section with two annotated artifact panels. |
| Tim Van Damme | https://timvandamme.com/ | Identity through a custom illustrated type treatment, not a template hero. |
| Rinat Seif | https://seifrinat.com | A diagrammatic, annotated personal index that treats metadata as part of the composition. |
| Flowjam | http://flowjam.com | A serif headline with a small accent and a very quiet surrounding surface. |

Section references: Manna (how-it-works), Pre-stealth (how-it-works), Solea (how-it-works), REBAR (CTA), Port Research (CTA and pricing), Northeast Tomato (CTA), Fonting (pricing), Hoy (pricing).

## What was adopted

- A warm near-white ground with one saturated warm primary and a large radius.
- A big serif voice for editorial statements, a sans for interface text and a mono for evidence labels.
- A layered artifact board in the hero instead of a banner above a separate screenshot.
- Numbered process columns and generous vertical rhythm.
- One strong pill action per band, with a quiet secondary.
- Product proof before abstract claims: the hero shows the two studies; the comparison section embeds the real studio.

## What was rejected

- Playful pricing-card illustration: Cutline has no pricing to show, and inventing one would be dishonest.
- Quote walls, client logos or adoption counters: no verified material exists.
- Copying any reference's headline, layout, brand colors or media. The new Cutline palette and typography come from the owner-supplied shadcn theme, and the study art is Cutline's own.
- Turning the site into a generic SaaS feature grid. Cutline's visitor question is about choosing a direction, so the page keeps the two-study comparison as its main proof.

## Collection status

These are research references, not reviewed catalogue records. The public live-reference gate in `docs/BUILD_STATUS.md` remains open.

## Hero and navigation pass

Second round, same day. Queries: `search_sections(section_type=cta-hero, limit=6)`, `search_sections(section_type=header-navigation, limit=6)`, `search_inspiration(style=typographic, limit=6)`, `search_inspiration(style=minimal, genre=landing-page, limit=6)`, `search_inspiration(style=minimal, genre=portfolio, limit=6)`.

| Reference | Link | Principle observed |
|---|---|---|
| Manna | https://www.mannadesign.net | Large editorial statement left, a short paragraph and one action right, then the work. The headline is not boxed into a card. |
| REBAR | https://www.rebarbizops.com | A hero that is both a claim and a product demonstration; original illustration carries the personality. |
| Northeast Tomato | https://www.northeasttomato.com | A centered product scene with a serif headline and exactly one red action. |
| Pre-stealth | https://pre-stealth.com | A narrative scene with a small copy card; the illustration is the setting, not decoration around a template. |
| Muesli | https://www.muesli.ing/ | A quiet two-line promise, then the actual interface. Small nav, small CTA. |
| Solea | https://solea-dj.com/ | Very large type against a dense, project-specific technical artwork. |
| Rinat Seif | https://seifrinat.com | A compact paper-toned masthead: tiny mono links, a small outlined contact action. |
| Fonting | https://www.fonting.co | A minimal nav with one dark pill; no floating card or heavy shadow. |
| Clips | https://plastic.audio/clips | A slim dark nav with a single lime accent and compact links. |
| SUPORTE | https://suportecomunica.com.br | All-caps mono navigation on a hairline bar; identity from spacing, not size. |
| Kyrylo Orlov | https://www.kyryloorlov.com | Typographic identity can be the whole hero when the content is a person. |
| Gaspard Courrier | https://gaspardcourrier.com | A modular type collage; strong personality without a product screenshot. |
| Once Again | https://www.onceagain.au | Type and a real object share the frame; the words are part of the image. |

Adopted: a slim numbered masthead with a scroll cutline, a full-width hero statement with a small supporting column, and a two-specimen shelf that shows real Cutline output rather than a banner. Rejected: oversized floating pill navigation, hero cards that hide the proof in a narrow half-column, and copying any reference's type or layout wholesale.
