# Certification report — openai-agents-js-agent

Date: 24 December 2026. Independent Nift Labs certification; not an OpenAI-endorsed deployment.

## Pinned baseline and measurement boundary

- Variant: `agent`; repository commit `482c398d26cc364575d558403c528673f48849fb`; Nift v4.20.0 SHA-256 `5ad21fd3eb4346be7e91ab160e75ee284c76de317036e3c7f96da50ee91a0d31`.
- Upstream pin: `openai/openai-agents-js@61d98448a633532b1f3b70665a189895bec49e0c` (MIT).
- Upstream lockfile hashes: `{"pnpm-lock.yaml": "5f097ba9ff1fbb2002c3e97311d3a929933a53977d31aa717c12e2228a68f39a", "package.json": "5e7efc51a8de62fcb1768003f7b2d66bd6d46305119a75c8e5f55815df4bdb0c"}`.
- Hosts: two isolated shared-CPU Linode `g6-standard-6` instances in Sydney; dedicated-CPU requests were denied by account entitlement. Publication benchmarks ran sequentially on the primary host with no competing campaign workloads; serving/browser/search/portability ran on the equivalent secondary host. No dedicated-CPU claim is made.
- Timing boundaries: **cold complete** = no generated state + extraction/preparation/publication/exports; **warm full** = forced complete publication pass in an existing dependency tree; **incremental** = wrapper build/validation after edit; **development server** `scripts/dev.py` = full-page live reload, not HMR, not benchmarked; **complete CI workflow** not timed end-to-end. Dependency installation was not separately re-timed in the final campaign. `verify.py` full-gate time is measured separately (23.69 s for this variant).

## Headline results (10 observations per configuration)

| Metric | Upstream | Nift faithful | Nift agent |
|---|---:|---:|---:|
| Warm full publication median (range) | 231.53 s (227.81–237.97) | **5.75 s** (5.51–6.49) | **5.68 s** (5.41–6.53) |
| Publication speedup vs upstream | — | **40.3×** | **40.8×** |
| Routes published | 5,153 | 5,153 | 5,153 |
| Warm full sampled process-tree RSS median | 3,334.5 MiB | 72.9 MiB (**45.8× lower**) | 73.0 MiB |
| Warm full sampled cgroup peak delta median | 3,245.8 MiB | 55.4 MiB (**58.6× lower**) | 54.9 MiB |
| No-change median (10) | not supported for upstream | 1.45 s | 1.40 s |
| One-guide edit median (10) | full build | 3.24 s | 3.14 s |
| One-translation edit median (10) | full build | 3.11 s | 2.96 s |
| Cold complete measured | not re-timed in final run; round-two wall ref 271.35 s | 46.91 s | 45.83 s |

Standard median is the arithmetic mean of the two middle observations for n=10, rounded half-up for display; ranges are min–max; no confidence intervals are claimed. The earlier Nift upper-middle convention is corrected. Equivalent memory comparisons use sampled process-tree RSS (primary) and cgroup peak delta (cross-check). GNU-time single-process max RSS was captured for Nift only (cold: faithful 943.8 MiB, agent 945.4 MiB; warm: faithful 48.5 MiB, agent 48.5 MiB) and was not captured for the final upstream warm runs, so it is not used for a ratio. Browser JS heap in search is a client measurement, not build memory.

## Verification (`investigation/verification-report.json`)

- Routes: **5,153** published / 5,153 expected (missing 0, extra 0).
- Structure/metadata: 5,153 pages checked; issues: {}.
- URL contract: canonical checked 5,153; hreflang tags 15,456; canonical mismatches 0; missing hreflang 0; nonreciprocal 0; sitemap 5,152/5,152 (missing 0, extra 0); 404 present True.
- Links: 5,153 pages; **total occurrences 175,960** = local internal 60,905 + same-origin absolute 20,609 + fragment-only 88,541 + external inventoried 5,905 (not fetched); unique local destinations 7,901; anchor occurrences 93,809, unique anchor targets 62,987; missing targets **0**, missing anchors **0**, base-path violations **0**.
- API/search/exports: API pages 5,012 (markers 4/4); search counts {'en': 1288, 'ja': 1288, 'ko': 1288, 'zh': 1288}; sitemap 665,562 bytes, llms 167,946 bytes, llms-full 2,875,447 bytes.
- Verification result: passed=True, issues=[], warnings=1; report `investigation/verification-report.json`.
- Incremental differential and recovery: **14/14 checks passed** (9 mutation classes + 5 recovery cases); corrupted/partial/interrupted recovery included.

- Internal anchors: **0 missing internally referenced anchors** and **0 missing internal targets**. This is distinct from historical upstream ID preservation below.

