"""Static reference catalogue pages with a client-side filter runtime."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from cutline.adapters.catalog import CatalogData
from cutline.data import get_direction, package_assets_dir
from cutline.domain.color import resolve_tokens
from cutline.html.visuals import render_visual


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _card(record: Any, catalog: CatalogData) -> str:
    direction = None
    if record.study_id and record.study_id in catalog.studies:
        study = catalog.studies[record.study_id]
        direction = get_direction(study.candidates[0].direction_id)
    spine = direction.colors.action if direction else "#1b1a17"
    source = record.source.kind.value
    return f"""
    <li class="catalog-card" data-catalog-card
        data-search="{_esc(' '.join([record.question, record.lesson, record.mechanism, record.avoid_when, ' '.join(record.feeling), record.section.value, ' '.join(p.value for p in record.purpose), source, record.study_id or '']))}"
        data-section="{_esc(record.section.value)}"
        data-purpose="{_esc('|'.join(p.value for p in record.purpose))}"
        data-feeling="{_esc('|'.join(record.feeling))}"
        data-source="{_esc(source)}">
      <a href="{_esc(record.id)}.html">
        <span class="spine" style="--spine:{_esc(spine)}" aria-hidden="true"></span>
        <p class="eyebrow">{_esc(record.section.value)} · {_esc(record.purpose[0].value)} · {_esc(source)}</p>
        <h2>{_esc(record.question)}</h2>
        <p>{_esc(record.lesson)}</p>
        <p class="meta">{_esc(' · '.join(record.feeling[:3]))}</p>
      </a>
    </li>"""


def _preview(record: Any, catalog: CatalogData) -> str:
    if not record.study_id or record.study_id not in catalog.studies:
        return ""
    study = catalog.studies[record.study_id]
    candidate = study.candidates[0]
    direction = get_direction(candidate.direction_id)
    visual = render_visual(study, candidate, direction)
    tokens = resolve_tokens(direction)
    return f"""
    <section class="detail-block">
      <h2>Original study</h2>
      <div class="study-preview dir-{_esc(direction.id.value)}" style="{_esc(tokens.as_css_vars())}">
        <div class="top"><span>{_esc(study.product)}</span><span>{_esc(direction.name)} / {_esc(visual.treatment)}</span></div>
        <h2>{_esc(study.headline)}</h2>
        <svg viewBox="0 0 560 340" role="img" aria-labelledby="study-preview-title">
          <title id="study-preview-title">{_esc(visual.alt)}</title>
          {visual.svg}
        </svg>
        <p class="caption">{_esc(study.captions[0] if study.captions else study.summary)}</p>
      </div>
      <p style="margin-top:10px;color:#67645c;font-size:12px">Authored illustration and timing. Not a capture of a third-party site.</p>
    </section>"""


def _detail(record: Any, catalog: CatalogData) -> str:
    source = record.source
    source_line = (
        f'<a href="{_esc(source.url)}" rel="noopener noreferrer">{_esc(source.url)}</a>'
        if source.url
        else "Original Cutline study. No external URL."
    )
    rights = record.rights
    motion = record.motion
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(record.question)} · Cutline catalogue</title>
<style>{(package_assets_dir() / "catalog.css").read_text(encoding="utf-8")}</style>
</head>
<body>
<div class="catalog-shell">
  <header class="catalog-header">
    <a class="catalog-wordmark" href="index.html"><i aria-hidden="true"></i>Cutline catalogue</a>
    <a class="back" href="index.html">← All references</a>
  </header>
  <main>
    <div class="detail-header">
      <p class="eyebrow">{_esc(record.section.value)} · {' · '.join(p.value for p in record.purpose)} · <span class="tag">{_esc(source.kind.value)}</span></p>
      <h1>{_esc(record.question)}</h1>
      <p class="lede">{_esc(record.lesson)}</p>
    </div>
    <div class="detail-grid">
      <section class="detail-block">
        <h2>What it teaches</h2>
        <h3>Mechanism</h3><p>{_esc(record.mechanism)}</p>
        <h3>When it fails</h3><p>{_esc(record.avoid_when)}</p>
        <h3>Mobile</h3><p>{_esc(record.mobile)}</p>
        <h3>Accessibility</h3><p>{_esc(record.accessibility)}</p>
        <h3>Text alternative</h3><p>{_esc(record.text_alternative)}</p>
        <h3>Takeaway</h3><p>{_esc(record.takeaway or 'Not recorded.')}</p>
        <h3>Limitation</h3><p>{_esc(record.limitation or 'Not recorded.')}</p>
        <h3>Source</h3><p class="route">{source_line}</p>
        <p style="color:#67645c;font-size:12px">Creator: {_esc(source.creator or 'unknown')} · language {_esc(record.language)} · observed {_esc(record.observed_at or 'unknown')}</p>
      </section>
      <aside class="detail-block">
        <h2>Record</h2>
        <dl class="facts">
          <div><dt>ID</dt><dd class="route">{_esc(record.id)}</dd></div>
          <div><dt>Review</dt><dd>{_esc(record.review.state.value)}</dd></div>
          <div><dt>Checked</dt><dd>{_esc(record.review.checked_at or 'unknown')}</dd></div>
          <div><dt>Reviewer</dt><dd>{_esc(record.review.reviewer_type)}</dd></div>
          <div><dt>Confidence</dt><dd>{record.confidence:.2f}</dd></div>
          <div><dt>Cost</dt><dd>{_esc(record.cost.value)}</dd></div>
        </dl>
        <h3>Motion observation</h3>
        <p>Trigger {_esc(motion.trigger)} · basis {_esc(motion.evidence.value)} · duration {motion.duration_ms if motion.duration_ms is not None else 'unknown'} ms · uncertainty {motion.uncertainty_ms if motion.uncertainty_ms is not None else 'unknown'} ms.</p>
        <p>{_esc(motion.note or 'No motion note.')}</p>
        <h3>Evidence categories</h3>
        <p>{_esc(', '.join(item.value for item in record.evidence) or motion.evidence.value)}</p>
        <h3>Rights</h3>
        <ul class="rights-list">
          <li><span>Metadata</span><span>{_esc(rights.metadata)}</span></li>
          <li><span>Media</span><span>{_esc(rights.media)}</span></li>
          <li><span>Credit</span><span>{_esc(rights.credit)}</span></li>
          <li><span>Licence</span><span>{_esc(rights.license or 'not recorded')}</span></li>
          <li><span>Permitted</span><span>{_esc(', '.join(rights.permitted_uses) or 'none')}</span></li>
          <li><span>Expires</span><span>{_esc(rights.expires_at or 'no expiry recorded')}</span></li>
        </ul>
        <p style="margin-top:10px;color:#67645c;font-size:12px">A link does not establish rights to its media. Missing permission means that use stays disabled.</p>
        <h3>Review note</h3><p>{_esc(record.review.note or 'No note.')}</p>
      </aside>
    </div>
    {_preview(record, catalog)}
  </main>
  <footer class="catalog-footer"><span>Cutline reference catalogue · Apache-2.0 original work</span><span>No external content is copied into this page.</span></footer>
</div>
</body>
</html>"""


