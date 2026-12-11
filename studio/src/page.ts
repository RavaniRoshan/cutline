/**
 * Full-page runtime: the hero scene and the labeled local example.
 * No network, no storage, no invented measurement.
 */
import { simulateBudget, parseLimit } from "./budget";
import type { BudgetResult } from "./budget";
import { evaluate } from "./motion";
import type { Scene, Track } from "./motion";

interface PageData {
  hero: { stage_id: string; scene: Scene | null } | null;
  simulator: { min: number; max: number; rule: string; costs: number[] } | null;
}

interface PageApi {
  seek: (ms: number) => void;
  play: () => void;
  pause: () => void;
  settled: () => void;
  setLimit: (raw: string) => { ok: boolean; message: string; limit?: number };
  state: () => { time: number; playing: boolean; still: boolean; limit: number | null };
}

const dataElement = document.getElementById("cutline-page-data");
const data: PageData | null = dataElement?.textContent ? (JSON.parse(dataElement.textContent) as PageData) : null;
const reduceQuery = window.matchMedia("(prefers-reduced-motion: reduce)");

const clamp = (value: number, low = 0, high = 1): number => Math.min(high, Math.max(low, value));

class HeroScene {
  private readonly stage: HTMLElement;
  private readonly scene: Scene;
  private readonly replay: HTMLButtonElement | null;
  private time = 0;
  private playing = false;
  private frame = 0;
  private startStamp = 0;

  constructor(stage: HTMLElement, scene: Scene, replay: HTMLButtonElement | null) {
    this.stage = stage;
    this.scene = scene;
    this.replay = replay;
    this.replay?.removeAttribute("hidden");
    this.replay?.removeAttribute("disabled");
    this.replay?.addEventListener("click", () => {
      this.stop();
      this.seek(0);
      this.play();
    });
    if (reduceQuery.matches) {
      this.settle();
      return;
    }
    this.seek(0);
    this.observe();
  }

  private observe(): void {
    if (typeof IntersectionObserver === "undefined") {
      window.setTimeout(() => this.play(), 300);
      return;
    }
    let fired = false;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting && !fired) {
            fired = true;
            observer.disconnect();
            window.setTimeout(() => this.play(), 260);
          }
        }
      },
      { threshold: 0.3 },
    );
    observer.observe(this.stage);
  }

  private play(): void {
    if (this.playing || reduceQuery.matches) return;
    if (this.time >= this.scene.duration_ms) this.seek(0);
    this.playing = true;
    this.startStamp = performance.now() - this.time;
    const tick = (now: number): void => {
      if (!this.playing) return;
      const next = now - this.startStamp;
      if (next >= this.scene.duration_ms) {
        this.seek(this.scene.duration_ms);
        this.stop();
        return;
      }
      this.seek(next);
      this.frame = requestAnimationFrame(tick);
    };
    this.frame = requestAnimationFrame(tick);
  }

  private stop(): void {
    if (this.frame) cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.playing = false;
  }

  seek(ms: number): void {
    this.time = Math.max(0, Math.min(this.scene.duration_ms, ms));
    for (const track of this.scene.tracks) {
      for (const element of Array.from(this.stage.querySelectorAll(`[data-cutline-id="${CSS.escape(track.target)}"]`))) {
        this.apply(track, element, evaluate(track, this.time));
      }
    }
  }

  private apply(track: Track, element: Element, value: number): void {
    if (track.property === "path_progress") {
      const paths = Array.from(element.querySelectorAll<SVGElement>("[data-cutline-path]"));
      const list = paths.length ? paths : element instanceof SVGElement ? [element] : [];
      for (const path of list) {
        path.setAttribute("pathLength", "1");
        path.setAttribute("stroke-dasharray", "1 1");
        path.setAttribute("stroke-dashoffset", String(1 - value));
      }
    } else if (track.property === "opacity" || track.property === "emphasis") {
      (element as HTMLElement).style.opacity = String(value);
      element.setAttribute("opacity", String(value));
    } else if (track.property === "stroke_width") {
      element.setAttribute("stroke-width", String(value));
    } else if (track.property === "width") {
      element.setAttribute("width", String(value));
    } else if (element instanceof SVGElement) {
      if (track.property === "rotate") element.setAttribute("transform", `rotate(${value})`);
      if (track.property === "translate_x") element.setAttribute("transform", `translate(${value} 0)`);
      if (track.property === "translate_y") element.setAttribute("transform", `translate(0 ${value})`);
      if (track.property === "scale") element.setAttribute("transform", `scale(${value})`);
    }
  }

  settle(): void {
    this.stop();
    this.seek(this.scene.duration_ms);
  }

  startPlayback(): void {
    this.play();
  }

  pausePlayback(): void {
    this.stop();
  }

  get state(): { time: number; playing: boolean } {
    return { time: this.time, playing: this.playing };
  }

  get duration(): number {
    return this.scene.duration_ms;
  }
}

