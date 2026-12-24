# Maintainability and security review — openai-agents-js-agent

Independent review of the Nift documentation migration for maintainers. This is
an engineering assessment, not an endorsement by OpenAI.

## Custom code and replaced functionality

This repository adds approximately **2753 lines of production tooling**
(`scripts/build.py`, `prepare.py`, `mdrender.py`, `extract_api.*`,
`build_search.py`, `siteconfig.py` and the Nift template) plus about
**265 lines** of original client CSS/JS (including readable
`assets-src/` where present). Verification/benchmark/dev scripts add further
code outside the publication path.

Functionality supplied by the upstream framework that would become the
migration's responsibility includes:

- Markdown/MDX or Markdown rendering and the `MDX/Starlight` component
  adapter, including link rewriting, heading IDs/aliases and code highlighting.
- API reference extraction orchestration (TypeDoc workspace declarations or
  Griffe inspection), docstring section rendering, inherited members, aliases
  and overloads, and API source links.
- Multilingual routing, locale-aware navigation/chrome, hreflang/canonical URLs,
  sitemap and `llms.txt`/`llms-full.txt` exports.
- Client-side search index format, ranking/scoring, search dialog, keyboard
  navigation, theme, TOC, responsive sidebar and reading experience.
- Incremental dependency tracking, cache invalidation, stale-output pruning,
  cache portability/recovery and a custom `build.py` wrapper around Nift.
- Replacement browser assets (API sidebar uses package index pages rather than
  the upstream framework's generated sidebar; search relevance and API page
  layout differ from upstream by design).

This is a material maintenance trade-off: the upstream stacks have large
ecosystems and contributor familiarity, while this migration is a small
bespoke layer whose scripts must be maintained as the SDK/docs evolve. The
semantic verification scripts in the repository make regressions detectable,
but do not eliminate that maintenance responsibility.

## Dependency lifecycle and reproducible installation

- TypeScript tooling pins direct npm dependency versions in `package.json`;
  upstream pnpm lockfile hashes and the exact dependency list are recorded in
  evidence. The pinned SDK source lives under `upstream/`.
- Python tooling pins versions in `requirements.txt`; `requirements.lock` (when
  generated from the clean environment) records full transitive versions.
- Recommended practice for a production pilot: commit a full lockfile
  (`package-lock.json`/lockfile equivalent) and install with `npm ci` or an
  equivalent frozen install; run dependency and vulnerability scans on a
  schedule; pin and checksum-verify the Nift binary in CI.
- Nift v4.20.0 is not vendored here; the official binary SHA-256 is recorded in
  `ATTRIBUTION.md` and `evidence/`. Obtain it from the official release and
  verify its SHA-256 before use.

## Licences and attribution

Upstream documentation and source are MIT-licensed, Copyright © 2025 OpenAI; the
pinned `upstream/` snapshot, `LICENSE`, `ATTRIBUTION.md`, `NOTICE.md` and
upstream notices are preserved. Experiment scripts/templates/styles are MIT
(experiment code). Bundled third-party runtime assets (e.g. Mermaid in the
Python migration, if present) retain their own licence notices. No OpenAI logos
or endorsement are claimed. Reviewers should re-check third-party licence
obligations before any production deployment.

## Security review

- **Subprocess and shell handling.** Build/dev/verification scripts invoke
  external tools (`nift`, Node/TypeScript/TypeDoc, Python modules) with argument
  arrays and `shell=False` semantics; no `shell=True`, `eval`, `exec` or
  `os.system` was found in the production scripts.
- **Path containment.** The dev server resolves request paths and checks they
  stay under `public/`; markdown/MDX raw-import resolution was additionally
  constrained in this campaign to keep imported snippet paths inside the pinned
  `upstream/` root. Residual: `pymdownx.snippets` is configured with
  `check_paths=False` and a base path of `.`; unlike the explicit MDX import
  resolver this relies on trusted authored Markdown. If untrusted documentation
  contributions are accepted, enable path checks/allow-listing and run the build
  in an unprivileged sandbox.
