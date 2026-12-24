# openai-agents-js — performance-oriented agent-maintained Nift migration (Nift Labs experiment)

**Independent experiment.** This repository is not affiliated with, authorised by, or endorsed by OpenAI. It migrates the public documentation repository `https://github.com/openai/openai-agents-js` at commit `61d98448a633532b1f3b70665a189895bec49e0c` to Nift **v4.20.0** for evaluation. The official documentation lives at https://openai.github.io/openai-agents-js/.

Sibling implementation: [`nift-experiments/openai-agents-js`](https://github.com/nift-experiments/openai-agents-js).

## What this is

A performance-oriented agent-maintained documentation publication for the OpenAI Agents SDK (TypeScript) replacing Astro Starlight as the site generator while preserving the upstream authored sources, route structure, multilingual content and generated API reference.

- **Pinned upstream:** `https://github.com/openai/openai-agents-js` @ `61d98448a633532b1f3b70665a189895bec49e0c` (MIT licence, Copyright © 2025 OpenAI; `LICENSE` and `upstream/LICENSE` preserved).
- **Pinned generator:** official Nift v4.20.0 Linux binary, SHA-256 `5ad21fd3eb4346be7e91ab160e75ee284c76de317036e3c7f96da50ee91a0d31`.
- **API tooling:** TypeDoc 0.28.20 + typedoc-plugin-markdown 4.14.1 + typedoc-plugin-frontmatter 1.3.3 + typedoc-plugin-zod 1.4.3, TypeScript 6.0.3.
- **No upstream HTML is consumed.** Both API extraction and content preparation run from the pinned source snapshot in `upstream/`.

## Route inventory

| Route family | en | ja | ko | zh | Total |
|---|---:|---:|---:|---:|---:|
| API reference | 1,253 | 1,253 | 1,253 | 1,253 | 5,012 |
| Guides, extensions and home | 35 | 35 | 35 | 35 | 140 |
| 404 (English only) | 1 | 0 | 0 | 0 | 1 |
| **Total** | **1,289** | **1,288** | **1,288** | **1,288** | **5,153** |

The route set matches the upstream production output exactly (verified against `baseline/routes.txt`). API reference content is published under each locale prefix as in the upstream fallback behaviour; UI chrome, navigation, TOC and metadata are localized while localized authored guides retain their committed translations.

## Architecture

- **Agent source model:** the same pinned authored sources and TypeDoc extraction, rendered to lightly minified static HTML bodies with compact per-locale search arrays, a smaller original stylesheet and a minified vanilla controller. Shared templates hold all page chrome. The final implementation keeps inline minified bodies after a shared-body-file prototype proved slower (see `investigation/OPTIMISATION.md`).
- **API extraction:** five incremental package groups (`core`, `openai`, `realtime`, `agents`, `extensions`) are hashed from source/tsconfig/package metadata. TypeDoc is rerun only for groups whose dependency source changed; the TypeScript compiler emits `.d.ts` declarations first because the upstream package exports resolve through `dist/*.d.ts`. Stale generated routes are removed from contexts, tracked registry and published output.
TypeDoc markdown is converted once per API route and localized link prefixes are applied per locale. TypeDoc output is generated directly from the pinned SDK source; no Astro HTML or pre-generated Astro output is consumed.

- **Preparation:** `scripts/prepare.py` hashes source files and extracts/changes only affected pages, writes compact JSON contexts under `generated/data/routes/`, a Nift tracked registry (`.nift/tracked.json`), localized navigation (`generated/site/nav/`), search records and route metadata. Incremental state lives in `generated/state/manifest.json`.
- **Nift rendering:** one shared template (`templates/page.html`) composes canonical metadata, alternates, responsive sidebar, TOC, previous/next links, language switcher, dark/light mode and accessible search dialog. Nift owns HTML generation, incremental dependency tracking and publication. `content/` is optional (`optional-content: true`) and templates read injected page contexts. The `pre build` hook (`scripts/prepare.f`) refreshes preparation on ordinary `nift build`; `scripts/build.py` runs the measured staged pipeline.
- **API reference:** TypeDoc output markdown is post-processed to route links, canonical heading anchors and localized prefixes. All 1,253 API pages per locale (5,012 routes) are present.
- **Multilingual:** locales `en`, `ja`, `ko`, `zh`. One localized document edit rebuilds only that locale page. A shared navigation label edit rebuilt only the English locale pages in the measured test (1289 pages). Translation heading identifiers and aliases are preserved.
- **Search and exports:** static per-locale JSON search indexes (`public/search/<locale>.json`) are loaded lazily by a dependency-free vanilla controller; `sitemap.xml`, `llms.txt` and `llms-full.txt` are generated from published routes/content. CSS/JS are original to this experiment (no Starlight/Material CSS or JS), with no remote runtime requests.
- **Assets:** upstream documentation images are copied from `upstream/docs/src/assets/images` under their MIT licence; OpenAI logos/wordmarks are not reproduced. `stylesheets`, templates and controller are original.

## Reproduce

Requirements: Nift v4.20.0 on `PATH` (or `NIFT_BIN`), Python 3.11+; for TypeScript also Node.js 24 and npm. Run all commands from this repository root.

```sh
npm install --ignore-scripts
mkdir -p node_modules/@openai
for p in agents agents-core agents-openai agents-realtime agents-extensions; do
  ln -sfn ../../upstream/packages/$p node_modules/@openai/$p
done
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# Full clean production-equivalent build (extraction + preparation + Nift + search + exports)
.venv/bin/python scripts/build.py --cold

# Warm rebuild / incremental rebuild
.venv/bin/python scripts/build.py --full
.venv/bin/python scripts/build.py

# Direct Nift incremental build (the pre-build hook runs preparation)
NIFT_SKIP_PREPARE=0 nift build

# Functional verification (route parity, metadata, headings, links/anchors, API, search, exports)
.venv/bin/python scripts/verify.py

# Reproduce warm/incremental/mode benchmarks (temporarily edits and restores inputs; ten repetitions)
.venv/bin/python scripts/dev.py                # dev server + automatic live reload (not HMR)
.venv/bin/python scripts/benchmark.py --repeats 10
```

# Regression tests and corpus audit for source-derived code/JSX expressions
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/audit_mdx.py

# Regression tests and corpus audit for source-derived code/JSX expressions
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/audit_mdx.py

# Regression tests and corpus audit for source-derived code/JSX expressions
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/audit_mdx.py

# Regression tests and corpus audit for source-derived code/JSX expressions
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/audit_mdx.py

# Regression tests and corpus audit for source-derived code/JSX expressions
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/audit_mdx.py

After an interrupted build, run `nift build --repair` once and repeat the build. Outputs are written to `public/`; serve the experimental base path `/openai-agents-js/` with a local static server/proxy that strips that prefix (for example nginx `location /openai-agents-js/ { alias /path/to/public/; }`).

## Measured results (certification, 2026-12-24)

Hosts: two isolated shared-CPU Linode `g6-standard-6` instances (6 shared vCPU, 16 GiB RAM, 320 GB SSD, Sydney). Publication benchmarks ran sequentially on the primary host; serving/browser/search/portability ran on an equivalent secondary host. Dedicated-CPU plans were denied by account entitlement; no dedicated-CPU claim is made. Raw JSON/logs and individual observations are in `evidence/benchmarks/certification.json` and `evidence/certification/`. Source-derived MDX code-expression tests/audit (TypeScript repos): `.venv/bin/python -m unittest discover -s tests` and `.venv/bin/python scripts/audit_mdx.py`; refreshed TypeScript correctness evidence is in `evidence/certification/typescript-fix-revalidation.json`.

| Headline result | Certified value |
|---|---:|
| Upstream warm full publication (10-run median) | 231.53 s (227.81–237.97) |
| Nift faithful warm full publication (10-run median) | **5.75 s** (5.51–6.49) |
| Publication speedup (faithful vs upstream) | **40.3×** |
| Routes published | 5,153 (agent variant 5.68 s warm full) |
| Nift incremental no-change | 1.45 s median (10) |
| Nift one-guide edit / translation edit | 3.24 s / 3.11 s median (10) |
| Measured warm repetitions | 10 per configuration |

Median is the arithmetic mean of the two middle observations for n=10; ranges are min–max; no confidence intervals are claimed. Cold complete is a separate workload: Nift 46.91 s (943.8 MiB GNU-time / 2,545.9 MiB process-tree / 2,358.2 MiB cgroup delta). Upstream cold was not re-timed in the final 10-run capture; round-two wall reference 271.35 s. Warm timings exclude dependency installation, verification and semantic analysis; no end-to-end CI runner timing or HMR comparison is claimed. `scripts/dev.py` is full-page live reload, not HMR.

| Additional workload | Upstream | Nift faithful | Nift agent |
|---|---:|---:|---:|
| Warm full (10, median) | 231.53 s (227.81–237.97) | 5.75 s (5.51–6.49) | 5.68 s (5.41–6.53) |
| No-change (10, median) | not supported | 1.45 s | 1.40 s |
| Guide edit (10, median) | full build | 3.24 s (3.08–3.46) | 3.14 s (2.85–3.34) |
| Translation edit (10, median) | full build | 3.11 s (3.01–3.59) | 2.96 s (2.73–4.27) |
| SDK docstring / signature (10, median) | full rebuild | 8.17 / 8.46 s | 8.20 / 8.25 s |
| Warm full process-tree RSS (10, median) | 3,334.5 MiB | 72.9 MiB (45.8× lower) | 73.0 MiB |
| Warm full cgroup delta (10, median) | 3,245.8 MiB | 55.4 MiB (58.6× lower) | 54.9 MiB |
| Warm full GNU-time max RSS (single process) | not measured in final run | 48.5 MiB | 48.5 MiB |

Equivalent memory comparisons use sampled process-tree RSS (primary) and sampled cgroup peak delta (cross-check) for both implementations. GNU-time maximum RSS is a single-process Nift metric and was not captured for upstream's final warm runs, so it is not used for a ratio. Browser JavaScript heap is a client measurement, not build memory.

### Verification summary

- Routes: **5,153** published / 5,153 expected (missing 0, extra 0).
- Structure/metadata: 5,153 pages checked; issues: {}.
- URL contract: canonical checked 5,153; hreflang tags 15,456; canonical mismatches 0; missing hreflang 0; nonreciprocal 0; sitemap 5,152/5,152 (missing 0, extra 0); 404 present True.
- Links: 5,153 pages; **total occurrences 175,960** = local internal 60,905 + same-origin absolute 20,609 + fragment-only 88,541 + external inventoried 5,905 (not fetched); unique local destinations 7,901; anchor occurrences 93,809, unique anchor targets 62,987; missing targets **0**, missing anchors **0**, base-path violations **0**.
- API/search/exports: API pages 5,012 (markers 4/4); search counts {'en': 1288, 'ja': 1288, 'ko': 1288, 'zh': 1288}; sitemap 665,562 bytes, llms 167,946 bytes, llms-full 2,875,447 bytes.
- Verification result: passed=True, issues=[], warnings=1; report `investigation/verification-report.json`.
- Incremental differential and recovery: **14/14 checks passed** (9 mutation classes + 5 recovery cases).

### API semantic verification

- Upstream TypeDoc Markdown files 1,253; Nift extraction 1,258 (five Nift-only intermediate namespace READMEs intentionally omitted); common 1,253.
- After normalization: 1,071 identical; 182 differing (42 reordered/whitespace-only, 130 union-formatting/line-wrapping, 2 upstream inheritance-attribution, 8 script-flagged unexpected). The 8 script-flagged files were editorially inspected as intermediate namespace-link normalization, table leading-pipe/union-order and deprecation-placement differences; the raw label is retained.
- Rendered API page-level comparison across 1,253 English routes: **1,026 identical**, 224 presentation-only, 3 documented upstream differences; unresolved after review 0. This is page-level token/structure review, not an object-level TypeScript symbol inventory or AST/type-checker proof. The three upstream differences are two TypeDoc inherited-member attribution quirks and one realtime README title correction.
- Real defect found and fixed: missing optional peer `@a2a-js/sdk` made A2AClient return `Promise<any>` and A2AExecutor `implements unknown`; pinning `@a2a-js/sdk` 1.3.0 restored `Promise<Message | Task>` and `AgentExecutor` semantics. Table-cell Markdown, escaped angle brackets, list interruption and repeated-hyphen slugs were also fixed.
- Former raw-import `.replace(...)` rendering defects on `/extensions/twilio/` and `/guides/tracing/` are fixed across all four locales in both TypeScript migrations; regression tests and `scripts/audit_mdx.py` audit all 136 MDX files and 5,153 HTML pages. Unresolved authored-content defects: 0.

### Authored content, routes and historical anchors

- Internal verification reports **0 missing internal targets** and **0 missing internally referenced anchors** across 5,153 pages. This is distinct from historical upstream ID preservation below.
- Authored-content comparison (English): {"identical": 4, "presentation_only": 30, "intentional_adaptation": 1, "unresolved_content_defect": 0}; unresolved: 0.
  - TS: 4 identical, 30 presentation-only, 1 intentional custom home adaptation, **0 unresolved content defects** after the raw-import `.replace(...)` fix; `authored-content-verification.json` records the refreshed review and `typescript-fix-revalidation.json` records the regression evidence.
  - Python: 35 identical, 6 presentation-only, 0 unresolved on 41 English authored routes. Non-English pages receive structural checks only.
- Historical upstream IDs: TS 44 missing across 4 routes (11 home UI/tab IDs × 4 locales; 4 heading IDs), 5,193 additive IDs. Python 1 missing (`concepts_1` in the Sandbox guide), 2,625 additive IDs; 3 translated heading-sequence warnings. These are not broken internal links/anchors.
- URL contract: exact route parity, canonical URLs, reciprocal absolute hreflang alternates, sitemap, preserved base path and single English 404 are checked by `scripts/verify.py`.

### Search, browser, serving and agent tasks

- Search: small authored corpus (32 TS / 30 Python queries; one observation per query; one no-match query per mode). Latency in evidence includes scripted synchronization waits (Nift 180 ms, Starlight 350 ms, Material 1000 ms), so ranking is primary and latency indicative; no general search-superiority claim. Nift uses a per-locale static JSON index.
- Browser/axe: Chromium covered the extended page set; Firefox/WebKit covered home/guide/API only. Two viewports (1440×900, 390×844); axe scans ran once per page in light theme (not a separate dark-theme scan). Automated checks are not a manual assistive-technology audit. Lighthouse sampled three English pages, three runs each, mobile preset with simulated throttling.
- Serving: equivalent nginx on an isolated host; caveats include root nginx, curl compression metadata not forcing Accept-Encoding, a 1 s warmup inside the cache-dropped phase, host-wide CPU including load generator, incomplete saturation drop accounting and possible null wrk decimal percentiles. Local results do not predict OpenAI hosting/CDN.
- Agent tasks: 10 scripted tasks, all passed; median tooling wait 23.97 s. Suites ran concurrently on the isolated secondary host; 9/10 tasks use `verify.py --skip-links`, accessibility appends a template probe, interrupted recovery is best effort. No live external-model cohort, token accounting or model-latency claim.

### Cache portability, CI pilot and security

- Relocated-tree checks cover no-op, one-document edit/restore, renderer-source invalidation and missing-HTML recovery at an alternate root. Cold-first-run, dependency-upgrade/older-revision caches and cross-OS portability were not separately tested.
- Non-authoritative workflow: `examples/github-actions/nift-parallel-docs.yml`; procedure/cache keys: `investigation/CI-PILOT.md`. No end-to-end CI runner cost was measured.
- Audits: 4 vulnerability entries (4 moderate, 0 high, 0 critical) representing 2 distinct transitive minimatch advisories propagated through TypeDoc/plugin build dependencies; the audit manifest was a synthetic dependency probe and is not a repository-lockfile integrity attestation; no high/critical; no known vulnerabilities in the 8 audited runtime packages; verification-only packages (beautifulsoup4/lxml) were not included in that audit run. Licence/attribution files were spot-checked, not a repository-wide legal scan. Raw audit JSON is retained in `evidence/certification/`.

### Adoption recommendation

<table><thead><tr><th>Maintenance model</th><th>Recommendation</th></tr></thead><tbody><tr><td>Human and agent collaboration</td><td>Keep upstream as authoritative publication; run a faithful-Nift parallel pilot. Agent variant remains a compact-payload experiment.</td></tr><tr><td>Agents operating under human direction</td><td>Use the faithful variant for a gated pilot with maintainer review; do not switch official publication or maintain two production variants.</td></tr><tr><td>Initial adoption</td><td>Reversible parallel CI pilot beside upstream; measure real maintainer and runner costs before cutover.</td></tr><tr><td>Immediate production replacement</td><td>Not recommended without maintainer acceptance of bespoke tooling, presentation/anchor residuals, accessibility review and real-infrastructure CI evidence.</td></tr></tbody></table>

### Known divergences

"Distinct original visual design (not a Starlight pixel clone); source-driven MDX/TypeDoc publication. TypeDoc markdown/ordering/line-wrapping and deprecation placement differ presentationally; three documented upstream page-level differences remain (two TypeDoc inherited-member attribution quirks: CloudflareRealtimeTransportLayer and OpenAIRealtimeWebRTC; realtime README title @openai/agents vs @openai/agents/realtime). API page-level comparison is page-level token/structure, not object-level symbol inventory or AST proof. Authored English comparison: 4 identical, 30 presentation-only (callout labels, code-block whitespace/composition, local asset path rewrite), and 1 intentional custom home adaptation (shorter title/layout, source samples retained, disclaimer added); unresolved authored-content defects are zero. The former JSX .replace(...) raw-import rendering defects on /extensions/twilio/ and /guides/tracing/ are fixed across all four locales using a non-evaluating parser that preserves syntax highlighting, escaping, import path containment and cache dependency tracking. Historical anchor preservation: 44 upstream IDs absent across four home pages (11 per locale: _top, 5 tab buttons, 5 tab panels; 4 heading IDs), 5,193 additive Nift IDs; internal verification reports 0 broken link targets/anchors. Search uses a small 32-query authored corpus and a static deterministic index rather than Pagefind ranking; latency includes synchronization waits. Memory headline uses sampled process-tree RSS (3,334.5 → 72.9 MiB); cgroup delta (3,245.8 → 55.4 MiB) is a cross-check; GNU-time single-process RSS (48.5 MiB) was not captured upstream and is not ratioed. Shared-CPU Linodes (dedicated plans denied); local serving (root nginx, cache/gzip/CPU caveats) is not a hosting prediction. Automated browser/axe coverage is limited; no manual assistive-technology sign-off. Cache portability covers relocated no-op/edit/invalidation/missing-output only; no end-to-end CI runner timing; agent-task timings ran concurrently across four suites; no live external-model cohort. Independent experiment with no OpenAI endorsement."

### Bugs found/fixed and remaining defects

Fixed: template expression leaks; Griffe docstring object-repr leak; missing `@a2a-js/sdk` optional TypeDoc peer restoring A2A types; TypeDoc table-cell Markdown/escaped angle brackets; CommonMark list interruption; TS Slug repeated-hyphen handling and JSX attribute decoding; Python overloads, aliases, documented-only members, `__init__`, inherited bases, type-parameter tables and member anchors; output stat/hash validation, `--verify-outputs`/`--repair-outputs`, cache/search corruption recovery.

Former TS raw-import defect fixed: `/extensions/twilio/` and `/guides/tracing/` render source-derived examples correctly across all four locales, with regression tests and corpus audit. TS historical home-page anchor IDs remain absent; Python retains one historical `concepts_1` heading-ID exception and three translated heading-sequence warnings. These are listed, not hidden.

### Reproduction

See README and `scripts/build.py`, `verify.py`, `verify_semantics.py`, `differential_build.py`, `agent_tasks.py`, `benchmark.py --repeats 10`. Raw logs, inventories and machine-readable comparisons are under `evidence/`; cleanup receipt is `evidence/certification/cleanup.json`; editorial corrections are `evidence/certification/editorial-corrections.json`.
## Licence and attribution

See `LICENSE`, `ATTRIBUTION.md` and `NOTICE.md`. Upstream source and documentation are MIT-licensed, Copyright © 2025 OpenAI; original notices are preserved in `LICENSE`, `upstream/LICENSE` and upstream source files. This repository's migration scripts, templates, styles, controller and reports are provided under the same MIT licence for the experiment; Nift itself is a separate project and is not vendored here. No OpenAI endorsement is implied.

## Historical campaigns

Earlier round-two figures are superseded by the certification evidence above and remain available in git history.
