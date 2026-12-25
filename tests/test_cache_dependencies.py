#!/usr/bin/env python3
"""Ensure renderer/raw-import/cache-context inputs cannot reuse stale output."""
from __future__ import annotations

import hashlib
import inspect
import json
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
    def test_renderer_version_hashes_context_inputs(self):
        self.assertEqual(prepare.RENDERER_VERSION, prepare.renderer_context_hash())
        self.assertEqual(len(prepare.RENDERER_VERSION), 16)
        source = inspect.getsource(prepare.renderer_context_hash)
        for name in ("mdrender.py", "prepare.py", "siteconfig.py", "requirements.txt", "package.json"):
            self.assertIn(name, source)

    def test_docs_source_hash_includes_imported_raw_sources_and_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            upstream = root / "upstream"
            docs = upstream / "docs"
            examples = upstream / "examples"
            docs.mkdir(parents=True)
            examples.mkdir(parents=True)
            raw = examples / "example.ts"
            raw.write_text("export const answer = 1;\n", encoding="utf-8")
            mdx = docs / "guide.mdx"
            mdx.write_text("import example from '../examples/example.ts?raw';\n\n<Code code={example} />\n", encoding="utf-8")
            h1 = prepare.docs_source_hash(mdx, "guide.mdx", docs, upstream_root=upstream)
            raw.write_text("export const answer = 2;\n", encoding="utf-8")
            h2 = prepare.docs_source_hash(mdx, "guide.mdx", docs, upstream_root=upstream)
            self.assertNotEqual(h1, h2)
            mdx.write_text("  import example from '../examples/example.ts?raw';\n\n<Code code={example} />\n", encoding="utf-8")
            h_indented = prepare.docs_source_hash(mdx, "guide.mdx", docs, upstream_root=upstream)
            raw.write_text("export const answer = 3;\n", encoding="utf-8")
            h_indented2 = prepare.docs_source_hash(mdx, "guide.mdx", docs, upstream_root=upstream)
            self.assertNotEqual(h_indented, h_indented2)
            raw.unlink()
            with self.assertRaises(FileNotFoundError):
                prepare.docs_source_hash(mdx, "guide.mdx", docs, upstream_root=upstream)
            (root / "outside.ts").write_text("SECRET = 1\n", encoding="utf-8")
            mdx.write_text("import outside from '../../outside.ts?raw';\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                prepare.docs_source_hash(mdx, "guide.mdx", docs, upstream_root=upstream)

    def test_valid_cached_context_rejects_corrupt_or_mismatched_context(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "ctx.json"
            good = {"name": "index", "locale": "en", "route": "/", "source": "index.md",
                    "title": "Home", "body": "<p>ok</p>", "headings": [], "toc": []}
            good["content_digest"] = prepare.context_content_digest(good)
            p.write_text(json.dumps(good), encoding="utf-8")
            self.assertIsNotNone(prepare.valid_cached_context(p, name="index", locale="en", route="/", source="index.md"))
            for bad in ({"body": "<p>altered</p>"}, {"title": "Changed"}, {"headings": [{"depth": 2, "id": "x", "text": "X"}]}, {"toc": [{"id": "x"}]}):
                p.write_text(json.dumps(dict(good, **bad)), encoding="utf-8")
                self.assertIsNone(prepare.valid_cached_context(p, name="index", locale="en", route="/", source="index.md"))
            p.write_text(json.dumps(dict(good, route="/other/")), encoding="utf-8")
            self.assertIsNone(prepare.valid_cached_context(p, name="index", locale="en", route="/", source="index.md"))
            p.write_text(json.dumps(dict(good, source="other.md")), encoding="utf-8")
            self.assertIsNone(prepare.valid_cached_context(p, name="index", locale="en", route="/", source="index.md"))
            p.write_text("{broken", encoding="utf-8")
            self.assertIsNone(prepare.valid_cached_context(p, name="index", locale="en", route="/", source="index.md"))
            p.write_text(json.dumps(dict(good, body=None)), encoding="utf-8")
            self.assertIsNone(prepare.valid_cached_context(p, name="index", locale="en", route="/", source="index.md"))

    def test_api_index_validation_rejects_empty_or_partial_state(self):
        good = {"a.md": {"rel": "a.md", "route_name": "a/index", "route": "/a/", "hash": "x", "output": "a"}}
        self.assertTrue(prepare.api_index_valid(good))
        self.assertFalse(prepare.api_index_valid({}))
        self.assertFalse(prepare.api_index_valid(None))
        self.assertFalse(prepare.api_index_valid({"a.md": {"rel": "a.md", "route": "/a/"}}))
        self.assertFalse(prepare.api_index_valid({"b.md": good["a.md"]}))

    def test_docs_source_hash_ignores_fenced_code_imports(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            upstream = root / "upstream"
            docs = upstream / "docs"
            docs.mkdir(parents=True)
            mdx = docs / "guide.mdx"
            mdx.write_text("```ts\nimport example from './missing.ts?raw';\n```\n", encoding="utf-8")
            h = prepare.docs_source_hash(mdx, "guide.mdx", docs, upstream_root=upstream)
            self.assertEqual(len(h), 64)

    def test_translation_heading_dependency_tracks_english_headings(self):
        a = [{"depth": 2, "id": "concepts", "text": "Concepts", "aliases": []}]
        b = [{"depth": 2, "id": "concepts_1", "text": "Concepts", "aliases": []}]
        self.assertNotEqual(prepare.translation_headings_hash(a), prepare.translation_headings_hash(b))
        self.assertEqual(prepare.translation_headings_hash(a), prepare.translation_headings_hash(a))


if __name__ == "__main__":
    unittest.main()
