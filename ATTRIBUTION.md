# Attribution and licence

## Upstream

- Repository: https://github.com/openai/openai-agents-js
- Pinned revision: `61d98448a633532b1f3b70665a189895bec49e0c`
- Licence: MIT License, Copyright (c) 2025 OpenAI (`LICENSE` and `upstream/LICENSE`).
- A pinned copy of the upstream source tree is included under `upstream/` to make API extraction, documentation preparation and incremental source-change tests reproducible without network access. Upstream licence, copyright, contribution and security notices are retained verbatim.
- Upstream-authored documentation content and documentation images under `upstream/docs/` remain the work of their original authors under the upstream MIT licence. Images referenced by guides are copied to `public/assets/images/` on build (`harness_with_compute.png`); no OpenAI logos or wordmarks are reproduced in the experimental interface.

## Experiment material

- Migration scripts, templates, stylesheets, browser controller, documentation and reports in this repository were created for the Nift Labs experiment and are provided under the MIT licence in `LICENSE` (experiment code copyright 2026 Nift Labs contributors).
- Nift v4.20.0 is a separate project (MIT licensed, Copyright (c) 2015 Nicholas Ham); its Linux binary is not vendored. Installed binary SHA-256 for this campaign: `5ad21fd3eb4346be7e91ab160e75ee284c76de317036e3c7f96da50ee91a0d31`.
- Runtime libraries (`typedoc`, `typedoc-plugin-markdown`, `typedoc-plugin-frontmatter`, `typedoc-plugin-zod`, `typescript`, runtime type shims, Python-Markdown, pymdown-extensions, Pygments, PyYAML, Griffe) are installed from registries according to `package.json` / `requirements.txt` and are not vendored in this repository. Their own licences apply.

## Independence and trademarks

This is an independent experiment. It is **not affiliated with, authorised by, sponsored by, or endorsed by OpenAI**. "OpenAI", "OpenAI Agents SDK", and related names are trademarks of their respective owner and are used only for attribution and identification of the migrated public documentation. The official documentation remains at https://openai.github.io/openai-agents-js/. No upstream issues, pull requests, or contacts were created from this experiment.
