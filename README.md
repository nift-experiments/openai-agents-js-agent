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

# Reproduce warm/incremental/mode benchmarks (temporarily edits and restores inputs; repeats 3)
.venv/bin/python scripts/dev.py                # dev server + automatic live reload (not HMR)
.venv/bin/python scripts/benchmark.py
```

After an interrupted build, run `nift build --repair` once and repeat the build. Outputs are written to `public/`; serve the experimental base path `/openai-agents-js/` with a local static server/proxy that strips that prefix (for example nginx `location /openai-agents-js/ { alias /path/to/public/; }`).

## Measured results (certification campaign, 2026-12-24)

Host: Linode `g6-standard-6` (6 shared vCPU, 16 GiB RAM, 320 GB SSD, Ubuntu 24.04.5 LTS, Sydney); dedicated-CPU plan requests were denied by account entitlement and documented in `evidence/PROVISIONING.md`. Publication benchmarks ran sequentially on the primary host with no competing campaign workloads; isolated serving/browser/search/portability measurements ran on an equivalent secondary host. Raw JSON/logs and individual observations are in `evidence/benchmarks/certification.json` and `evidence/certification/`.

| Scenario | Upstream | Nift faithful | Nift agent |
|---|---:|---:|---:|
| Warm full publication (10 measured, median) | 231.53 s (227.81–237.97) | 5.83 s (5.51–6.49) | 5.68 s (5.41–6.53) |
| Cold complete (upstream round-two reference; Nift measured) | 271.35 s + 41.37 s build:ci | 45.83 s | see certification |
| No-change incremental (10) | not supported | 1.40 s | see certification |
| One guide edit (10) | full build | 3.16 s | see certification |
| One translation edit (10) | full build | 2.97 s | see certification |
| SDK docstring / signature edit | full rebuild | 8.26 / 8.28 s | see certification |
| Warm full max RSS median (upstream sampled process-tree; Nift GNU-time; distinct metrics) | 3334.4 MiB | 48.5 MiB | see certification |

Upstream warm measurements are ten fresh sequential observations (the historical two-warm/one-cold mislabel is reconciled in `investigation/CERTIFICATION.md` and the lab report). Median warm ratio: **40.8×** for the faithful js migration on this host/corpus.

### Verification summary

- Routes: **5,153** published / 5,153 expected (missing 0, extra 0).
- Structure/metadata: 5,153 pages checked; issues: {}.
- URL contract: canonical checked 5,153; hreflang tags 15,456; canonical mismatches 0; missing hreflang 0; nonreciprocal 0; sitemap 5,152/5,152 (missing 0, extra 0); 404 present True.
- Links: 5,153 pages; **total occurrences 175,960** = local internal 60,905 + same-origin absolute 20,609 + fragment-only 88,541 + external inventoried 5,905 (not fetched); unique local destinations 7,901; anchor occurrences 93,809, unique anchor targets 62,987; missing targets **0**, missing anchors **0**, base-path violations **0**.
- API/search/exports: API pages 5,012 (markers 4/4); search counts {'en': 1288, 'ja': 1288, 'ko': 1288, 'zh': 1288}; sitemap 665,562 bytes, llms 167,946 bytes, llms-full 2,874,539 bytes.
- Verification result: passed=True, issues=[], warnings=1; report `investigation/verification-report.json`.

### API semantic verification

- Upstream TypeDoc markdown files 1,253 vs Nift 1,258; common 1,253; intentionally omitted Nift-only namespace READMEs 5.
- After normalising frontmatter, links and markdown escapes: 1,071 identical; 182 differing files classified as presentation/ordering or documented upstream TypeDoc quirks (union member order, line-wrapping/leading pipes, deprecation placement, two upstream inheritance-attribution misattributions).
- TypeScript HTML semantic comparison across 1,253 English API routes (page-level blocks): {'presentation_only': 224, 'identical': 1025, 'upstream_difference': 4}; unresolved/reviewed differences 0. Remaining page-level differences are reviewed in evidence as deprecation-aside/heading presentation, empty heading-ID fallback, two upstream TypeDoc inheritance-attribution quirks, and the upstream realtime README title. This comparison is token/structure based, not an AST proof.
- Certification found and fixed a real migration defect: missing optional TypeDoc peer `@a2a-js/sdk` made A2AClient return `Promise<any>` and A2AExecutor `implements unknown`; pinning `@a2a-js/sdk` 1.3.0 restored `Promise<Message | Task>` and `AgentExecutor` semantics. HTML table cells and escaped `<`/`>` now render correctly, ordered/unordered lists after paragraphs parse as lists, embedded Unicode/JSX attribute escapes no longer double-encode, and docstring/deprecation content is preserved.

### Certification evidence and limitations

- Full certification report: `investigation/CERTIFICATION.md`.
- Evidence: `evidence/certification/` (semantic inventories/comparisons, authored-content/anchor verification, search corpus/results, browser/axe/Lighthouse JSON, serving/compression/cache JSON, differential/agent-task results, portability, audits, CI pilot).
- Independent review response and acceptance gates are recorded in the lab report and `evidence/certification/reviews.json`.
- Limitations: distinct visual/presentation design (not pixel parity); search ranking differs; upstream TypeDoc/mkdocstrings presentation quirks documented; live external-model productivity cohort not run (scripted task suite only); local serving measurements do not predict OpenAI hosting/CDN; manual screen-reader testing not claimed; raw HTML/Markdown trust and pymdown snippet paths require trusted contributors or additional sandboxing.
- Residual warnings: translated heading sequence differences (inspected/classified in evidence); very short API stub pages match upstream reference coverage.

### Agent maintenance and CI

- Task suite (scripted, isolated copies): `evidence/certification/agent-tasks.json`; median tooling wait 23.96 s; all tasks passed True.
- CI parity workflow (non-authoritative): `examples/github-actions/nift-parallel-docs.yml`, documented in `investigation/CI-PILOT.md`.
- Wrapper validation/recovery: `scripts/build.py --verify-outputs` / `--repair-outputs`; differential harness `scripts/differential_build.py`; semantic gate `scripts/verify_semantics.py`.

## Licence and attribution

See `LICENSE`, `ATTRIBUTION.md` and `NOTICE.md`. Upstream source and documentation are MIT-licensed, Copyright © 2025 OpenAI; original notices are preserved in `LICENSE`, `upstream/LICENSE` and upstream source files. This repository's migration scripts, templates, styles, controller and reports are provided under the same MIT licence for the experiment; Nift itself is a separate project and is not vendored here. No OpenAI endorsement is implied.

## Round-two optimisations and evidence

Round-two reduces the complete production and incremental pipelines while retaining exact route parity (5,153 HTML pages):

- **Build pipeline:** preparation runs in-process (no phase subprocesses); TypeDoc declaration emit / Griffe extraction and page rendering are incremental and parallelised; search/exports/plaintext caches update only changed locales/pages; Nift skips unchanged output via a fingerprinted skip marker. Recommended incremental mode remains `hash`.
- **Measured (same Linode, repeated):** cold 41.15 s / 2082.8 MiB max RSS; warm full median 3.56 s (3.80, 3.56, 3.49) / 34.2 MiB; no-change median 0.76 s; one-guide edit median 1.53 s (1 page); translation 1.46 s; SDK docstring/signature edit 5.94 / 5.67 s (4 HTML pages); upstream warm median 211.97 s / 3140 MiB.
- **Functional parity/browser:** Playwright desktop/tablet/mobile checks, 0 console errors, 0 page-width overflow, 0 axe-core violations on sampled pages; Lighthouse home/guide scores 100/97/100/100 / 100/100/100/100 (performance/accessibility/best-practices/SEO).
- **Dev/serving/portability:** `scripts/dev.py` starts in 1.07 s and delivers edits in 2.08 s via automatic full-page live reload (not HMR); nginx wrk home throughput 55607 req/s vs upstream 10499; relocated cross-machine no-op 1.41 s with 0 changed HTML.
- **Evidence:** `evidence/benchmarks/nift-v420.json`, `evidence/benchmarks/round2-suite.json`, `evidence/benchmarks/logs/`, `investigation/verification-report.json`, `investigation/OPTIMISATION.md`.
