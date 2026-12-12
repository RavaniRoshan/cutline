# Using Cutline tokens with Astro and shadcn

Cutline does not install shadcn or replace your components. It exports a theme that fits the shadcn/Tailwind v4 variable contract, so your existing blocks keep their structure while the direction changes the argument.

## What Cutline writes

Every selected revision includes `tokens-shadcn.css`:

```css
:root {
  --background: #101414;       /* Cutline surface */
  --foreground: #EDF3EE;       /* Cutline body */
  --primary: #C1FC77;          /* Cutline action */
  --primary-foreground: #101414;
  --radius: 10px;
  --font-sans: Arial, Helvetica, sans-serif;
  --font-serif: Arial, Helvetica, sans-serif;
  --font-mono: "Courier New", Courier, monospace;
}

@theme inline {
  --color-background: var(--background);
  --color-primary: var(--primary);
  --radius-lg: var(--radius);
}
```

Values come from the chosen Cutline direction and any brand locks in the brief. The exported file also includes the rest of the shadcn roles (`card`, `popover`, `secondary`, `muted`, `accent`, `destructive`, `border`, `input`, `ring`, five chart roles) and the `@theme inline` bridge Tailwind v4 expects. Comments map each variable back to its Cutline role.

One theme is exported. A `.dark` variant is a decision for your design system; Cutline does not invert a palette and call it dark mode.

## Astro setup

Create or use an Astro project with Tailwind v4 and shadcn:

```bash
npm create astro@latest my-site
cd my-site
npx shadcn@latest init -d --template astro
```

Copy the exported file next to your global styles, then import it **after** Tailwind and your shadcn base variables:

```astro
---
import "../styles/global.css";
---
```

```css
/* src/styles/global.css */
@import "tailwindcss";
@import "./tokens-shadcn.css";
```

Add components from the registry as usual:

```bash
npx shadcn@latest add button card badge separator
```

Then use them with real content:

```astro
---
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
---

<section class="mx-auto max-w-5xl px-6 py-24">
  <p class="font-mono text-xs uppercase tracking-[0.18em] text-muted-foreground">One direction</p>
  <h1 class="mt-4 font-serif text-5xl leading-[0.98] tracking-tight">A hard limit should look like a decision.</h1>
  <div class="mt-8 grid gap-4 md:grid-cols-2">
    <Card>
      <CardHeader><CardTitle>The trace</CardTitle></CardHeader>
      <CardContent class="pt-0 text-muted-foreground">Requests advance and stop at one fixed boundary.</CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle>The instrument</CardTitle></CardHeader>
      <CardContent class="pt-0 text-muted-foreground">A pointer reaches the threshold and the annotation names it.</CardContent>
    </Card>
  </div>
  <Button class="mt-8 rounded-full">Read the example</Button>
</section>
```

## Keep the design honest

- Use the direction's composition as well as its colours. A shadcn block with the default grid and a new primary colour is still the default page.
- Keep your accessibility behaviour: focus states, labels, reduced motion and the no-JS result. `tokens-shadcn.css` changes theme values only.
- Replace placeholder cards with real product states or clearly labeled examples.
- Do not add a customer, price or benchmark that the brief did not supply.
- Inspect the page at 390 and 1440 px after the theme change. A component library does not guarantee a composition.

## The site's own theme

The Cutline product site you are reading uses a warm orange shadcn preset supplied by the project owner, with self-hosted Plus Jakarta Sans, Lora and IBM Plex Mono. It is a demonstration of the same variable contract, not a Cutline direction and not a required style for your project. The theme source lives at `site/src/theme.css`; the three font families are self-hosted under the SIL Open Font License.
