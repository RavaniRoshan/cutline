# 90-second demo script

Screen recording of the real product at 1440x900, cut to 1280x720. No mock data. Use the committed Backstop fixture. A phone crop at 390 px shows the stacked study.

| Time | Picture | Voiceover / on-screen |
|---|---|---|
| 0-8 s | The two study slips, slowly switching A/B | "Same brief. Same words. Same button. Two completely different decisions." |
| 8-20 s | The brief editor and one-line product summary | "Cutline starts with one sentence, the visitor's doubt and a state change. No URLs, no gallery account." |
| 20-35 s | Studio page, both studies, play from 0 | "It composes two studies of the same story. Composition, visual device and motion change. The copy does not." |
| 35-50 s | Scrub to 720 and 1260 ms; the boundary stays fixed | "The trace stops at a fixed boundary. The instrument reaches a threshold. All timings are authored, not scraped from a reference site." |
| 50-62 s | Click B, then export the selection | "Choose a direction. The selection carries the plan hash, so a stale choice cannot silently compile." |
| 62-75 s | `DESIGN.md`, `MOTION.md`, `PAGE.md`, `tokens.css` quickly stacked | "One resolved plan feeds the page, the motion contract, the tokens and the review assertions." |
| 75-85 s | `preview.html`, scroll to the simulator, set limit 12 | "The received page is real: working actions, a labeled example, keyboard controls and a settled state without JavaScript." |
| 85-90 s | End card: Cutline, demo URL, Apache-2.0 | "Local-first. Open source. Two directions, one decision." |

## Production notes
- Record the actual screen at device scale 1. Use a readable cursor size.
- Cut pauses and loading; never speed through a state so it becomes misleading.
- Caption every claim. Keep the disclosure "illustrative" visible.
- Provide a silent version with burned-in captions and a separate transcript.
- Do not show the private project path in the terminal or the address bar. Record from a clean demo directory.
- Export MP4 H.264 plus a poster frame. Keep the raw recording out of the repository.
