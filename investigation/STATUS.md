# STATUS.md — openai-agents-js (agent)

## Phases

| Phase | Status | Evidence |
|---|---|---|
| 1 Baseline frozen | done | `investigation/BASELINE.md`, `baseline/routes.txt`, `evidence/baseline/` |
| 2 Parity contract + verification | done | `investigation/PARITY-CONTRACT.md`, `scripts/verify.py`, `investigation/verification-report.json` |
| 3 Initial Nift structure + compatibility proof | done | `scripts/prepare.py`, `scripts/build.py`, `.nift/config.json` |
| 4 Shared shells/templates | done | `templates/page.html`, `public/assets/site.css`, `public/assets/site.js` |
| 5 Authored content preserved | done | `upstream/docs/...`; no content rewrites |
| 6 Source compatibility | done | MDX/Starlight component adapter (TS) or Griffe reference renderer (Python) + Python-Markdown pipeline |
| 7 Route/content/structure verification | done (sampled API/browser checks documented) | `scripts/verify.py` report; 0 issues; exact route inventory |
| 8 Incremental correctness | done | `scripts/benchmark.py` scenarios, `evidence/benchmarks/nift-v420.json` |
| 9 Optimisation campaign | done | `investigation/OPTIMISATION.md` |
| 10 Reports/publication | done | README, investigation documents, lab report, evidence |

## Current state

- Pages: 5,153 HTML routes, exact upstream inventory parity.
- Final verification: `passed: true`, 0 issues; warnings: canonical heading mismatch in inherited translated page(s) and valid short API/type-alias pages (details in verification report).
- Full clean build (TS): 69.56 s, peak RSS 953.38 MiB; warm full median 6.0 s, RSS 62.92 MiB; no-change median 4.34 s.
- Incremental edits: doc/translation one page rebuilt in ~4.43 s; API docstring/signature edit 12.79 / 14.28 s; public API addition creates 4 routes and removal restores 5153.
- Recommended mode: `hash` (committed). Cache relocation no-op: 0.50 s on same host.
- Known divergences and limitations: `investigation/KNOWN-DIVERGENCES.md`.

## Reproduction

```sh
.venv/bin/python scripts/build.py --cold
.venv/bin/python scripts/build.py --full
.venv/bin/python scripts/build.py
nift build --repair     # only after an interrupted build
.venv/bin/python scripts/verify.py
.venv/bin/python scripts/benchmark.py
```
