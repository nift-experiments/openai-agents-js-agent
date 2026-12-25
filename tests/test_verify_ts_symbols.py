#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_ts_symbols as v  # noqa: E402


BASE_HTML = '''<html><body><article class="prose"><h1>Thing</h1><p>Thing docs.</p>
<h2>Properties</h2><h3>value?</h3><pre><code>value?: string;</code></pre><p>Value docs.</p>
<h2>Methods</h2><h3>run()</h3><pre><code>run(input): Promise&lt;string&gt;;</code></pre>
<h4>Parameters</h4><table><tr><th>Parameter</th><th>Type</th></tr><tr><td>input</td><td>string</td></tr></table>
</article></body></html>'''


def thing_symbol():
    return {
        "stable_id": "demo.Thing#Class",
        "page": "demo/classes/thing/index.html",
        "name": "Thing",
        "kind_id": 128,
        "kind": "Class",
        "flags": {},
        "type_parameters": [],
        "signatures": [],
        "comment": {"summary": "Thing docs.", "block_tags": [], "modifier_tags": []},
        "members": [
            {
                "name": "value", "stable_id": "demo.Thing#Class/Property:value",
                "kind_id": 1024, "kind": "Property", "flags": {"isOptional": True},
                "type": {"type": "intrinsic", "name": "string"},
                "comment": {"summary": "Value docs.", "block_tags": [], "modifier_tags": []},
            },
            {
                "name": "run", "stable_id": "demo.Thing#Class/Method:run",
                "kind_id": 2048, "kind": "Method", "flags": {},
                "signatures": [{
                    "name": "run", "flags": {}, "type_parameters": [],
                    "parameters": [{"name": "input", "flags": {}, "type": {"type": "intrinsic", "name": "string"}}],
                    "return_type": {"type": "reference", "name": "Promise", "typeArguments": [{"type": "intrinsic", "name": "string"}]},
                }],
            },
        ],
    }


def run_verify(html, sym=None):
    sym = sym or thing_symbol()
    model = v.page_model_html(html, False)
    issues = v.verify_symbol(sym, model, model, Path("x"), Path("y"))
    return [i["check"] for side in issues if side["side"] == "nift" for i in side["issues"]]


