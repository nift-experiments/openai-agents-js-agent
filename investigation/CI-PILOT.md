# Parallel CI pilot guide (non-authoritative)

The goal of this pilot is to let maintainers evaluate the Nift publication path
against the same SDK revision without changing the production deployment. The
pilot is designed to be reversible and read-only with respect to official
Pages output.

## What the example workflow does

An example GitHub Actions workflow is provided at
`examples/github-actions/nift-parallel-docs.yml`.

- Installs the pinned official Nift v4.20.0 Linux binary and checks its SHA-256.
- Restores dependency/extraction caches keyed by the upstream lockfile, Nift
  dependency pins, renderer scripts, Nift version and template/config hashes.
- Builds the parallel Nift publication into `public/`.
- Runs `scripts/verify.py` (route/link/anchor/metadata/search/exports gate).
- Uploads `public/`, verification and build reports as separate preview
  artifacts named `nift-<repo>-preview`; it never replaces official output,
  never writes to GitHub Pages, and requests only `contents: read`.

## Maintainer pilot procedure

1. On a pull request or manual dispatch, run the workflow above beside the
   existing documentation check/build job, from the same checkout revision.
2. Compare `public/` routes, links/anchors, API inventories and authored content
   using the semantic verification script supplied with this experiment
   (`scripts/verify_semantics.py`, with `beautifulsoup4`/`lxml` from
   `requirements-verify.txt`). For the pinned upstream snapshot here, the
   upstream production output can be built in `upstream/` for a direct
   comparison. On the upstream repository, build the existing official site and
   pass its output directory to `--upstream-root`.
3. Download the preview artifact and review a representative home, guide, long
   guide, API and translated page in a browser.
4. Keep the official deployment untouched until maintainers accept design,
   accessibility, authoring and semantic parity. Rollback is simply disabling the
   pilot job while the existing pipeline continues to publish.

## Cache keys and portability

The cached state is derived data plus dependencies, never authoritative source.
Important cache-key inputs are: Python/Node versions, `requirements*.txt` /
`package.json` + lockfiles, upstream SDK revision/lockfiles, TypeScript/TypeDoc
or Griffe versions, renderer/prepare scripts, templates, `.nift/config.json`,
Nift binary version/SHA, and the site/navigation config. Do not share caches
across untrusted forks; the example workflow uses read-only permissions and
does not publish.

The wrapper's fast skip path validates the cached output marker's file
sizes/mtimes and can self-heal corrupted/missing outputs; both
`scripts/build.py --verify-outputs` (explicit content-hash check) and
`scripts/build.py --repair-outputs` (verify + repair) are documented in the
repository evidence.

## CI resource comparison note

The nginx/browser measurements in this experiment are local static-hosting
characteristics, not predictions of OpenAI's own CDN/hosting. CI cost estimates
should be derived from end-to-end build time, aggregate memory and cache
transfer size for the runner class used by maintainers; a parallel pilot is the
right place to measure those actual hosted-runner numbers.
