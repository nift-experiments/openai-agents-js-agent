#!/usr/bin/env python3
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

from verify_semantics import (content_root, extract_generic, norm_code, norm_text,
                              strip_ui)

KIND_NAMES = {
    1: "Project", 2: "Module", 4: "Namespace", 8: "Enumeration", 16: "EnumMember",
    32: "Variable", 64: "Function", 128: "Class", 256: "Interface", 512: "Constructor",
    1024: "Property", 2048: "Method", 4096: "CallSignature", 8192: "ConstructorSignature",
    16384: "ConstructorSignature", 32768: "Parameter", 65536: "TypeLiteral",
    131072: "TypeParameter", 262144: "Accessor", 524288: "GetSignature",
    1048576: "SetSignature", 2097152: "TypeAlias", 4194304: "Reference",
}
TOP_KIND_DIRS = {
    8: "enumerations", 32: "variables", 64: "functions", 128: "classes",
    256: "interfaces", 2097152: "type-aliases",
}
MEMBER_KINDS = {512, 1024, 2048, 262144}
RENDER_PAGE = None
KNOWN_UPSTREAM_TS = {
    "openai/agents-extensions/classes/cloudflarerealtimetransportlayer/index.html":
        "upstream TypeDoc attributes inherited status to sibling TwilioRealtimeTransportLayer; Nift matches source",
    "openai/agents-realtime/classes/openairealtimewebrtc/index.html":
        "upstream TypeDoc attributes inherited members to OpenAIRealtimeWebSocket; source defines them on OpenAIRealtimeBase",
    "openai/agents-realtime/readme/index.html":
        "upstream generated frontmatter title @openai/agents for the realtime package; Nift uses @openai/agents/realtime",
}
WS_RE = re.compile(r"\s+")
WORD_RE = re.compile(r"[A-Za-z_$][\w$]*|\d+")
TYPE_TOKEN_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_$][\w$]*|\d+(?:\.\d+)?|[^\s]'
)


def clean_heading(text: str) -> str:
    text = norm_text(text)
    text = re.sub(r"\s*[#¶]+$", "", text).strip()
    if text.startswith("~~") and text.endswith("~~"):
        text = text[2:-2].strip()
    return text


def word_tokens(text: str) -> Counter:
    return Counter(m.group(0).lower() for m in WORD_RE.finditer(text or ""))


def strip_markdown(text: str) -> str:
    if not text:
        return text
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"```[^\n]*\n?", "", text)
    text = re.sub(r"(?m)^\s*\d+[.)]\s+", "", text)
    text = re.sub(r"(?<!\w)_+([^_\n]+?)_+(?!\w)", r"\1", text)
    text = re.sub(r"\*\*([^*\n]+?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)", r"\1", text)
    return text


def strip_leading_union_bars(text: str) -> str:
    if not text:
        return text
    text = re.sub(r"=>\s*\|\s*", "=> ", text)
    text = re.sub(r"^\s*\|\s*", "", text)
    return re.sub(r"([:(\[{<,=])\s*\|\s*", r"\1 ", text)


def html_type_tokens(text: str) -> Counter:
    return type_tokens(strip_leading_union_bars(text or ""))


def type_tokens(text: str) -> Counter:
    out = []
    for m in TYPE_TOKEN_RE.finditer(text or ""):
        tok = m.group(0).strip()
        if not tok:
            continue
        if len(tok) >= 2 and tok[0] in "'\"" and tok[-1] == tok[0]:
            val = tok[1:-1].replace("\\'", "'").replace('\\"', '"')
            out.append("str:" + val)
        else:
            out.append(tok)
    return Counter(out)


def parts_text(parts) -> str:
    out = []
    for p in parts or []:
        if not isinstance(p, dict):
            continue
        kind = p.get("kind")
        if kind == "text":
            out.append(p.get("text", ""))
        elif kind == "code":
            out.append(p.get("text", ""))
        elif kind == "inline-tag":
            out.append(p.get("text", "") or p.get("name", "") or "")
        elif kind in ("relative-link", "symbol", "link"):
            out.append(p.get("text", "") or p.get("name", "") or "")
        else:
            if "text" in p:
                out.append(p.get("text", ""))
    return strip_markdown("".join(out))


def clean_comment(c):
    if not c:
        return None
    blocks = []
    for b in c.get("blockTags", []) or []:
        blocks.append({
            "tag": b.get("tag"),
            "name": b.get("name"),
            "text": parts_text(b.get("content", [])),
        })
    return {
        "summary": parts_text(c.get("summary", [])),
        "block_tags": blocks,
        "modifier_tags": list(c.get("modifierTags", []) or []),
    }


def comment_tokens(comment) -> Counter:
    if not comment:
        return Counter()
    c = Counter(word_tokens(comment.get("summary", "")))
    for b in comment.get("block_tags", []):
        c.update(word_tokens(b.get("text", "")))
    return c


def has_tag(comment, tag: str) -> bool:
    if not comment:
        return False
    if tag in (comment.get("modifier_tags") or []):
        return True
    return any(b.get("tag") == tag for b in comment.get("block_tags", []))


def clean_flags(flags) -> dict:
    return {k: True for k, v in sorted((flags or {}).items()) if v}


def clean_ref_link(obj, id_index):
    if not isinstance(obj, dict):
        return None
    name = obj.get("name")
    target = obj.get("target")
    if isinstance(target, int):
        t = id_index.get(target)
        if t and not name:
            name = t.get("name")
        if t and t.get("kind") == 131072:
            name = name or t.get("name")
    elif isinstance(target, dict) and not name:
        name = target.get("qualifiedName")
    if not name:
        return None
    out = {"name": name}
    if isinstance(target, int):
        t = id_index.get(target)
        if t:
            out["target_kind"] = KIND_NAMES.get(t.get("kind"), str(t.get("kind")))
    elif isinstance(target, dict):
        if target.get("packageName"):
            out["package"] = target.get("packageName")
        if target.get("qualifiedName"):
            out["qualified_name"] = target.get("qualifiedName")
    return out


def clean_type(t, id_index):
    if t is None:
        return None
    if isinstance(t, int):
        t2 = id_index.get(t)
        if t2:
            return {"type": "reference", "name": t2.get("name"), "target_kind": KIND_NAMES.get(t2.get("kind"), str(t2.get("kind")))}
        return {"type": "reference", "name": f"<unresolved:{t}>", "refers_to_type_parameter": False}
    if not isinstance(t, dict):
        return {"type": "unknown", "name": str(t)}
    k = t.get("type")
    if k == "reference":
        out = {"type": "reference"}
        name = t.get("name")
        target = t.get("target")
        pkg = t.get("package")
        qn = t.get("qualifiedName")
        if isinstance(target, int):
            tr = id_index.get(target)
            if not name and tr:
                name = tr.get("name")
            if tr and tr.get("kind") == 131072:
                out["refers_to_type_parameter"] = True
            if tr:
                out["target_kind"] = KIND_NAMES.get(tr.get("kind"), str(tr.get("kind")))
            out["_target_id"] = target
        elif isinstance(target, dict):
            pkg = pkg or target.get("packageName")
            qn = qn or target.get("qualifiedName")
        if not name and qn:
            name = qn.split(".")[-1]
        out["name"] = name
        if pkg:
            out["package"] = pkg
        if qn:
            out["qualified_name"] = qn
        if t.get("refersToTypeParameter"):
            out["refers_to_type_parameter"] = True
        if t.get("typeArguments"):
            out["typeArguments"] = [clean_type(x, id_index) for x in t.get("typeArguments", [])]
        return out
    if k == "intrinsic":
        return {"type": "intrinsic", "name": t.get("name")}
    if k == "unknown":
        return {"type": "unknown", "name": t.get("name")}
    if k == "literal":
        return {"type": "literal", "value": t.get("value")}
    if k in ("array", "rest", "optional"):
        return {"type": k, "elementType": clean_type(t.get("elementType") or t.get("type"), id_index)}
    if k == "union":
        return {"type": "union", "types": [clean_type(x, id_index) for x in t.get("types", [])]}
    if k == "intersection":
        return {"type": "intersection", "types": [clean_type(x, id_index) for x in t.get("types", [])]}
    if k == "tuple":
        return {"type": "tuple", "elements": [clean_type(x, id_index) for x in t.get("elements", [])]}
    if k == "namedTupleMember":
        return {"type": "namedTupleMember", "name": t.get("name"), "isOptional": bool(t.get("isOptional")),
                "element": clean_type(t.get("element"), id_index)}
    if k == "typeOperator":
        return {"type": "typeOperator", "operator": t.get("operator"),
                "target": clean_type(t.get("target"), id_index)}
    if k == "indexedAccess":
        return {"type": "indexedAccess", "objectType": clean_type(t.get("objectType"), id_index),
                "indexType": clean_type(t.get("indexType"), id_index)}
    if k == "conditional":
        return {"type": "conditional", "checkType": clean_type(t.get("checkType"), id_index),
                "extendsType": clean_type(t.get("extendsType"), id_index),
                "trueType": clean_type(t.get("trueType"), id_index),
                "falseType": clean_type(t.get("falseType"), id_index)}
    if k == "predicate":
        out = {"type": "predicate", "asserts": bool(t.get("asserts")), "name": t.get("name")}
        tt = t.get("targetType") if t.get("targetType") is not None else t.get("type")
        if tt is not None:
            out["targetType"] = clean_type(tt, id_index)
        return out
    if k == "query":
        qt = t.get("queryType")
        return {"type": "query", "queryType": clean_type(qt, id_index) if qt is not None else None}
    if k == "reflection":
        return {"type": "reflection", "declaration": clean_inline_decl(t.get("declaration"), id_index)}
    if k == "templateLiteral":
        return {"type": "templateLiteral", "head": t.get("head"), "tail": [clean_type(x, id_index) for x in t.get("tail", [])]}
    if k == "typeParameter":
        return {"type": "typeParameter", "name": t.get("name"), "constraint": clean_type(t.get("constraint"), id_index), "default": clean_type(t.get("default"), id_index)}
    if k in ("mapped", "inferred"):
        return {"type": k, "raw": t.get("name") or t.get("parameter") or t.get("constraint")}
    return {"type": str(k), "name": t.get("name")}


