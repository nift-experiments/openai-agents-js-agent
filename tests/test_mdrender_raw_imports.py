#!/usr/bin/env python3
"""Regression tests for source-derived MDX code expressions and corpus hygiene."""
from __future__ import annotations

import html
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mdrender  # noqa: E402


def plain_code(rendered_html: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", rendered_html))


class RawImportExpressionTests(unittest.TestCase):
    def make_renderer(self, tmp: Path, files: dict[str, str], mdx_rel="docs/guide.mdx"):
        upstream = tmp / "upstream"
        upstream.mkdir(parents=True, exist_ok=True)
        for rel, text in files.items():
            p = upstream / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        mdx = upstream / mdx_rel
        mdx.parent.mkdir(parents=True, exist_ok=True)
        return upstream, mdx, mdrender.MDXRenderer(mdx, upstream)

    def test_multiline_replace_expression_renders_filtered_example_with_highlighting(self):
        example = """import { Transport } from '@example/sdk';

const transport = new Transport({
  // @ts-expect-error - this is not defined
  socket: connection,
});
"""
        expected = example.replace("  // @ts-expect-error - this is not defined\n", "")
        with tempfile.TemporaryDirectory() as td:
            upstream, mdx, renderer = self.make_renderer(
                Path(td),
                {"examples/example.ts": example},
                "docs/extensions/guide.mdx",
            )
            source = """---
title: Example
---
import example from '../../examples/example.ts?raw';

<Code lang="typescript" code={example.replace(
  /\\n\\s+\\/\\/ @ts-expect-error.*/g,
  '',
)} />
"""
            _, out, _ = renderer.render(source)
            self.assertNotIn("example.replace", out)
            self.assertNotIn("@ts-expect-error", out)
            self.assertIn('<figure class="code-block">', out)
            self.assertIn("<span", out)  # Pygments syntax highlighting retained
            self.assertIn("socket:", plain_code(out))
            self.assertEqual(plain_code(out).replace("Copy", "", 1).strip(), expected.strip())

    def test_tracing_style_replace_expression_preserves_escaping_and_line_structure(self):
        example = """export default {
  // @ts-expect-error - Cloudflare Workers types are not available in this snippet
  async fetch(request): Promise<Box<string>> {
    return { raw: '<tag> & more' };
  },
};
"""
        expected = "\n".join(line for line in example.splitlines() if "@ts-expect-error" not in line) + "\n"
        with tempfile.TemporaryDirectory() as td:
            upstream, mdx, renderer = self.make_renderer(
                Path(td),
                {"examples/workers.ts": example},
                "docs/guides/tracing.mdx",
            )
            source = """---
title: Tracing
---
import workers from '../../examples/workers.ts?raw';

<Code lang="typescript" code={workers.replace(/\\s+\\/\\/ @ts-expect-error.*$/m, '')} />
"""
            _, out, _ = renderer.render(source)
            self.assertNotIn("workers.replace", out)
            self.assertNotIn("@ts-expect-error", out)
            self.assertIn("&lt;", out)
            self.assertIn("&gt;", out)
            self.assertNotIn("<tag>", out)
            self.assertIn("<span", out)
            decoded = plain_code(out).replace("Copy", "", 1)
            self.assertIn("<tag> & more", decoded)
            self.assertIn("<Box<string>>", decoded)
            self.assertEqual(decoded.strip(), expected.strip())

    def test_plain_raw_import_still_renders(self):
        with tempfile.TemporaryDirectory() as td:
            upstream, mdx, renderer = self.make_renderer(
                Path(td),
                {"examples/plain.ts": "export const answer = 42;\n"},
            )
            source = """import example from '../examples/plain.ts?raw';

<Code lang="typescript" code={example} />
"""
            _, out, _ = renderer.render(source)
            self.assertIn("export const answer = 42;", plain_code(out))
            self.assertIn("<span", out)

    def test_path_outside_upstream_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "outside.ts").write_text("SECRET = 1\n", encoding="utf-8")
            upstream = tmp / "upstream"
            (upstream / "docs").mkdir(parents=True)
            mdx = upstream / "docs" / "guide.mdx"
            renderer = mdrender.MDXRenderer(mdx, upstream)
            source = "import outside from '../../../outside.ts?raw';\n\n<Code code={outside} />\n"
            with self.assertRaises(FileNotFoundError):
                renderer.render(source)

    def test_unsupported_expression_is_rejected_not_evaluated_or_rendered(self):
        with tempfile.TemporaryDirectory() as td:
            upstream, mdx, renderer = self.make_renderer(Path(td), {})
            for expr in ["require('fs').readFileSync('/etc/passwd','utf8')", "globalThis.process.exit(1)", "unknownIdentifier"]:
                source = "import value from '../examples/value.ts?raw';\n\n<Code code={%s} />\n" % expr
                with self.assertRaises(ValueError):
                    renderer.render(source)

    def test_actual_twilio_and_tracing_pages_render_expected_examples(self):
        docs = ROOT / "upstream" / "docs" / "src" / "content" / "docs"
        cases = [
            ("extensions/twilio.mdx", "twilioBasicExample", ["TwilioRealtimeTransportLayer", "connectAuthenticatedSession"]),
            ("ja/extensions/twilio.mdx", "twilioBasicExample", ["TwilioRealtimeTransportLayer", "connectAuthenticatedSession"]),
            ("ko/extensions/twilio.mdx", "twilioBasicExample", ["TwilioRealtimeTransportLayer", "connectAuthenticatedSession"]),
            ("zh/extensions/twilio.mdx", "twilioBasicExample", ["TwilioRealtimeTransportLayer", "connectAuthenticatedSession"]),
            ("guides/tracing.mdx", "cloudflareWorkers", ["getGlobalTraceProvider", "async fetch"]),
            ("ja/guides/tracing.mdx", "cloudflareWorkers", ["getGlobalTraceProvider", "async fetch"]),
            ("ko/guides/tracing.mdx", "cloudflareWorkers", ["getGlobalTraceProvider", "async fetch"]),
            ("zh/guides/tracing.mdx", "cloudflareWorkers", ["getGlobalTraceProvider", "async fetch"]),
        ]
        for rel, ident, snippets in cases:
            with self.subTest(file=rel):
                p = docs / rel
                renderer = mdrender.MDXRenderer(p, ROOT / "upstream")
                meta, out, _ = renderer.render(p.read_text(encoding="utf-8"))
                self.assertNotIn(f"{ident}.replace(", out)
                self.assertNotIn("@ts-expect-error", out)
                text = plain_code(out)
                for snippet in snippets:
                    self.assertIn(snippet, text)
                self.assertIn('<figure class="code-block">', out)
                self.assertIn("<span", out)