class Simulator {
  private readonly form: HTMLFormElement;
  private readonly input: HTMLInputElement;
  private readonly error: HTMLElement | null;
  private readonly result: HTMLElement | null;
  private readonly costs: number[];
  private readonly rule: string;
  private lastValid: BudgetResult;

  constructor(form: HTMLFormElement, costs: number[], rule: string) {
    this.form = form;
    this.input = form.querySelector<HTMLInputElement>("[data-budget-input]") ?? (() => {
      throw new Error("budget input missing");
    })();
    this.error = document.querySelector<HTMLElement>("#budget-error");
    this.result = document.querySelector<HTMLElement>("#budget-result");
    this.costs = costs;
    this.rule = rule;
    const initial = Number(this.input.value || "10");
    this.lastValid = simulateBudget(initial, costs);
    for (const element of Array.from(form.querySelectorAll<HTMLElement>("[data-requires-js]"))) {
      (element as HTMLButtonElement | HTMLInputElement).disabled = false;
    }
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      this.apply();
    });
    for (const button of Array.from(document.querySelectorAll<HTMLButtonElement>("[data-limit]"))) {
      button.disabled = false;
      button.addEventListener("click", () => {
        this.input.value = String(button.dataset.limit ?? "10");
        this.apply();
      });
    }
    document.querySelector("#budget-reset")?.addEventListener("click", () => {
      this.input.value = "10";
      this.apply();
    });
    this.render(this.lastValid, "The default example. Change the limit to compare.");
  }

  setLimit(raw: string): { ok: boolean; message: string; limit?: number } {
    try {
      const limit = parseLimit(raw);
      const result = simulateBudget(limit, this.costs);
      this.input.value = String(limit);
      this.input.removeAttribute("aria-invalid");
      this.error && (this.error.textContent = "");
      this.applyResult(result);
      return { ok: true, message: this.message(result), limit };
    } catch (error) {
      const message = error instanceof Error ? error.message : "Invalid limit.";
      this.input.setAttribute("aria-invalid", "true");
      if (this.error) this.error.textContent = message;
      return { ok: false, message };
    }
  }

  private apply(): void {
    const outcome = this.setLimit(this.input.value);
    if (outcome.ok && this.result) {
      this.result.textContent = outcome.message;
    } else if (!outcome.ok && this.result) {
      this.result.textContent = `The last valid limit is still shown. ${outcome.message}`;
    }
  }

  private applyResult(result: BudgetResult): void {
    this.lastValid = result;
    this.render(result, this.message(result));
  }

  private message(result: BudgetResult): string {
    return `At a ${result.limit}-unit limit: ${result.admitted} admitted, ${result.blocked} blocked. Spent ${result.spent}, remaining ${result.remaining}.`;
  }

  private render(result: BudgetResult, message: string): void {
    if (this.result) this.result.textContent = message;
    const rows = document.querySelector<HTMLElement>("[data-budget-rows]");
    if (rows) {
      rows.replaceChildren(
        ...result.rows.map((row) => {
          const item = document.createElement("li");
          item.className = `request-row ${row.decision}`;
          const number = document.createElement("span");
          number.className = "request-number";
          number.textContent = `Request ${row.request}`;
          const cost = document.createElement("span");
          cost.className = "request-cost";
          cost.textContent = `cost ${row.cost}`;
          const expression = document.createElement("code");
          expression.textContent = row.expression;
          const decision = document.createElement("strong");
          decision.textContent = row.decision;
          item.append(number, cost, expression, decision);
          return item;
        }),
      );
    }
    const tbody = document.querySelector<HTMLTableSectionElement>("[data-budget-table] tbody");
    if (tbody) {
      tbody.replaceChildren(
        ...result.rows.map((row) => {
          const tr = document.createElement("tr");
          for (const value of [String(row.request), String(row.cost), row.decision, String(row.spent_after), String(row.remaining)]) {
            const td = document.createElement("td");
            td.textContent = value;
            tr.append(td);
          }
          return tr;
        }),
      );
    }
    const spent = document.querySelector<HTMLElement>("[data-budget-spent]");
    const remaining = document.querySelector<HTMLElement>("[data-budget-remaining]");
    const admitted = document.querySelector<HTMLElement>("[data-budget-admitted]");
    const blocked = document.querySelector<HTMLElement>("[data-budget-blocked]");
    const barSpent = document.querySelector<HTMLElement>("[data-bar-spent]");
    const barFree = document.querySelector<HTMLElement>("[data-bar-free]");
    if (spent) spent.textContent = String(result.spent);
    if (remaining) remaining.textContent = String(result.remaining);
    if (admitted) admitted.textContent = String(result.admitted);
    if (blocked) blocked.textContent = String(result.blocked);
    if (barSpent) barSpent.style.width = `${(result.spent / result.limit) * 100}%`;
    if (barFree) barFree.style.width = `${(result.remaining / result.limit) * 100}%`;
    document.querySelector("[data-budget-limit-label]")?.replaceChildren(document.createTextNode(String(result.limit)));
    document.querySelector("[data-budget-rule]")?.replaceChildren(document.createTextNode(this.rule));
  }

  get limit(): number {
    return this.lastValid.limit;
  }
}

