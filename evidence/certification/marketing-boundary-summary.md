# Nift OpenAI Agents SDK pilot — canonical summary and claim boundaries

**Canonical date:** 25 December 2026  
**Sources:** `openai-cert-work/evidence/cert/final-summary.json`, the current lab reports, symbol-verification ledgers, and the campaign poster/claim brief. Use this note for communications instead of earlier drafts or graphics.

## One-sentence summary

An independent Nift v4.20.0 pilot reproduces the OpenAI Agents SDK documentation routes for TypeScript (5,153 routes) and Python (1,173 routes), while cutting measured full-publication time and memory in a controlled local environment; it is a reversible pilot candidate, not an official OpenAI migration or an endorsement.

## Headline numbers that are safe to reuse

| Metric (10-run median, same 6-vCPU shared Linode class, Sydney) | TypeScript | Python |
| --- | --- | --- |
| Routes published | 5,153 (exact route parity) | 1,173 (exact route parity) |
| Upstream full publication | 231.53 s | 261.61 s |
| Nift faithful warm full publication | 5.75 s | 2.52 s |
| Measured speedup | 40.3× | 103.8× |
| Nift no-change build | 1.45 s | 0.45 s |
| Nift one-guide edit | 3.24 s | 1.26 s |
| Nift cold clean publication | 46.91 s | 10.52 s |
| Process-tree RSS (upstream → Nift faithful) | 3,334.5 → 72.9 MiB (45.8× lower) | 627.3 → 45.4 MiB (13.8× lower) |
| cgroup peak-delta cross-check | 3,245.8 → 55.4 MiB (58.6× lower) | 609.7 → 27.4 MiB (22.2× lower) |

Medians are the arithmetic mean of the two middle observations (n=10); ranges and raw runs are retained in evidence. Benchmarks ran on shared-CPU Linodes; dedicated-CPU requests were denied. Memory headline uses sampled process-tree RSS; cgroup delta is a separate aggregate cross-check. Timings exclude dependency installation and verification, and are **not** GitHub Actions or production-hosting predictions.

## Correctness statements that are safe to reuse

- **TypeScript:** current local finished outputs for both faithful and agent variants passed the TypeDoc reflection-model ledger against **1,246 symbols / 1,253 API pages** (1,253 includes 7 API readme routes), covering **3,730 members and 1,942 signatures**, with **0 unresolved differences**; 76 namespace export references were resolved to their declaration symbols, and **16/16 injected negative controls were detected** (baseline-clean plus allowed-check assertions). Page-level reviewed classification: faithful **1,037 identical / 213 presentation-only / 3 upstream differences**; agent **1,026 / 224 / 3**. 16/16 controls and 0/0 direct unresolved checks are bounded regression evidence, not a full type-checker proof, completeness proof or blanket security certification. Page-level upstream/Nift comparison retains its separately documented presentation and upstream differences; symbol-level comparison is against the pinned TypeDoc reflection model and published HTML, not a full TypeScript type-checker proof.
- **Python:** current finished outputs compared **252 English API pages / 3,102 symbols / 3,136 signatures / 3,016 documented members** with **0 missing/extra symbols, 0 semantic signature/docstring differences** within the documented normalization method. English authored comparison: **35 identical, 6 presentation-only, 0 unresolved**. Non-English API pages are verified structurally, not object-by-object.
- **Routes and links:** exact route parity in all four repositories; internal verification reports zero missing internal targets and zero broken internal anchors in current finished outputs.
- **Known residuals to state if space allows:** TypeScript has 44 absent historical IDs total across four custom-home routes (40 UI/tab + 4 `_top` heading IDs; 11 per locale; 5,193 additive IDs), and documented upstream presentation/inherited-attribution differences; Python preserves one missing historical `concepts_1` heading ID (2,625 additive IDs) and three translated sandbox-guide heading warnings. Non-collaborator PRs are not accepted by the upstream repos; outreach is issue-first and was not sent.
- **Cache hardening:** renderer cache versions now include rendering/config/dependency context; imported raw sources are resolved with the renderer's parser and missing/escaping imports fail closed; cached contexts are identity/shape/digest validated before reuse; targeted tests and corruption/stale-manifest rebuild checks are retained.

## Claims that must not be made

- Do not say OpenAI approved, endorsed, adopted, or partnered on this experiment.
- Do not claim official production replacement, pixel-identical docs, universal semantic/type equivalence, manual accessibility certification, hosted-runner speedups, real CI cost savings, or live external-model productivity gains.
- Do not reuse earlier drafts' figures, screenshots, or charts blindly: early round-one/two benchmark numbers, pre-fix raw-import screenshots (Twilio/Tracing), and pre-reflection TypeScript “complete object-level API” wording are **superseded**. Historical posts/graphics remain historical; if referenced, label them superseded and link the current report/evidence. Do not silently overwrite or delete earlier social graphics; publish new material only from this canonical version.

## Provenance and graphics history

- Nift binary v4.20.0, SHA-256 `5ad21fd3eb4346be7e91ab160e75ee284c76de317036e3c7f96da50ee91a0d31`; release tarball SHA-256 `8e553fcd559757a136ee124a912a464640cffc7d1957c2b208d8cd253b888f0e`.
- Pinned upstream sources: TypeScript `61d98448a633532b1f3b70665a189895bec49e0c`; Python `14970b205abd4c1871aa3cee77fc1fe2c87293a9`; upstream projects are MIT-licensed; this independent experiment is not an OpenAI publication.
- Current graphics/diagrams must derive from the current `final-summary.json` and the two lab reports; earlier benchmark and defect screenshots are retained only as historical provenance. Current TypeScript code fixes replace the earlier literal-JSX screenshots; current TS symbol verification supersedes the earlier page-level-only wording. No benchmark was rerun for the cache/reflection follow-up, so the headline figures above retain the certified v4.20.0 campaign provenance.

## Maintainer-facing ask (never auto-sent)

Ask maintainers only whether a read-only parallel CI pilot beside the official docs job would be useful. Keep official Pages untouched; request review of the verification method and issue/PR policy compliance; send no secrets and make no production-cutover request. Full draft and public contact routes: `maintainer-outreach-research.md`.
