# Controlled page comparison

This harness tests whether the Cutline workflow improves a page over a plain prompt and gallery search alone. It is **not run**.

## Conditions

| ID | Intervention |
|---|---|
| A | Plain product prompt |
| B | Same prompt plus gallery search |
| C | Same prompt, same gallery access and the Cutline workflow |

## Protocol

- Use the same base model, agent version, assets, user content, tools other than the intervention, time and output budget for every run.
- Use a clean working directory per run. Rotate condition order. Keep failed runs.
- Record model settings, prompts, tool calls, elapsed time and any reported cost in `runs.jsonl` using `session-template.json`.
- Capture anonymous recordings of equivalent duration and stills at identical widths. Hide condition labels.
- Ask reviewers: what the product does after five seconds, where they would click, which page fits the audience, what confused them, and whether movement prevented reading. Include a reduced-motion pass.
- Ask the creator whether choosing a direction required unfamiliar design terms.
- Require at least three independent ratings per brief for the directional assessment.

## Exploratory decision rule

C is preferred over B on at least 7 of 10 briefs, with no decline in correctly understood product purpose and no additional blocking accessibility defects. Record ties as ties. This is a small exploratory signal, not general proof.

## Files

- `briefs.json` - the ten briefs.
- `session-template.json` - one run record shape.
- `runs.jsonl` - not created until real runs exist.
