# Using Cutline tokens with Space UI and Base UI

Space UI distributes tactile, motion-powered React components built on Base UI, Tailwind CSS v4, and the shadcn registry (`@spaceui/*`). Cutline does not replace Space UI's primitives—it supplies the locked art direction, typography scale, contrast-checked color roles, and browser-verified motion contract that keep every block visually coherent.

## Why pair Cutline with Space UI

Component registries solve interaction mechanics: accessible popovers, rolling buttons, squircle masks, and UI sound hooks. What a registry cannot decide for you is **which visual argument fits your brief** or whether your live page still satisfies its contrast and motion budgets after ten agent edits.

Cutline resolves that boundary cleanly:

- **Cutline owns the direction**: composition, color tokens (`tokens-shadcn.css`), type hierarchy (`DESIGN.md`), authored timings (`MOTION.md`), and live Chromium verification (`verify_design_contract`, `inspect_motion_live`).
- **Space UI owns the interactive primitives**: Base UI state machines, tactile micro-interactions, squircle cards, and optional Web Audio feedback.

## Project setup

Initialize a Tailwind v4 project with shadcn registry support, then add Space UI's essentials:

```bash
pnpm dlx shadcn@latest init
pnpm dlx shadcn@latest add @spaceui/essentials
```

Export your locked Cutline revision (`cutline export --profile shadcn-astro` or MCP `export_bundle`) and import `tokens-shadcn.css` **after** Tailwind and your base registry CSS so your chosen Cutline direction governs every Space UI surface, border, ring, and accent:

```css
/* src/styles/global.css */
@import "tailwindcss";
@import "./tokens-shadcn.css";

/* Optional: propagate Cutline's squircle & motion tokens into Space UI blocks */
:root {
  --space-surface: var(--card);
  --space-border: var(--border);
  --space-accent: var(--primary);
  --space-ring: var(--ring);
  --space-radius-card: var(--radius);
}
```

## Mapping Cutline roles to Space UI surfaces

| Cutline token | Space UI / Base UI usage | Verification rule |
| --- | --- | --- |
| `--background` / `--card` | Page canvas, floating dock, squircle panels | Audited by `verify_design_contract` |
| `--primary` / `--primary-foreground` | Rolling-text primary CTA, active dock state | Enforces >= 4.5:1 text contrast |
| `--border` / `--ring` | Card hairlines, popover edges, `:focus-visible` | Checked on real keyboard focus in Chromium |
| `--accent` / `--muted-foreground` | Secondary tabs, quiet metadata, subtle hover fills | Preserves hierarchy without pill clutter |

## Tactile motion and audio discipline

Space UI makes rich micro-interactions easy to add. Pair them with Cutline's motion checks so polish never turns into visual noise or layout thrash:

1. **Keep rolling buttons and dock transitions compositor-only**: Animate `transform` and `opacity` only, targeting `<= 200 ms` settle time for routine controls.
2. **Gate UI sounds behind a visible mute toggle**: Initialize `AudioContext` only after a user gesture, persist the user's mute choice locally, and keep sounds silent by default under `prefers-reduced-motion: reduce`.
3. **Verify live behavior before shipping**: Run Cutline's Motion Oscilloscope (`inspect_motion_live`) on your running dev server to confirm `CLS <= 0.05`, zero layout-property animations, and clean reduced-motion fallbacks.

```bash
uv run cutline review --project my-app --target local
```

## Native demonstration on this site

The Cutline product site you are browsing is hybrid: the home page is a React app (Vite, `site/src/App.jsx`) while every other page stays a fully static Python-generated page demonstrating the same tactile contract natively: procedural Web Audio feedback, the floating bottom utility dock with saved study bookmarks, rolling-text primary buttons, and squircle cards.
