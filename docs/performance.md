# Performance report

Generated 2026-12-11T19:32:01+00:00 on Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.39 with Python 3.12.3.
CPU: AMD Ryzen 7 4800H with Radeon Graphics. Browser: Chromium headless (Playwright cache).

Synthetic records are isolated to the benchmark process and never enter the public catalogue.

| Budget | Measured | Target | Result |
|---|---|---|---|
| Local search p95 (10000 synthetic records, 100 warm queries) | 65.5 ms (p50 47.47, max 70.49) | < 200 ms | PASS |
| Deterministic two-study composition (median of 3) | 15.51 ms | < 1000 ms | PASS |
| Two-study portable HTML | 121627 bytes | <= 2 MiB | PASS |
| Page runtime gzip | 2962 bytes | <= 40 KiB | PASS |

Search used the SQLite FTS5 shortlist plus deterministic reranking.

Browser long tasks, dropped frames and idle-loop release are covered by the browser suite rather than this table.
