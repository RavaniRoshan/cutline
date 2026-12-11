# ADR 0002: Host agent and Cutline server split

Status: accepted · 2026-12-11

## Context

Two kinds of intelligence are involved: language judgment about a repository and product, and deterministic design mechanics (geometry, timing, validation, replay).

## Decision

The host language model summarizes the repository, judges content fit, describes emotional intent, writes original copy and applies changes. Cutline supplies validated references, constraints, exact geometry, replayable states, reproducible exports and review evidence. Cutline does not call a model.

## Consequences

- A text-only client still receives rationale and implementation detail.
- The MCP surface stays small and inspectable.
- Semantic judgment cannot be hidden in a ranking score.
- The deterministic fallback must produce an honest, usable result when the host has no visual capability.
