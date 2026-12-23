# STATUS.md — openai-agents-js-agent

## Phases

| Phase | Status | Evidence |
|---|---|---|
| 1 Baseline frozen | done | `investigation/BASELINE.md`, `baseline/routes.txt`, `evidence/baseline/` |
| 2 Parity contract + verification | done | `investigation/PARITY-CONTRACT.md`, `scripts/verify.py`, `investigation/verification-report.json` |
| 3 Nift structure + compatibility | done | `scripts/prepare.py`, `scripts/build.py`, `.nift/config.json` |
| 4 Shared shells/templates/assets | done | `templates/page.html`, `public/assets/`, `assets-src/` (agents) |
| 5 Authored content preserved | done | `upstream/`; no source rewrites |
| 6 Functional/source parity | done | component adapter/TypeDoc (TS) or Griffe/Markdown/Mermaid/annotations/source links (Python) |
| 7 Route/content/structure/browser verification | done | `scripts/verify.py` (0 issues), Playwright/axe/Lighthouse evidence |
| 8 Incremental correctness + repeats | done | `scripts/benchmark.py`, `evidence/benchmarks/nift-v420.json` |
| 9 Optimisation/parity campaign | done | `investigation/OPTIMISATION.md`, `evidence/benchmarks/round2-suite.json` |
| 10 Reports/publication | done | README, lab report, investigation documents, evidence, committed |

## Current state — round two

- Exact routes: 5,153 HTML pages; verification passed with 0 issues, 0 axe-core violations on sampled browser pages, 0 console errors/overflow.
- Cold clean: 41.15 s / 2082.8 MiB max RSS; warm full median 3.56 s / 34.2 MiB; no-change median 0.76 s (three repeats each). Upstream warm median 211.97 s / 3140 MiB.
- Incremental medians: guide 1.53 s, translation 1.46 s, template 3.18 s, CSS 3.45 s, navigation 1.74 s, API docstring 5.94 s, signature 5.67 s, add public export 7.93 s.
- Dev loop: `scripts/dev.py` starts 1.07 s, edit-to-DOM 2.08 s median (full-page live reload, not HMR). nginx wrk home 55607 req/s vs upstream 10499; Lighthouse home/guide 100/97/100/100/100/100/100/100.
- Relocated cross-machine no-op: 1.41 s, 0 changed HTML; res recommended mode `hash` committed.
- Known divergences and limitations: `investigation/KNOWN-DIVERGENCES.md`.
