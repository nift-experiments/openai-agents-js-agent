<!-- nift:migration:start -->
## Nift migration

This project is being migrated to Nift.

Read MIGRATION.md for the method, investigation/STATUS.md for where the
migration is, and HANDOVER.md for current state.
The initial Nift scaffold is placeholder; the baseline must be frozen before
any content translation.
Preserve the source baseline until parity verification is complete.
Follow migration checkpoints. Framework islands are valid Nift architecture;
Nift generation composes with independently prepared browser-side bundles.
Prove parity, then profile/optimize, revalidate full parity, and benchmark.
Maintain route/content/behaviour parity unless divergence is explicitly approved.
Record and classify known divergences (investigation/KNOWN-DIVERGENCES.md).
Do not modify Nift core to solve source-project compatibility gaps without
stopping and reporting the requirement.
Prefer compatibility adapters/stages over rewriting source semantics solely for
cleanliness.
Run the required parity/build checks before checkpoint commits.
Update HANDOVER.md and investigation/STATUS.md after meaningful checkpoints.
Do not declare completion without clean-checkout verification.
<!-- nift:migration:end -->


<!-- project-specific:migration -->
## Project-specific instructions — openai-agents-js (agent Nift migration)

- This is an unofficial Nift Labs experiment; never imply affiliation with or endorsement by OpenAI.
- Pinned upstream source is in `upstream/` (MIT licence preserved). Edit sources there to test incremental propagation; do not rewrite upstream documentation to simplify parsing.
- Run order for any change: `.venv/bin/python scripts/build.py` (or `nift build` with the pre-build hook), then `.venv/bin/python scripts/verify.py`. Use `scripts/build.py --cold` for clean production-equivalent publication and `scripts/benchmark.py` only when inputs can be temporarily edited/restored.
- Do not hand-edit `generated/`, `.nift/tracked.json`, published HTML or search indexes; they are generated. Authored assets are `public/assets/site.css`, `public/assets/site.js` (agent readable source in `assets-src/`), templates in `templates/page.html`.
- TypeScript repos need Node 24/npm install, workspace symlinks under `node_modules/@openai/`, and `.venv` requirements before builds. Python repos need `.venv` requirements only. Nift v4.20.0 is required; do not modify Nift core.
- Use `nift build --repair` once after an interrupted Nift build.
- Record any divergence in `investigation/KNOWN-DIVERGENCES.md`; keep `HANDOVER.md`, `investigation/STATUS.md` and evidence current. Preserve exact upstream commit pins and report independence.
<!-- /project-specific:migration -->

### Round-two commands and evidence

- `python scripts/dev.py --port 8090` (TS) / `--port 8092` (Python): local static server + watch + automatic full-page live reload (SSE), not HMR.
- Use `scripts/benchmark.py --repeats 3` for repeated warm/no-op/doc/translation/API scenarios; do not run benchmarks concurrently on the same host.
- New evidence lives in `evidence/benchmarks/nift-v420.json`, `evidence/benchmarks/round2-suite.json`, `evidence/benchmarks/logs/` and `investigation/verification-report.json`.
