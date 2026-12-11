import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { evaluate } from "../src/motion";
import type { Scene, Track } from "../src/motion";
import { parseLimit, simulateBudget } from "../src/budget";

interface VectorFile {
  tolerance: number;
  track_vectors: Array<{ track: Track; time_ms: number; expected: number }>;
  scene: Scene;
  scene_vectors: Array<{ time_ms: number; targets: Record<string, Record<string, number>> }>;
}

const vectors = JSON.parse(
  readFileSync(resolve(__dirname, "../../tests/fixtures/motion_vectors.json"), "utf8"),
) as VectorFile;

describe("numeric evaluator parity", () => {
  it("agrees with every shared Python vector", () => {
    for (const vector of vectors.track_vectors) {
      expect(Math.abs(evaluate(vector.track, vector.time_ms) - vector.expected)).toBeLessThanOrEqual(
        vectors.tolerance,
      );
    }
  });
  it("agrees on the whole scene", () => {
    for (const vector of vectors.scene_vectors) {
      for (const track of vectors.scene.tracks) {
        const target = vector.targets[track.target];
        if (!target) continue;
        const value = target[track.property];
        if (value === undefined) continue;
        expect(Math.abs(evaluate(track, vector.time_ms) - value)).toBeLessThanOrEqual(vectors.tolerance);
      }
    }
  });
  it("clamps before the start and after the end", () => {
    const track = vectors.track_vectors[0]?.track;
    expect(track).toBeDefined();
    if (!track) return;
    expect(evaluate(track, -100)).toBe(track.from);
    expect(evaluate(track, 1_000_000)).toBe(track.to);
  });
});

describe("illustrative budget", () => {
  it("admits the first two requests at a 10-unit limit", () => {
    const result = simulateBudget(10, [3, 4, 5]);
    expect(result.rows.map((row) => row.decision)).toEqual(["admitted", "admitted", "blocked"]);
    expect(result.spent).toBe(7);
    expect(result.remaining).toBe(3);
  });
  it("admits all three at a 12-unit limit", () => {
    const result = simulateBudget(12, [3, 4, 5]);
    expect(result.rows.every((row) => row.decision === "admitted")).toBe(true);
    expect(result.spent).toBe(12);
    expect(result.remaining).toBe(0);
  });
  it("rejects empty, fractional, negative and non-finite limits", () => {
    for (const raw of ["", "3.5", "-1", "+2", "Infinity", "NaN", "1e2", "0", "100"]) {
      expect(() => parseLimit(raw), raw).toThrow();
    }
    expect(parseLimit(" 12 ")).toBe(12);
  });
});
