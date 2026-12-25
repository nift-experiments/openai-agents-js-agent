# Parallel CI pilot guide (non-authoritative)

This pilot lets maintainers evaluate the Nift publication path against the same
SDK revision **without changing the production documentation deployment**. It
is read-only with respect to official Pages output and publishes only separate
preview artifacts.

**Status of this example:** syntax-validated YAML plus commands exercised by the
local build/test suite; the workflow has **not** been executed on a GitHub-hosted
runner; hosted-runner wall time and cache-transfer cost remain unmeasured.

## Provided files

- TypeScript: `examples/github-actions/nift-parallel-docs.yml`
- Python: `examples/github-actions/nift-parallel-docs.yml` (separate repository)
- Local build/verification entry points: `scripts/build.py`, `scripts/verify.py`,
  and the repository tests under `tests/`.

## Maintainer workflow A — default read-only pilot

1. Run the supplied workflow manually on the migration repository or a fork
   (or open a PR changing matching docs/SDK/script paths).
2. The workflow installs the checksum-pinned Nift v4.20.0 Linux binary, restores
   dependency caches through `setup-node`/`setup-python`, installs pinned
   dependencies, runs targeted tests, builds either a clean `cold` publication
   or an `incremental` one (manual input), verifies routes/links/metadata, and
   uploads `public/`, `generated/build-report.json` and
   `investigation/verification-report.json` as a preview artifact.
3. It requests only `contents: read`, never uploads to Pages, never stores
   credentials and does not write to the official site.
4. Reviewers inspect the artifact and the workflow summary. Official
   publication continues from the existing pipeline unchanged.

## Maintainer workflow B — branch pilot inside the upstream repository

1. Copy the migration files needed by the workflow into an upstream feature
   branch (or vendor them under an isolated directory and adjust the workflow
   paths). Required runtime files are the production `scripts/` used by
   `scripts/build.py`, `scripts/verify.py`, `templates/`, `.nift/config.json`,
   `requirements*.txt` (plus TypeScript `package.json`/`package-lock.json`), and
   the pinned upstream source snapshot. The migration repository's layout is the
   simplest reference; maintainers should map the official repository's existing
   docs/SDK package layout explicitly rather than copying `public/`.
2. Keep the workflow non-authoritative: separate job, separate artifact name,
   no `pages: write`, no `id-token: write`, no deployment environment settings.
3. Run `cold` first for reproducible output; use `incremental` only to measure
   warm-cache behavior and inspect build-report rendered/skipped counts.
4. For semantic comparison against the official site, build the upstream site
   in a separate job/step and pass its output to `scripts/verify_semantics.py`
   (the semantic script is offline analysis, not part of the timed build).

## Workflow C — production cutover (not implemented here)

Cutover is out of scope for this pilot. It requires maintainer ownership,
deployment permissions/rollback design, official-site accessibility and design
sign-off, real hosted-runner cost measurements, and approval of residual
presentation/anchor differences. Do not add official deployment steps to this
workflow until that review is complete.

## Steps, phases and gates

| Phase | Cold (`mode=cold`, default) | Incremental (`mode=incremental`) |
| --- | --- | --- |
| Setup | Checkout, setup Node 24 + Python 3.14 (TypeScript) or Python 3.14 (Python), verify Nift v4.20.0 tarball SHA-256, install pinned dependencies | Same |
| Tests | Targeted regression tests (`tests/`) | Same |
| Cache | Toolchain dependency caches only; no generated-state restore | Restores only `generated/` with an exact key; context identity/digest/source hashes are validated before reuse and corrupt/stale entries re-render |
| Build | `scripts/build.py --cold` (clean output) | `scripts/build.py` (incremental, still validates hashes/contexts) |
| Gate | TypeScript: `scripts/audit_mdx.py` + `scripts/verify.py`; Python: `scripts/verify.py` | Same |
| Output | Preview artifact + reports only; never official Pages | Same |

`cold` is the default recommendation because it is reproducible and avoids
trusting restored state. `incremental` still runs content/source hash checks,
context validation and the full verification gate; it is a pilot mode for
observing reuse, not a shortcut around correctness.

## Cache keys and trust boundary

- Toolchain dependencies use GitHub Actions `setup-node`/`setup-python` caches
  keyed by `package-lock.json` / `requirements*.txt` / `requirements.lock`.
- Incremental generated-state cache keys include operating system, runtime
  versions, source/dependency lockfiles, renderer scripts, templates,
  `.nift/config.json`, docs/SDK source patterns and the Nift build configuration.
  TypeScript and Python have separate keys; never share caches across forks or
  untrusted pull requests.
- The Nift binary is pinned to v4.20.0 and its tarball SHA-256 is verified before
  extraction. The archive URL is an external dependency for the runner; if
  maintainers cannot allow that download, mirror the release archive internally
  and update the URL/hash together.
- Generated caches contain no secret material in this repository; preview
  artifacts are retained for 14 days.

## Honest cost statement

No end-to-end GitHub-hosted runner timing, cache-transfer measurement or
official-CI cost saving is claimed. Benchmark timings in the reports were measured
on isolated shared-CPU Linodes and exclude dependency installation, verification
and semantic analysis; published `cold`/`warm`/`no-change` values should not be
reported as GitHub Actions minutes. Measure real runner labels, checkout,
dependency/restore cost and artifact size during a maintainer pilot before
attributing CI savings.

## Rollback

Disable or remove the separate pilot job/workflow. The official documentation
pipeline, Pages deployment and permissions are untouched, so no content rollback
is required.


## Review hardening notes (25 December 2026)

- TypeScript workflow now installs `requirements-verify.txt` too so clean test runs can import the reflection verifier helper; both migration and upstream path patterns trigger PR runs.
- Generated-state cache excludes `.nift/config.json` and `.nift/tracked.json`; no broad prefix restore is used.
- Known residual supply-chain note: actions use maintained major tags (`actions/checkout@v4`, `actions/setup-*@v5`, `actions/cache@v4`, `actions/upload-artifact@v4`) and pip requirements pin versions without hash-lock enforcement. Official adoption should pin actions by commit SHA and add hash-locked installs subject to maintainer policy; this example does not claim that hardening.
- Nift binary download is checksum-verified; GitHub-hosted execution and costs are still unmeasured.
