#!/usr/bin/env python3
"""Ensure renderer/raw-import edits remain part of cache invalidation inputs."""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prepare  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CacheDependencyTests(unittest.TestCase):
    def test_renderer_version_hashes_mdrender_and_prepare_scripts(self):
        expected = hashlib.sha256((sha256_file(ROOT / "scripts/mdrender.py") + sha256_file(ROOT / "scripts/prepare.py")).encode()).hexdigest()[:16]
        self.assertEqual(prepare.RENDERER_VERSION, expected)

    def test_docs_source_hash_includes_imported_raw_sources(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "example.ts"
            raw.write_text("export const answer = 1;\n", encoding="utf-8")
            mdx = root / "guide.mdx"
            mdx.write_text("import example from './example.ts?raw';\n\n<Code code={example} />\n", encoding="utf-8")
            h1 = prepare.docs_source_hash(mdx, "guide.mdx", root)
            raw.write_text("export const answer = 2;\n", encoding="utf-8")
            h2 = prepare.docs_source_hash(mdx, "guide.mdx", root)
            self.assertNotEqual(h1, h2)


if __name__ == "__main__":
    unittest.main()
