# Optimisation campaign — round two

Baseline functionality was established first: exact route inventory, content/API extraction from pinned sources, per-locale search, exports and verification. Round two focused on cold/warm/incremental speed, memory clarity, functional parity and a stronger benchmark suite.

## Pipeline optimisation

- **Preparation in-process:** `scripts/build.py` imports preparation functions directly instead of spawning phase subprocesses; lazy imports avoid loading rendering stacks on no-op paths.
- **Incremental API extraction:** TypeScript declarations compile in dependency levels with `tsc --emitDeclarationOnly --noCheck --incremental --tsBuildInfoFile`; TypeDoc runs only for affected package groups with `--only`. Group hash includes source/tsconfig/package metadata plus extraction script version. Stale routes are pruned.
- **Context and cache tracking:** navigation/render caches, per-locale search, export/plaintext caches (`generated/exports/plain`), dirty-file tracking and changed-route maps avoid redundant work. Nift output skip marker (`generated/state/nift-ok.json`) with fingerprint + output existence check lets no-op builds skip Nift; interrupted builds recover cleanly.
- **Page rendering:** API body rendering uses a fork pool where helpful; unchanged bodies/contexts are skipped; optional-content setup avoids placeholder source files.
- **Agent variant:** compact search arrays, smaller browser CSS/JS (readable source in `assets-src/`), light HTML minification outside code blocks, accessible focusable `<pre>` blocks, normalised Steps and Hero three-tab CTA panel.

## Measured results (Linode g6-standard-6, Sydney, sequential)

- Cold clean: **41.15 s** / 2082.8 MiB max RSS (sampled cgroup aggregate 2114 MiB due concurrent compiler children); agent 36.96 s.
- Warm full (3 repeats): **3.56 s median** (3.80, 3.56, 3.49 s) / 34.2 MiB; agent 3.22 s. Upstream Astro warm median 211.97 s / 3140 MiB (first 271.35 s).
- No-change (3 repeats): **0.76 s median** (0.73, 0.76, 0.77 s); agent 0.57 s.
- One guide edit: median **1.53 s** (1 page); translation **1.46 s** (1 page); repeated 3x each.
- Shared template 3.18 s / CSS 3.45 s (all 5,153 pages); navigation 1.74 s (1,289 English pages).
- SDK docstring/signature edits: **5.94 / 5.67 s** medians, 4 HTML locale pages, ~680 MiB max RSS; add public export 7.93 s, +4 routes restored cleanly.
- Modes: modified 1.33 / 1.33 s; hash 1.57 / 1.44 s; hybrid 1.52 / 1.41 s. `hash` is committed for deterministic correctness.
- Relocated cross-machine portability (second Linode, different root): no-op 1.41 s, 0 changed HTML; one-page edit 1.75 s, 1 page; restore 1.48 s.

## Functional parity and browser/accessibility

- Hero three-tab topline code panel with CTA link switching; Steps normalised to one ordered list; accessible focusable scrollable code blocks; ARIA labels, 24px TOC targets and absolute hreflang links.
- Playwright: 0 console errors, 0 request failures, 0 page-width overflow at 1440/768/390 px; 0 axe-core violations on sampled home/guide/API pages.
- Lighthouse (home/guide): 100/97/100/100 / 100/100/100/100 vs upstream 98/97/100/100 / 89/96/100/100.
- nginx wrk home/guide/API: 55607 / 55012 / 32079 req/s vs upstream 10499 / 10447 / 7896.
- Dev `scripts/dev.py`: startup 1.07 s, edit-to-DOM 2.08 s median (3 edits, full-page SSE reload, not HMR). Astro docs:dev startup 55.4 s and edit median 5.91 s (observed full navigation).

## Residual limits

TypeScript/TypeDoc remains the dominant cold/API cost and keeps the TypeScript toolchain necessary. Sampled aggregate memory and single-process max RSS are distinct metrics. The agent variant targets payload/maintenance compactness rather than faster render. No Nift core changes were made; all experiments are independent of OpenAI.


## Certification results (10-repetition campaign, 2026-12-24)

Warm full median 5.68 s (5.41–6.53); no-change 1.40 s; guide edit 3.16 s; translation 2.97 s; SDK docstring/signature 8.26/8.28 s. Added output-stat/hash marker recovery, `--verify-outputs`/`--repair-outputs`, list-parsing/table-renderer/docstring/overload/alias fixes, semantic verification, differential and agent-task harnesses. Raw data: `evidence/benchmarks/certification.json` and `evidence/certification/`.

## Editorial certification results (2026-12-24)

Standard 10-run medians: warm full 5.75 s (5.51–6.49); no-change 1.45 s; guide edit 3.24 s; translation 3.11 s; SDK docstring/signature 8.17/8.46 s. Equivalent process-tree RSS 72.9 MiB vs upstream 3,334.5 MiB. Raw data: `evidence/certification/benchmark-certification.json`.
