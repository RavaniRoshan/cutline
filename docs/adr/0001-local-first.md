# ADR 0001: Local-first operation

Status: accepted · 2026-12-11

## Context

The product must work without mandatory paid APIs, accounts or a hosted database. Coding agents already provide language reasoning, and design references are sensitive to what a user is building.

## Decision

The core package runs entirely locally. It ships original catalogue records, a deterministic ranker, a compiler and a local browser worker. Remote reference discovery is an optional adapter that is off by default and receives only normalized public filters. No hidden model call is made and repository contents are never transmitted for ranking.

## Consequences

- The offline path must be complete and tested.
- Provider failure degrades to local results with a warning.
- Every remote field needs an explicit privacy boundary.
- Hosted collaboration and a crawler farm are out of scope.
