# Agent maintenance experience — round two

_Round-two historical table retained for provenance; it is not the final certification task suite (see below)._

Controlled tasks were executed by opencode / deepseek-v4.1-flash in one session using repository scripts on the same Linode host. Each task edited pinned source/template/asset, ran the complete `scripts/build.py` pipeline and verified marker/route persistence and restoration. Raw data: `evidence/benchmarks/nift-v420.json`, `evidence/benchmarks/round2-suite.json`.

| Maintenance task | Complete feedback time | Validation | Rebuilt pages |
|---|---:|---|---:|
| Add paragraph to authored English guide | 1.53 s (3-run median) | Marker in published page; restored | 1 |
| Edit one translation | 1.46 s (3-run median) | Marker in locale page only; restored | 1 |
| Change navigation label | 1.74 s | Marker in sidebar; restored | 1,289 |
| Change shared template | 3.18 s | Marker in output; restored | 5,153 |
| Change shared CSS | 3.45 s | Asset version changed; restored | 5,153 |
| Change API docstring | 5.94 s (3-run median) | Marker in API page; restored | 4 |
| Change public signature/type | 5.67 s (3-run median) | New signature in API page; restored | 4 |
| Add public API then remove | 7.93 s | Route delta 4; restored clean=verified | 8 |
| Interrupted build recovery | repair 2.90 s + 0.71 s | Marker verified; `nift build --repair` | — |

Observations:
- Ordinary docs/translation edits touch one authored source file; API edits touch one SDK source file; navigation/template/CSS are single shared files. No generated markdown copy needs manual editing.
- `scripts/dev.py` starts in 1.07 s and delivers edited content in 2.08 s median via full-page live reload (not HMR) in this environment; production `build.py` flows are shown above.
- `scripts/verify.py` is the single validation gate (~11 s) covering routes, metadata, headings, links/anchors, API, search and exports; browser/axe/Lighthouse evidence is retained separately.
- Limitations: one model/session, single controlled edit per task, artificial markers, no token accounting/human trial. Public API additions can widen affected pages via re-exports/inherited members/cross-reference indexes.


## Certification task suite (2026-12-24)

- Scripted 10-task maintenance suite in isolated copies: `scripts/agent_tasks.py`; results `evidence/certification/agent-tasks.json`.
- Tasks: guide correction/expansion, documented SDK example, translation update, SDK signature+docs, public API addition, navigation refactor, cross-reference resolution, accessibility/presentation fix, coordinated multi-file change, interrupted-build recovery.
- Result: passed=True; median tooling wait 23.96 s; per-task build/verify logs retained.
- Limitation: scripted tooling measurement, not a live external-model cohort; no token-accounting or model-variance claim.
