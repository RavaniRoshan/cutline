"""Prepare an offline, reproducible evaluation workspace.

This generates a comparison viewer, a blank scoring sheet, a scorer and an
honest report template. It never manufactures a rating.
"""

from __future__ import annotations

import json
import random
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cutline.domain.evaluation import render_report

LABELS = ["A", "B", "C", "D"]


def _prompts(repo: Path) -> dict[str, Any]:
    path = repo / "eval" / "prompts.json"
    if not path.exists():
        from cutline.paths import default_data_dir

        path = default_data_dir() / "eval" / "prompts.json"
    if not path.exists():
        raise FileNotFoundError("eval/prompts.json is not available in this installation")
    return json.loads(path.read_text(encoding="utf-8"))


def prepare_eval(service: Any, *, offline: bool = True, out: Path, generated_at: str | None = None) -> dict[str, Any]:
    repo = Path(__file__).resolve().parents[2] if (Path(__file__).resolve().parents[2] / "eval").exists() else Path.cwd()
    payload = _prompts(repo)
    out = out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    timestamp = generated_at or datetime.now(UTC).isoformat(timespec="seconds")
    runs: list[dict[str, Any]] = []
    answer_key: dict[str, dict[str, dict[str, str]]] = {}
    results_total = 0
    for prompt in payload["prompts"]:
        outcome = service.search_references(prompt["input"], limit=4, providers=["local"])
        rows = outcome.as_dict()["results"]
        shuffled = list(rows)
        random.Random(f"{service.catalog.version}:{prompt['id']}").shuffle(shuffled)
        labeled = []
        key: dict[str, dict[str, str]] = {}
        for label, row in zip(LABELS, shuffled, strict=False):
            provenance = row.get("provenance") or {}
            url = provenance.get("url")
            domain = "cutline-original"
            if url:
                from urllib.parse import urlparse

                domain = urlparse(url).hostname or "unknown"
            labeled.append(
                {
                    "label": label,
                    "id": row["id"],
                    "title": row["title"],
                    "section": row.get("section"),
                    "job": row.get("job"),
                    "fit": row.get("fit"),
                    "limitation": row.get("limitation"),
                    "availability": row.get("availability"),
                    "domain": domain,
                }
            )
            key[label] = {"id": row["id"], "domain": domain}
        answer_key[prompt["id"]] = key
        results_total += len(labeled)
        runs.append(
            {
                "query_id": prompt["id"],
                "input": prompt["input"],
                "expected_intent": prompt.get("expected_intent", []),
                "exclusions": prompt.get("exclusions", []),
                "results": labeled,
                "warnings": outcome.warnings,
                "catalog_version": service.catalog.version,
                "provider_mode": "offline-local",
            }
        )
    automated = {
        "prompts": len(runs),
        "queries_with_results": sum(1 for run in runs if run["results"]),
        "queries_with_fewer_than_two": sum(1 for run in runs if len(run["results"]) < 2),
        "results": results_total,
    }
    manifest = {
        "schema_version": "1.0",
        "generated_at": timestamp,
        "catalog_version": service.catalog.version,
        "provider_mode": "offline-local",
        "prompts": len(runs),
        "results": results_total,
        "queries_with_results": automated["queries_with_results"],
        "queries_with_fewer_than_two": automated["queries_with_fewer_than_two"],
        "human_reviews": 0,
        "note": "Automated retrieval output only. No relevance judgment has been made.",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (out / "runs.jsonl").write_text("".join(json.dumps(run, ensure_ascii=False) + "\n" for run in runs), encoding="utf-8")
    (out / "answer-key.json").write_text(json.dumps(answer_key, indent=2) + "\n", encoding="utf-8")
    (out / "viewer.html").write_text(_viewer(runs, timestamp), encoding="utf-8")
    (out / "scoring-sheet.csv").write_text(
        "query_id,reviewer,label,judgment,rationale,constraint_violation\n", encoding="utf-8"
    )
    no_scores = {
        "status": "no scores",
        "queries": len(runs),
        "reviews": 0,
        "relevant_at_4": {},
        "coverage": {"queries_with_a_relevant_result": 0, "queries": len(runs), "ratio": 0.0},
        "domain_diversity": {"mean_distinct_domains": 0.0, "queries_measured": 0},
        "hard_constraint_violations": {"yes": 0, "no": 0, "unknown": 0},
        "queries_with_fewer_than_two_useful": [],
        "missing_results": {"expected": 4 * len(runs), "scored": 0, "missing": 4 * len(runs)},
        "disagreements": [],
        "warnings": ["No human scores were supplied. Nothing was inferred."],
    }
    (out / "report.md").write_text(render_report(no_scores, generated_at=timestamp, automated=automated), encoding="utf-8")
    score_source = repo / "eval" / "score.py"
    if score_source.exists():
        shutil.copyfile(score_source, out / "score.py")
    comparison = repo / "eval" / "comparison"
    if comparison.exists():
        destination = out / "comparison"
        destination.mkdir(exist_ok=True)
        for item in comparison.iterdir():
            if item.is_file():
                shutil.copyfile(item, destination / item.name)
    return {
        "out": str(out),
        "viewer": str(out / "viewer.html"),
        "scoring_sheet": str(out / "scoring-sheet.csv"),
        "report": str(out / "report.md"),
        "manifest": str(out / "manifest.json"),
        "runs": str(out / "runs.jsonl"),
        "answer_key": str(out / "answer-key.json"),
        "automated": automated,
        "human_reviews": 0,
        "note": "No human ratings were created. The answer key is separate from the viewer.",
    }


def _viewer(runs: list[dict[str, Any]], generated_at: str) -> str:
    sections = []
    for run in runs:
        cards = []
        for result in run["results"]:
            label = result["label"]
            group = f"judgment-{run['query_id']}-{label}"
            cards.append(
                f"""
      <article class="result" aria-labelledby="result-{run['query_id']}-{label}">
        <header><span class="label" aria-hidden="true">{label}</span><h3 id="result-{run['query_id']}-{label}">{html_escape(result['title'])}</h3><span class="meta">{html_escape(str(result.get('section') or ''))} · {html_escape(str(result.get('job') or ''))}</span></header>
        <p>{html_escape(str(result.get('fit') or ''))}</p>
        <p class="limit"><strong>Limit</strong> {html_escape(str(result.get('limitation') or ''))}</p>
        <fieldset>
          <legend>Was this reference useful for the prompt?</legend>
          <label><input type="radio" name="{group}" value="relevant"> Relevant</label>
          <label><input type="radio" name="{group}" value="partial"> Partially useful</label>
          <label><input type="radio" name="{group}" value="irrelevant"> Irrelevant</label>
        </fieldset>
        <label class="block">One-line rationale <input type="text" name="rationale-{run['query_id']}-{label}" maxlength="240"></label>
        <label class="block">Explicit constraint violation?
          <select name="constraint-{run['query_id']}-{label}"><option value="">Not judged</option><option value="no">No</option><option value="yes">Yes</option><option value="unknown">Unknown</option></select>
        </label>
      </article>"""
        )
        warnings = "".join(f"<li>{html_escape(str(warning))}</li>" for warning in run["warnings"])
        sections.append(
            f"""
    <section class="prompt" data-query="{run['query_id']}">
      <p class="eyebrow">Prompt {run['query_id']}</p>
      <h2>{html_escape(run['input'])}</h2>
      <p class="muted">Frozen expected intent: {html_escape(', '.join(run['expected_intent']))}{(' · Exclusions: ' + html_escape(', '.join(run['exclusions']))) if run['exclusions'] else ''}</p>
      {('<ul class="warnings">' + warnings + '</ul>') if warnings else ''}
      <div class="results">{''.join(cards) or '<p class="empty">No reference passed the local confidence floor. Record that honestly; do not invent a result.</p>'}</div>
    </section>"""
        )
    rows = "".join(sections)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cutline reference evaluation</title>
<style>
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #e9e8e2; color: #1b1a17; font: 15px/1.55 "Segoe UI", system-ui, Arial, sans-serif; }}
header.top {{ background: #f7f6f1; border-bottom: 1px solid #cfccc2; padding: 22px 24px; }}
.wrap {{ max-width: 1100px; margin: 0 auto; }}
h1 {{ margin: 0 0 6px; font-size: 25px; letter-spacing: -.03em; }}
.muted {{ color: #67645c; }}
.prompt {{ background: #f7f6f1; border: 1px solid #cfccc2; margin: 24px auto; padding: 20px; max-width: 1100px; }}
.eyebrow {{ font: 11px/1.4 "Courier New", monospace; letter-spacing: .09em; text-transform: uppercase; color: #67645c; margin: 0 0 4px; }}
.prompt h2 {{ margin: 0 0 6px; font-size: 20px; }}
.results {{ display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 12px; margin-top: 16px; }}
.result {{ background: #fff; border: 1px solid #d8d4ca; padding: 12px; min-width: 0; }}
.result header {{ display: grid; grid-template-columns: auto minmax(0,1fr); gap: 4px 9px; align-items: baseline; }}
.result h3 {{ margin: 0; font-size: 15px; }}
.label {{ width: 23px; height: 23px; display: inline-grid; place-items: center; background: #1b1a17; color: #fff; font: 700 11px/1 "Courier New", monospace; border-radius: 50%; }}
.meta {{ grid-column: 2; color: #67645c; font: 10px/1.4 "Courier New", monospace; text-transform: uppercase; }}
.result p {{ font-size: 12.5px; margin: 8px 0; }}
.result .limit {{ color: #67645c; }}
fieldset {{ border: 1px solid #d8d4ca; margin: 8px 0; padding: 7px 9px; }}
legend {{ font: 10px/1.3 "Courier New", monospace; text-transform: uppercase; letter-spacing: .05em; color: #67645c; }}
fieldset label {{ margin-right: 10px; font-size: 12px; min-height: 36px; display: inline-flex; align-items: center; gap: 4px; }}
.block {{ display: grid; gap: 3px; font-size: 11px; color: #67645c; margin-top: 7px; }}
.block input, .block select {{ min-height: 36px; padding: 5px 7px; border: 1px solid #b8b3a7; font: 12px inherit; background: #fff; }}
.toolbar {{ position: sticky; top: 0; z-index: 5; background: #e9e8e2; border-bottom: 1px solid #cfccc2; padding: 12px 24px; display: flex; gap: 12px; flex-wrap: wrap; align-items: center; }}
.toolbar input {{ min-height: 40px; padding: 6px 9px; border: 1px solid #b8b3a7; }}
.toolbar button {{ min-height: 40px; padding: 8px 14px; background: #1b1a17; color: #fff; border: 0; font-weight: 700; cursor: pointer; }}
.toolbar button.secondary {{ background: transparent; color: #1b1a17; border: 1px solid #1b1a17; }}
.feedback {{ min-height: 22px; font-size: 12px; }}
.warnings {{ color: #8a3d22; font-size: 12px; }}
.empty {{ border: 1px dashed #b8b3a7; padding: 14px; color: #67645c; }}
footer {{ padding: 24px; text-align: center; color: #67645c; font-size: 12px; }}
:focus-visible {{ outline: 3px solid #1f5c8b; outline-offset: 2px; }}
@media (max-width: 760px) {{ .results {{ grid-template-columns: minmax(0,1fr); }} }}
</style>
</head>
<body>
<header class="top"><div class="wrap"><h1>Cutline reference evaluation</h1><p class="muted">Offline viewer · generated {html_escape(generated_at)} · labels are randomized per prompt. No relevance judgment has been made for you.</p></div></header>
<div class="toolbar">
  <label for="reviewer">Reviewer</label><input id="reviewer" maxlength="60" autocomplete="off" placeholder="Initials or pseudonym">
  <button type="button" id="download">Download scores CSV</button>
  <button type="button" class="secondary" id="copy">Copy CSV</button>
  <span class="feedback" id="feedback" role="status"></span>
</div>
<main class="wrap">{rows}</main>
<footer>Blank judgments are omitted. The answer key is a separate file; do not open it while reviewing.</footer>
<script>
const rows = {json.dumps([{"query_id": run["query_id"], "labels": [result["label"] for result in run["results"]]} for run in runs], ensure_ascii=False)};
const csvEscape = value => '"' + String(value ?? '').replaceAll('"', '""') + '"';
function collect() {{
  const reviewer = document.getElementById('reviewer').value.trim();
  const lines = ['query_id,reviewer,label,judgment,rationale,constraint_violation'];
  let complete = 0;
  for (const row of rows) {{
    for (const label of row.labels) {{
      const checked = document.querySelector('input[name="judgment-' + row.query_id + '-' + label + '"]:checked');
      if (!checked) continue;
      complete += 1;
      const rationale = document.querySelector('input[name="rationale-' + row.query_id + '-' + label + '"]').value;
      const violation = document.querySelector('select[name="constraint-' + row.query_id + '-' + label + '"]').value;
      lines.push([row.query_id, reviewer, label, checked.value, rationale, violation].map(csvEscape).join(','));
    }}
  }}
  return {{ text: lines.join('\\n') + '\\n', complete }};
}}
async function copyText(text) {{
  try {{ await navigator.clipboard.writeText(text); return true; }} catch {{ return false; }}
}}
document.getElementById('download').addEventListener('click', () => {{
  const {{ text, complete }} = collect();
  const blob = new Blob([text], {{ type: 'text/csv' }});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = 'cutline-scores.csv'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1200);
  document.getElementById('feedback').textContent = complete ? `${{complete}} judged result(s) prepared for download.` : 'No judgments yet. Nothing downloaded.';
}});
document.getElementById('copy').addEventListener('click', async () => {{
  const {{ text, complete }} = collect();
  if (!complete) {{ document.getElementById('feedback').textContent = 'No judgments yet. Nothing to copy.'; return; }}
  const ok = await copyText(text);
  document.getElementById('feedback').textContent = ok ? 'Scores copied as CSV.' : 'Clipboard blocked. Use Download instead.';
}});
</script>
</body>
</html>"""


def html_escape(value: str) -> str:
    import html

    return html.escape(value, quote=True)
