#!/usr/bin/env python3
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from bs4 import BeautifulSoup, Tag

from verify_ts_symbols import (canonicalize_reflection, clean_heading, page_model_html,
                               verify_symbol)


def load_symbols(reflection_root: Path):
    out = {}
    for p in sorted(reflection_root.rglob("reflection.json")):
        prefix = p.parent.relative_to(reflection_root).as_posix()
        syms, _ = canonicalize_reflection(json.loads(p.read_text()), prefix)
        for s in syms:
            out[s["page"]] = s
    return out


def soup(html: str):
    return BeautifulSoup(html, "lxml")


def member_nodes(s, heading, occurrence=0):
    hs = [h for h in s.find_all("h3") if clean_heading(h.get_text(" ")) == heading]
    if len(hs) <= occurrence:
        raise RuntimeError(f"heading not found: {heading} #{occurrence}")
    h = hs[occurrence]
    nodes = [h]
    for sib in h.next_siblings:
        if getattr(sib, "name", None) in ("h2", "h3"):
            break
        nodes.append(sib)
    return nodes


def first_pre(nodes, contains=None):
    for n in nodes:
        if not isinstance(n, Tag):
            continue
        pres = [n] if n.name == "pre" else n.find_all("pre")
        for pre in pres:
            text = pre.get_text("")
            if contains is None or contains in text:
                return pre
    raise RuntimeError("pre not found")


def set_pre(pre, code):
    pre.clear()
    pre.append(code)


def find_h4(nodes, starts):
    for n in nodes:
        if not isinstance(n, Tag):
            continue
        hs = [n] if n.name == "h4" else n.find_all("h4")
        for h in hs:
            if clean_heading(h.get_text(" ")).startswith(starts):
                return h
    return None


def first_any_pre(s, contains):
    for pre in s.find_all("pre"):
        if contains in pre.get_text(""):
            return pre
    raise RuntimeError("pre not found")


def mutate_variable_kind(html, symbol, name):
    s = soup(html)
    pre = first_any_pre(s, "const DEFAULT_OPENAI_REALTIME_MODEL")
    set_pre(pre, pre.get_text("").replace("const ", "let ", 1))
    return str(s)


def mutate_function_return(html, symbol, name):
    s = soup(html)
    pre = first_any_pre(s, "function applyDiff")
    set_pre(pre, pre.get_text("").replace("): string;", "): number;", 1))
    return str(s)


def mutate_missing_type_param_section(html, symbol, name):
    s = soup(html)
    h2 = [x for x in s.find_all("h2") if clean_heading(x.get_text(" ")) == "Type Parameters"][0]
    to_remove = [h2]
    for sib in h2.next_siblings:
        if getattr(sib, "name", None) in ("h2", "h3"):
            break
        to_remove.append(sib)
    for node in to_remove:
        if isinstance(node, Tag):
            node.decompose()
    return str(s)


def mutate_extra_member_memberless(html, symbol, name):
    s = soup(html)
    article = s.find("article")
    frag = soup("<div><h3>ghost()</h3><pre><code>ghost(): void;</code></pre></div>")
    for child in list(frag.div.children):
        if isinstance(child, Tag):
            article.append(child.extract())
    return str(s)


def mutate_missing_page(html, symbol, name):
    return html


def mutate_missing_member(html, symbol, name):
    s = soup(html)
    h = [x for x in s.find_all("h3") if clean_heading(x.get_text(" ")) == "asTool()"][0]
    h.decompose()
    return str(s)


def mutate_signature_param(html, symbol, name):
    s = soup(html)
    nodes = member_nodes(s, "Constructor")
    pre = first_pre(nodes, "new Agent<TContext, TOutput>(config)")
    code = pre.get_text("").replace("(config)", "(cfg)")
    set_pre(pre, code)
    return str(s)


def mutate_signature_return(html, symbol, name):
    s = soup(html)
    nodes = member_nodes(s, "Constructor")
    pre = first_pre(nodes, "new Agent<TContext, TOutput>(config)")
    code = pre.get_text("").replace(": Agent<TContext, TOutput>;", ": Agent<TContext, TOutput> | null;")
    set_pre(pre, code)
    return str(s)


def mutate_property_type(html, symbol, name):
    s = soup(html)
    nodes = member_nodes(s, "mcpConfig")
    pre = first_pre(nodes, "mcpConfig: object;")
    set_pre(pre, "mcpConfig: string;")
    return str(s)


