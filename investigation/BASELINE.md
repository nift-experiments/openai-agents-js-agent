# BASELINE.md — frozen upstream baseline

## Upstream reference

- Repository: https://github.com/openai/openai-agents-js
- Exact commit: `61d98448a633532b1f3b70665a189895bec49e0c`
- Source directory: `upstream/` (pinned snapshot of the repository source, documentation, lockfiles and licences)
- Generator: Astro Starlight 0.43.2 + starlight-typedoc 0.22.0 + Astro 7.4.13
- Licence: MIT (Copyright © 2025 OpenAI; preserved)
- Nift: v4.20.0 official Linux binary, SHA-256 `5ad21fd3eb4346be7e91ab160e75ee284c76de317036e3c7f96da50ee91a0d31` (unchanged; no Nift core modifications)
- Runtime: Node.js 24.24.0, pnpm 12.29.0, Python 3.12.3 (migration helper venv), Ubuntu 24.04.5 LTS, kernel 6.8.0-155-generic

## Source model

- **Authored** sources preserved under `upstream/docs/`:
  - TypeScript: Markdown/MDX + frontmatter under `upstream/docs/src/content/docs/` (140 authored documents: 35 English + 35 each ja/ko/zh), MDX component imports and raw example imports, plus SDK package sources under `upstream/packages/*/src` for TypeDoc.
  - Python: Markdown + frontmatter under `upstream/docs/` (41 English + 41 each ja/ko/zh authored guides, plus 252 API reference stubs under `upstream/docs/ref/`) and SDK package sources under `upstream/src/agents`.
- Original upstream source is never rewritten to make Nift processing easier; compatibility adapters run at preparation time.

## Complete production pipeline

1. Dependency installation (`pnpm install --frozen-lockfile`).
2. SDK compilation (`pnpm build:ci`) — required so TypeDoc resolves workspace package exports through `dist/*.d.ts`.
2. Reference/stub generation and content preparation:
   - TypeScript: TypeDoc (7 entry configurations in 5 incremental package groups) emits Markdown API reference; Astro Starlight builds authored MDX and API pages.
   - Python: `docs/scripts/translate_docs.py --mode check-models` (offline consistency check) + `docs/scripts/generate_ref_files.py` + MkDocs with mkdocstrings and mkdocs-static-i18n.
3. Publication: `pnpm docs:build` writes `docs/dist/` (5,153 HTML pages, Pagefind search index, llms.txt exports, sitemap).
4. Migration-complete pipeline: dependency install (once) → pinned source snapshot → TypeScript declaration emit + TypeDoc extraction + Markdown/MDX conversion + Nift page rendering + assets + search indexes + sitemap/llms exports. `scripts/build.py` measures each stage and writes `generated/build-report.json`.

## Frozen reference output

- Upstream route inventory: `baseline/routes.txt` (captured from the upstream production build of the pinned commit; no upstream HTML is consumed by normal Nift builds).
- Upstream baseline logs: `evidence/baseline/logs/` (gzip) and summary `evidence/baseline/summary.json`.
- Migration output: `public/` (generated; HTML/search/exports ignored by git; authored CSS/JS/favicon and copied images are static assets).

## Upstream determinism

- Semantic deterministic across runs; generated HTML contains timestamps/ids/order that are not byte-identical between upstream builds (Astro/Pagefind and MkDocs warnings/ordering), while route inventory, authored text, examples, API symbol set and heading identifiers are stable. Nift outputs are deterministic for a fixed input snapshot and renderer version.

## Baseline measurements (historical round-one/two baseline; superseded by the final 10-run certification in README/CERTIFICATION)

| Upstream baseline metric | Measured value |
|---|---:|
| Upstream generator | Astro Starlight 0.43.2 + starlight-typedoc 0.22.0 + Astro 7.4.13 |
| Pinned commit | `61d98448a633532b1f3b70665a189895bec49e0c` |
| Published HTML routes | 5,153 |
| First documented production build | 271.348 s / 3295.9 MiB peak RSS |
| Warm repeated production build | 211.97 s / 3139.85 MiB peak RSS |
| Published output | 1.7 GiB |

- Fresh dependency install: `pnpm install --frozen-lockfile` — **10.61 s**, peak RSS **1472.5 MiB**, 2.2G node_modules.
- Required SDK compilation before publication: `pnpm build:ci` — **41.37 s**, peak RSS **1390.9 MiB** (TypeDoc resolves workspace packages through emitted declarations).

Upstream baseline commands and full logs are retained; the published upstream documentation build was not disadvantaged by excluding its required SDK compile step or reference generation. Network/registry caches: Python fresh install measured with a clean `UV_CACHE_DIR`; TypeScript install measured on the clean clone with the host's package-manager cache state recorded in logs.

## Source-change dependency model

- TypeScript: `upstream/packages/<group>` + dependent re-export packages are hashed per API group; changed groups emit declarations and rerun TypeDoc into `generated/typedoc/`, comparing output hashes to update only affected API pages and remove stale ones. Authored MDX files hash source + local imported snippet/image files; canonical heading IDs are derived from English source headings plus `canonicalHeadingIds` metadata.
- Python: `upstream/src/agents/**/*.py` and `upstream/docs/ref/**/*.md` are hashed. Griffe loads the pinned package, builds the cross-reference map including aliases/inheritance, and tracks each reference page's source-file dependencies; only pages whose stub/dependency/cross-reference mapping changed are re-rendered. Guide pages track the cross-reference symbols they use.

## Measured migration results (historical baseline; final certification is in README/CERTIFICATION)

See `README.md`, `evidence/benchmarks/nift-v420.json`, `evidence/benchmarks/logs/`, and `investigation/verification-report.json`.
