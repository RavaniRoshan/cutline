/**
 * Cutline portable studio runtime.
 *
 * Hydrates server-rendered studies, drives the authored scene graph from one
 * absolute clock, and turns a selection or copy edit into portable data. It
 * never fetches, never evaluates user strings and never changes product facts.
 */

import type { Scene, Track } from "./motion";
import { evaluate } from "./motion";

interface Candidate {
  candidate_id: string;
  direction_id: string;
  direction_name: string;
  treatment_id: string;
  treatment_name: string;
  plan_hash: string;
  label: string;
  rationale: string;
  reject_when: string;
  scene: Scene | null;
  brief_markdown: string;
  evidence: Array<{ title: string; detail: string }>;
  differences: string[];
}

interface CopyEditPayload {
  product?: string;
  headline?: string;
  before?: string;
  after?: string;
  action_label?: string;
}

interface PageData {
  schema_version: string;
  project: {
    id: string;
    revision: number;
    product: string;
    headline: string;
    summary: string;
    before: string;
    after: string;
    action_label: string;
    action_href: string;
    evidence_kind: string;
    disclosure: string;
    catalog_version: string;
    brief: Record<string, unknown>;
  };
  candidates: Candidate[];
  selection: {
    candidate_id: string;
    motion_mode: "auto" | "static" | "reduced";
  } | null;
}

interface SelectionPayload {
  schema_version: string;
  project_id: string;
  revision: number;
  candidate_id: string;
  direction_id: string;
  treatment_id: string;
  palette_id: string;
  type_id: string;
  timing_profile: string;
  motion_mode: "auto" | "static" | "reduced";
  method: "guided" | "autonomous" | "mixed";
  reason: string | null;
  plan_hash: string;
  compatibility_notes: string[];
  edits: CopyEditPayload;
}

interface TargetState {
  transformTracks: Track[];
  opacity: number | null;
}

const formatTime = (ms: number): string => `${(ms / 1000).toFixed(2)} s`;

const findData = (): PageData | null => {
  const element = document.getElementById("cutline-data");
  if (!element?.textContent) return null;
  try {
    return JSON.parse(element.textContent) as PageData;
  } catch {
    return null;
  }
};

const svgTargets = (pane: HTMLElement, target: string): Element[] =>
  Array.from(pane.querySelectorAll(`[data-cutline-id="${CSS.escape(target)}"]`));

class Pane {
  readonly root: HTMLElement;
  readonly candidate: Candidate;
  private readonly transforms = new Map<Element, Map<string, number>>();

  constructor(root: HTMLElement, candidate: Candidate) {
    this.root = root;
    this.candidate = candidate;
  }

  seek(time: number): void {
    const scene = this.candidate.scene;
    if (!scene) return;
    const grouped = new Map<string, Track[]>();
    for (const track of scene.tracks) {
      const list = grouped.get(track.target) ?? [];
      list.push(track);
      grouped.set(track.target, list);
    }
    for (const [target, tracks] of grouped) {
      for (const element of svgTargets(this.root, target)) {
        const state: TargetState = { transformTracks: [], opacity: null };
        for (const track of tracks) {
          const value = evaluate(track, time);
          if (track.property === "path_progress") {
            const paths = Array.from(
              element.querySelectorAll<SVGElement>("[data-cutline-path]"),
            );
            const list = paths.length > 0 ? paths : element instanceof SVGElement ? [element] : [];
            for (const path of list) {
              path.setAttribute("pathLength", "1");
              path.setAttribute("stroke-dasharray", "1 1");
              path.setAttribute("stroke-dashoffset", String(1 - value));
            }
          } else if (track.property === "opacity" || track.property === "emphasis") {
            state.opacity = value;
          } else if (track.property === "stroke_width") {
            element.setAttribute("stroke-width", String(value));
          } else if (track.property === "width") {
            element.setAttribute("width", String(value));
          } else {
            state.transformTracks.push(track);
            const values = this.transforms.get(element) ?? new Map<string, number>();
            values.set(track.property, value);
            this.transforms.set(element, values);
          }
        }
        if (state.opacity !== null) {
          (element as HTMLElement).style.opacity = String(state.opacity);
          element.setAttribute("opacity", String(state.opacity));
        }
        this.applyTransform(element, state.transformTracks);
      }
    }
  }