def mutate_parameter_type(html, symbol, name):
    s = soup(html)
    for tr in s.find_all("tr"):
        cells = tr.find_all(["td", "th"], recursive=False)
        if cells and clean_heading(cells[0].get_text(" ")) == "input":
            cells[1].clear()
            cells[1].append("number")
            return str(s)
    raise RuntimeError("input parameter row not found")


def mutate_optional_heading(html, symbol, name):
    s = soup(html)
    h = [x for x in s.find_all("h3") if clean_heading(x.get_text(" ")) == "prompt?"][0]
    h.clear()
    h.append("prompt")
    return str(s)


def mutate_readonly_modifier(html, symbol, name):
    s = soup(html)
    nodes = member_nodes(s, "captureRejectionSymbol")
    pre = first_pre(nodes, "captureRejectionSymbol")
    code = pre.get_text("").replace("readonly static", "static")
    set_pre(pre, code)
    return str(s)


def mutate_inheritance_heading(html, symbol, name):
    s = soup(html)
    nodes = member_nodes(s, "on()")
    h4 = find_h4(nodes, "Inherited from")
    if h4 is None:
        raise RuntimeError("Inherited from heading not found")
    h4.decompose()
    return str(s)


def mutate_deprecation(html, symbol, name):
    s = soup(html)
    hs = [h for h in s.find_all("h3") if clean_heading(h.get_text(" ")) == "listenerCount()"]
    chosen = None
    for h in hs:
        nodes = member_nodes(s, "listenerCount()", occurrence=hs.index(h))
        h4 = find_h4(nodes, "Deprecated")
        if h4 is not None:
            chosen = nodes
            break
    if chosen is None:
        raise RuntimeError("deprecated member not found")
    for n in chosen:
        if isinstance(n, Tag) and (n.name == "h4" and clean_heading(n.get_text(" ")).startswith("Deprecated") or n.name == "p" and "deprecated" in n.get_text(" ").lower()):
            n.decompose()
    return str(s)


def mutate_docs(html, symbol, name):
    s = soup(html)
    for p in s.find_all("p"):
        if p.get_text(" ").strip().startswith("The class representing an AI agent"):
            p.decompose()
            return str(s)
    raise RuntimeError("symbol docs paragraph not found")


def mutate_extra_member(html, symbol, name):
    s = soup(html)
    article = s.find("article")
    frag = soup("<div><h2>Methods</h2><h3>ghostMethod()</h3><pre><code>ghostMethod(): void;</code></pre></div>")
    for child in list(frag.div.children):
        if isinstance(child, Tag):
            article.append(child.extract())
    return str(s)


CONTROLS = [
    ("missing_page", "openai/agents/classes/agent/index.html", "page_missing",
     "pass no page model for the symbol", mutate_missing_page),
    ("missing_member", "openai/agents/classes/agent/index.html", "member_heading_missing",
     "remove the asTool() heading from the Agent class page", mutate_missing_member),
    ("broken_signature_parameter", "openai/agents/classes/agent/index.html", "signature_parameters_mismatch",
     "rename constructor parameter config to cfg in the signature code block", mutate_signature_param),
    ("broken_signature_return", "openai/agents/classes/agent/index.html", "signature_return_type_mismatch",
     "change constructor return type to Agent<TContext, TOutput> | null", mutate_signature_return),
    ("broken_property_type", "openai/agents/classes/agent/index.html", "property_type_mismatch",
     "change mcpConfig property type object to string", mutate_property_type),
    ("broken_parameter_type", "openai/agents-core/functions/applydiff/index.html", "parameter_type_mismatch",
     "change applyDiff input parameter table type string to number", mutate_parameter_type),
    ("altered_optional_metadata", "openai/agents/classes/agent/index.html", "member_heading_missing",
     "remove the optional ? from the prompt? member heading", mutate_optional_heading),
    ("altered_readonly_modifier", "openai/agents/classes/runtimeeventemitter/index.html", "property_modifiers_mismatch",
     "remove readonly modifier from captureRejectionSymbol", mutate_readonly_modifier),
    ("missing_inheritance_metadata", "openai/agents/classes/agent/index.html", "metadata_heading_missing",
     "remove Inherited from heading on inherited on() method", mutate_inheritance_heading),
    ("missing_deprecation_metadata", "openai/agents/classes/runtimeeventemitter/index.html", "deprecation_marker_missing",
     "remove Deprecated heading/callout from deprecated static listenerCount()", mutate_deprecation),
    ("documentation_omission", "openai/agents/classes/agent/index.html", "symbol_doc_missing",
     "remove Agent top-level documentation paragraph", mutate_docs),
    ("extra_member", "openai/agents/classes/agent/index.html", "unexpected_member_heading",
     "append an extra ghostMethod() member section", mutate_extra_member),
    ("extra_member_memberless", "openai/agents/type-aliases/retrypolicy/index.html", "unexpected_member_heading",
     "append a ghost() member heading to a memberless type alias", mutate_extra_member_memberless),
    ("altered_variable_kind", "openai/agents-realtime/variables/default_openai_realtime_model/index.html", "variable_kind_mismatch",
     "change const declaration to let while reflection declares const", mutate_variable_kind),
    ("broken_function_return", "openai/agents-core/functions/applydiff/index.html", "function_return_type_mismatch",
     "change applyDiff return type string to number", mutate_function_return),
    ("missing_type_parameter_section", "openai/agents/classes/agent/index.html", "type_parameter_section_missing",
     "remove the Type Parameters section and table from Agent", mutate_missing_type_param_section),
]

