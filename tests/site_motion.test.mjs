import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

function loadScriptInSandbox(relPath) {
  const fullPath = path.resolve(relPath);
  const code = fs.readFileSync(fullPath, "utf8");
  const sandbox = { globalThis: {} };
  sandbox.globalThis = sandbox;
  vm.runInNewContext(code, sandbox, { filename: fullPath });
  return sandbox;
}

test("ASCII shader field math produces bounded energies, valid glyphs, multi-mode palettes, and editorial legibility clearing", () => {
  const ctx = loadScriptInSandbox("site/src/ascii-shader.js");
  const math = ctx.CutlineAsciiMath;
  assert.ok(math, "CutlineAsciiMath should be exported on globalThis");

  const headlineMask = math.computeLegibilityMask(0.28, 0.36, "hero");
  const rightFieldMask = math.computeLegibilityMask(0.78, 0.46, "hero");
  assert.ok(
    headlineMask < rightFieldMask,
    `Left editorial headline zone (${headlineMask}) should be softer than right prism field (${rightFieldMask})`
  );
  assert.ok(headlineMask >= 0.1 && headlineMask <= 0.4, "Headline mask keeps hero copy high-contrast");

  const modes = ["signal", "plate", "press", "atelier"];
  const energies = new Set();
  for (const mode of modes) {
    assert.ok(math.MODES[mode], `Mode ${mode} should be defined`);
    const cell = math.evaluateCell(0.72, 0.48, 1.5, { x: 0.72, y: 0.48, active: 1 }, "hero", mode);
    assert.ok(cell.energy >= 0 && cell.energy <= 1, `${mode} energy stays within [0, 1]`);
    assert.ok(cell.phase >= 0 && cell.phase <= 1, `${mode} phase stays within [0, 1]`);
    energies.add(cell.energy.toFixed(4));

    const glyph = math.pickGlyph(cell.energy, mode);
    assert.equal(glyph.length, 1);
    assert.ok(math.MODES[mode].ramp.includes(glyph), `${mode} glyph belongs to its ramp`);

    const lightColor = math.pickColor(cell.phase, false, cell.energy, mode);
    const darkColor = math.pickColor(cell.phase, true, cell.energy, mode);
    assert.match(lightColor, /^rgba\(\d+,\d+,\d+,0\.\d+\)$/);
    assert.match(darkColor, /^rgba\(\d+,\d+,\d+,0\.\d+\)$/);
    assert.notEqual(lightColor, darkColor, `${mode} light and dark palettes differ`);
  }
  assert.ok(energies.size >= 3, "Different direction modes compute materially distinct shader fields");
});

test("ASCII banner variant clears left headline column and intensifies toward right", () => {
  const ctx = loadScriptInSandbox("site/src/ascii-shader.js");
  const math = ctx.CutlineAsciiMath;
  const leftMask = math.computeLegibilityMask(0.2, 0.5, "banner");
  const rightMask = math.computeLegibilityMask(0.75, 0.5, "banner");
  assert.ok(rightMask > leftMask, "Banner ASCII field stays subtle behind left headline");
});

test("GSAP motion config keeps above-the-fold elements immediately visible and bounds scroll phase", () => {
  const ctx = loadScriptInSandbox("site/src/motion-gsap.js");
  const cfg = ctx.CutlineMotionConfig;
  assert.ok(cfg, "CutlineMotionConfig should be exported on globalThis");

  assert.equal(cfg.shouldAnimateReveal(200, 900), false, "Above-the-fold elements skip scroll-hide");
  assert.equal(cfg.shouldAnimateReveal(1100, 900), true, "Below-the-fold elements animate on scroll");
  assert.equal(cfg.computeScrollPhase(-0.2), 0);
  assert.equal(cfg.computeScrollPhase(0.5), 1.2);
  assert.equal(cfg.computeScrollPhase(1.5), 2.4);
});

test("Space UI tactile logic toggles favorites cleanly, cycles CLI clients, and evaluates timeline landmarks", () => {
  const ctx = loadScriptInSandbox("site/src/tactile-spaceui.js");
  const logic = ctx.CutlineTactileLogic;
  assert.ok(logic, "CutlineTactileLogic should be exported on globalThis");

  const added = logic.toggleFavorite([], { id: "s01", title: "Backstop", href: "studies/s01.html", meta: "Precise" });
  assert.equal(added.length, 1);
  assert.equal(added[0].id, "s01");

  const removed = logic.toggleFavorite(added, { id: "s01" });
  assert.equal(removed.length, 0);

  const nextCli = logic.cycleClient("claude");
  assert.equal(nextCli.key, "codex");
  assert.equal(logic.cycleClient("cli").key, "claude");

  const mid = logic.evaluateTimeline(720, false);
  assert.equal(mid.landmark.label, "Boundary");
  assert.equal(mid.reducedMode, "compositor-transform");

  const reduced = logic.evaluateTimeline(720, true);
  assert.equal(reduced.visualPct, 100);
  assert.equal(reduced.reducedMode, "instant-opacity");
});