  private applyTransform(element: Element, tracks: Track[]): void {
    if (tracks.length === 0) return;
    const values = this.transforms.get(element);
    if (!values) return;
    const rotate = values.get("rotate");
    const tx = values.get("translate_x");
    const ty = values.get("translate_y");
    const scale = values.get("scale");
    if (element instanceof SVGElement) {
      if (rotate !== undefined && tx === undefined && ty === undefined) {
        element.setAttribute("transform", `rotate(${rotate})`);
      } else if (tx !== undefined || ty !== undefined) {
        element.setAttribute("transform", `translate(${tx ?? 0} ${ty ?? 0})`);
      } else if (scale !== undefined) {
        element.setAttribute("transform", `scale(${scale})`);
      }
    } else {
      const parts: string[] = [];
      if (tx !== undefined || ty !== undefined) parts.push(`translate(${tx ?? 0}px, ${ty ?? 0}px)`);
      if (rotate !== undefined) parts.push(`rotate(${rotate}deg)`);
      if (scale !== undefined) parts.push(`scale(${scale})`);
      (element as HTMLElement).style.transform = parts.join(" ");
    }
  }
}

class Studio {
  private readonly data: PageData;
  private readonly panes: Pane[];
  private readonly maxDuration: number;
  private readonly scrub: HTMLInputElement | null;
  private readonly output: HTMLElement | null;
  private readonly playButton: HTMLButtonElement | null;
  private readonly replayButton: HTMLButtonElement | null;
  private readonly stillButton: HTMLButtonElement | null;
  private readonly linkMotion: HTMLInputElement | null;
  private readonly linkLabel: HTMLElement | null;
  private readonly status: HTMLElement | null;
  private readonly selectionOutput: HTMLTextAreaElement | null;
  private readonly reduceQuery: MediaQueryList;
  private time = 0;
  private playing = false;
  private still = false;
  private frame = 0;
  private startStamp = 0;
  private selected: string | null;
  private linked = true;
  private readonly times = new Map<string, number>();
  private edits: CopyEditPayload = {};
  private dirty = false;

  constructor(data: PageData) {
    this.data = data;
    this.reduceQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    this.panes = data.candidates
      .map((candidate) => {
        const root = document.querySelector<HTMLElement>(
          `[data-pane="${CSS.escape(candidate.candidate_id)}"]`,
        );
        return root ? new Pane(root, candidate) : null;
      })
      .filter((pane): pane is Pane => pane !== null);
    this.maxDuration = Math.max(
      1,
      ...data.candidates.map((candidate) => candidate.scene?.duration_ms ?? 0),
    );
    this.scrub = document.querySelector<HTMLInputElement>("#cutline-scrub");
    this.output = document.querySelector<HTMLElement>("#cutline-time");
    this.playButton = document.querySelector<HTMLButtonElement>("#cutline-play");
    this.replayButton = document.querySelector<HTMLButtonElement>("#cutline-replay");
    this.stillButton = document.querySelector<HTMLButtonElement>("#cutline-still");
    this.linkMotion = document.querySelector<HTMLInputElement>("#cutline-link");
    this.linkLabel = document.querySelector<HTMLElement>("#cutline-link-label");
    this.status = document.querySelector<HTMLElement>("#cutline-status");
    this.selectionOutput = document.querySelector<HTMLTextAreaElement>("#selection-json");
    this.selected = data.selection?.candidate_id ?? null;
    for (const candidate of data.candidates) this.times.set(candidate.candidate_id, 0);
    this.still = this.reduceQuery.matches || data.selection?.motion_mode === "static";
    this.setupControls();
    this.setupTabs();
    this.setupSelection();
    this.setupCopyFields();
    this.observe();
    this.reflectStill();
    this.seek(this.still ? this.maxDuration : 0);
    this.announce(this.still ? "Motion is reduced. The settled studies are shown." : "Studies ready.");
    this.reduceQuery.addEventListener("change", () => {
      this.still =
        this.reduceQuery.matches || this.stillButton?.getAttribute("aria-pressed") === "true";
      if (this.reduceQuery.matches) this.pause();
      this.reflectStill();
      this.seek(this.reduceQuery.matches ? this.maxDuration : this.time);
      this.announce(
        this.reduceQuery.matches
          ? "Motion preference changed. Settled studies are shown."
          : "Reduced motion is no longer requested. You can enable motion.",
      );
    });
    if (this.selected) this.select(this.selected, false);
    document.documentElement.dataset.enhanced = "true";
    (window as unknown as { __cutlineReady: boolean }).__cutlineReady = true;
    this.exposeTestApi();
  }