## API semantic verification

- Upstream TypeDoc Markdown files 1,253; Nift extraction 1,258 (five Nift-only intermediate namespace READMEs intentionally omitted); common 1,253.
- After normalization: 1,071 identical; 182 differing (42 reordered/whitespace-only, 130 union-formatting/line-wrapping, 2 upstream inheritance-attribution, 8 script-flagged unexpected). The 8 script-flagged files were editorially inspected as intermediate namespace-link normalization, table leading-pipe/union-order and deprecation-placement differences; the raw label is retained.
- Rendered API page-level comparison across 1,253 English routes: faithful **1,037 identical**, 213 presentation-only, 3 documented upstream differences (agent variant **1,026 / 224 / 3**); unresolved after review 0. A separate TypeDoc reflection ledger covers 1,246 symbol pages / 3,730 members / 1,942 signatures with 0 unresolved differences and 16/16 injected negative controls detected in both TS variants; bounded regression evidence, not a full TypeScript type-checker proof. The page-level comparison itself is token/structure review; the separate reflection ledger provides object-level regression evidence, not a full TypeScript type-checker/AST proof. The three upstream differences are two TypeDoc inherited-member attribution quirks and one realtime README title correction; known page-level exceptions are separate from the reflection ledger's direct unresolved count.
- Real defect found and fixed: missing optional peer `@a2a-js/sdk` made A2AClient return `Promise<any>` and A2AExecutor `implements unknown`; pinning `@a2a-js/sdk` 1.3.0 restored `Promise<Message | Task>` and `AgentExecutor` semantics. Table-cell Markdown, escaped angle brackets, list interruption and repeated-hyphen slugs were also fixed.
- Former raw-import `.replace(...)` rendering defects on `/extensions/twilio/` and `/guides/tracing/` are fixed across all four locales in both TypeScript migrations; regression tests and `scripts/audit_mdx.py` audit all 136 MDX files and 5,153 HTML pages. Unresolved authored-content defects: 0.

## Authored content, routes and historical anchors

- Authored-content comparison (English routes): `{"identical": 4, "presentation_only": 30, "intentional_adaptation": 1, "unresolved_content_defect": 0}`; unresolved: 0.
- TS: 4 identical, 30 presentation-only, 1 intentional custom-home adaptation, **0 unresolved content defects** after the raw-import `.replace(...)` renderer fix (regression tests + MDX audit added). Python: 35 identical, 6 presentation-only, 0 unresolved across 41 English authored routes.
- Non-English pages: structural route/heading/link verification, not full semantic block/object comparison. Python has 3 translated sandbox-guide heading-sequence warnings; TS has no missing published routes.
- Historical upstream anchor preservation: TS 44 missing IDs across 4 routes (11 Starlight home UI/tab IDs × 4 locales; 4 heading IDs), 5,193 additive IDs. Python 1 missing ID (`concepts_1` in Sandbox guide), 2,625 additive IDs. These are historical preservation exceptions, not broken internal links.

## Search, browser, serving, tasks and operations

- Search: small authored corpus (32 TS / 30 Python queries, one observation each, one no-match query); latency includes scripted synchronization waits (Nift 180 ms, Starlight 350 ms, Material 1000 ms), so ranking metrics are primary and latency is indicative only. No general search-quality claim.
- Browser/axe: Chromium extended page set; Firefox/WebKit home/guide/API subset; two viewports 1440×900 and 390×844; axe scanned once per page in light theme only; no manual assistive-technology sign-off. Lighthouse: three English pages, three runs each, mobile preset with simulated throttling.
- Serving: equivalent nginx configurations on an isolated host; root nginx, curl gzip metadata not forcing Accept-Encoding, a 1 s warmup after cache drop, host-wide CPU including load generator, incomplete saturation-drop accounting and possible null wrk decimal percentiles are disclosed. Local results do not predict OpenAI hosting/CDN.
- Agent tasks: 10 scripted tasks, all passed; median tooling wait 23.97 s; four repository suites ran concurrently on the isolated secondary host; 9/10 tasks use `verify.py --skip-links`, accessibility is a template probe, interrupted recovery is best-effort. No live external-model cohort or token-accounting claim.
- Cache portability: relocated-tree no-op, one-document edit/restore, renderer-source invalidation and missing-HTML recovery only; no cold-first/dependency-upgrade/older-revision/cross-OS claim.
- Non-authoritative CI workflow: `examples/github-actions/nift-parallel-docs.yml`; procedure/cache keys: `investigation/CI-PILOT.md`. No end-to-end CI runner cost was measured on OpenAI infrastructure.
- Audits: 4 vulnerability entries (4 moderate, 0 high, 0 critical) representing 2 distinct transitive minimatch advisories propagated through TypeDoc/plugin build dependencies; the audit manifest was a synthetic dependency probe and is not a repository-lockfile integrity attestation; no high/critical; no known vulnerabilities in the 8 audited runtime packages; verification-only packages (beautifulsoup4/lxml) were not included in that audit run. Licence/attribution files were spot-checked, not legally reviewed.