def clean_inline_decl(d, id_index):
    if not isinstance(d, dict):
        return None
    out = {
        "name": d.get("name"),
        "kind": KIND_NAMES.get(d.get("kind"), str(d.get("kind"))),
        "flags": clean_flags(d.get("flags")),
        "comment": clean_comment(d.get("comment")),
    }
    if d.get("typeParameters"):
        out["type_parameters"] = [clean_type_param(tp, id_index) for tp in d.get("typeParameters", [])]
    if d.get("type"):
        out["type"] = clean_type(d.get("type"), id_index)
    sigs = d.get("signatures") or []
    if sigs:
        out["signatures"] = [clean_signature(s, id_index) for s in sigs]
    if d.get("children"):
        out["children"] = [clean_member(c, id_index) for c in d.get("children", [])]
    if d.get("indexSignatures"):
        out["index_signatures"] = [clean_signature(s, id_index) for s in d.get("indexSignatures", [])]
    return out


def clean_type_param(tp, id_index):
    out = {"name": tp.get("name"), "flags": clean_flags(tp.get("flags"))}
    if tp.get("type"):
        out["constraint"] = clean_type(tp.get("type"), id_index)
    if tp.get("default"):
        out["default"] = clean_type(tp.get("default"), id_index)
    c = clean_comment(tp.get("comment"))
    if c:
        out["comment"] = c
    return out


def clean_param(p, id_index):
    out = {"name": p.get("name"), "flags": clean_flags(p.get("flags"))}
    if p.get("type") is not None:
        out["type"] = clean_type(p.get("type"), id_index)
    if p.get("defaultValue") is not None:
        out["default_value"] = p.get("defaultValue")
    c = clean_comment(p.get("comment"))
    if c:
        out["comment"] = c
    return out


def clean_signature(s, id_index):
    out = {
        "name": s.get("name"),
        "kind": KIND_NAMES.get(s.get("kind"), str(s.get("kind"))),
        "flags": clean_flags(s.get("flags")),
        "type_parameters": [clean_type_param(tp, id_index) for tp in s.get("typeParameters", []) or []],
        "parameters": [clean_param(p, id_index) for p in s.get("parameters", []) or []],
    }
    if s.get("type") is not None:
        out["return_type"] = clean_type(s.get("type"), id_index)
    c = clean_comment(s.get("comment"))
    if c:
        out["comment"] = c
    for key, outkey in (("inheritedFrom", "inherited_from"), ("implementationOf", "implementation_of"),
                        ("overwrites", "overrides"), ("overrides", "overrides")):
        if s.get(key):
            ref = clean_ref_link(s.get(key), id_index)
            if ref:
                out[outkey] = ref
    return out


def clean_member(c, id_index):
    kind = c.get("kind")
    out = {
        "name": c.get("name"),
        "kind": KIND_NAMES.get(kind, str(kind)),
        "kind_id": kind,
        "flags": clean_flags(c.get("flags")),
    }
    c1 = clean_comment(c.get("comment"))
    if c1:
        out["comment"] = c1
    if c.get("type") is not None:
        out["type"] = clean_type(c.get("type"), id_index)
    if c.get("defaultValue") is not None:
        out["default_value"] = c.get("defaultValue")
    if c.get("signatures"):
        out["signatures"] = [clean_signature(s, id_index) for s in c.get("signatures", [])]
    if c.get("getSignature"):
        out["get_signature"] = clean_signature(c.get("getSignature"), id_index)
    if c.get("setSignature"):
        out["set_signature"] = clean_signature(c.get("setSignature"), id_index)
    if c.get("typeParameters"):
        out["type_parameters"] = [clean_type_param(tp, id_index) for tp in c.get("typeParameters", [])]
    for key, outkey in (("inheritedFrom", "inherited_from"), ("implementationOf", "implementation_of"),
                        ("overwrites", "overrides"), ("overrides", "overrides")):
        if c.get(key):
            ref = clean_ref_link(c.get(key), id_index)
            if ref:
                out[outkey] = ref
    return out


def render_needs_parens(t) -> bool:
    if not isinstance(t, dict):
        return False
    k = t.get("type")
    if k in ("union", "intersection", "conditional", "typeOperator"):
        return True
    if k == "reflection":
        d = t.get("declaration") or {}
        return len(d.get("signatures") or []) == 1 and not d.get("children")
    return False


def render_needs_parens_intersection(t) -> bool:
    if not isinstance(t, dict):
        return False
    k = t.get("type")
    if k in ("union", "conditional"):
        return True
    if k == "reflection":
        d = t.get("declaration") or {}
        return len(d.get("signatures") or []) == 1 and not d.get("children")
    return False


def render_function_type_sig(sig, force=False, separator=" => ") -> str:
    tps = sig.get("type_parameters") or []
    prefix = "<" + ", ".join(tp.get("name") or "" for tp in tps) + ">" if tps else ""
    if sig.get("kind") == "ConstructorSignature":
        prefix = ("abstract " if sig.get("flags", {}).get("isAbstract") else "") + "new " + prefix
    params = []
    for p in sig.get("parameters") or []:
        fl = p.get("flags") or {}
        nm = ("..." if fl.get("isRest") else "") + (p.get("name") or "") + ("?" if fl.get("isOptional") else "")
        params.append(nm)
    ret = render_plugin_type(sig.get("return_type"), force)
    return prefix + "(" + ", ".join(params) + ")" + separator + ret


def render_decl_plugin(d, force=False) -> str:
    if not d:
        return ""
    parts = []
    for isig in d.get("index_signatures", []) or []:
        ps = isig.get("parameters") or []
        inner = ""
        if ps:
            p = ps[0]
            inner = "[" + (p.get("name") or "key") + ": " + render_plugin_type(p.get("type"), False) + "]: "
        else:
            inner = "[key: string]: "
        inner += render_plugin_type(isig.get("return_type"), False) + ";"
        parts.append(inner)
    for sig in d.get("signatures", []) or []:
        parts.append(render_function_type_sig(sig, force, ": ") + ";")
    for c in d.get("children", []) or []:
        name = c.get("name") or ""
        kind = c.get("kind_id")
        flags = c.get("flags") or {}
        if kind == 1024:
            nm = json.dumps(name) if not re.match(r"^[A-Za-z_$][\w$]*$", name) else name
            parts.append(nm + ("?" if flags.get("isOptional") else "") + ": " + render_plugin_type(c.get("type"), force) + ";")
        elif kind == 262144:
            gs = c.get("get_signature")
            if gs:
                parts.append("get " + name + "(): " + render_plugin_type(gs.get("return_type"), force) + ";")
            ss = c.get("set_signature")
            if ss:
                parts.append("set " + name + "(" + ", ".join((p.get("name") or "") for p in ss.get("parameters") or []) + "): " + render_plugin_type(ss.get("return_type"), force) + ";")
        elif kind == 2048:
            for sig in c.get("signatures", []) or []:
                parts.append(name + ("?" if flags.get("isOptional") else "") + render_function_type_sig(sig, force, ": ") + ";")
        elif kind == 512:
            for sig in c.get("signatures", []) or []:
                r = render_function_type_sig(sig, force, ": ")
                parts.append("new " + r + ";")
    return "{ " + " ".join(parts) + " }"


def render_plugin_type(t, force=False) -> str:
    if t is None:
        return ""
    if not isinstance(t, dict):
        return str(t)
    k = t.get("type")
    if k in ("intrinsic", "unknown"):
        return t.get("name") or ("unknown" if k == "unknown" else "unknown")
    if k == "reference":
        out = t.get("name") or ""
        rname = t.get("resolved_name")
        rpage = t.get("resolved_page")
        if rname and rpage and RENDER_PAGE and rpage != RENDER_PAGE:
            out = rname
        args = t.get("typeArguments") or []
        if args:
            rendered = []
            for a in args:
                if isinstance(a, dict) and a.get("type") == "reflection":
                    rendered.append(render_plugin_type(a, True))
                else:
                    rendered.append(render_plugin_type(a, False))
            out += "<" + ", ".join(rendered) + ">"
        return out
    if k == "literal":
        v = t.get("value")
        if isinstance(v, str):
            return json.dumps(v)
        if v is True:
            return "true"
        if v is False:
            return "false"
        if v is None:
            return "null"
        return str(v)
    if k == "array":
        et = t.get("elementType")
        elem = render_plugin_type(et, False)
        if render_needs_parens(et):
            elem = "(" + elem + ")"
        return elem + "[]"
    if k == "rest":
        return "..." + render_plugin_type(t.get("elementType"), False)
    if k == "optional":
        et = t.get("elementType")
        out = render_plugin_type(et, force)
        if render_needs_parens(et):
            out = "(" + out + ")"
        return out + "?"
    if k == "union":
        parts = []
        for x in t.get("types", []):
            part = render_plugin_type(x, True)
            if isinstance(x, dict) and x.get("type") == "reflection" and (x.get("declaration") or {}).get("signatures"):
                part = "(" + part + ")"
            parts.append(part)
        return " | ".join(parts)
    if k == "intersection":
        parts = []
        for x in t.get("types", []):
            part = render_plugin_type(x, False)
            if render_needs_parens_intersection(x):
                part = "(" + part + ")"
            parts.append(part)
        return " & ".join(parts)
    if k == "tuple":
        return "[" + ", ".join(render_plugin_type(x, True) for x in t.get("elements", [])) + "]"
    if k == "namedTupleMember":
        return (t.get("name") or "") + ("?" if t.get("isOptional") else "") + ": " + render_plugin_type(t.get("element"), False)
    if k == "typeOperator":
        return (t.get("operator") or "") + " " + render_plugin_type(t.get("target"), False)
    if k == "indexedAccess":
        return render_plugin_type(t.get("objectType"), False) + "[" + render_plugin_type(t.get("indexType"), False) + "]"
    if k == "conditional":
        return (render_plugin_type(t.get("checkType"), False) + " extends " + render_plugin_type(t.get("extendsType"), False) +
                " ? " + render_plugin_type(t.get("trueType"), False) + " : " + render_plugin_type(t.get("falseType"), False))
    if k == "predicate":
        return ("asserts " if t.get("asserts") else "") + (t.get("name") or "") + (
            " is " + render_plugin_type(t.get("targetType"), False) if t.get("targetType") else "")
    if k == "query":
        return "typeof " + render_plugin_type(t.get("queryType"), False)
    if k == "reflection":
        d = t.get("declaration") or {}
        sigs = d.get("signatures") or []
        children = d.get("children") or []
        idxs = d.get("index_signatures") or []
        if len(sigs) == 1 and not children and not idxs:
            return render_function_type_sig(sigs[0], False)
        if force or sigs:
            return render_decl_plugin(d, force)
        return "object"
    if k == "templateLiteral":
        return str(t.get("head") or "")
    if k == "mapped":
        return str(t.get("raw") or "")
    if k == "inferred":
        return "infer " + str(t.get("raw") or "")
    return t.get("name") or str(t.get("raw") or "")