- **Raw HTML / Markdown.** Authored Markdown may contain raw HTML and MDX
  components, as in the upstream projects; Nift preserves these semantics.
  Treat documentation pull requests as trusted code, or sanitise generated HTML
  before publication. Nift template output escapes context values with
  `html_escape`/`attr_escape`, while rendered page bodies are intentionally
  inserted as HTML.
- **Client-side rendering.** Search results are constructed with escaped text
  and HTML-escaped attributes (`escapeHtml` for titles/URLs/snippets); no user
  query is inserted unescaped into the DOM. Generated search indexes are static
  JSON, fetched from the site origin. No remote runtime scripts are loaded in
  the Nift publication; Mermaid (Python) is vendored locally.
- **Search-index handling.** Indexes contain only public documentation text and
  URLs; no credentials or build secrets are included. Verify path normalisation
  if the publish origin/base changes.
- **Publication boundaries.** Outputs are static files under `public/`; the
  generator writes only tracked/generated paths. Do not run the local dev server
  or build scripts as a privileged service; serve the built directory with a
  static web server/nginx and appropriate security headers (CSP, X-Content-Type-
  Options, HSTS at the hosting layer).
- **Dependency / supply chain.** The lockfile/scan recommendations above apply.
  `npm install --ignore-scripts` and no remote runtime assets reduce browser-
  side supply-chain exposure; TypeDoc plugins and Griffe/Markdown packages still
  execute at build time. Pin and audit them.
- **CI permissions and recovery.** The example parallel workflow requests only
  `contents: read`, uploads separate artifacts and never replaces the official
  deployment. Cache keys include dependencies/scripts/Nift version; avoid
  restoring caches across untrusted fork trust boundaries. Keep the upstream
  publish job enabled during the pilot; rollback is disabling the parallel job.
  Interrupted/corrupted builds are recoverable through `nift build --repair`
  and `scripts/build.py --repair-outputs`/`--verify-outputs`; the wrapper's
  normal path checks output stat metadata and self-heals mismatches. Same-size,
  same-mtime malicious tampering is only detected by explicit content-hash
  verification.
- **Vulnerability scanning.** npm audit: 4 vulnerability entries (4 moderate, 0 high, 0 critical) representing 2 distinct transitive minimatch advisories propagated through TypeDoc/plugin build dependencies; the audit manifest was a synthetic dependency probe and is not a repository-lockfile integrity attestation; no high/critical; pip-audit: no known vulnerabilities in the 8 audited runtime packages; verification-only packages (beautifulsoup4/lxml) were not included in that audit run. Raw audit JSON is retained under evidence/certification/.

## Practical contributor procedure

1. Edit authored documentation under `upstream/docs/` (and SDK source under
   `upstream/` for API-reference changes). Do not edit generated HTML, contexts
   or `.nift/tracked.json` by hand.
2. Run the documented build command (`.venv/bin/python scripts/build.py --cold`
   for a clean production-equivalent publication, or `scripts/build.py` for an
   incremental build). For a direct Nift incremental build, the pre-build hook
   refreshes preparation, or set `NIFT_SKIP_PREPARE=1` after running
   `scripts/prepare.py`.
3. Run `.venv/bin/python scripts/verify.py`; fix any route, link, anchor,
   metadata, API-marker or search-export issue before submitting.
4. For API/version changes, also run the semantic comparison
   (`scripts/verify_semantics.py`) against a pinned upstream build or review the
   updated semantic inventory; confirm no missing symbols, signatures or
   docstring content.
5. If a build was interrupted, run `nift build --repair` once, then the normal
   build. If generated output is suspected corrupt, run
   `scripts/build.py --verify-outputs` and `--repair-outputs`.
6. Keep `upstream/` pinned at the reviewed revision; record lockfile/version
   changes and re-run benchmark/verification evidence when updating the
   toolchain.