## Adoption recommendation

<table><thead><tr><th>Maintenance model</th><th>Recommendation</th></tr></thead><tbody><tr><td>Human and agent collaboration</td><td>Keep upstream as authoritative publication; run the faithful-Nift parallel pilot. Agent variant remains a compact-payload experiment.</td></tr><tr><td>Agents operating under human direction</td><td>Use the faithful variant for a gated pilot with maintainer review; do not switch official publication or maintain two production variants.</td></tr><tr><td>Initial adoption</td><td>Reversible parallel CI pilot beside upstream; measure real maintainer and runner costs before cutover.</td></tr><tr><td>Immediate production replacement</td><td>Not recommended without maintainer acceptance of bespoke tooling, presentation/anchor residuals, accessibility review and real-infrastructure CI evidence.</td></tr></tbody></table>

## Known divergences

"Distinct original visual design (not a Starlight pixel clone); source-driven MDX/TypeDoc publication. TypeDoc markdown/ordering/line-wrapping and deprecation placement differ presentationally; three documented upstream page-level differences remain (two TypeDoc inherited-member attribution quirks: CloudflareRealtimeTransportLayer and OpenAIRealtimeWebRTC; realtime README title @openai/agents vs @openai/agents/realtime). API page-level comparison is page-level token/structure, not object-level symbol inventory or AST proof. Authored English comparison: 4 identical, 30 presentation-only (callout labels, code-block whitespace/composition, local asset path rewrite), and 1 intentional custom home adaptation (shorter title/layout, source samples retained, disclaimer added); unresolved authored-content defects are zero. The former JSX .replace(...) raw-import rendering defects on /extensions/twilio/ and /guides/tracing/ are fixed across all four locales using a non-evaluating parser that preserves syntax highlighting, escaping, import path containment and cache dependency tracking. Historical anchor preservation: 44 upstream IDs absent across four home pages (11 per locale: _top, 5 tab buttons, 5 tab panels; 4 heading IDs), 5,193 additive Nift IDs; internal verification reports 0 broken link targets/anchors. Search uses a small 32-query authored corpus and a static deterministic index rather than Pagefind ranking; latency includes synchronization waits. Memory headline uses sampled process-tree RSS (3,334.5 → 72.9 MiB); cgroup delta (3,245.8 → 55.4 MiB) is a cross-check; GNU-time single-process RSS (48.5 MiB) was not captured upstream and is not ratioed. Shared-CPU Linodes (dedicated plans denied); local serving (root nginx, cache/gzip/CPU caveats) is not a hosting prediction. Automated browser/axe coverage is limited; no manual assistive-technology sign-off. Cache portability covers relocated no-op/edit/invalidation/missing-output only; no end-to-end CI runner timing; agent-task timings ran concurrently across four suites; no live external-model cohort. Independent experiment with no OpenAI endorsement."

## Bugs fixed and remaining defects

Fixed: template expression leaks; Griffe docstring object-repr leak; missing optional `@a2a-js/sdk` peer restoring A2A types; TypeDoc table-cell Markdown/escaped angle brackets; CommonMark list interruption; TS repeated-hyphen slugs and JSX string-attribute decoding; Python overloads, aliases, documented-only members, `__init__`, inherited bases, type-parameter tables and member anchors; output stat/hash validation, `--verify-outputs`/`--repair-outputs`, cache/search corruption recovery.

Former raw-import rendering defects: `/extensions/twilio/` and `/guides/tracing/` now render source-derived examples correctly in all four locales with syntax highlighting, escaping, path containment and cache dependency tracking; regression tests and `scripts/audit_mdx.py` cover the corpus. Remaining limitations are historical anchor residuals and translated heading warnings listed above rather than suppressed.

## Reproduction and evidence

Run `scripts/build.py --cold`, `scripts/build.py`, `scripts/verify.py`, `scripts/differential_build.py`, `scripts/verify_semantics.py` (see `requirements-verify.txt`), `scripts/agent_tasks.py`, and `scripts/benchmark.py --repeats 10` as documented in README. Canonical evidence is retained under `evidence/certification/`; editorial corrections are recorded in `evidence/certification/editorial-corrections.json`; cleanup receipt is `evidence/certification/cleanup.json`.