def render_type(t) -> str:
    return render_plugin_type(t, True)


def render_type_code(t) -> str:
    return render_plugin_type(t, False)


def render_inline_decl(d) -> str:
    return render_decl_plugin(d, False)


def render_params_short(params) -> str:
    out = []
    for p in params or []:
        flags = p.get("flags") or {}
        s = p.get("name") or ""
        if flags.get("isRest"):
            s = "..." + s
        if param_is_optional(p):
            s += "?"
        out.append(s)
    return ", ".join(out)


def render_signature_short(sig) -> str:
    tps = sig.get("type_parameters") or []
    prefix = "<" + ", ".join(tp.get("name") or "" for tp in tps) + ">" if tps else ""
    return prefix + "(" + render_params_short(sig.get("parameters")) + ") => " + render_plugin_type(sig.get("return_type"), False)


def render_params_gen(sig) -> str:
    tps = sig.get("type_parameters") or []
    prefix = "<" + ", ".join(tp.get("name") or "" for tp in tps) + ">" if tps else ""
    return prefix + "(" + render_params_short(sig.get("parameters")) + ")"


def canonicalize_reflection(data, prefix):
    id_index = {}
    namespace_refs = []

    def index_ids(x):
        if isinstance(x, dict):
            if "id" in x and "kind" in x and "name" in x:
                id_index[x["id"]] = x
            for v in x.values():
                index_ids(v)
        elif isinstance(x, list):
            for v in x:
                index_ids(v)

    index_ids(data)
    symbols = []
    id_to_symbol = {}
    namespace_pages = []

    def walk(children, ns_stack, route_prefix, scope_occ):
        counts = {}
        for c in children or []:
            kind = c.get("kind")
            name = c.get("name", "")
            if kind == 4:
                walk(c.get("children", []), ns_stack + [name],
                     route_prefix + "openai/namespaces/" + name.lower() + "/", {})
                continue
            if kind == 4194304:
                ref = clean_ref_link(c, id_index)
                target = c.get("target")
                target_info = id_index.get(target) if isinstance(target, int) else None
                namespace_refs.append({
                    "package_prefix": prefix,
                    "namespace": ".".join(ns_stack),
                    "name": name,
                    "target_id": target,
                    "target_reflection_name": target_info.get("name") if target_info else None,
                    "target_kind": KIND_NAMES.get(target_info.get("kind"), str(target_info.get("kind"))) if target_info else None,
                    "reason": "TypeDoc namespace export reference; namespace README pages are not published by upstream or Nift",
                })
                continue
            if kind not in TOP_KIND_DIRS:
                continue
            key = (kind, name.lower())
            idx = counts.get(key, 0)
            counts[key] = idx + 1
            fname = name.lower() + (f"-{idx}" if idx else "")
            route = route_prefix + TOP_KIND_DIRS[kind] + "/" + fname + "/index.html"
            fq = ".".join([prefix.replace("/", ".")] + ns_stack + [name])
            stable_id = f"{fq}#{KIND_NAMES.get(kind, kind)}" + (f"[{idx}]" if idx else "")
            members = []
            mc = {}
            for ch in c.get("children", []) or []:
                if ch.get("kind") not in MEMBER_KINDS:
                    continue
                ck = (ch.get("kind"), ch.get("name", "").lower())
                ci = mc.get(ck, 0)
                mc[ck] = ci + 1
                mem = clean_member(ch, id_index)
                mem["stable_id"] = f"{stable_id}/{mem['kind']}:{mem['name']}" + (f"[{ci}]" if ci else "")
                members.append(mem)
            types = []
            if c.get("typeParameters"):
                types = [clean_type_param(tp, id_index) for tp in c.get("typeParameters", [])]
            sigs = [clean_signature(s, id_index) for s in c.get("signatures", []) or []] if c.get("signatures") else []
            base_type = c.get("type")
            sym = {
                "stable_id": stable_id,
                "page": route,
                "package_prefix": prefix,
                "namespace": ".".join(ns_stack),
                "kind": KIND_NAMES.get(kind, str(kind)),
                "kind_id": kind,
                "name": name,
                "occurrence": idx,
                "flags": clean_flags(c.get("flags")),
                "comment": clean_comment(c.get("comment")),
                "type_parameters": types,
                "signatures": sigs,
            }
            global RENDER_PAGE
            RENDER_PAGE = route
            if base_type is not None:
                sym["type"] = clean_type(base_type, id_index)
                sym["type_rendered"] = render_type(sym["type"])
            if c.get("extendedTypes"):
                sym["extended_types"] = [clean_type(x, id_index) for x in c.get("extendedTypes", [])]
            if c.get("implementedTypes"):
                sym["implemented_types"] = [clean_type(x, id_index) for x in c.get("implementedTypes", [])]
            if members:
                sym["members"] = members
            for key, outkey in (("inheritedFrom", "inherited_from"), ("implementationOf", "implementation_of"),
                                ("overwrites", "overrides"), ("overrides", "overrides")):
                if c.get(key):
                    ref = clean_ref_link(c.get(key), id_index)
                    if ref:
                        sym[outkey] = ref
            if kind == 2097152 and members and base_type is None:
                sym["type_rendered"] = "object"
            if c.get("id") is not None:
                id_to_symbol[c["id"]] = {"stable_id": stable_id, "page": route, "name": name,
                                         "kind": KIND_NAMES.get(kind, str(kind))}
            symbols.append(sym)
            if kind == 32 and c.get("defaultValue") is not None:
                sym["default_value"] = c.get("defaultValue")

    walk(data.get("children", []), [], prefix + "/", {})

    def resolve_refs(obj):
        if isinstance(obj, dict):
            if obj.get("type") == "reference" and "_target_id" in obj:
                tid = obj.pop("_target_id")
                info = id_to_symbol.get(tid)
                if info:
                    if info.get("name") and info.get("name") != obj.get("name"):
                        obj["resolved_name"] = info.get("name")
                    obj["resolved_page"] = info.get("page")
            for v in obj.values():
                resolve_refs(v)
        elif isinstance(obj, list):
            for v in obj:
                resolve_refs(v)
    resolve_refs(symbols)
    for nr in namespace_refs:
        target = nr.get("target_id")
        if isinstance(target, int) and target in id_to_symbol:
            cand = id_to_symbol[target]
            nr["target_stable_id"] = cand["stable_id"]
            nr["target_page"] = cand["page"]
    return symbols, namespace_refs


def page_model_html(html_text: str, upstream: bool):
    soup = BeautifulSoup(html_text, "lxml")
    title_el = soup.find("h1")
    title = clean_heading(title_el.get_text(" ")) if title_el else ""
    root = content_root(soup, "ts", upstream)
    if root is None:
        return None
    strip_ui(root, "ts", upstream, True)
    blocks = extract_generic(root)
    h2_sections = []
    member_sections = []
    current_h2 = None
    current_member = None
    for b in blocks:
        if b.get("type") == "heading":
            lvl = b.get("level")
            title_b = clean_heading(b.get("text", ""))
            if lvl == 2:
                current_h2 = {"title": title_b, "blocks": []}
                h2_sections.append(current_h2)
                current_member = None
            elif lvl == 3:
                current_member = {"heading": title_b, "blocks": []}
                member_sections.append(current_member)
                if current_h2 is not None:
                    current_h2["blocks"].append(b)
            else:
                if current_member is not None:
                    current_member["blocks"].append(b)
                if current_h2 is not None:
                    current_h2["blocks"].append(b)
        else:
            if current_member is not None:
                current_member["blocks"].append(b)
            if current_h2 is not None:
                current_h2["blocks"].append(b)
    return {"title": title, "blocks": blocks, "h2": h2_sections, "members": member_sections,
            "codes": [b.get("text", "") for b in blocks if b.get("type") == "code"]}


def page_model(path: Path, upstream: bool):
    return page_model_html(path.read_text(encoding="utf-8", errors="replace"), upstream)


def blocks_type_tokens(blocks) -> Counter:
    parts = []
    for b in blocks:
        t = b.get("type")
        if t == "code":
            parts.append(b.get("text", ""))
        elif t in ("paragraph", "summary", "text", "heading"):
            parts.append(b.get("text", ""))
        elif t == "table":
            for row in b.get("rows", []):
                parts.extend(row)
        elif t in ("ul", "ol"):
            parts.extend(b.get("items", []))
    return html_type_tokens(" ".join(parts))


def block_tokens(blocks, include_code=True) -> Counter:
    c = Counter()
    for b in blocks:
        t = b.get("type")
        if t == "code":
            if include_code:
                c.update(word_tokens(b.get("text", "")))
        elif t == "heading":
            c.update(word_tokens(b.get("text", "")))
        elif t == "table":
            for row in b.get("rows", []):
                for cell in row:
                    c.update(word_tokens(cell))
        elif t in ("ul", "ol"):
            for item in b.get("items", []):
                c.update(word_tokens(item))
        elif t in ("paragraph", "summary", "text"):
            c.update(word_tokens(b.get("text", "")))
        elif t == "image":
            c.update(word_tokens(b.get("alt", "")))
    return c


