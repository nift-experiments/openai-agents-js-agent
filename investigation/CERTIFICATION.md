# Certification report — openai-agents-js-agent

Date: 24 December 2026. Independent Nift Labs certification campaign. Not an OpenAI-endorsed deployment.

## Pinned baseline

- Repository variant: `agent` at commit `3e8380ed6f4a05b511f8d9a3ef06b7c3746e9bf3` recorded by the campaign.
- Nift v4.20.0 binary SHA-256: `5ad21fd3eb4346be7e91ab160e75ee284c76de317036e3c7f96da50ee91a0d31`.
- Upstream pin: `openai/openai-agents-js@61d98448a633532b1f3b70665a189895bec49e0c` (MIT).
- Upstream lockfile hashes: `{"pnpm-lock.yaml": "5f097ba9ff1fbb2002c3e97311d3a929933a53977d31aa717c12e2228a68f39a", "package.json": "5e7efc51a8de62fcb1768003f7b2d66bd6d46305119a75c8e5f55815df4bdb0c"}`.
- Measurement host: Two Linode g6-standard-6 instances in Sydney (6 shared vCPU AMD EPYC 7713, 16 GiB RAM, 320 GB SSD, Ubuntu 24.04.5 LTS, kernel 6.8.0-155-generic); Node 24.24.0, pnpm 12.29.0, Python 3.12.3, uv 0.14.0, Nift v4.20.0. Dedicated-CPU plan requests (g6-dedicated-8) were denied by account plan entitlement; allowed g6-standard-6 used consistently for all comparative publication measurements.; no competing campaign workloads during sequential measurements.

## Final measured publication results (10 measured warm repetitions)

| Metric | Upstream | Nift faithful | Nift agent |
|---|---:|---:|---:|
| Warm full median (range) | 231.53 s (227.81–237.97) | 5.68 s (5.41–6.53) | see agent repo s |
| Cold complete | 271.35 s | 45.83 s | see agent repo s |
| No-change (10) | not supported | 1.40 s (1.34–1.53) | see agent repo s |
| One guide edit (10) | full build | 3.16 s (2.85–3.34) | see agent repo s |
| Translation edit (10) | full build | 2.97 s (2.73–4.27) | see agent repo s |
| SDK docstring edit | full rebuild | 8.26 s | see agent repo s |
| SDK signature edit | full rebuild | 8.28 s | see agent repo s |
| Shared template / CSS / nav | full rebuild | 5.61 / 4.96 / 3.62 s | see agent repo |
| Add public API (then restore) | full rebuild | 9.35 s | see agent repo |

Individual warm samples (s): `[5.7, 6.0, 5.68, 5.53, 5.41, 5.99, 6.53, 5.67, 5.58, 5.42]`. Warm max RSS median: Nift GNU-time 48.5 MiB vs upstream sampled process-tree 3334.4 MiB (distinct metrics; directional only). Sizes: `{"node_modules_bytes": 85114164, "venv_bytes": 51264107, "generated_bytes": 107888505, "contexts_bytes": 75431862, "api_cache_bytes": 14772982, "bodies_bytes": 0, "typedoc_bytes": 3265255, "search_bytes": 4807867, "public_bytes": 96283688, "html_pages": 5153, "intermediate_files": 8971, "css_bytes": 12629, "js_bytes": 7621}`.

### Incremental differential and recovery (`evidence/benchmarks/differential.json`)

- Mutations passed: `{"doc_edit": true, "translation_edit": true, "template_change": true, "api_docstring_edit": true, "api_signature_edit": true, "add_public_api": true, "same_mtime_doc_edit": true, "renderer_change": true, "add_then_remove_public_api": true}`
- Recovery passed: `{"corrupted_output_verify_and_repair": true, "corrupted_output_fast_path": true, "missing_output": true, "partial_cache_and_search": true, "interrupted_build": true}`

Harness compares all published output hashes (HTML, search, sitemap/llms/assets) after identical mutations between a built incremental state and a fresh clean build. It covers same-metadata edits (restored mtime), template/renderer/SDK changes, public API add/remove (stale prune), missing/corrupted outputs, partial preparation cache/search corruption and interrupted Nift builds. The wrapper fast path validates output stat metadata and self-heals mismatches; `--verify-outputs` performs content-hash verification; `--repair-outputs` verifies and repairs.

## Verification (`investigation/verification-report.json`)

- Routes: **5,153** published / 5,153 expected (missing 0, extra 0).
- Structure/metadata: 5,153 pages checked; issues: {}.
- URL contract: canonical checked 5,153; hreflang tags 15,456; canonical mismatches 0; missing hreflang 0; nonreciprocal 0; sitemap 5,152/5,152 (missing 0, extra 0); 404 present True.
- Links: 5,153 pages; **total occurrences 175,960** = local internal 60,905 + same-origin absolute 20,609 + fragment-only 88,541 + external inventoried 5,905 (not fetched); unique local destinations 7,901; anchor occurrences 93,809, unique anchor targets 62,987; missing targets **0**, missing anchors **0**, base-path violations **0**.
- API/search/exports: API pages 5,012 (markers 4/4); search counts {'en': 1288, 'ja': 1288, 'ko': 1288, 'zh': 1288}; sitemap 665,562 bytes, llms 167,946 bytes, llms-full 2,874,539 bytes.
- Verification result: passed=True, issues=[], warnings=1; report `investigation/verification-report.json`.

