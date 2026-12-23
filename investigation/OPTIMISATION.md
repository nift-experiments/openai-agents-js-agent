# Optimisation campaign

Baseline functionality was established first: exact route inventory, content/API extraction from pinned sources, per-locale search, exports and verification. Optimisation then focused on incremental correctness and footprint.

## Common work

- Incremental extraction is source-hash driven and caches API bodies/metadata; unchanged inputs avoid re-running TypeDoc/Griffe entirely (no-op build stage ~0.55 s for API check + ~1.59 s content/tracked check + Nift render + search/exports).
- Nift incremental modes `modified`, `hash`, `hybrid` were measured on single-document and single-translation edits. All three were correct; `modified` was slightly fastest (4.36 s / 4.39 s), `hash` (4.53 s / 4.48 s) and `hybrid` (4.66 s / 4.85 s) are within measurement noise. `hash` is recommended for deterministic correctness under same-timestamp edits and checkout/cache restoration; `hybrid` remains a valid alternative. Copied `.nift`/`generated` state at a new root rebuilt no-op in 0.50 s with all pages present (same-host portability only).
- Shared template/CSS/navigation changes rebuild only dependent pages: CSS hash version changes invalidate pages referencing assets; template changes rebuild all pages; changing an English-only navigation label rebuilt 1,289 English TS pages (other locales untouched) and 294 English Python pages.
- API pages are de-duplicated per locale where content is translated/fallback (API bodies rendered once, localized link prefixes per locale); stale pages and generated caches are pruned on deletion/rename.
- Verification runs in ~11 s over all pages, all internal links and anchors.

## Agent variant optimisation and shared-body prototype

The agent implementation prioritizes small transfer/payload and compact data representations while keeping maintenance straightforward:

- Original CSS is compact (TS 12.0 KB vs 14.7 KB; Python 12.0 KB vs 15.7 KB) and agent JavaScript is Nift-minified (7.27 KB vs 9.15 KB) with the readable source retained in `assets-src/`.
- Search records are compact arrays (TS 4.89 MB vs 5.42 MB total; Python 2.67 MB vs 3.05 MB).
- Rendered page body HTML is lightly minified outside `<pre>`/`<code>` regions, reducing published output (TS 94.1 MB vs 95.2 MB; Python 50.2 MB vs 50.65 MB) and context size slightly.
- A shared-body-file prototype removed duplicated API bodies from per-locale contexts (TS contexts 15.4 MB vs 74.8 MB, bodies 55.6 MB; Python contexts 6.1 MB vs 26.2 MB) but required an extra file open per page during Nift rendering. Measured warm full build was slower (TS 6.2–6.7 s vs faithful ~5.9 s; Nift render ~2.6 s vs ~1.9 s) and increased intermediate files (TS 12,831 vs 7,679), so it was replaced by inline minified bodies. This trade-off is recorded rather than hidden; shared bodies remain a reasonable choice when context JSON size matters more than render file I/O.
- Resulting agent build times are comparable to faithful (warm medians TS 6.0 s vs sibling, Python 6.0 s), with smaller browser payload/output/search and fewer written bytes, rather than a dramatic speed-up. The main performance win in both Nift variants is replacing the upstream generator's full publication path (and TypeDoc/MkDocs rendering overhead) with Nift's injected-context renderer.

## Upstream source-change pipeline observations

- TypeScript declaration emit + TypeDoc extraction dominates cold and SDK-change cost (~45 s cold extraction inside a ~69.56 s complete cold build; ~12–15 s for an extensions-group API docstring/signature/add change). This is shared compiler/type-analysis cost that replacing Astro does not eliminate.
- Python Griffe load (~2 s) dominates API edits, while page rendering is incremental; inherited member display broadens dependency impact (56 pages for an `Agent.clone` signature/docstring edit).
- The remaining full-build Nift cost is context JSON injection, template evaluation and file writes; memory remains ~62.92 MiB peak for full rendering on this host versus 3491 MiB upstream.