def build_catalog_pages(catalog: CatalogData, out: Path) -> list[str]:
    out = out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    records = [record for record in catalog.sections.values() if record.source.kind.value != "original_fixture"]
    records.sort(key=lambda record: (record.section.value, record.id))
    counts = catalog.counts()
    sections = sorted({record.section.value for record in records})
    purposes = sorted({purpose.value for record in records for purpose in record.purpose})
    feelings = sorted({feeling for record in records for feeling in record.feeling})
    sources = sorted({record.source.kind.value for record in records})
    options = lambda values: "".join(f'<option value="{_esc(value)}">{_esc(value.replace("-", " "))}</option>' for value in values)  # noqa: E731
    runtime = (package_assets_dir() / "cutline-catalog.js").read_text(encoding="utf-8")
    index = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cutline reference catalogue</title>
<style>{(package_assets_dir() / "catalog.css").read_text(encoding="utf-8")}</style>
</head>
<body>
<div class="catalog-shell">
  <header class="catalog-header">
    <a class="catalog-wordmark" href="index.html"><i aria-hidden="true"></i>Cutline catalogue</a>
    <a class="back" href="../studies.html">← Direction studies</a>
  </header>
  <main>
    <div class="catalog-intro">
      <div><h1>Reference catalogue</h1><p>Original Cutline studies with their lessons, contraindications, evidence basis and rights. Live third-party references are counted separately and none are claimed here.</p></div>
      <span class="count-badge">{counts.original_studies} original studies · {counts.live_lessons} live lessons</span>
    </div>
    <form class="filters" id="catalog-filters" role="search" aria-label="Filter references">
      <div class="field"><label for="catalog-search">Search</label><input id="catalog-search" type="search" name="q" placeholder="budget, editorial, onboarding…" autocomplete="off"></div>
      <div class="field"><label for="filter-section">Section</label><select id="filter-section" name="section"><option value="">All</option>{options(sections)}</select></div>
      <div class="field"><label for="filter-purpose">Purpose</label><select id="filter-purpose" name="purpose"><option value="">All</option>{options(purposes)}</select></div>
      <div class="field"><label for="filter-feeling">Feeling</label><select id="filter-feeling" name="feeling"><option value="">All</option>{options(feelings)}</select></div>
      <div class="field"><label for="filter-source">Source</label><select id="filter-source" name="source"><option value="">All</option>{options(sources)}</select></div>
      <button type="button" id="catalog-reset">Reset</button>
    </form>
    <p class="catalog-count" id="catalog-count" role="status">{len(records)} of {len(records)} records</p>
    <noscript><p class="empty-state">JavaScript is off. All {len(records)} records are shown below; filters need JavaScript.</p></noscript>
    <ul class="catalog-grid">
      {''.join(_card(record, catalog) for record in records)}
    </ul>
    <p class="empty-state" id="catalog-empty" hidden>No record matches those filters. Clear a filter or search for a broader design problem.</p>
    <p style="color:#67645c;font-size:12px;max-width:70ch">A link does not establish rights to its media. Synthetic test fixtures are excluded from these counts. The public live-reference collection is a development build until real reviewed sources exist.</p>
  </main>
  <footer class="catalog-footer"><span>Cutline · offline · Apache-2.0 original work</span><span>{_esc(catalog.version)}</span></footer>
</div>
<script>{runtime.replace("</script>", "<\\/script>")}</script>
</body>
</html>"""
    (out / "index.html").write_text(index, encoding="utf-8")
    written = ["index.html"]
    for record in records:
        name = f"{record.id}.html"
        (out / name).write_text(_detail(record, catalog), encoding="utf-8")
        written.append(name)
    return written
