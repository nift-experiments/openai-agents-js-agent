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

# Reproduce warm/incremental/mode benchmarks (temporarily edits and restores inputs)
.venv/bin/python scripts/benchmark.py
```

After an interrupted build, run `nift build --repair` once and repeat the build. Outputs are written to `public/`; serve the experimental base path `/openai-agents-js/` with a local static server/proxy that strips that prefix (for example nginx `location /openai-agents-js/ { alias /path/to/public/; }`).

## Measured results (same host, sequential)

Host: Linode `g6-standard-6` — 6 shared vCPU (AMD EPYC 7713), 16 GiB RAM, 320 GB SSD, Ubuntu 24.04.5 LTS, kernel 6.8.0-155, Sydney (`ap-southeast`), one host for all measurements; Nift v4.20.0 binary as above. Full raw JSON and logs: `evidence/benchmarks/nift-v420.json`, `evidence/benchmarks/logs/`, `evidence/baseline/`.

### Upstream baseline

| Upstream baseline metric | Measured value |
|---|---:|
| Upstream generator | Astro Starlight 0.43.2 + starlight-typedoc 0.22.0 + Astro 7.4.13 |
| Pinned commit | `61d98448a633532b1f3b70665a189895bec49e0c` |
| Published HTML routes | 5,153 |
| First documented production build | 221.14 s / 3345 MiB peak RSS |
| Warm repeated production build | 216.91 s / 3490.8 MiB peak RSS |
| Published output | 1.7 GiB |

- Fresh dependency install: `pnpm install --frozen-lockfile` — **10.61 s**, peak RSS **1472.5 MiB**, 2.2G node_modules.
- Required SDK compilation before publication: `pnpm build:ci` — **41.37 s**, peak RSS **1390.9 MiB** (TypeDoc resolves workspace packages through emitted declarations).

Full upstream reproduction commands: `pnpm install --frozen-lockfile && pnpm build:ci && pnpm docs:build`. Baseline logs are preserved (gzip) under `evidence/baseline/logs/`. The first and warm builds are both reported; upstream TypeScript compilation (`build:ci`) is reported separately because it is required before documentation publication.

### Nift migration

| Scenario (complete source-to-publication wall time unless noted) | Agent Nift result |
|---|---:|
| Cold clean build (`scripts/build.py --cold`) | 69.56 s / 953.38 MiB |
| Warm full build (`--full`), 3 runs | median **6.0 s** (5.81–6.19), RSS 62.92 MiB |
| No-change incremental build, 3 runs | median **4.34 s** (4.23–4.47), RSS 62.84 MiB |
| Single Markdown edit | 4.43 s, 1 page rebuilt |
| Single translation edit | 4.59 s, 1 page rebuilt |
| Shared template edit | 6.34 s, 5153 pages rebuilt |
| Shared CSS edit | 6.73 s, 5153 pages rebuilt |
| Shared navigation edit | 4.89 s, 1289 pages rebuilt |
| SDK docstring edit → API reference | 12.79 s, 4 HTML pages changed |
| SDK signature/interface edit → API reference | 14.28 s, 4 HTML pages changed |
| Add public API (then remove) | 12.29 s; route delta 4; restored routes 5153 |
| Interrupted `nift build --all` recovery | repair 3.57 s + recovery build 4.44 s; marker verified=True |


Incremental mode comparison (complete build.py wall time; all outputs verified):

| Mode | Doc edit (s) | Translation edit (s) | Rebuilt pages |
|---|---:|---:|---:|
| modified | 4.36 | 4.39 | 1 / 1 |
| hash | 4.53 | 4.48 | 1 / 1 |
| hybrid | 4.66 | 4.85 | 1 / 1 |

Nift `hash` mode is the recommended production configuration and is committed in `.nift/config.json`: content-hash invalidation is deterministic under same-second edits and checkout/cache restoration, with a small measured overhead over `modified`. All three modes produced correct outputs and rebuilt the expected single page in these tests. A relocated-copy test (copying `.nift` and `generated` state to a new root path and running `nift build` with preparation skipped) produced all 5,153 HTML files with 0.50 s no-op wall time, confirming cache portability across roots on the same host. Full cross-host/OS cache portability was not tested.

### Footprint

| Footprint | Value |
|---|---:|
| Nift dependency install (Node `node_modules`) | 80.4 MB apparent / ~100 MB disk |
| Nift Python virtualenv (render helpers) | 52.9 MB apparent |
| Prepared contexts (`generated/data/routes`) | 73.57 MB |
| API cache (`generated/api` / `generated/typedoc`) | 17.60 MB |
| Browser search indexes | 4.89 MB total |
| Published output | 94.14 MB |
| Stylesheet / JavaScript delivered | 11.8 KB / 7.1 KB |
| Intermediate files | 7,679 |


The Nift footprint is ~80 MB apparent (~100 MB disk) of Node modules + ~53 MB of Python render helpers vs 2.2 GiB upstream node_modules and a 1.7 GiB Astro output; the remaining TypeScript toolchain is necessary for TypeDoc extraction. Neither migration claims to eliminate the SDK's own development dependencies.

## Verification summary

`scripts/verify.py` (report: `investigation/verification-report.json`) passed for this repository:

- Exact route parity with the pinned upstream inventory (5,153 HTML files).
- One `h1` per page, title, non-empty description, canonical, language, viewport, no duplicate IDs, no unresolved Nift/placeholder tokens, no missing local assets.
- Internal links and anchors checked across all pages (70,095 links checked; 0 missing targets, 0 missing anchors in the final run).
- API reference markers/signatures/docstrings verified; API route counts 1,253 per locale.
- 4 locale search indexes contain all pages and respond to sample queries (`Runner` / localized terms); translated pages are included in per-locale indexes (deliberate improvement over upstream English-only search).
- Machine-readable exports present: `sitemap.xml`, `llms.txt`, `llms-full.txt`.

Residual warnings are recorded, not hidden: 1 translated TS page has a canonical heading metadata mismatch inherited from upstream translated anchors, and 472 short API pages are valid stub/type-alias pages. See `investigation/KNOWN-DIVERGENCES.md` and `investigation/verification-report.json`.

## Limitations, feature parity and independence

- This is an independent evaluation, not an official OpenAI documentation deployment. It uses an origin under `nift-experiments.github.io` for canonical URLs while preserving the upstream base path; it does not claim ownership of OpenAI trademarks or documentation.
- The visual design is intentionally distinct from Astro Starlight; component behaviour (tabs, code copy, accessible search dialog, theme toggle, language switching, responsive navigation, previous/next, heading anchors, admonitions/details, tables, code highlighting) is preserved.
- Hero composition is simplified compared with the custom Astro Hero component; the same quickstart examples are present in the Hello World tabs section. API sidebar navigation exposes package API indexes rather than every one of the 1,253 individual API symbols; API index pages list all symbols and internal API links are complete.
- Search uses a lightweight static JSON index and deterministic scoring rather than Pagefind; relevance/ranking is not identical. API reference formatting is distinct from Astro Starlight, though public symbol coverage, ids, signatures, annotations, docstrings and inherited members are verified.
- Benchmarks are sequential measurements on one shared-CPU Linode; upstream baselines have two docs-build runs each, Nift warm/no-op scenarios have three runs, and destructive incremental scenarios are single measured runs with restored inputs. No statistical generalisation beyond this host/cohort is claimed.
- `upstream/` is a pinned source snapshot for reproducible extraction and incremental experiments; upstream's own workflow documents (`AGENTS.md`, `CLAUDE.md`, etc.) remain reference material only and do not govern this experiment.

## Agent maintenance

See `investigation/AGENT-MAINTENANCE.md` for controlled maintenance tasks (document edit, translation, navigation, shared template/CSS, SDK docstring/signature/public-API changes), files touched, feedback times, validation and limitations, plus `scripts/benchmark.py` for reproduction.

## Licence and attribution

See `LICENSE`, `ATTRIBUTION.md` and `NOTICE.md`. Upstream source and documentation are MIT-licensed, Copyright © 2025 OpenAI; original notices are preserved in `LICENSE`, `upstream/LICENSE` and upstream source files. This repository's migration scripts, templates, styles, controller and reports are provided under the same MIT licence for the experiment; Nift itself is a separate project and is not vendored here. No OpenAI endorsement is implied.