def section_tables(blocks):
    return [b for b in blocks if b.get("type") == "table"]


def parse_tables(blocks):
    out = []
    for b in blocks:
        rows = b.get("rows", [])
        if not rows:
            continue
        headers = [norm_text(x).strip().lower() for x in rows[0]]
        body = rows[1:] if any(h in ("parameter", "type parameter", "name", "type", "description", "default value", "default type") for h in headers) else rows
        out.append({"headers": headers, "rows": body})
    return out


def find_param_row(tables, pname):
    for tbl in tables:
        hs = tbl["headers"]
        if not hs or not (hs[0].startswith("parameter") or hs[0] == "name"):
            continue
        if "type parameter" in hs[0]:
            continue
        for row in tbl["rows"]:
            if not row:
                continue
            raw = norm_text(row[0]).strip()
            name = raw.lstrip(".").rstrip("?").strip()
            if name == pname:
                return tbl, row
    return None, None


def find_tp_row(tables, tpname):
    for tbl in tables:
        hs = tbl["headers"]
        if not hs or "type parameter" not in hs[0]:
            continue
        for row in tbl["rows"]:
            if not row:
                continue
            raw = norm_text(row[0]).strip()
            m = re.match(r"([A-Za-z_$][\w$]*)", raw)
            if m and m.group(1) == tpname:
                return tbl, row
    return None, None


def col_index(headers, *names):
    for i, h in enumerate(headers):
        for n in names:
            if h == n or h.startswith(n):
                return i
    return None


def diff_counters(expected: Counter, actual: Counter):
    missing = expected - actual
    extra = actual - expected
    if not missing and not extra:
        return None
    return {"missing": dict(missing.most_common(12)), "extra": dict(extra.most_common(12))}


def parse_top_split(s: str):
    out, cur, depth = [], [], 0
    quote = None
    esc = False
    for ch in s:
        if quote:
            cur.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
            cur.append(ch)
        elif ch in "([{<":
            depth += 1
            cur.append(ch)
        elif ch in ")]}>":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def norm_sig_text(code: str) -> str:
    s = norm_code(code).strip()
    if s.endswith(";"):
        s = s[:-1].strip()
    return WS_RE.sub(" ", s)


def parse_type_params_text(text: str):
    text = (text or "").strip()
    if not text:
        return []
    names = []
    for part in parse_top_split(text):
        m = re.match(r"(?:const\s+)?([A-Za-z_$][\w$]*)", part.strip())
        names.append(m.group(1) if m else part.strip())
    return names


def parse_params_text(text: str):
    text = (text or "").strip()
    if not text:
        return []
    out = []
    for part in parse_top_split(text):
        part = WS_RE.sub(" ", part.strip())
        rest = part.startswith("...")
        if rest:
            part = part[3:].strip()
        optional = part.endswith("?")
        if optional:
            part = part[:-1].strip()
        m = re.match(r"([A-Za-z_$][\w$]*)$", part)
        name = m.group(1) if m else part
        out.append({"name": name, "optional": optional, "rest": rest})
    return out


def parse_params_with_types_from_code_not_used():
    return []


def parse_property_code(code: str, name: str, cls_name: str | None = None):
    s = norm_code(code).strip()
    if s.endswith(";"):
        s = s[:-1].strip()
    s = s.replace("\n", " ")
    s = WS_RE.sub(" ", s)
    name_pat = r'(?:"' + re.escape(name) + r'"|'' + re.escape(name) + r''|' + re.escape(name) + r")"
    pat = re.compile(
        r"^(?P<mods>(?:(?:abstract|readonly|static|public|private|protected|declare|accessor)\s+)*)"
        + name_pat + r"(?P<opt>\?)?\s*:\s*(?P<rest>.+)$"
    )
    m = pat.match(s)
    if not m:
        return None
    mods = set(m.group("mods").split())
    rest = m.group("rest").strip()
    default = None
    if " = " in rest:
        rest, default = rest.split(" = ", 1)
    return {"mods": mods, "optional": bool(m.group("opt")), "type": rest.strip(), "default": default.strip() if default is not None else None}


def split_callable_prefix(code: str):
    s = norm_code(code).strip()
    if s.endswith(";"):
        s = s[:-1].strip()
    return WS_RE.sub(" ", s)


def parse_callable_code(code: str, kind: str, name: str, cls_name: str | None = None):
    s = split_callable_prefix(code)
    mods = set()
    tps_text = ""
    params_text = ""
    ret_text = ""
    opt = False
    if kind == "function":
        pat = re.compile(r"^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*(?:<(?P<tps>.*?)>)?\s*\((?P<params>.*)\)\s*:\s*(?P<ret>.+)$")
        m = pat.match(s)
        if not m or m.group(1) != name:
            return None
        tps_text, params_text, ret_text = m.group("tps") or "", m.group("params"), m.group("ret")
    elif kind == "constructor":
        pat = re.compile(r"^new\s+([A-Za-z_$][\w$]*)\s*(?:<(?P<tps>.*?)>)?\s*\((?P<params>.*)\)\s*:\s*(?P<ret>.+)$")
        m = pat.match(s)
        if not m or (cls_name and m.group(1) != cls_name):
            return None
        tps_text, params_text, ret_text = m.group("tps") or "", m.group("params"), m.group("ret")
    else:
        mod_pat = r"(?P<mods>(?:(?:abstract|static|readonly|public|private|protected|declare|override)\s+)*)"
        if kind == "accessor_get":
            pat = re.compile("^" + mod_pat + r"(?P<accessor>get)\s+(?P<midmods>(?:(?:abstract|static|readonly)\s+)*)" + re.escape(name) + r"\s*\(\)\s*:\s*(?P<ret>.+)$")
            m = pat.match(s)
            if not m:
                return None
            mods = set(m.group("mods").split()) | set((m.group("midmods") or "").split())
            ret_text = m.group("ret")
        elif kind == "accessor_set":
            pat = re.compile("^" + mod_pat + r"(?P<accessor>set)\s+(?P<midmods>(?:(?:abstract|static|readonly)\s+)*)" + re.escape(name) + r"\s*\((?P<params>.*)\)(?:\s*:\s*(?P<ret>.+))?$")
            m = pat.match(s)
            if not m:
                return None
            mods = set(m.group("mods").split()) | set((m.group("midmods") or "").split())
            params_text = m.group("params")
            ret_text = m.group("ret") or ""
        else:
            pat = re.compile("^" + mod_pat + re.escape(name) + r"(?P<opt>\?)?\s*(?:<(?P<tps>.*?)>)?\s*\((?P<params>.*)\)\s*:\s*(?P<ret>.+)$")
            m = pat.match(s)
            if not m:
                return None
            mods = set(m.group("mods").split())
            opt = bool(m.group("opt"))
            tps_text, params_text, ret_text = m.group("tps") or "", m.group("params"), m.group("ret")
    return {
        "mods": mods,
        "optional": opt,
        "type_parameters": parse_type_params_text(tps_text),
        "parameters": parse_params_text(params_text),
        "return_type": ret_text.strip(),
    }


def split_contexts(blocks, matcher):
    contexts = []
    cur = None
    pre = []
    for b in blocks:
        if b.get("type") == "code" and matcher(b.get("text", "")):
            cur = {"code": b.get("text", ""), "blocks": [b]}
            contexts.append(cur)
        else:
            if cur is None:
                pre.append(b)
            else:
                cur["blocks"].append(b)
    return contexts, pre


def param_is_optional(p) -> bool:
    return bool(p.get("flags", {}).get("isOptional")) or p.get("default_value") is not None


def expected_mods(flags, extra=()) -> set:
    mods = set()
    if flags.get("isStatic"):
        mods.add("static")
    if flags.get("isReadonly"):
        mods.add("readonly")
    if flags.get("isAbstract"):
        mods.add("abstract")
    mods.update(extra)
    return mods


def expected_param_list(sig):
    out = []
    for p in sig.get("parameters", []):
        fl = p.get("flags", {})
        out.append({"name": p.get("name"), "optional": param_is_optional(p),
                    "rest": bool(fl.get("isRest"))})
    return out


def check_relations(member, section_blocks, sec_tokens, heading_titles, check_code_text):
    issues = []
    combined = member
    # relations can be on member or signatures/accessors
    rels = []
    for src in [member] + member.get("signatures", []) + [member.get("get_signature"), member.get("set_signature")]:
        if not src:
            continue
        for key, label in (("inherited_from", "Inherited from"), ("implementation_of", "Implementation of"),
                           ("overrides", "Overrides")):
            if src.get(key):
                rels.append((label, src[key].get("name") or ""))
    for label, target in rels:
        if label.lower() not in {h.lower() for h in heading_titles}:
            issues.append({"check": "metadata_heading_missing", "detail": {"label": label, "target": target}})
        target_member = target.split(".")[-1]
        target_tokens = word_tokens(target_member)
        if target_tokens and (target_tokens - sec_tokens):
            issues.append({"check": "metadata_target_missing", "detail": {"label": label, "target": target,
                                                                          "missing_tokens": dict((target_tokens - sec_tokens).most_common(8))}})
    comments = [member.get("comment")] + [s.get("comment") for s in member.get("signatures", [])]
    for cs in (member.get("get_signature"), member.get("set_signature")):
        if cs:
            comments.append(cs.get("comment"))
    dep_comments = [c for c in comments if has_tag(c, "@deprecated")]
    if dep_comments:
        if "deprecated" not in sec_tokens:
            issues.append({"check": "deprecation_marker_missing"})
        for c in dep_comments:
            for b in c.get("block_tags", []):
                if b.get("tag") == "@deprecated":
                    miss = word_tokens(b.get("text", "")) - sec_tokens
                    if miss:
                        issues.append({"check": "deprecation_text_missing",
                                       "detail": {"missing_tokens": dict(miss.most_common(10))}})
    return issues