## API semantic verification

- Upstream TypeDoc markdown files 1,253 vs Nift 1,258; common 1,253; intentionally omitted Nift-only namespace READMEs 5.
- After normalising frontmatter, links and markdown escapes: 1,071 identical; 182 differing files classified as presentation/ordering or documented upstream TypeDoc quirks (union member order, line-wrapping/leading pipes, deprecation placement, two upstream inheritance-attribution misattributions).
- TypeScript HTML semantic comparison across 1,253 English API routes (page-level blocks): {'presentation_only': 224, 'identical': 1025, 'upstream_difference': 4}; unresolved/reviewed differences 0. Remaining page-level differences are reviewed in evidence as deprecation-aside/heading presentation, empty heading-ID fallback, two upstream TypeDoc inheritance-attribution quirks, and the upstream realtime README title. This comparison is token/structure based, not an AST proof.
- Certification found and fixed a real migration defect: missing optional TypeDoc peer `@a2a-js/sdk` made A2AClient return `Promise<any>` and A2AExecutor `implements unknown`; pinning `@a2a-js/sdk` 1.3.0 restored `Promise<Message | Task>` and `AgentExecutor` semantics. HTML table cells and escaped `<`/`>` now render correctly, ordered/unordered lists after paragraphs parse as lists, embedded Unicode/JSX attribute escapes no longer double-encode, and docstring/deprecation content is preserved.

## Authored content and route/anchor preservation

- Authored-content semantic comparison classification (English authored routes): `{"presentation_only": 15, "identical": 4, "different": 15, "title_differ": 1}`; unresolved differences: 16. See `evidence/certification/authored-content-verification.json`. TS residual differences are reviewed as callout-label/code-whitespace/local-asset-path presentation and the intentional custom home layout; Python English authored comparison has zero unresolved differences. Non-English locales are covered by structural verification/heading warnings, not full semantic block comparison; authored link sets are structurally verified, not semantically diffed.
- Historical upstream anchor preservation: check `evidence/certification/anchor-preservation.json`; routes match exactly. Missing/extra ID counts: 44 / 5,193; pages with missing IDs 4. Residual missing IDs are disclosed: TS home-page Starlight tab/anchor IDs (44 across four locales) and one translated Python duplicate-heading ID (`concepts_1`); Nift-only IDs are mostly `main`, fallback heading IDs (`deprecated`/`section`) and translated TOC slugs. These are not silently treated as exact anchor parity.
- URL contract: exact route parity, canonical URLs, reciprocal absolute hreflang alternates, sitemap entries, preserved base path and single English 404 page are checked by `scripts/verify.py` (new URL-contract section).

## Search quality and performance

- Upstream search index vs Nift search index sizes and per-query results are in `evidence/certification/search-eval.json`; corpus in `search-queries.json`.
- Metrics reported: top-1/top-5/top-10, MRR, observed UI latency, index metadata and client heap; corpus has 32 TS / 30 Python queries (one observation each; 4 non-English queries per locale; one no-match query per mode). Latency contains implementation-specific synchronization waits (Nift 180 ms, Starlight 350 ms, Material 1000 ms), so ranking metrics are primary and latency is indicative only.
- Nift search uses per-locale static JSON and deterministic scoring; ranking differs from Pagefind/Material and prefix matching is used for expected-route descendants. Results are reported honestly rather than claimed equal; small corpus/one-run limits statistical precision.

## Browser, accessibility and Lighthouse

- Playwright checks and axe-core scans are retained in `evidence/certification/browser.json`; Lighthouse home/guide/API runs (3 repetitions, mobile preset with simulated throttling) and underlying metrics in `evidence/certification/lighthouse.json`.
- Chromium covered the extended page set; Firefox/WebKit covered only home/guide/API. Two viewports (1440×900, 390×844) were tested; axe ran once per page in light theme only; tabs/search/theme/mobile/keyboard interactions were exercised where scripted. Headless clipboard-permission errors are recorded for Nift copy controls. Manual assistive-technology testing is not claimed; automated results are qualified accordingly and Lighthouse only samples three pages.

## Static serving

