/** Shared numeric evaluator. The Python compiler implements the same five curves. */

export interface Track {
  target: string;
  property:
    | "path_progress"
    | "opacity"
    | "translate_x"
    | "translate_y"
    | "scale"
    | "rotate"
    | "emphasis"
    | "stroke_width"
    | "width";
  from: number;
  to: number;
  start_ms: number;
  duration_ms: number;
  ease: "linear" | "out_cubic" | "in_out_cosine" | "out_quad" | "in_out_cubic";
}

export interface Scene {
  id: string;
  section_id: string;
  purpose: string;
  duration_ms: number;
  tracks: Track[];
  persistent: string[];
  sample_ms: number[];
  reason?: string;
  description?: string;
}

export const clamp = (value: number, low = 0, high = 1): number =>
  Math.min(high, Math.max(low, value));

export const EASINGS: Record<Track["ease"], (p: number) => number> = {
  linear: (p) => p,
  out_cubic: (p) => 1 - (1 - p) ** 3,
  in_out_cosine: (p) => (1 - Math.cos(Math.PI * p)) / 2,
  out_quad: (p) => 1 - (1 - p) ** 2,
  in_out_cubic: (p) => (p < 0.5 ? 4 * p ** 3 : 1 - ((-2 * p + 2) ** 3) / 2),
};

export const evaluate = (track: Track, time: number): number => {
  const progress =
    track.duration_ms === 0
      ? time >= track.start_ms
        ? 1
        : 0
      : clamp((time - track.start_ms) / track.duration_ms);
  return track.from + (track.to - track.from) * EASINGS[track.ease](progress);
};