class MdxCorpusAuditTests(unittest.TestCase):
    def test_all_corpus_code_expressions_resolve_and_no_unresolved_jsx_leaks(self):
        docs = ROOT / "upstream" / "docs" / "src" / "content" / "docs"
        files = sorted(docs.rglob("*.mdx"))
        self.assertGreater(len(files), 100)
        code_attr_re = re.compile(r"<Code\b[^>]*\bcode=\{([^}]*)\}", re.S)
        for path in files:
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=path.relative_to(docs).as_posix()):
                # Fences must balance so no literal MDX/JSX leaks through.
                fence = None
                for line in text.splitlines():
                    m = re.match(r" {0,3}(`{3,}|~{3,})(.*)$", line)
                    if not m:
                        continue
                    marker = m.group(1)
                    if fence is None:
                        fence = marker[0]
                    elif marker[0] == fence:
                        fence = None
                self.assertIsNone(fence, "unclosed code fence")
                renderer = mdrender.MDXRenderer(path, ROOT / "upstream")
                meta, out, _ = renderer.render(text)
                self.assertNotIn("NIFTFENCE", out)
                self.assertNotIn("NIFTBLOCK", out)
                self.assertNotIn("code={", out)
                self.assertNotIn('<Code ', out)
                self.assertNotIn("{harnessWithCompute.src}", out)
                for expr in code_attr_re.findall(text):
                    expr = expr.strip()
                    if mdrender._BARE_CODE_EXPR_RE.fullmatch(expr):
                        continue
                    self.assertIsNotNone(mdrender._RAW_REPLACE_RE.match(expr), f"unsupported code expr: {expr[:80]}")
                    transformed = renderer.render_code_expression(expr)
                    self.assertNotIn("@ts-expect-error", transformed)
                    self.assertNotIn(".replace(", transformed)


if __name__ == "__main__":
    unittest.main()