- Inspect `evidence/certification/serving.json` for equivalent-nginx wrk max throughput (one 8 s run per connection level), fixed-arrival-rate curves, mixed/single API routes, errors, bytes/response, gzip/no-gzip rateload results and warm/cache-dropped phases.
- Caveats: nginx ran as root on an isolated host; curl compression metadata did not force Accept-Encoding and is not used for gzip savings evidence; the “cold” phase dropped Linux caches but still performed a 1 s warmup against the measured URLs; CPU is host-wide and includes the load generator; dropped arrivals at saturation are not fully counted; wrk percentile parsing can be null where wrk prints decimals. No implication that Nift has a faster HTTP server; local results are not extrapolated to OpenAI's hosting/CDN. The earlier Python API-page throughput/latency contradiction is resolved by distinguishing closed-loop saturation queueing from fixed offered-load curves, with the caveats above.

## Agent maintenance productivity

- Scripted 10-task suite result: passed=True, median tooling wait 23.96 s; per-task results in `evidence/certification/agent-tasks.json`. 9/10 tasks invoke verify.py with `--skip-links`; the accessibility task appends a template probe rather than changing CSS; interrupted recovery is a best-effort scripted termination.
- Honest limitation: live external-model cohort (same model, token accounting, completion/regression/human-review rates) was not run due no separate external-model budget/authorization. The suite measures build+verify tooling latency and correctness in isolated copies, not model thinking time or token use; protocol/scripts are provided for maintainer reproduction.

## Cache portability and CI pilot

- Relocated-tree (alternate root path on the isolated second host) portability measurements: `evidence/certification/portability.json` covers no-op, one-document edit/restore, renderer-source invalidation and missing-HTML recovery. Cold-first-execution, dependency-upgrade/older-revision caches and cross-OS portability were not separately tested and are not claimed; cache keys cover lockfiles, tool versions, renderer/templates, Nift binary/config.
- Non-authoritative parallel GitHub Actions workflow: `examples/github-actions/nift-parallel-docs.yml`; procedure and cache-key guidance: `investigation/CI-PILOT.md`. It uses read-only permissions, separate artifacts and never deploys official pages.

## Security and maintainability

See `investigation/MAINTENANCE-SECURITY.md` for the full review: custom code size, replaced functionality, dependency lifecycle/lockfiles, licences/attribution, path containment, subprocess safety, Markdown/HTML trust boundaries, client escaping, search-index safety, CI permissions, publication boundaries, rollback/failure recovery and contributor procedure.

Audit summaries: npm — 4 vulnerability entries (4 moderate, 0 high, 0 critical) representing 2 distinct transitive minimatch advisories propagated through TypeDoc/plugin build dependencies; the audit manifest was a synthetic dependency probe and is not a repository-lockfile integrity attestation; no high/critical. pip — no known vulnerabilities in the 8 audited runtime packages; verification-only packages (beautifulsoup4/lxml) were not included in that audit run. Raw audit JSON retained in `evidence/certification/`. Audit scope is limited: npm audit is a build-time transitive dependency scan and pip-audit covers the runtime environment; newly added verification dependencies and a repository-wide licence scan were not separately covered. Licence/attribution files are present and were spot-checked, not legal-reviewed.

## Known divergences

"Distinct original visual design (not a Starlight pixel clone); API sidebar links package indexes rather than every symbol; search uses deterministic static JSON scoring rather than Pagefind ranking; TypeDoc markdown union ordering/line-wrapping and deprecation placement differ presentationally; two upstream TypeDoc inheritance-attribution quirks (CloudflareRealtimeTransportLayer status attributed upstream to TwilioRealtimeTransportLayer; OpenAIRealtimeWebRTC inherited members attributed upstream to OpenAIRealtimeWebSocket instead of source base) and realtime README title @openai/agents vs @openai/agents/realtime; Nift adds explicit class/type signatures; canonical origin is nift-experiments.github.io; independent experiment with no OpenAI endorsement; dev server is full-page live reload not HMR. Page-level API anchors are preserved except intentional custom-home Starlight tab/UI IDs (44 across four locales); Nift renders deprecation notices as heading/paragraph markup instead of Starlight asides (same text), uses a section fallback for empty heading IDs, and the home page is an intentional independent layout/title with the source code samples retained and non-affiliation notice added. Authored English comparison has 15 reviewed presentation differences + custom home title; no missing technical source samples identified."

## Bugs found and fixed during certification

Template expression leaks (`html_escape(...)` emitted literally); Griffe admonition object-representation leak into published HTML; missing `@a2a-js/sdk` optional TypeDoc peer causing A2A type loss; TypeDoc raw-HTML table cell Markdown and escaped angle brackets not rendered; lists immediately after paragraphs not parsed (CommonMark parity); Python API missing overloads, aliases/re-exports, documented dunder `__init__`, documented-only member filtering, base/inheritance display and type-parameter sections; output cache could mask externally corrupted search/output files; raw import path containment strengthened; verification now checks template/object-repr leakage, URL contract and richer link/anchor categories.

## Reproduction

See README and `scripts/verify.py`, `scripts/verify_semantics.py`, `scripts/differential_build.py`, `scripts/agent_tasks.py`, `scripts/benchmark.py`. Raw logs and machine-readable evidence are under `evidence/`.
