# EXTERNAL-INPUTS.md

## Pinned inputs

| Input | Revision / value |
|---|---|
| Upstream repository | https://github.com/openai/openai-agents-js |
| Upstream commit | `61d98448a633532b1f3b70665a189895bec49e0c` |
| Upstream licence | MIT, Copyright (c) 2025 OpenAI |
| Source snapshot | `upstream/` (copied from pinned commit; no live network access during build) |
| Lockfiles | `upstream/pnpm-lock.yaml`, `upstream/package.json`, `upstream/docs/package.json` |
| Nift binary | v4.20.0, Linux x86_64, SHA-256 `5ad21fd3eb4346be7e91ab160e75ee284c76de317036e3c7f96da50ee91a0d31` |
| Toolchain | Node 24.24.0 / npm / Python 3.12.3 migration venv; TypeScript 6.0.3, TypeDoc 0.28.20, typedoc-plugin-markdown 4.14.1, typedoc-plugin-frontmatter 1.3.3, typedoc-plugin-zod 1.4.3, openai 7.79.0, zod 4.6.7, tar 8.1.4, ws 8.23.3, @types/ws 8.18.2, @types/node 22.19.13, @standard-schema/spec 1.1.0, debug 4.4.3; Python markdown 3.10.2, pymdown-extensions 12.1, PyYAML 6.0.3, Pygments 2.21.1 |

## Generated inputs

- TypeDoc output is regenerated from `upstream/packages/*/src` and `upstream/package.json` via `scripts/extract_api.mjs`; declarations are emitted into `upstream/packages/*/dist` by the pinned TypeScript compiler before extraction. No pre-generated API Markdown or Astro HTML is required.
- Python API reference bodies are regenerated from `upstream/src/agents` and `upstream/docs/ref` stubs via `scripts/extract_api.py`; no MkDocs HTML, mkdocstrings HTML or pre-rendered reference content is required.
- Upstream documentation images are copied from `upstream/docs/src/assets/images` at build time.
- Search indexes, sitemap and llms exports are generated from prepared Nift contexts/search records.

## Network

Normal builds are offline with respect to documentation sources and do not fetch upstream APIs, pages, translations or assets. Dependency installation is the only network step and is recorded separately in `evidence/baseline/summary.json`. No paid translation API is called; committed translations are preserved and edited only during the explicit translation-edit test (restored afterwards).