const boot = (): void => {
  let hero: HeroScene | null = null;
  if (data?.hero?.scene) {
    const stage = document.getElementById(data.hero.stage_id);
    if (stage) {
      hero = new HeroScene(stage, data.hero.scene, document.querySelector<HTMLButtonElement>("#hero-replay"));
    }
  }
  let simulator: Simulator | null = null;
  const form = document.querySelector<HTMLFormElement>("#budget-form");
  if (form && data?.simulator) {
    simulator = new Simulator(form, data.simulator.costs, data.simulator.rule);
  }
  document.documentElement.dataset.enhanced = "true";
  const api: PageApi = {
    seek: (ms: number) => hero?.seek(ms),
    play: () => hero?.startPlayback(),
    pause: () => hero?.pausePlayback(),
    settled: () => hero?.settle(),
    setLimit: (raw: string) => simulator?.setLimit(raw) ?? { ok: false, message: "No simulator on this page." },
    state: () => ({
      time: hero?.state.time ?? 0,
      playing: hero?.state.playing ?? false,
      still: reduceQuery.matches,
      limit: simulator?.limit ?? null,
    }),
  };
  (window as unknown as { cutlinePage: PageApi }).cutlinePage = api;
  if (reduceQuery.matches) hero?.settle();
  reduceQuery.addEventListener("change", () => {
    if (reduceQuery.matches) hero?.settle();
    api.seek(clamp(api.state().time, 0, hero?.duration ?? 0));
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") api.settled();
  });
};

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot, { once: true });
} else {
  boot();
}
