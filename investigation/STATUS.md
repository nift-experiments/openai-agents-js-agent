# Migration status

Status: **editorial certification complete** (2026-12-24). Repository `openai-agents-js-agent` builds cleanly, verifies with 0 issues, and retains canonical evidence under `evidence/certification/`.

- Warm full median (10 runs): 5.75 s (upstream 231.53 s; 40.3× faster); cold 46.91 s; no-change 1.45 s; guide edit 3.24 s; translation 3.11 s. Standard magnitude medians are used (arithmetic mean of the two middle observations for n=10).
- Equivalent memory: process-tree RSS 72.9 vs 3,334.5 MiB upstream (45.8× lower); cgroup delta 55.4 vs 3,245.8 MiB (58.6× lower).
- Verification: 0 issues; 5,153 routes; 0 missing internal targets/anchors. Historical anchor exceptions: TS 44 IDs / Python 1 ID (see `KNOWN-DIVERGENCES.md`); internal broken anchors remain 0.
- Semantics: Python API 3,102 symbols, 0 missing/extra, 0 semantic signature/docstring differences within the documented method; TS API faithful 1,037 identical / 213 presentation-only / 3 documented upstream differences at page level (agent 1,026 / 224 / 3); TypeDoc reflection ledger 1,246 symbol pages / 0 unresolved with 16/16 injected controls; TS authored 4 identical / 30 presentation-only / 1 intentional home adaptation / 0 unresolved content defects.
- Differential/recovery: 14/14 checks passed; scripted task suite: yes (concurrency/timing caveat in evidence).
- Reports: `README.md`, `investigation/CERTIFICATION.md`, `investigation/KNOWN-DIVERGENCES.md`, `investigation/CI-PILOT.md`, `investigation/MAINTENANCE-SECURITY.md`, lab report.
- No OpenAI contact/issues/PRs. Temporary Linodes deleted; receipt in `evidence/certification/cleanup.json`.