def check_type_param_rows(tables, tps, section_tokens=None, ctx_blocks=None):
    issues = []
    for tp in tps:
        name = tp.get("name") or ""
        tbl, row = find_tp_row(tables, name)
        if row is None:
            issues.append({"check": "type_parameter_row_missing", "detail": {"name": name}})
            continue
        row_text = " ".join(row)
        row_tokens = type_tokens(row_text)
        if tp.get("constraint"):
            exp = type_tokens(render_type_code(tp.get("constraint")))
            if exp - row_tokens:
                issues.append({"check": "type_parameter_constraint_mismatch",
                               "detail": {"name": name, "expected": render_type_code(tp.get("constraint")), "row": row_text[:250],
                                          "missing": dict((exp - row_tokens).most_common(8))}})
        if tp.get("default"):
            exp = type_tokens(render_type_code(tp.get("default")))
            if exp - row_tokens:
                issues.append({"check": "type_parameter_default_mismatch",
                               "detail": {"name": name, "expected": render_type_code(tp.get("default")), "row": row_text[:250],
                                          "missing": dict((exp - row_tokens).most_common(8))}})
        i = col_index(tbl["headers"], "description")
        if tp.get("comment"):
            ct = comment_tokens(tp.get("comment"))
            where = word_tokens(row[i]) if i is not None and i < len(row) else (section_tokens or Counter())
            if ct - where:
                issues.append({"check": "type_parameter_doc_missing",
                               "detail": {"name": name, "missing_tokens": dict((ct - where).most_common(10))}})
    return issues


def check_param_rows(tables, sig, section_tokens=None):
    issues = []
    params_all = sig.get("parameters", [])
    first_optional_idx = next((i for i, pp in enumerate(params_all) if pp.get("flags", {}).get("isOptional")), -1)
    for pi, p in enumerate(params_all):
        pname = p.get("name") or ""
        tbl, row = find_param_row(tables, pname)
        if row is None:
            issues.append({"check": "parameter_row_missing", "detail": {"name": pname}})
            continue
        hs = tbl["headers"]
        first = norm_text(row[0]).strip()
        fl = p.get("flags", {})
        actual_opt = first.endswith("?")
        actual_rest = first.startswith("...")
        expected_table_opt = (bool(fl.get("isOptional")) or p.get("default_value") is not None
                              or (first_optional_idx != -1 and pi > first_optional_idx))
        if expected_table_opt != actual_opt:
            issues.append({"check": "parameter_optionality_mismatch",
                           "detail": {"name": pname, "expected": expected_table_opt, "actual": actual_opt, "cell": first}})
        if bool(fl.get("isRest")) != actual_rest:
            issues.append({"check": "parameter_rest_mismatch",
                           "detail": {"name": pname, "expected": bool(fl.get("isRest")), "actual": actual_rest, "cell": first}})
        ti = col_index(hs, "type")
        if ti is None:
            issues.append({"check": "parameter_type_column_missing", "detail": {"name": pname}})
        else:
            cell = row[ti] if ti < len(row) else ""
            exp = type_tokens(render_type(p.get("type")))
            act = html_type_tokens(cell)
            diff = diff_counters(exp, act)
            if diff:
                issues.append({"check": "parameter_type_mismatch",
                               "detail": {"name": pname, "expected": render_type(p.get("type")), "actual": cell[:400], "diff": diff}})
        di = col_index(hs, "default")
        if p.get("default_value") not in (None, "...", "{}") and di is None:
            issues.append({"check": "parameter_default_column_missing", "detail": {"name": pname, "expected": p.get("default_value")}})
        if p.get("default_value") not in (None, "...") and di is not None and di < len(row):
            exp = type_tokens(p.get("default_value", ""))
            act = type_tokens(row[di])
            diff = diff_counters(exp, act)
            if diff:
                issues.append({"check": "parameter_default_mismatch",
                               "detail": {"name": pname, "expected": p.get("default_value"), "actual": row[di], "diff": diff}})
        desci = col_index(hs, "description")
        if p.get("comment"):
            ct = comment_tokens(p.get("comment"))
            where = word_tokens(row[desci]) if desci is not None and desci < len(row) else (section_tokens or Counter())
            if ct - where:
                issues.append({"check": "parameter_doc_missing",
                               "detail": {"name": pname, "missing_tokens": dict((ct - where).most_common(10))}})
    return issues


def check_docs(comment, tokens, label="doc"):
    if not comment:
        return []
    exp = comment_tokens(comment)
    missing = exp - tokens
    if missing:
        return [{"check": label + "_missing", "detail": {"missing_tokens": dict(missing.most_common(12))}}]
    return []


def check_inline_type_docs(t, section_tokens, issues):
    if not isinstance(t, dict) or t.get("type") != "reflection":
        return
    d = t.get("declaration") or {}
    for c in d.get("children", []) or []:
        if c.get("comment"):
            for iss in check_docs(c.get("comment"), section_tokens, "inline_member_doc"):
                iss["detail"] = dict(iss.get("detail", {}), member=c.get("name"))
                issues.append(iss)
        if isinstance(c.get("type"), dict) and c.get("type", {}).get("type") == "reflection":
            check_inline_type_docs(c.get("type"), section_tokens, issues)
        if c.get("signatures"):
            for s in c.get("signatures", []) or []:
                if s.get("comment"):
                    for iss in check_docs(s.get("comment"), section_tokens, "inline_signature_doc"):
                        issues.append(iss)


def verify_callable(sig_list, kind, member_name, member_flags, section, cls_name=None, include_relations_member=None, check_tp_rows=True):
    issues = []
    sec_codes = [b.get("text", "") for b in section["blocks"] if b.get("type") == "code"]

    def matcher(code):
        return parse_callable_code(code, kind, member_name, cls_name) is not None

    contexts, pre = split_contexts(section["blocks"], matcher)
    if not contexts:
        return [{"check": "signature_code_missing", "detail": {"member": member_name, "kind": kind}}]
    if len(contexts) != len(sig_list):
        issues.append({"check": "signature_count_mismatch",
                       "detail": {"member": member_name, "expected": len(sig_list), "actual": len(contexts)}})
    for i, sig in enumerate(sig_list):
        if i >= len(contexts):
            issues.append({"check": "signature_missing", "detail": {"member": member_name, "index": i}})
            continue
        ctx = contexts[i]
        parsed = parse_callable_code(ctx["code"], kind, member_name, cls_name)
        if parsed is None:
            issues.append({"check": "signature_parse_failed", "detail": {"member": member_name, "index": i, "code": ctx["code"][:300]}})
            continue
        exp_tp_names = [tp.get("name") for tp in sig.get("type_parameters", [])]
        if exp_tp_names != parsed["type_parameters"]:
            issues.append({"check": "signature_type_parameters_mismatch",
                           "detail": {"member": member_name, "index": i, "expected": exp_tp_names, "actual": parsed["type_parameters"]}})
        exp_params = expected_param_list(sig)
        act_params = [{"name": p["name"], "optional": p["optional"], "rest": p["rest"]} for p in parsed["parameters"]]
        if exp_params != act_params:
            issues.append({"check": "signature_parameters_mismatch",
                           "detail": {"member": member_name, "index": i, "expected": exp_params, "actual": act_params,
                                      "code": ctx["code"][:300]}})
        exp_ret = type_tokens(render_type_code(sig.get("return_type")))
        act_ret = html_type_tokens(parsed["return_type"])
        diff = diff_counters(exp_ret, act_ret)
        if diff:
            issues.append({"check": "signature_return_type_mismatch",
                           "detail": {"member": member_name, "index": i, "expected": render_type_code(sig.get("return_type")),
                                      "actual": parsed["return_type"], "diff": diff}})
        if kind in ("method",):
            exp_mods = expected_mods(member_flags) | expected_mods(sig.get("flags", {}))
            exp_mods.discard("static") if False else None
            if parsed["mods"] != exp_mods:
                issues.append({"check": "signature_modifiers_mismatch",
                               "detail": {"member": member_name, "index": i, "expected": sorted(exp_mods),
                                          "actual": sorted(parsed["mods"])}})
            if bool(member_flags.get("isOptional")) != parsed["optional"]:
                issues.append({"check": "method_optionality_mismatch",
                               "detail": {"member": member_name, "index": i, "expected": bool(member_flags.get("isOptional")),
                                          "actual": parsed["optional"]}})
        ctx_tables = parse_tables(ctx["blocks"])
        ctx_tokens = block_tokens(ctx["blocks"], include_code=True)
        section_tokens = block_tokens(section["blocks"], include_code=True)
        if check_tp_rows:
            issues += check_type_param_rows(ctx_tables, sig.get("type_parameters", []), section_tokens=section_tokens, ctx_blocks=ctx["blocks"])
        issues += check_param_rows(ctx_tables, sig, section_tokens=section_tokens)
        if sig.get("comment"):
            for iss in check_docs(sig.get("comment"), ctx_tokens, "signature_doc"):
                iss["detail"] = dict(iss.get("detail", {}), member=member_name, index=i)
                issues.append(iss)
        for p in sig.get("parameters", []):
            if p.get("comment"):
                for iss in check_docs(p.get("comment"), section_tokens, "signature_param_doc"):
                    iss["detail"] = dict(iss.get("detail", {}), member=member_name, index=i, param=p.get("name"))
                    issues.append(iss)
            if isinstance(p.get("type"), dict) and p.get("type", {}).get("type") == "reflection":
                check_inline_type_docs(p.get("type"), section_tokens, issues)
    return issues


