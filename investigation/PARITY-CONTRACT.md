# PARITY-CONTRACT.md

## Required parity

1. **Routes:** exact match to the pinned upstream production route inventory (5,153 HTML files, including 404 page, localized prefixes and API reference routes).
2. **Content:** authored Markdown/MDX and committed translations preserved; examples, headings, code fences, admonitions/asides, tabs, tables, links, images and API docstring/signature/type information rendered from the pinned source. No upstream Astro/MkDocs HTML consumed.
3. **API reference:** all public API pages present per locale (1,253 TypeDoc pages × 4); signatures, annotations, inheritance, docstrings, canonical heading identifiers and cross-references preserved (TypeDoc output).
4. **Multilingual:** four locales (`en`, `ja`, `ko`, `zh`); committed translations used; canonical heading IDs/aliases; language switch links; per-locale search indexes; locale-specific routes.
5. **Behaviour:** code copy, tabs, details/admonitions, responsive navigation, keyboard-accessible search dialog (`/`, arrow keys, Enter, Escape), theme persistence, skip link, TOC, previous/next, accessible labels, one H1 per page, heading permalinks, no remote asset requests.
6. **Publication:** deterministic full and incremental builds; incremental output equivalent to clean full publication for each tested change class; interrupted-build recovery with `nift build --repair`; stale page removal on API deletion/rename; portability of prepared state across root paths on same host.
7. **Metadata/exports:** titles, descriptions, canonical URLs (experimental origin + preserved base path), hreflang alternates, Open Graph/Twitter tags, sitemap and llms exports.

## Verification commands

```sh
.venv/bin/python scripts/verify.py
.venv/bin/python scripts/benchmark.py
```

## Acceptance evidence

- `investigation/verification-report.json` — route inventory, structure, locale coverage, API markers, search, exports, internal links/anchors.
- `evidence/benchmarks/nift-v420.json` + `evidence/benchmarks/logs/` — cold/warm/no-op/incremental/API change/mode/recovery measurements with restoration checks (`verified`, `restored_output_clean`, route counts).
- `evidence/baseline/` — upstream pinned baseline logs/summary.

## Accepted differences

See `investigation/KNOWN-DIVERGENCES.md`. Any deviation from upstream visual design, search ranking, API navigation shape, Mermaid/annotation interactivity, or canonical host is explicitly recorded there. Verification does not claim exhaustive browser or visual parity testing; automated structural/content/link/API gates and representative manual inspection were performed.
