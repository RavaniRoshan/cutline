import { build, context } from "esbuild";
import { mkdirSync } from "node:fs";

const watch = process.argv.includes("--watch");
mkdirSync(new URL("../dist", import.meta.url), { recursive: true });

const base = {
  bundle: true,
  format: "iife",
  target: ["es2022"],
  minify: true,
  sourcemap: false,
  legalComments: "none",
  logLevel: "info",
};
const entries = [
  { entryPoints: [new URL("../src/runtime.ts", import.meta.url).pathname], outfile: new URL("../dist/cutline-runtime.js", import.meta.url).pathname, globalName: "CutlineRuntime" },
  { entryPoints: [new URL("../src/page.ts", import.meta.url).pathname], outfile: new URL("../dist/cutline-page.js", import.meta.url).pathname, globalName: "CutlinePage" },
  { entryPoints: [new URL("../src/catalog.ts", import.meta.url).pathname], outfile: new URL("../dist/cutline-catalog.js", import.meta.url).pathname, globalName: "CutlineCatalog" },
];
const options = entries.map((entry) => ({ ...base, ...entry }));

if (watch) {
  for (const option of options) {
    const ctx = await context(option);
    await ctx.watch();
  }
} else {
  for (const option of options) await build(option);
}