class VerifyTsSymbolTests(unittest.TestCase):
    def test_baseline_passes(self):
        self.assertEqual(run_verify(BASE_HTML), [])

    def test_detects_property_type_mismatch(self):
        html = BASE_HTML.replace("value?: string;", "value?: number;")
        self.assertIn("property_type_mismatch", run_verify(html))

    def test_detects_property_modifier_mismatch(self):
        sym = thing_symbol()
        sym["members"][0]["flags"]["isReadonly"] = True
        self.assertIn("property_modifiers_mismatch", run_verify(BASE_HTML, sym))

    def test_detects_optional_heading_mismatch(self):
        html = BASE_HTML.replace("<h3>value?</h3>", "<h3>value</h3>")
        checks = run_verify(html)
        self.assertIn("member_heading_missing", checks)
        self.assertIn("missing_member_heading", checks)

    def test_detects_missing_and_extra_members(self):
        html = BASE_HTML.replace("<h3>run()</h3>", "")
        self.assertIn("member_heading_missing", run_verify(html))
        extra = BASE_HTML.replace("</article>", "<h2>Methods</h2><h3>ghost()</h3><pre><code>ghost(): void;</code></pre></article>")
        self.assertIn("unexpected_member_heading", run_verify(extra))

    def test_detects_docs_omission(self):
        html = BASE_HTML.replace("<p>Thing docs.</p>", "")
        self.assertIn("symbol_doc_missing", run_verify(html))
        html = BASE_HTML.replace("<p>Value docs.</p>", "")
        self.assertIn("member_doc_missing", run_verify(html))

    def test_detects_parameter_type_mismatch(self):
        html = BASE_HTML.replace("<td>input</td><td>string</td>", "<td>input</td><td>number</td>")
        self.assertIn("parameter_type_mismatch", run_verify(html))

    def test_detects_signature_return_and_parameter_mismatch(self):
        html = BASE_HTML.replace("run(input): Promise&lt;string&gt;;", "run(cfg): Promise&lt;string | number&gt;;")
        checks = run_verify(html)
        self.assertIn("signature_parameters_mismatch", checks)
        self.assertIn("signature_return_type_mismatch", checks)

    def test_detects_missing_page(self):
        sym = thing_symbol()
        model = v.page_model_html(BASE_HTML, False)
        issues = v.verify_symbol(sym, None, model, Path("x"), Path("y"))
        checks = [i["check"] for side in issues if side["side"] == "nift" for i in side["issues"]]
        self.assertIn("page_missing", checks)

    def test_type_renderer_type_doc_collapse_and_expansion(self):
        obj = {"type": "reflection", "declaration": {"signatures": [], "children": [
            {"name": "x", "kind_id": 1024, "flags": {}, "type": {"type": "intrinsic", "name": "string"}}
        ]}}
        union = {"type": "union", "types": [{"type": "intrinsic", "name": "string"}, obj]}
        ref = {"type": "reference", "name": "Promise", "typeArguments": [obj]}
        arr = {"type": "array", "elementType": obj}
        self.assertEqual(v.render_type_code(obj), "object")
        self.assertIn("x: string", v.render_type_code(union))
        self.assertIn("x: string", v.render_type_code(ref))
        self.assertEqual(v.render_type_code(arr), "object[]")

    def test_reference_display_depends_on_target_page(self):
        ref = {"type": "reference", "name": "EventEmitter", "resolved_name": "RuntimeEventEmitter",
               "resolved_page": "pkg/classes/runtimeeventemitter/index.html"}
        old = v.RENDER_PAGE
        try:
            v.RENDER_PAGE = "pkg/classes/runtimeeventemitter/index.html"
            self.assertEqual(v.render_type_code(ref), "EventEmitter")
            v.RENDER_PAGE = "pkg/classes/realtimesession/index.html"
            self.assertEqual(v.render_type_code(ref), "RuntimeEventEmitter")
        finally:
            v.RENDER_PAGE = old

    def test_detects_extra_heading_on_memberless_symbol(self):
        html = BASE_HTML + "<h3>ghost()</h3><pre><code>ghost(): void;</code></pre>"
        sym = {
            "stable_id": "demo.Alias#TypeAlias", "page": "demo/type-aliases/alias/index.html",
            "name": "Alias", "kind_id": 2097152, "kind": "TypeAlias", "flags": {},
            "type_parameters": [], "signatures": [],
            "type": {"type": "intrinsic", "name": "string"},
            "comment": {"summary": "Alias docs.", "block_tags": [], "modifier_tags": []},
        }
        # Use a minimal memberless page rather than the class fixture body.
        alias_html = "<html><body><article class='prose'><h1>Alias</h1><p>Alias docs.</p><pre><code>type Alias = string;</code></pre><h3>ghost()</h3><pre><code>ghost(): void;</code></pre></article></body></html>"
        self.assertIn("unexpected_member_heading", run_verify(alias_html, sym))

    def test_variable_kind_is_checked_nonlinearly(self):
        base = "const MOD: number;"
        sym = {
            "stable_id": "demo.MOD#Variable", "page": "demo/variables/mod/index.html",
            "name": "MOD", "kind_id": 32, "kind": "Variable", "flags": {},
            "type_parameters": [], "signatures": [], "type": {"type": "intrinsic", "name": "number"},
            "comment": {"summary": "Mod docs.", "block_tags": [], "modifier_tags": []},
        }
        let_html = "<html><body><article class='prose'><h1>MOD</h1><p>Mod docs.</p><pre><code>let MOD: number;</code></pre></article></body></html>"
        self.assertEqual(run_verify(let_html, sym), [])
        const_html = let_html.replace("let MOD", "const MOD")
        self.assertIn("variable_kind_mismatch", run_verify(const_html, sym))

    def test_missing_type_parameter_section_detected(self):
        sym = {
            "stable_id": "demo.Box#Class", "page": "demo/classes/box/index.html",
            "name": "Box", "kind_id": 128, "kind": "Class", "flags": {},
            "type_parameters": [{"name": "T", "flags": {}, "constraint": {"type": "intrinsic", "name": "object"}}],
            "signatures": [], "members": [],
            "comment": {"summary": "Box docs.", "block_tags": [], "modifier_tags": []},
        }
        html = "<html><body><article class='prose'><h1>Box</h1><p>Box docs.</p></article></body></html>"
        self.assertIn("type_parameter_section_missing", run_verify(html, sym))

    def test_quoted_property_and_property_default_parse(self):
        p = v.parse_property_code('readonly "~standard": string = "x";', "~standard")
        self.assertEqual(p["mods"], {"readonly"})
        self.assertEqual(p["type"], "string")
        self.assertEqual(p["default"], '"x"')


if __name__ == "__main__":
    unittest.main()