def verify_member(member, sections_by_heading, class_name, page):
    label = member_heading_label(member)
    secs = sections_by_heading.get(label, [])
    sigs_all = member.get("signatures", [])
    if member.get("kind_id") == 512 and len(sigs_all) > 1 and len(secs) == len(sigs_all):
        merged = []
        for i, (sig, sec) in enumerate(zip(sigs_all, secs)):
            one = dict(member)
            one["signatures"] = [sig]
            one["comment"] = sig.get("comment") or member.get("comment")
            one["_heading_idx"] = 0
            mi = verify_member(one, {label: [sec]}, class_name, page)
            for x in mi:
                x["signature_index"] = i
                merged.append(x)
        return merged
    issues = []
    idx = member.get("_heading_idx", 0)
    if idx >= len(secs):
        return [{"check": "member_heading_missing", "detail": {"member": member.get("name"), "expected_heading": label}}]
    section = secs[idx]
    sec_tokens = block_tokens(section["blocks"], include_code=True)
    headings = [clean_heading(b.get("text", "")) for b in section["blocks"] if b.get("type") == "heading"]
    fl = member.get("flags", {})
    kind_id = member.get("kind_id")
    if member.get("comment"):
        for iss in check_docs(member.get("comment"), sec_tokens, "member_doc"):
            iss["detail"] = dict(iss.get("detail", {}), member=member.get("name"))
            issues.append(iss)
    issues += check_relations(member, section["blocks"], sec_tokens, headings, True)
    if kind_id == 1024:
        codes = [b.get("text", "") for b in section["blocks"] if b.get("type") == "code"]
        parsed_any = None
        for code in codes:
            p = parse_property_code(code, member.get("name", ""))
            if p is not None:
                parsed_any = p
                break
        if parsed_any is None:
            issues.append({"check": "property_code_missing", "detail": {"member": member.get("name")}})
        else:
            exp_mods = expected_mods(fl)
            if parsed_any["mods"] != exp_mods:
                issues.append({"check": "property_modifiers_mismatch",
                               "detail": {"member": member.get("name"), "expected": sorted(exp_mods), "actual": sorted(parsed_any["mods"])}})
            if bool(fl.get("isOptional")) != parsed_any["optional"]:
                issues.append({"check": "property_optionality_mismatch",
                               "detail": {"member": member.get("name"), "expected": bool(fl.get("isOptional")), "actual": parsed_any["optional"]}})
            exp = type_tokens(render_type_code(member.get("type")))
            act = html_type_tokens(parsed_any["type"])
            diff = diff_counters(exp, act)
            if diff:
                issues.append({"check": "property_type_mismatch",
                               "detail": {"member": member.get("name"), "expected": render_type_code(member.get("type")),
                                          "actual": parsed_any["type"], "diff": diff}})
            dv = member.get("default_value")
            if dv not in (None, "...") and parsed_any["default"] is not None:
                diffd = diff_counters(type_tokens(dv), type_tokens(parsed_any["default"]))
                if diffd:
                    issues.append({"check": "property_default_mismatch",
                                   "detail": {"member": member.get("name"), "expected": dv,
                                              "actual": parsed_any["default"], "diff": diffd}})
        sec_tables = parse_tables(section["blocks"])
        # property marker docs preserved
    elif kind_id == 262144:
        gs = member.get("get_signature")
        ss = member.get("set_signature")
        sig_list = []
        if gs:
            sig_list.append((gs, "accessor_get"))
        if ss:
            sig_list.append((ss, "accessor_set"))
        for sig, skind in sig_list:
            if skind == "accessor_get":
                matcher = lambda code, sk=skind: parse_callable_code(code, sk, member.get("name", "")) is not None
            else:
                matcher = lambda code, sk=skind: parse_callable_code(code, sk, member.get("name", "")) is not None
            contexts, pre = split_contexts(section["blocks"], matcher)
            if not contexts:
                issues.append({"check": "accessor_code_missing", "detail": {"member": member.get("name"), "kind": skind}})
                continue
            parsed = parse_callable_code(contexts[0]["code"], skind, member.get("name", ""))
            exp_mods = expected_mods(fl) | expected_mods(sig.get("flags", {}))
            if parsed["mods"] != exp_mods:
                issues.append({"check": "accessor_modifiers_mismatch",
                               "detail": {"member": member.get("name"), "expected": sorted(exp_mods), "actual": sorted(parsed["mods"])}})
            if skind == "accessor_get":
                exp_ret = type_tokens(render_type_code(sig.get("return_type")))
                act_ret = html_type_tokens(parsed["return_type"])
                diff = diff_counters(exp_ret, act_ret)
                if diff:
                    issues.append({"check": "accessor_return_type_mismatch",
                                   "detail": {"member": member.get("name"), "expected": render_type_code(sig.get("return_type")),
                                              "actual": parsed["return_type"], "diff": diff}})
                if sig.get("comment"):
                    ctx_tokens = block_tokens(contexts[0]["blocks"], include_code=True)
                    for iss in check_docs(sig.get("comment"), ctx_tokens, "accessor_doc"):
                        iss["detail"] = dict(iss.get("detail", {}), member=member.get("name"))
                        issues.append(iss)
            else:
                ctx_tables = parse_tables(contexts[0]["blocks"])
                issues += check_param_rows(ctx_tables, sig, section_tokens=sec_tokens)
                for p in sig.get("parameters", []):
                    if p.get("comment"):
                        for iss in check_docs(p.get("comment"), sec_tokens, "accessor_param_doc"):
                            issues.append(iss)
                    if isinstance(p.get("type"), dict) and p.get("type", {}).get("type") == "reflection":
                        check_inline_type_docs(p.get("type"), sec_tokens, issues)
    elif kind_id in (2048, 512):
        ckind = "constructor" if kind_id == 512 else "method"
        sigs = member.get("signatures", [])
        issues += verify_callable(sigs, ckind, class_name if ckind == "constructor" else member.get("name", ""),
                                  fl, section, cls_name=class_name, check_tp_rows=(ckind != "constructor"))
    else:
        issues.append({"check": "unsupported_member_kind", "detail": {"member": member.get("name"), "kind": member.get("kind")}})
    return issues


def member_heading_label(m):
    kind = m.get("kind_id")
    name = m.get("name") or ""
    if kind == 512:
        return "Constructor"
    if kind == 2048:
        return name + "()" + ("?" if m.get("flags", {}).get("isOptional") else "")
    if kind in (1024, 262144):
        return name + ("?" if m.get("flags", {}).get("isOptional") else "")
    return name


STRUCTURAL_H3 = {"Type Parameters", "Parameters", "Returns", "Type Declaration", "Call Signature",
                 "Overrides", "Inherited from", "Get Signature", "Set Signature", "Deprecated", "Since",
                 "Type Literal", "Function"}


def collect_type_member_headings(t, out):
    if not isinstance(t, dict):
        return
    k = t.get("type")
    if k == "declaration" and False:
        return
    if k == "reflection":
        d = t.get("declaration") or {}
        for c in d.get("children", []) or []:
            if c.get("kind_id") in (1024, 2048, 262144):
                out.append(member_heading_label(c))
            if c.get("type"):
                collect_type_member_headings(c.get("type"), out)
            for sig in c.get("signatures", []) or []:
                for p in sig.get("parameters", []) or []:
                    collect_type_member_headings(p.get("type"), out)
                collect_type_member_headings(sig.get("return_type"), out)
        for sig in d.get("signatures", []) or []:
            for p in sig.get("parameters", []) or []:
                collect_type_member_headings(p.get("type"), out)
            collect_type_member_headings(sig.get("return_type"), out)
        for isig in d.get("index_signatures", []) or []:
            collect_type_member_headings(isig.get("return_type"), out)
    elif k in ("union", "intersection"):
        for x in t.get("types", []) or []:
            collect_type_member_headings(x, out)
    elif k in ("array", "rest", "optional"):
        collect_type_member_headings(t.get("elementType"), out)
    elif k == "reference":
        for x in t.get("typeArguments", []) or []:
            collect_type_member_headings(x, out)
    elif k == "tuple":
        for x in t.get("elements", []) or []:
            collect_type_member_headings(x, out)
    elif k == "namedTupleMember":
        collect_type_member_headings(t.get("element"), out)
    elif k in ("conditional", "predicate", "typeOperator"):
        for key in ("checkType", "extendsType", "trueType", "falseType", "targetType", "target", "type"):
            if key in t:
                collect_type_member_headings(t.get(key), out)
    elif k in ("indexedAccess",):
        collect_type_member_headings(t.get("objectType"), out)
        collect_type_member_headings(t.get("indexType"), out)
    elif k == "query":
        collect_type_member_headings(t.get("queryType"), out)