ALLOWED = {
    "missing_page": {"page_missing"},
    "missing_member": {"member_heading_missing", "missing_member_heading", "unexpected_member_heading"},
    "broken_signature_parameter": {"signature_parameters_mismatch"},
    "broken_signature_return": {"signature_return_type_mismatch"},
    "broken_property_type": {"property_type_mismatch"},
    "broken_parameter_type": {"parameter_type_mismatch"},
    "altered_optional_metadata": {"member_heading_missing", "missing_member_heading", "unexpected_member_heading"},
    "altered_readonly_modifier": {"property_modifiers_mismatch"},
    "missing_inheritance_metadata": {"metadata_heading_missing"},
    "missing_deprecation_metadata": {"deprecation_marker_missing", "deprecation_text_missing"},
    "documentation_omission": {"symbol_doc_missing"},
    "extra_member": {"unexpected_member_heading"},
    "extra_member_memberless": {"unexpected_member_heading"},
    "altered_variable_kind": {"variable_kind_mismatch"},
    "broken_function_return": {"function_return_type_mismatch"},
    "missing_type_parameter_section": {"type_parameter_section_missing"},
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reflection-root", required=True)
    ap.add_argument("--nift-root", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    symbols = load_symbols(Path(args.reflection_root))
    results = []
    failed = []
    for name, page, expected_check, mutation, fn in CONTROLS:
        sym = symbols[page]
        orig_html = (Path(args.nift_root) / page).read_text(encoding="utf-8")
        orig_model = page_model_html(orig_html, False)
        baseline = verify_symbol(sym, orig_model, orig_model, Path(args.nift_root) / page, Path(args.nift_root) / page)
        baseline_nift = [x for side in baseline if side["side"] == "nift" for x in side["issues"]]
        baseline_clean = len(baseline_nift) == 0
        mutated_html = fn(orig_html, sym, name)
        if name == "missing_page":
            mutated_model = None
        else:
            mutated_model = page_model_html(mutated_html, False)
        issues = verify_symbol(sym, mutated_model, orig_model, Path(args.nift_root) / page, Path(args.nift_root) / page)
        nift_issues = [x for side in issues if side["side"] == "nift" for x in side["issues"]]
        checks = sorted({x["check"] for x in nift_issues})
        allowed = ALLOWED.get(name, {expected_check})
        unexpected = sorted(set(checks) - allowed)
        detected = bool(baseline_clean and expected_check in checks and not unexpected)
        results.append({
            "control": name,
            "page": page,
            "stable_id": sym["stable_id"],
            "mutation": mutation,
            "baseline_clean": baseline_clean,
            "expected_check": expected_check,
            "allowed_checks": sorted(allowed),
            "detected": detected,
            "detected_checks": checks,
            "unexpected_checks": unexpected,
            "details": nift_issues[:6],
        })
        if not detected:
            failed.append(name)
    out = {
        "schema": "nift-ts-symbol-negative-controls-v1",
        "controls_total": len(results),
        "controls_detected": sum(1 for r in results if r["detected"]),
        "controls_failed": failed,
        "controls": results,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "controls"}, indent=2))
    for r in results:
        print(f"{'PASS' if r['detected'] else 'FAIL'} {r['control']}: {r['detected_checks']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
