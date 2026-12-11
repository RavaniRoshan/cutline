# ADR 0003: One resolved plan feeds every artifact

Status: accepted · 2026-12-11

## Context

Design, motion, page and preview outputs can drift when each is produced by an independent template.

## Decision

Compile the brief, references and selection into one immutable `ResolvedPlan`. Derive DESIGN.md, MOTION.md, PAGE.md, tokens.css, timeline.json, preview.html, studies.html and the manifest from it. Validate cross-file consistency on structured fields, never by comparing prose numbers.

## Consequences

- A template cannot invent a timing or colour.
- A plan hash identifies the choice and detects stale selections.
- Every artifact can be traced to one revision.
- Failed builds leave the previous valid export untouched.