def verify_symbol(sym, nift, up, nift_path, up_path):
    global RENDER_PAGE
    RENDER_PAGE = sym["page"]
    issues = []
    for side, model, path in (("nift", nift, nift_path), ("upstream", up, up_path)):
        side_issues = []
        if model is None:
            side_issues.append({"check": "page_missing", "detail": {"path": str(path)}})
            issues.append({"side": side, "issues": side_issues})
            continue
        if model["title"] and model["title"] != sym["name"]:
            side_issues.append({"check": "title_mismatch", "detail": {"expected": sym["name"], "actual": model["title"]}})
        all_tokens = block_tokens(model["blocks"], include_code=True)
        if sym.get("comment"):
            for iss in check_docs(sym.get("comment"), all_tokens, "symbol_doc"):
                side_issues.append(iss)
        if sym.get("type_parameters"):
            found_tp_section = False
            for h2 in model["h2"]:
                if h2["title"].lower().startswith("type parameter"):
                    found_tp_section = True
                    htables = parse_tables(h2["blocks"])
                    if htables:
                        side_issues += check_type_param_rows(htables, sym.get("type_parameters", []), section_tokens=all_tokens)
                    else:
                        side_issues.append({"check": "type_parameter_table_missing"})
                    break
            if not found_tp_section:
                side_issues.append({"check": "type_parameter_section_missing"})
        for key, heading in (("extended_types", "extends"), ("implemented_types", "implements")):
            for t in sym.get(key, []) or []:
                h2b = None
                for h2 in model["h2"]:
                    if h2["title"].lower().startswith(heading):
                        h2b = h2
                        break
                if h2b is None:
                    side_issues.append({"check": "inheritance_heading_missing", "detail": {"expected": heading, "type": render_type(t)}})
                    continue
                toks = blocks_type_tokens(h2b["blocks"])
                exp = type_tokens(render_type_code(t))
                if exp - toks:
                    side_issues.append({"check": "inheritance_type_mismatch",
                                        "detail": {"expected": render_type_code(t), "section": heading,
                                                   "missing": dict((exp - toks).most_common(10))}})
        kind_id = sym.get("kind_id")
        if kind_id == 64:
            sec = {"blocks": model["blocks"]}
            sigs = sym.get("signatures", [])
            def fmatcher(code):
                return parse_callable_code(code, "function", sym["name"]) is not None
            contexts, pre = split_contexts(model["blocks"], fmatcher)
            if len(contexts) != len(sigs):
                side_issues.append({"check": "function_signature_count_mismatch",
                                    "detail": {"expected": len(sigs), "actual": len(contexts)}})
            for i, sig in enumerate(sigs):
                if i >= len(contexts):
                    side_issues.append({"check": "function_signature_missing", "detail": {"index": i}})
                    continue
                ctx = contexts[i]
                parsed = parse_callable_code(ctx["code"], "function", sym["name"])
                exp_tp = [tp.get("name") for tp in sig.get("type_parameters", [])]
                if exp_tp != parsed["type_parameters"]:
                    side_issues.append({"check": "function_type_parameters_mismatch",
                                        "detail": {"index": i, "expected": exp_tp, "actual": parsed["type_parameters"]}})
                exp_params = expected_param_list(sig)
                if exp_params != [{"name": p["name"], "optional": p["optional"], "rest": p["rest"]} for p in parsed["parameters"]]:
                    side_issues.append({"check": "function_parameters_mismatch",
                                        "detail": {"index": i, "expected": exp_params, "actual": parsed["parameters"],
                                                   "code": ctx["code"][:300]}})
                diff = diff_counters(type_tokens(render_type_code(sig.get("return_type"))), html_type_tokens(parsed["return_type"]))
                if diff:
                    side_issues.append({"check": "function_return_type_mismatch",
                                        "detail": {"index": i, "expected": render_type_code(sig.get("return_type")),
                                                   "actual": parsed["return_type"], "diff": diff}})
                ctx_tables = parse_tables(ctx["blocks"])
                side_issues += check_type_param_rows(ctx_tables, sig.get("type_parameters", []), section_tokens=all_tokens)
                side_issues += check_param_rows(ctx_tables, sig, section_tokens=all_tokens)
                if sig.get("comment"):
                    ctx_tokens = block_tokens(ctx["blocks"], include_code=True)
                    for iss in check_docs(sig.get("comment"), ctx_tokens, "function_signature_doc"):
                        iss["detail"] = dict(iss.get("detail", {}), index=i)
                        side_issues.append(iss)
                for p in sig.get("parameters", []):
                    if p.get("comment"):
                        for iss in check_docs(p.get("comment"), all_tokens, "function_param_doc"):
                            side_issues.append(iss)
                    if isinstance(p.get("type"), dict) and p.get("type", {}).get("type") == "reflection":
                        check_inline_type_docs(p.get("type"), all_tokens, side_issues)
        elif kind_id == 2097152:
            pat = re.compile(r"^type\s+" + re.escape(sym["name"]) + r"\s*(?:<(?P<tps>.*?)>)?\s*=\s*(?P<rhs>.+?)\s*;?\s*$", re.S)
            found = None
            for code in model["codes"]:
                s = norm_code(code).strip()
                s2 = s[:-1].strip() if s.endswith(";") else s
                s2 = WS_RE.sub(" ", s2)
                m = pat.match(s2)
                if m:
                    found = m
                    break
            if found is None:
                side_issues.append({"check": "type_alias_code_missing"})
            else:
                exp_tp = [tp.get("name") for tp in sym.get("type_parameters", [])]
                act_tp = parse_type_params_text(found.group("tps") or "")
                if exp_tp != act_tp:
                    side_issues.append({"check": "type_alias_type_parameters_mismatch",
                                        "detail": {"expected": exp_tp, "actual": act_tp}})
                exp_str = render_type_code(sym.get("type")) if sym.get("type") else sym.get("type_rendered", "object")
                exp_rhs = type_tokens(exp_str)
                act_rhs = html_type_tokens(found.group("rhs"))
                diff = diff_counters(exp_rhs, act_rhs)
                if diff:
                    side_issues.append({"check": "type_alias_rhs_mismatch",
                                        "detail": {"expected": exp_str, "actual": found.group("rhs"), "diff": diff}})
        elif kind_id == 32:
            pat = re.compile(r"^(?P<kw>const|let|var)\s+" + re.escape(sym["name"]) + r"(?:\s*:\s*(?P<rest>.+))?$", re.S)
            found = None
            for code in model["codes"]:
                sc = norm_code(code).strip()
                s2 = sc[:-1].strip() if sc.endswith(";") else sc
                s2 = WS_RE.sub(" ", s2)
                m = pat.match(s2)
                if m:
                    found = {"kw": m.group("kw"), "type": None, "default": None}
                    rest = (m.group("rest") or "").strip()
                    if " = " in rest:
                        rest, dv = rest.split(" = ", 1)
                        found["default"] = dv.strip()
                    found["type"] = rest.strip()
                    break
            if found is None:
                side_issues.append({"check": "variable_code_missing"})
            else:
                is_const = bool(sym.get("flags", {}).get("isConst"))
                exp_kw = "const" if is_const else "let|var"
                kind_ok = (found["kw"] == "const") if is_const else (found["kw"] in ("let", "var"))
                if not kind_ok:
                    side_issues.append({"check": "variable_kind_mismatch", "detail": {"expected": exp_kw, "actual": found["kw"]}})
                exp_var_type = render_type_code(sym.get("type"))
                diff = diff_counters(type_tokens(exp_var_type), html_type_tokens(found["type"] or ""))
                if diff:
                    side_issues.append({"check": "variable_type_mismatch",
                                        "detail": {"expected": exp_var_type, "actual": found["type"], "diff": diff}})
                if sym.get("default_value") not in (None, "..."):
                    dv = sym.get("default_value")
                    diff = diff_counters(type_tokens(dv), type_tokens(found["default"] or ""))
                    if diff:
                        side_issues.append({"check": "variable_default_mismatch", "detail": {"expected": dv, "actual": found["default"], "diff": diff}})
        # members (including verifying that memberless pages carry no stray member headings)
        member_sections_by_label = defaultdict(list)
        for sec in model["members"]:
            member_sections_by_label[sec["heading"]].append(sec)
        counters = defaultdict(int)
        member_list = sym.get("members", []) or []
        for m in member_list:
            label = member_heading_label(m)
            m = dict(m)
            m["_heading_idx"] = counters[label]
            counters[label] += 1
            mi = verify_member(m, member_sections_by_label, sym["name"], model)
            for x in mi:
                x["side"] = side
                x["member"] = m.get("name")
                x["member_id"] = m.get("stable_id")
            side_issues += mi
        direct_counts = Counter()
        for m in member_list:
            lbl = member_heading_label(m)
            if m.get("kind_id") == 512 and len(m.get("signatures", []) or []) > 1:
                direct_counts[lbl] += len(m.get("signatures", []))
            else:
                direct_counts[lbl] += 1
        expected_counts = Counter(direct_counts)
        nested_headings = []
        if sym.get("type"):
            collect_type_member_headings(sym["type"], nested_headings)
        for sig in sym.get("signatures", []) or []:
            for tp in sig.get("type_parameters", []) or []:
                if tp.get("constraint"):
                    collect_type_member_headings(tp.get("constraint"), nested_headings)
                if tp.get("default"):
                    collect_type_member_headings(tp.get("default"), nested_headings)
            for p in sig.get("parameters", []) or []:
                if p.get("type"):
                    collect_type_member_headings(p.get("type"), nested_headings)
            if sig.get("return_type"):
                collect_type_member_headings(sig.get("return_type"), nested_headings)
        for m in member_list:
            if m.get("type"):
                collect_type_member_headings(m.get("type"), nested_headings)
            for sig in m.get("signatures", []) or []:
                for p in sig.get("parameters", []) or []:
                    if p.get("type"):
                        collect_type_member_headings(p.get("type"), nested_headings)
                if sig.get("return_type"):
                    collect_type_member_headings(sig.get("return_type"), nested_headings)
        for lbl in nested_headings:
            expected_counts[lbl] += 1
        actual_counts = Counter(sec["heading"] for sec in model["members"])
        for lbl, n in (actual_counts - expected_counts).items():
            if lbl in STRUCTURAL_H3:
                continue
            side_issues.append({"check": "unexpected_member_heading", "detail": {"heading": lbl, "count": n}})
        for lbl, n in (direct_counts - actual_counts).items():
            side_issues.append({"check": "missing_member_heading", "detail": {"heading": lbl, "count": n}})
        if side_issues:
            issues.append({"side": side, "issues": side_issues})
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reflection-root", required=True)
    ap.add_argument("--nift-root", required=True)
    ap.add_argument("--upstream-root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--inventory-out", default=None)
    ap.add_argument("--filter", default=None)
    ap.add_argument("--fail-on-unresolved", action="store_true")
    args = ap.parse_args()
    refl_root = Path(args.reflection_root)
    nift_root = Path(args.nift_root)
    up_root = Path(args.upstream_root)
    all_symbols = []
    all_ns_refs = []
    reflection_files = sorted(refl_root.rglob("reflection.json"))
    if not reflection_files:
        print("No reflection.json files found", file=sys.stderr)
        return 2
    reflection_inputs = []
    for p in reflection_files:
        prefix = p.parent.relative_to(refl_root).as_posix()
        raw_bytes = p.read_bytes()
        reflection_inputs.append({"prefix": prefix, "bytes": len(raw_bytes),
                                  "sha256": hashlib.sha256(raw_bytes).hexdigest()})
        data = json.loads(raw_bytes)
        syms, nrefs = canonicalize_reflection(data, prefix)
        for s in syms:
            s["reflection_input"] = prefix
        all_symbols.extend(syms)
        all_ns_refs.extend(nrefs)
    # Resolve namespace references to symbols by name where possible
    target_by_name = defaultdict(list)
    for s in all_symbols:
        target_by_name[s["name"]].append(s)
    for nr in all_ns_refs:
        if nr.get("target_stable_id"):
            continue
        cands = target_by_name.get(nr.get("name", ""), [])
        if nr.get("target_reflection_name") == nr.get("name") and len(cands) == 1:
            nr["target_stable_id"] = cands[0]["stable_id"]
            nr["target_page"] = cands[0]["page"]
    expected_pages = {s["page"] for s in all_symbols}
    readmes = []
    prefixes = sorted({p.parent.relative_to(refl_root).as_posix() for p in reflection_files})
    for pref in prefixes:
        readmes.append(pref + "/readme/index.html")
    expected_api = expected_pages | set(readmes)
    nift_api = {p.relative_to(nift_root).as_posix() for p in (nift_root / "openai").rglob("index.html")} if (nift_root / "openai").exists() else set()
    up_api = {p.relative_to(up_root).as_posix() for p in (up_root / "openai").rglob("index.html")} if (up_root / "openai").exists() else set()
    page_results = []
    failed = []
    total = 0
    for si, sym in enumerate(all_symbols):
        if args.filter and args.filter not in sym["page"]:
            continue
        total += 1
        npath = nift_root / sym["page"]
        upath = up_root / sym["page"]
        nift = page_model(npath, False) if npath.exists() else None
        up = page_model(upath, True) if upath.exists() else None
        issues = verify_symbol(sym, nift, up, npath, upath)
        nift_issues = [x for side in issues if side["side"] == "nift" for x in side["issues"]]
        up_issues = [x for side in issues if side["side"] == "upstream" for x in side["issues"]]
        if nift_issues:
            classification = "nift_difference"
        elif up_issues:
            if sym["page"] in KNOWN_UPSTREAM_TS:
                classification = "upstream_difference"
            else:
                classification = "upstream_unresolved"
        else:
            classification = "verified"
        if classification not in ("verified", "upstream_difference"):
            failed.append({"stable_id": sym["stable_id"], "page": sym["page"], "classification": classification,
                           "nift_issues": nift_issues[:12], "upstream_issues": up_issues[:12]})
        if classification != "verified":
            page_results.append({"stable_id": sym["stable_id"], "page": sym["page"], "classification": classification,
                                 "nift_issues": nift_issues[:12], "upstream_issues": up_issues[:12]})
    # namespace ref target checks
    ns_issues = []
    for nr in all_ns_refs:
        if args.filter:
            break
        if not nr.get("target_stable_id"):
            ns_issues.append(dict(nr, check="namespace_export_target_unresolved"))
        else:
            for root_name, root in (("nift", nift_root), ("upstream", up_root)):
                if not (root / nr["target_page"]).exists():
                    ns_issues.append(dict(nr, check="namespace_export_target_page_missing", root=root_name))
    route_issues = []
    if not args.filter:
        for p in sorted(expected_api - nift_api):
            route_issues.append({"root": "nift", "page": p, "check": "expected_route_missing"})
        for p in sorted(nift_api - expected_api):
            route_issues.append({"root": "nift", "page": p, "check": "unexpected_route"})
        for p in sorted(expected_api - up_api):
            route_issues.append({"root": "upstream", "page": p, "check": "expected_route_missing"})
        for p in sorted(up_api - expected_api):
            route_issues.append({"root": "upstream", "page": p, "check": "unexpected_route"})
        for p in readmes:
            if not (nift_root / p).exists():
                route_issues.append({"root": "nift", "page": p, "check": "api_readme_missing"})
            if not (up_root / p).exists():
                route_issues.append({"root": "upstream", "page": p, "check": "api_readme_missing"})
    by_class = Counter()
    for s in all_symbols:
        if args.filter and args.filter not in s["page"]:
            continue
        by_class[s["kind"]] += 1
    unresolved = len(failed) + len(ns_issues) + len(route_issues)
    # rebuild classification for summary
    failed_ids = {x["stable_id"] for x in failed}
    up_ids = {x["stable_id"] for x in page_results if x["classification"] == "upstream_difference"}
    verified_count = total - len(failed_ids) - len(up_ids)
    duplicate_pages = [s["page"] for s in all_symbols if s.get("occurrence")]
    for s in all_symbols:
        s.pop("reflection_file", None)
    def _strip_ids(obj):
        if isinstance(obj, dict):
            obj.pop("_target_id", None)
            for v in obj.values():
                _strip_ids(v)
        elif isinstance(obj, list):
            for v in obj:
                _strip_ids(v)
    _strip_ids(all_symbols)
    _strip_ids(all_ns_refs)
    inventory = {
        "schema": "nift-ts-symbol-inventory-v1",
        "stable_identity": "package.namespace.name#Kind[index]; TypeDoc numeric ids excluded",
        "symbols": all_symbols,
        "namespace_export_references": [{k: v for k, v in nr.items() if k != "target_id"} for nr in all_ns_refs],
    }
    out = {
        "schema": "nift-ts-symbol-verification-v1",
        "reflection": {
            "tool": "TypeDoc JSON reflection",
            "files": reflection_inputs,
            "typedoc_version": (json.loads((Path(__file__).resolve().parents[1] / "node_modules/typedoc/package.json").read_text()).get("version")
                           if (Path(__file__).resolve().parents[1] / "node_modules/typedoc/package.json").is_file() else "unknown"),
            "declarations": len(all_symbols),
            "namespace_export_references": len(all_ns_refs),
            "api_readmes": len(readmes),
            "published_api_pages": len(expected_api),
            "nift_api_pages": len(nift_api),
            "upstream_api_pages": len(up_api),
        },
        "route_coverage": {
            "expected_api_pages": len(expected_api),
            "nift_api_pages": len(nift_api),
            "upstream_api_pages": len(up_api),
            "symbol_pages": len(expected_pages),
            "readme_pages": readmes,
            "missing_or_unexpected": route_issues,
        },
        "exceptions": {
            "namespace_export_references": {
                "count": len(all_ns_refs),
                "handling": "TypeDoc namespace export references have no independent published page; targets resolved to declaration symbols/pages and both sites checked."
            },
            "readme_pages": {
                "count": len(readmes),
                "handling": "Root API README routes are not reflection declarations; existence checked separately and page-level semantic evidence covers content."
            },
            "duplicate_declarations": {
                "count": len(duplicate_pages),
                "handling": "Deterministic TypeDoc slug occurrence suffix (-1, ...) assigned from reflection order; pages listed in inventory duplicate_declaration_pages.",
                "pages": duplicate_pages,
            },
            "unrendered_inline_member_docs": {
                "handling": "Comments on anonymous inline object literals nested in unions/arrays are not rendered by the upstream TypeDoc Markdown theme; direct documentation checks cover rendered declaration/member/signature/parameter/type-parameter docs. Upstream/Nift page-level semantic evidence verifies identical public rendering."
            },
        },
        "counts": {
            "symbols_checked": total,
            "members_checked": sum(len(s.get("members", []) or []) for s in all_symbols if not args.filter or args.filter in s["page"]),
            "signatures_checked": sum(len(s.get("signatures", []) or []) + sum(
                len(m.get("signatures", []) or []) + (1 if m.get("get_signature") else 0) + (1 if m.get("set_signature") else 0)
                for m in (s.get("members", []) or [])) for s in all_symbols if not args.filter or args.filter in s["page"]),
            "by_kind": dict(by_class),
            "verified": verified_count,
            "upstream_differences": len(up_ids),
            "unresolved": unresolved,
        },
        "classifications": {
            "verified": "reflection model checks pass against both upstream and Nift pages",
            "upstream_difference": "known upstream TypeDoc page difference; Nift passes reflection checks",
            "nift_difference": "Nift page fails reflection checks",
            "upstream_unresolved": "upstream page fails reflection checks and is not in known exception ledger",
        },
        "unresolved": {
            "symbols": failed,
            "namespace_exports": ns_issues,
            "routes": route_issues,
        },
        "duplicate_declaration_pages": duplicate_pages,
        "normalization": {
            "html": "TypeDoc Markdown/HTML blocks; headings stripped of anchor hash; table cells normalized whitespace",
            "type_tokens": "identifiers, literals (quote-style normalized), numbers, punctuation; whitespace ignored; exact Counter equality for type expressions",
            "docs": "lowercase word tokens required to be present in the corresponding section/table",
            "routes": "TypeDoc deterministic slug + occurrence suffix for duplicate declarations; namespace README pages omitted as upstream does; root API readme pages verified separately",
        },
        "known_exceptions": KNOWN_UPSTREAM_TS,
        "readme_pages": readmes,
        "filter": args.filter,
        "filter_note": "When --filter is used, full route/namespace coverage checks are skipped; canonical certification runs without a filter." if args.filter else None,
        "verifier": {
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "extract_script_sha256": (hashlib.sha256((Path(__file__).resolve().parent / "extract_reflection.mjs").read_bytes()).hexdigest()
                                      if (Path(__file__).resolve().parent / "extract_reflection.mjs").is_file() else None),
            "command": " ".join([sys.executable, *sys.argv]),
            "cwd": str(Path.cwd()),
        },
        "symbol_differences": page_results,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    if args.inventory_out:
        ip = Path(args.inventory_out)
        ip.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(inventory, ensure_ascii=False, separators=(",", ":")) + "\n"
        if ip.suffix == ".gz":
            with gzip.open(ip, "wt", encoding="utf-8") as f:
                f.write(payload)
        else:
            ip.write_text(payload)
    print(json.dumps({"symbols_checked": total, "verified": verified_count, "upstream_differences": len(up_ids),
                      "unresolved": unresolved, "route_issues": len(route_issues),
                      "failed": failed[:10]}, indent=2, ensure_ascii=False)[:12000])
    if args.fail_on_unresolved and unresolved:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