  private setupControls(): void {
    if (this.scrub) {
      this.scrub.max = String(this.maxDuration);
      this.scrub.addEventListener("input", () => {
        this.pause();
        this.seek(Number(this.scrub?.value ?? 0));
      });
    }
    this.playButton?.addEventListener("click", () => this.togglePlay());
    this.linkMotion?.addEventListener("change", () => {
      this.linked = this.linkMotion?.checked ?? true;
      if (this.linked) {
        const current = Math.max(...this.times.values(), 0);
        this.seek(current);
      } else {
        this.seek(this.times.get(this.selected ?? "") ?? 0);
      }
      this.reflectLink();
      this.announce(this.linked ? "Both studies share one clock." : "Progress is independent. The scrubber follows the selected study.");
    });
    this.replayButton?.addEventListener("click", () => {
      this.pause();
      this.seek(0);
      this.play();
    });
    this.stillButton?.addEventListener("click", () => {
      if (this.reduceQuery.matches) return;
      this.still = this.stillButton?.getAttribute("aria-pressed") !== "true";
      if (this.still) this.pause();
      this.reflectStill();
      this.seek(this.still ? this.maxDuration : 0);
      this.announce(this.still ? "Still mode. The settled studies are shown." : "Motion enabled. Replay starts the studies.");
    });
    document.querySelectorAll<HTMLButtonElement>("[data-seek]").forEach((button) => {
      button.addEventListener("click", () => {
        this.pause();
        this.seek(Number(button.dataset.seek ?? 0));
      });
    });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") this.pause();
    });
    window.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && this.playing) {
        this.pause();
        this.announce("Playback paused.");
      }
    });
  }

  private setupTabs(): void {
    const tabs = Array.from(document.querySelectorAll<HTMLButtonElement>("[role=tab][data-tab]"));
    if (tabs.length === 0) return;
    const narrow = window.matchMedia("(max-width: 940px)");
    const panes = Array.from(document.querySelectorAll<HTMLElement>("[data-pane]"));
    const apply = (id: string): void => {
      for (const tab of tabs) {
        const active = tab.dataset.tab === id;
        tab.setAttribute("aria-selected", String(active));
        tab.tabIndex = active ? 0 : -1;
      }
      for (const pane of panes) {
        pane.hidden = narrow.matches && pane.dataset.pane !== id;
      }
    };
    const initial = tabs.find((tab) => tab.getAttribute("aria-selected") === "true") ?? tabs[0];
    if (initial?.dataset.tab) apply(initial.dataset.tab);
    for (const [index, tab] of tabs.entries()) {
      tab.addEventListener("click", () => {
        if (tab.dataset.tab) apply(tab.dataset.tab);
      });
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        let next = index;
        if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
        if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
        if (event.key === "Home") next = 0;
        if (event.key === "End") next = tabs.length - 1;
        const target = tabs[next];
        if (target?.dataset.tab) {
          apply(target.dataset.tab);
          target.focus();
        }
      });
    }
    const onChange = (): void => {
      const active = tabs.find((tab) => tab.getAttribute("aria-selected") === "true");
      if (active?.dataset.tab) apply(active.dataset.tab);
    };
    narrow.addEventListener("change", onChange);
  }

  private setupSelection(): void {
    document.querySelectorAll<HTMLButtonElement>("[data-select]").forEach((button) => {
      button.addEventListener("click", () => {
        const id = button.dataset.select;
        if (id) this.select(id, true);
      });
    });
    document.querySelector("#cutline-copy")?.addEventListener("click", () => this.copySelection());
    document.querySelector("#cutline-download")?.addEventListener("click", () => this.downloadSelection());
    document.querySelector("#cutline-download-brief")?.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(this.data.project.brief, null, 2)], {
        type: "application/json",
      });
      this.download(blob, `cutline-brief-${this.data.project.id}.json`);
    });
    document.querySelector("#cutline-copy-brief")?.addEventListener("click", () => {
      const candidate = this.currentCandidate();
      if (!candidate) return;
      void this.copyText(candidate.brief_markdown, "Agent brief copied.");
    });
    const importInput = document.querySelector<HTMLInputElement>("#selection-import");
    importInput?.addEventListener("change", () => {
      const file = importInput.files?.[0];
      if (!file) return;
      void this.importSelection(file);
      importInput.value = "";
    });
  }

  private setupCopyFields(): void {
    document.querySelectorAll<HTMLInputElement>("[data-copy-field]").forEach((input) => {
      input.addEventListener("input", () => {
        const field = input.dataset.copyField as keyof CopyEditPayload | undefined;
        if (!field) return;
        const value = input.value.trim();
        if (value.length === 0) {
          input.setAttribute("aria-invalid", "true");
          return;
        }
        input.removeAttribute("aria-invalid");
        this.edits[field] = value;
        this.applyCopy(field, value);
        this.dirty = true;
        this.updateSelectionOutput();
        this.announce("Draft copy updated in both studies. Recompile to make it authoritative.");
      });
    });
    document.querySelector("#copy-reset")?.addEventListener("click", () => this.resetCopy());
  }

  private resetCopy(): void {
    this.edits = {};
    this.dirty = false;
    const fields = ["product", "headline", "before", "after", "action_label"] as const;
    for (const field of fields) {
      const input = document.querySelector<HTMLInputElement>(`[data-copy-field="${field}"]`);
      if (input) input.value = String(this.data.project[field]);
      this.applyCopy(field, String(this.data.project[field]));
    }
    this.updateSelectionOutput();
    this.announce("Draft copy reset to the compiled brief.");
  }

  private applyCopy(field: keyof CopyEditPayload, value: string): void {
    const selectorMap: Record<string, string> = {
      product: "[data-copy='product']",
      headline: "[data-copy='headline']",
      before: "[data-copy='before']",
      after: "[data-copy='after']",
      action_label: "[data-copy='action_label']",
    };
    const selector = selectorMap[field];
    if (!selector) return;
    for (const element of Array.from(document.querySelectorAll<HTMLElement>(selector))) {
      element.textContent = value;
    }
  }

  private observe(): void {
    const comparison = document.querySelector(".comparison");
    if (!comparison || this.still) return;
    if (typeof IntersectionObserver === "undefined") {
      window.setTimeout(() => this.play(), 260);
      return;
    }
    let fired = false;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting && !fired) {
            fired = true;
            observer.disconnect();
            window.setTimeout(() => {
              if (!this.still && !this.playing) {
                this.seek(0);
                this.play();
              }
            }, 240);
          }
        }
      },
      { threshold: 0.35 },
    );
    observer.observe(comparison);
  }

  private reflectStill(): void {
    const reduce = this.reduceQuery.matches;
    this.still = reduce || this.still;
    this.stillButton?.setAttribute("aria-pressed", String(this.still));
    if (this.stillButton) {
      this.stillButton.textContent = reduce
        ? "Settled (reduced motion)"
        : this.still
          ? "Enable motion"
          : "Still mode";
      this.stillButton.setAttribute("aria-disabled", String(reduce));
      this.stillButton.disabled = reduce;
    }
    if (this.playButton) {
      this.playButton.disabled = this.still;
      this.playButton.textContent = this.playing ? "Pause" : "Play";
    }
    if (this.replayButton) this.replayButton.disabled = this.still;
    if (this.scrub) this.scrub.disabled = this.still;
    document.documentElement.classList.toggle("is-still", this.still);
  }

  private togglePlay(): void {
    if (this.still) return;
    if (this.playing) {
      this.pause();
    } else {
      if (this.time >= this.limit()) this.seek(0);
      this.play();
    }
  }

  private play(): void {
    if (this.still || this.playing) return;
    this.playing = true;
    if (this.playButton) this.playButton.textContent = "Pause";
    this.startStamp = performance.now() - this.time;
    const tick = (now: number): void => {
      if (!this.playing) return;
      const next = now - this.startStamp;
      if (next >= this.limit()) {
        this.seek(this.limit());
        this.pause();
        this.announce("Playback complete. The result is settled.");
        return;
      }
      this.seek(next);
      this.frame = requestAnimationFrame(tick);
    };
    this.frame = requestAnimationFrame(tick);
    this.announce("Playback started.");
  }

  private pause(): void {
    if (this.frame) cancelAnimationFrame(this.frame);
    this.frame = 0;
    if (this.playing) {
      this.playing = false;
      if (this.playButton) this.playButton.textContent = "Play";
      this.reflectStill();
      this.announce("Playback paused.");
    }
  }

  private limit(): number {
    if (this.linked) return this.maxDuration;
    const candidate = this.currentCandidate();
    return candidate?.scene?.duration_ms ?? 0;
  }

  private seek(time: number): void {
    const bounded = Math.max(0, Math.min(this.limit(), time));
    if (this.linked) {
      for (const pane of this.panes) {
        this.times.set(pane.candidate.candidate_id, bounded);
        pane.seek(Math.min(bounded, pane.candidate.scene?.duration_ms ?? 0));
      }
    } else if (this.selected) {
      const pane = this.panes.find((item) => item.candidate.candidate_id === this.selected);
      if (pane) {
        this.times.set(this.selected, bounded);
        pane.seek(bounded);
      }
    }
    this.time = bounded;
    if (this.scrub) {
      this.scrub.max = String(this.limit());
      this.scrub.value = String(this.time);
    }
    if (this.output) this.output.textContent = formatTime(this.time);
    this.updateCurrentBeat();
  }

  private reflectLink(): void {
    if (this.linkMotion) this.linkMotion.checked = this.linked;
    if (this.linkLabel) {
      const candidate = this.currentCandidate();
      this.linkLabel.textContent = this.linked ? "Both studies" : candidate ? `${candidate.direction_name} only` : "Selected study only";
    }
  }

  private updateCurrentBeat(): void {
    for (const button of Array.from(document.querySelectorAll<HTMLButtonElement>("[data-seek]"))) {
      const at = Number(button.dataset.seek ?? 0);
      button.classList.toggle("current", Math.abs(at - this.time) < 120);
      const lane = button.closest(".beat-lane")?.getAttribute("data-lane");
      if (lane === "primary" && Math.abs(at - this.time) < 120) {
        button.setAttribute("aria-current", "true");
      } else {
        button.removeAttribute("aria-current");
      }
    }
  }

  private select(id: string, announce: boolean): void {
    const candidate = this.data.candidates.find((item) => item.candidate_id === id);
    if (!candidate) {
      this.setStatus("That candidate is not part of this revision.", true);
      return;
    }
    this.selected = id;
    for (const button of Array.from(document.querySelectorAll<HTMLButtonElement>("[data-select]"))) {
      button.setAttribute("aria-pressed", String(button.dataset.select === id));
    }
    for (const card of Array.from(document.querySelectorAll<HTMLElement>("[data-decision]"))) {
      card.dataset.selected = String(card.dataset.decision === id);
    }
    for (const pane of Array.from(document.querySelectorAll<HTMLElement>("[data-pane]"))) {
      pane.dataset.selected = String(pane.dataset.pane === id);
    }
    this.updateSelectionOutput();
    this.reflectLink();
    if (!this.linked) this.seek(this.times.get(id) ?? 0);
    this.setStatus(`${candidate.direction_name} / ${candidate.treatment_name} selected.`);
    if (announce) this.announce(`${candidate.direction_name} selected. The selection is ready to export.`);
  }

  private currentCandidate(): Candidate | undefined {
    return this.data.candidates.find((candidate) => candidate.candidate_id === this.selected);
  }

  private selectionPayload(): SelectionPayload | null {
    const candidate = this.currentCandidate();
    if (!candidate) return null;
    return {
      schema_version: this.data.schema_version,
      project_id: this.data.project.id,
      revision: this.data.project.revision,
      candidate_id: candidate.candidate_id,
      direction_id: candidate.direction_id,
      treatment_id: candidate.treatment_id,
      palette_id: candidate.direction_id,
      type_id: candidate.direction_id,
      timing_profile: "authored",
      motion_mode: this.still ? "reduced" : "auto",
      method: "guided",
      reason: null,
      plan_hash: candidate.plan_hash,
      compatibility_notes: [],
      edits: this.edits,
    };
  }

  private updateSelectionOutput(): void {
    if (!this.selectionOutput) return;
    const payload = this.selectionPayload();
    this.selectionOutput.value = payload ? JSON.stringify(payload, null, 2) : "";
    const state = this.dirty
      ? "Draft copy edits are included. Recompile to make them authoritative."
      : "Selection is portable. Import it with cutline import selection.";
    if (this.status && !this.status.classList.contains("error")) this.status.textContent = state;
  }

  private copySelection(): void {
    const payload = this.selectionPayload();
    if (!payload) return;
    void this.copyText(JSON.stringify(payload, null, 2), "Selection copied as JSON.");
  }

  private downloadSelection(): void {
    const payload = this.selectionPayload();
    if (!payload) return;
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    this.download(blob, `cutline-selection-${payload.project_id}-${payload.candidate_id}.json`);
    this.announce("Selection downloaded.");
  }

  private async importSelection(file: File): Promise<void> {
    if (file.size > 64_000) {
      this.setStatus("That file is too large for a Cutline selection.", true);
      return;
    }
    let parsed: unknown;
    try {
      parsed = JSON.parse(await file.text());
    } catch {
      this.setStatus("That file is not valid JSON. The current selection is unchanged.", true);
      return;
    }
    if (!parsed || typeof parsed !== "object") {
      this.setStatus("That file does not contain a selection object.", true);
      return;
    }
    const payload = parsed as Partial<SelectionPayload>;
    if (
      typeof payload.project_id !== "string" ||
      typeof payload.candidate_id !== "string" ||
      typeof payload.plan_hash !== "string" ||
      typeof payload.revision !== "number"
    ) {
      this.setStatus("The selection is missing project, candidate, revision or plan hash.", true);
      return;
    }
    if (payload.project_id !== this.data.project.id) {
      this.setStatus(`That selection belongs to project ${payload.project_id}, not ${this.data.project.id}.`, true);
      return;
    }
    const candidate = this.data.candidates.find((item) => item.candidate_id === payload.candidate_id);
    if (!candidate) {
      this.setStatus("The selected candidate is not present in this revision. Recompile the studies.", true);
      return;
    }
    if (payload.plan_hash !== candidate.plan_hash) {
      this.setStatus("REVISION_CONFLICT: this selection was made against a different plan. Reload the latest studies before selecting.", true);
      return;
    }
    if (payload.revision < this.data.project.revision) {
      this.setStatus(`This selection was made against revision ${payload.revision}; the current revision is ${this.data.project.revision}. The matching plan hash was accepted.`);
    }
    this.edits = payload.edits ?? {};
    const fields = ["product", "headline", "before", "after", "action_label"] as const;
    for (const field of fields) {
      const value = this.edits[field];
      if (typeof value !== "string" || value.length === 0) continue;
      const input = document.querySelector<HTMLInputElement>(`[data-copy-field="${field}"]`);
      if (input) input.value = value;
      this.applyCopy(field, value);
    }
    this.dirty = Object.keys(this.edits).length > 0;
    this.select(payload.candidate_id, false);
    this.setStatus("Selection imported and validated against this plan.");
    this.announce("Selection imported.");
  }

  private async copyText(text: string, message: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(text);
      this.announce(message);
      this.setStatus(message);
    } catch {
      if (this.selectionOutput) {
        this.selectionOutput.value = text;
        this.selectionOutput.focus();
        this.selectionOutput.select();
      }
      this.setStatus("Clipboard access was blocked. The JSON is selected in the text area for manual copy.");
    }
  }

  private download(blob: Blob, name: string): void {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.rel = "noopener";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  private setStatus(message: string, error = false): void {
    if (!this.status) return;
    this.status.textContent = message;
    this.status.classList.toggle("error", error);
  }

  private announce(message: string): void {
    const live = document.querySelector<HTMLElement>("#cutline-live");
    if (live) live.textContent = message;
  }

  private exposeTestApi(): void {
    const api = {
      seek: (ms: number) => {
        this.pause();
        this.seek(ms);
      },
      settled: () => {
        this.pause();
        this.seek(this.maxDuration);
      },
      play: () => this.play(),
      pause: () => this.pause(),
      select: (id: string) => this.select(id, false),
      state: () => ({
        time: this.time,
        playing: this.playing,
        still: this.still,
        selected: this.selected,
        linked: this.linked,
        times: Object.fromEntries(this.times),
        edits: this.edits,
      }),
      selection: () => this.selectionPayload(),
    };
    (window as unknown as { cutline: typeof api }).cutline = api;
  }
}

const boot = (): void => {
  const data = findData();
  if (!data) {
    const status = document.getElementById("cutline-status");
    if (status) status.textContent = "The embedded study data is missing. The settled studies remain readable.";
    return;
  }
  const studio = new Studio(data);
  void studio;
};

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot, { once: true });
} else {
  boot();
}
