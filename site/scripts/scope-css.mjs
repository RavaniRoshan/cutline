#!/usr/bin/env node
// Scope every captured section stylesheet under its wrapper class.
// - Style rules are wrapped in `@scope (.<folder>-root) { ... }`.
// - `html`, `body`, `:root`, and `#root` selectors become `:scope`.
// - @font-face stays global (unchanged). @keyframes stay global but are
//   renamed to `<folder>-<name>`; animation declarations are rewritten.
// - The wrapper gets `isolation: isolate` via a leading `:scope` rule.
// Usage: node scripts/scope-css.mjs [sectionsDir]
import { readdirSync, readFileSync, writeFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const siteRoot = fileURLToPath(new URL("..", import.meta.url));
const sectionsDir = process.argv[2] ? join(process.cwd(), process.argv[2]) : join(siteRoot, "src", "sections");

// --- low-level scanning helpers (string/comment/paren aware) -------------
function scan(css, start, stopChars) {
  let i = start, paren = 0, bracket = 0;
  while (i < css.length) {
    const c = css[i], n = css[i + 1];
    if (c === "/" && n === "*") { const e = css.indexOf("*/", i + 2); i = e < 0 ? css.length : e + 2; continue; }
    if (c === '"' || c === "'") { i++; while (i < css.length) { if (css[i] === "\\") i += 2; else if (css[i] === c) { i++; break; } else i++; } continue; }
    if (c === "(") paren++;
    else if (c === ")") paren--;
    else if (c === "[") bracket++;
    else if (c === "]") bracket--;
    else if (paren === 0 && bracket === 0 && stopChars.includes(c)) return i;
    i++;
  }
  return -1;
}

function matchingBrace(css, openIdx) {
  let depth = 0, i = openIdx;
  while (i < css.length) {
    const c = css[i], n = css[i + 1];
    if (c === "/" && n === "*") { const e = css.indexOf("*/", i + 2); i = e < 0 ? css.length : e + 2; continue; }
    if (c === '"' || c === "'") { i++; while (i < css.length) { if (css[i] === "\\") i += 2; else if (css[i] === c) { i++; break; } else i++; } continue; }
    if (c === "{") depth++;
    else if (c === "}" && --depth === 0) return i;
    i++;
  }
  return css.length;
}

function splitTopLevel(css) {
  const nodes = [];
  let i = 0;
  while (i < css.length) {
    while (i < css.length && /\s/.test(css[i])) i++;
    if (i >= css.length) break;
    const brace = scan(css, i, "{;");
    if (brace < 0) { const rest = css.slice(i).trim(); if (rest) nodes.push({ prelude: rest, body: null, raw: rest }); break; }
    if (css[brace] === ";") { nodes.push({ prelude: css.slice(i, brace).trim(), body: null, raw: css.slice(i, brace + 1) }); i = brace + 1; continue; }
    const close = matchingBrace(css, brace);
    nodes.push({ prelude: css.slice(i, brace).trim(), body: css.slice(brace + 1, close), raw: css.slice(i, close + 1) });
    i = close + 1;
  }
  return nodes;
}

function splitCommas(str) {
  const parts = []; let start = 0, i = 0;
  while (i < str.length) {
    const c = str[i];
    if (c === '"' || c === "'") { i++; while (i < str.length) { if (str[i] === "\\") i += 2; else if (str[i] === c) { i++; break; } else i++; } continue; }
    if (c === "(" || c === "[") { const close = scan(str, i + 1, c === "(" ? ")" : "]"); i = (close < 0 ? str.length : close) + 1; continue; }
    if (c === ",") { parts.push(str.slice(start, i)); start = i + 1; }
    i++;
  }
  parts.push(str.slice(start));
  return parts;
}

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function renameInAnimationDecls(body, names, folder) {
  if (!names.length) return body;
  return body.split(";").map((decl) => {
    const m = decl.match(/^(\s*[-\w]+)(\s*:)([\s\S]*)$/);
    if (!m) return decl;
    const prop = m[1].trim().toLowerCase();
    if (!/^(-webkit-|-moz-)?animation(-name)?$/.test(prop)) return decl;
    let val = m[3];
    for (const name of names) val = val.replace(new RegExp(`(?<![\\w-])${esc(name)}(?![\\w-])`, "g"), `${folder}-${name}`);
    return m[1] + m[2] + val;
  }).join(";");
}

function transformSelector(prelude) {
  return splitCommas(prelude).map((part) => {
    let s = part.trim();
    // Leading html/body/:root/#root (possibly chained) become :scope.
    s = s.replace(/^((html|body|:root|#root)+)(?=$|[\s>+~.:#\[])/, ":scope");
    s = s.replace(/^(html|body|:root|#root)+/, ":scope");
    return s;
  }).join(",");
}

function collectKeyframes(css, folder) {
  const names = new Set();
  const re = /@(?:-webkit-|-moz-)?keyframes\s+([-\w]+)/g;
  let m; while ((m = re.exec(css))) names.add(m[1]);
  return [...names];
}

const GROUP_AT = /^@(media|supports|layer|container|scope|document)\b/i;

function processCss(css, folder, names) {
  const outside = [], inside = [];
  for (const node of splitTopLevel(css)) {
    const p = node.prelude;
    if (node.body === null) { inside.push(node.raw); continue; }
    if (/^@font-face\b/i.test(p)) { outside.push(node.raw); continue; }
    const kf = p.match(/^@(?:-webkit-|-moz-)?keyframes\s+([-\w]+)/i);
    if (kf) { outside.push(node.raw.replace(kf[1], `${folder}-${kf[1]}`)); continue; }
    if (GROUP_AT.test(p)) {
      const inner = processCss(node.body, folder, names);
      outside.push(...inner.outside); // hoist any nested keyframes/font-faces
      inside.push(`${p}{${inner.inside}}`);
      continue;
    }
    if (p.startsWith("@")) { outside.push(node.raw); continue; } // unknown at-rule: keep global, flag in review
    inside.push(`${transformSelector(p)}{${renameInAnimationDecls(node.body, names, folder)}}`);
  }
  return { outside, inside: inside.join("\n") };
}

function scopeFile(file, folder) {
  const css = readFileSync(file, "utf8");
  const names = collectKeyframes(css, folder);
  const { outside, inside } = processCss(css, folder, names);
  const out = [...outside, `@scope (.${folder}-root){`, `:scope{isolation:isolate}`, inside, `}`].join("\n") + "\n";
  writeFileSync(file, out);
  return { keyframes: names, fontFaces: (css.match(/@font-face/g) || []).length };
}

let total = 0;
for (const entry of readdirSync(sectionsDir).sort()) {
  const dir = join(sectionsDir, entry);
  if (!statSync(dir).isDirectory()) continue;
  const cssFiles = readdirSync(dir).filter((f) => f.endsWith(".css"));
  for (const f of cssFiles) {
    const r = scopeFile(join(dir, f), entry);
    console.log(`${entry}/${f}: keyframes=[${r.keyframes.join(",")}] font-face=${r.fontFaces}`);
    total++;
  }
}
console.log(`Scoped ${total} stylesheets under ${sectionsDir}`);
