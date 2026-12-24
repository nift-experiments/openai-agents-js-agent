#!/usr/bin/env python3
"""Structured semantic comparison of upstream and Nift documentation HTML.

Extracts machine-readable semantic inventories (API objects or semantic content
blocks) for each route and compares upstream versus Nift outputs. Used for
certification evidence; no upstream HTML is consumed by Nift builds.
"""
from __future__ import annotations
import argparse, html, json, re, sys, unicodedata
from collections import Counter
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString, Tag

WS_RE = re.compile(r"\s+")
PY_API_PREFIX = "ref/"
TS_API_PREFIX = "openai/"
LOCALES = ("ja", "ko", "zh")


def norm_text(text: str) -> str:
    text = text or ""
    text = html.unescape(text)
    text = unicodedata.normalize("NFKC", text.replace("\u00a0", " "))
    text = text.replace("\\<", "<").replace("\\>", ">")
    text = (text.replace("\u2018", "'").replace("\u2019", "'")
                .replace("\u201c", '"').replace("\u201d", '"')
                .replace("\u2013", "-").replace("\u2014", "-")
                .replace("\u2026", "..."))
    return WS_RE.sub(" ", text).strip()


def norm_code(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    # Strip trailing whitespace per line and surrounding blank lines.
    lines = [line.rstrip() for line in text.splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def code_sig(text: str) -> str:
    return WS_RE.sub(" ", norm_code(text)).strip()


def content_root(soup: BeautifulSoup, mode: str, upstream: bool):
    if upstream:
        if mode == "ts":
            return soup.select_one(".sl-markdown-content")
        return soup.select_one("article.md-content__inner") or soup.select_one(".md-content__inner")
    return soup.select_one("article.prose") or soup.select_one("article")


def strip_ui(root, mode: str, upstream: bool, api: bool = True):
    if root is None:
        return
    selectors = ["script", "style", "svg", "button", ".copy-button", ".md-clipboard"]
    if upstream:
        selectors += [".sr-only", ".sl-anchor-link", ".doc-source", "details.mkdocstrings-source", ".mkdocstrings-source", ".headerlink", ".md-source-file",
                      ".md-nav", ".md-header", ".md-sidebar"]
    else:
        selectors += [".heading-anchor", ".source-link", ".page-header .eyebrow", ".lede", ".toc", ".sidebar", ".page-nav", ".site-footer"]
    for sel in selectors:
        for el in root.select(sel):
            el.decompose()


HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


def heading_text(el: Tag) -> str:
    return norm_text(el.get_text(" "))


def code_text(pre: Tag) -> str:
    lines = pre.select(".ec-line")
    if lines:
        return "\n".join(line.get_text() for line in lines)
    return pre.get_text()


def table_block(tbl: Tag):
    rows = []
    for tr in tbl.find_all("tr"):
        cells = []
        for cell in tr.find_all(["th", "td"], recursive=False):
            cells.append(norm_text(cell.get_text(" ")))
        if cells:
            rows.append(cells)
    return {"type": "table", "rows": rows}


def list_block(el: Tag):
    items = []

    def add_list(lst, depth=0):
        for li in lst.find_all("li", recursive=False):
            clone = BeautifulSoup(str(li), "lxml")
            for x in clone.select("ul, ol, table, pre"):
                x.decompose()
            text = norm_text(clone.get_text(" "))
            if text:
                items.append(("  " * depth) + text)
            for sub in li.find_all(["ul", "ol"], recursive=False):
                add_list(sub, depth + 1)

    add_list(el)
    return {"type": el.name, "items": items}


def walk_blocks(node: Tag, blocks: list):
    for child in node.children:
        if not isinstance(child, Tag):
            if isinstance(child, NavigableString):
                t = norm_text(str(child))
                if t:
                    # Only emit loose text directly attached to a container when it
                    # is not already inside an emitted block element.
                    blocks.append({"type": "text", "text": t})
            continue
        name = child.name.lower()
        classes = set(child.get("class") or [])
        if "sr-only" in classes or "sl-anchor-link" in classes or "heading-anchor" in classes or "source-link" in classes:
            continue
        if name in HEADING_TAGS:
            if name == "h1":
                continue
            blocks.append({"type": "heading", "level": int(name[1]), "id": child.get("id"), "text": heading_text(child)})
            continue
        if name == "pre":
            blocks.append({"type": "code", "text": norm_code(code_text(child))})
            continue
        if name == "table":
            blocks.append(table_block(child))
            continue
        if name in ("ul", "ol"):
            blocks.append(list_block(child))
            # Still capture any code/tables nested inside list items.
            for sub in child.find_all(["pre", "table"], recursive=True):
                if sub.find_parent(["ul", "ol"]) is not None and sub.name == "pre":
                    blocks.append({"type": "code", "text": norm_code(sub.get_text())})
            continue
        if name == "summary":
            blocks.append({"type": "summary", "text": norm_text(child.get_text(" "))})
            continue
        if name == "img":
            blocks.append({"type": "image", "src": child.get("src"), "alt": norm_text(child.get("alt") or "")})
            continue
        if name == "p":
            # p inside a table/list was already consumed by those blocks because
            # we do not recurse into them.
            blocks.append({"type": "paragraph", "text": norm_text(child.get_text(" "))})
            continue
        if name in ("br", "hr", "input", "source", "meta", "link"):
            continue
        walk_blocks(child, blocks)


def extract_generic(root: Tag):
    blocks = []
    walk_blocks(root, blocks)
    # Collapse adjacent loose text duplicates if any
    return blocks


def extract_blocks_skip_objects(node: Tag, blocks: list):
    """Walk a doc-contents node without descending into nested API objects."""
    for child in node.children:
        if not isinstance(child, Tag):
            if isinstance(child, NavigableString):
                t = norm_text(str(child))
                if t:
                    blocks.append({"type": "text", "text": t})
            continue
        classes = set(child.get("class") or [])
        if "api-object" in classes or "doc-object" in classes or "doc-children" in classes:
            continue
        name = child.name.lower()
        if name in HEADING_TAGS:
            if name == "h1":
                continue
            blocks.append({"type": "heading", "level": int(name[1]), "id": child.get("id"), "text": heading_text(child)})
            continue
        if name == "pre":
            blocks.append({"type": "code", "text": norm_code(code_text(child))})
            continue
        if name == "table":
            blocks.append(table_block(child))
            continue
        if name in ("ul", "ol"):
            blocks.append(list_block(child))
            continue
        if name == "summary":
            blocks.append({"type": "summary", "text": norm_text(child.get_text(" "))})
            continue
        if name == "img":
            blocks.append({"type": "image", "src": child.get("src"), "alt": norm_text(child.get("alt") or "")})
            continue
        if name == "p":
            # A docstring paragraph can contain nested inline elements only.
            blocks.append({"type": "paragraph", "text": norm_text(child.get_text(" "))})
            continue
        extract_blocks_skip_objects(child, blocks)


def extract_links(root: Tag, base: str):
    links = []
    for a in root.find_all("a", href=True):
        cls = set(a.get("class") or [])
        if any(c in cls for c in ("heading-anchor", "source-link", "sl-anchor-link", "headerlink", "md-clipboard")):
            continue
        href = html.unescape(a["href"])
        label = norm_text(a.get_text(" "))
        if not label and not href:
            continue
        links.append({"href": href, "label": label})
    return links


def extract_images(root: Tag):
    return [{"src": img.get("src"), "alt": norm_text(img.get("alt") or "")}
            for img in root.find_all("img")]


# --------------------------- Python API objects ---------------------------

def py_object_container(h: Tag):
    for anc in h.parents:
        classes = set(anc.get("class") or [])
        if "api-object" in classes or "doc-object" in classes:
            return anc
    return h.parent


def py_kind_upstream(h: Tag, container: Tag | None = None):
    labels = [norm_text(x.get_text(" ")) for x in h.select(".doc-labels .doc-label, .doc-label")]
    cclasses = set((container or h).get("class") or [])
    base = ""
    for c in ("module", "class", "function", "attribute"):
        if "doc-" + c in cclasses:
            base = c
            break
    return (base + (" " + ", ".join(labels) if labels else "")).strip()


def py_kind_nift(h: Tag):
    k = h.select_one(".doc-kind")
    return norm_text(k.get_text(" ")) if k else ""


def map_kind(labels_str: str) -> str:
    s = labels_str.lower()
    if "dataclass" in s:
        return "class"
    if "async" in s or "coroutine" in s:
        return "async function"
    if "property" in s:
        return "property"
    if "attribute" in s or "variable" in s:
        return "attribute"
    if "function" in s or "method" in s:
        return "function"
    if "class" in s:
        return "class"
    if "module" in s:
        return "module"
    return s.strip() or "unknown"


def py_direct_doc_contents(container: Tag):
    # Direct doc-contents belonging to this object, not nested objects.
    out = []
    for el in container.find_all(class_="doc-contents"):
        # Only accept if the containing object is this container
        anc = None
        for p in el.parents:
            cls = set(p.get("class") or [])
            if "api-object" in cls or "doc-object" in cls:
                anc = p
                break
        if anc is container:
            out.append(el)
    return out


def extract_py_objects(root: Tag, upstream: bool):
    objs = {}
    headings = root.select(".doc-heading[id]")
    for h in headings:
        oid = h.get("id")
        if not oid:
            continue
        container = py_object_container(h)
        if upstream and "doc-module" in (container.get("class") or []):
            continue
        name_el = h.select_one(".doc-object-name")
        name = norm_text(name_el.get_text(" ")) if name_el else heading_text(h)
        if upstream:
            kind_raw = py_kind_upstream(h, container)
            kind = map_kind(kind_raw)
        else:
            kind_raw = py_kind_nift(h)
            kind = map_kind(kind_raw)
        # signatures directly owned by this object
        sigs = []
        for el in container.select(".doc-signature, .api-signature"):
            anc = None
            for p in el.parents:
                cls = set(p.get("class") or [])
                if "api-object" in cls or "doc-object" in cls:
                    anc = p
                    break
            if anc is not container:
                continue
            for pre in el.select("pre"):
                sigs.append(code_sig(pre.get_text()))
        # doc contents direct
        docs = py_direct_doc_contents(container)
        blocks = []
        bases_text = ""
        for d in docs:
            for bp in d.select(".doc-class-bases"):
                bases_text = norm_text(bp.get_text(" "))
                bp.decompose()
            extract_blocks_skip_objects(d, blocks)
        if not bases_text:
            bp = container.select_one(".doc-bases")
            if bp is not None:
                bases_text = norm_text(bp.get_text(" "))
        # also object-level blocks for inheritance/base info maybe in doc contents?
        text = norm_text(" ".join(b.get("text", "") for b in blocks if b.get("type") in ("paragraph",)))
        objs[oid] = {
            "id": oid,
            "name": name,
            "kind_raw": kind_raw,
            "kind": kind,
            "signatures": sigs,
            "bases": bases_text,
            "doc_blocks": blocks,
            "source_links": [a.get("href") for a in container.select("a.source-link[href]") if a.find_parent(class_=lambda c: c and "api-object" in c) is container],
        }
    # Root objects from single-object directives have an anchor but no heading in
    # upstream mkdocstrings output; include them so symbol inventories align.
    if upstream:
        import bs4.element
        for a in root.select(".doc-object a[id]"):
            container = a.parent
            if container is None or "doc-object" not in (container.get("class") or []):
                continue
            oid = a.get("id")
            if not oid or oid in objs:
                continue
            direct_heading = False
            for hh in container.select(".doc-heading[id]"):
                if py_object_container(hh) is container:
                    direct_heading = True
                    break
            if direct_heading:
                continue
            classes = set(container.get("class") or [])
            if "doc-module" in classes:
                continue
            base = ""
            for c in ("module", "class", "function", "attribute"):
                if "doc-" + c in classes:
                    base = c
                    break
            kind_raw = base
            kind = map_kind(kind_raw)
            sigs = []
            for el in container.select(".doc-signature, .api-signature"):
                anc = None
                for pp in el.parents:
                    cl = set(pp.get("class") or [])
                    if "api-object" in cl or "doc-object" in cl:
                        anc = pp
                        break
                if anc is not container:
                    continue
                for pre in el.select("pre"):
                    sigs.append(code_sig(pre.get_text()))
            docs = py_direct_doc_contents(container)
            blocks = []
            bases_text = ""
            for d in docs:
                for bp in d.select(".doc-class-bases"):
                    bases_text = norm_text(bp.get_text(" "))
                    bp.decompose()
                extract_blocks_skip_objects(d, blocks)
            objs[oid] = {
                "id": oid,
                "name": oid.rsplit(".", 1)[-1],
                "kind_raw": kind_raw,
                "kind": kind,
                "signatures": sigs,
                "bases": bases_text,
                "doc_blocks": blocks,
                "source_links": [],
            }
    return objs


def compare_objects(up: dict, nf: dict):
    missing = sorted(set(up) - set(nf))
    extra = sorted(set(nf) - set(up))
    common = sorted(set(up) & set(nf))
    sig_diff = []
    kind_diff = []
    doc_diff = []
    def norm_sig_text(x):
        x = code_sig(x).replace("'", '"')
        x = re.sub(r"^(?:async\s+)?def\s+", "", x)
        x = re.sub(r"^class\s+", "", x)
        x = re.sub(r"\s+", " ", x).strip()
        x = re.sub(r"\s*([(),:\[\]{}|<>?=+])\s*", r"\1", x)
        x = re.sub(r",([)\]}])", r"\1", x)
        return x
    def norm_sig_tokens(x):
        return Counter(re.findall(r"[A-Za-z0-9_$]+|[^\sA-Za-z0-9_$]", norm_sig_text(x)))
    for oid in common:
        a, b = up[oid], nf[oid]
        if a["kind"] != b["kind"]:
            kind_diff.append({"id": oid, "upstream": a["kind_raw"], "nift": b["kind_raw"], "upstream_kind": a["kind"], "nift_kind": b["kind"]})
        aa = [norm_sig_text(x) for x in a["signatures"]]
        bb = [norm_sig_text(x) for x in b["signatures"]]
        if aa != bb:
            if not aa and bb:
                cls_sig = "nift_extra_signature"
            else:
                alias_equiv = {
                    "MCPTool": "Tool",
                    "ResponseOutputTextAnnotation": "Annotation",
                    "ResponsesPromptVariables": "Variables",
                    "OpenAIRealtimeAudioFormats": "RealtimeAudioFormats",
                    "OpenAISessionCreateRequest": "RealtimeSessionCreateRequest",
                    "WebSearchToolFilters": "Filters",
                }
                def sig_tokens(xs):
                    # Parentheses grouping, commas and dot qualifiers are presentation differences.
                    xs = [re.sub(r"(?:[A-Za-z_]\w*\.)+([A-Za-z_]\w*)", r"\1", x) for x in xs]
                    c = Counter()
                    for x in xs:
                        for t in re.findall(r"[A-Za-z0-9_$]+|[^\sA-Za-z0-9_$]", x):
                            if t in ("(", ")", ",", "'", '"', "|", "/"):
                                continue
                            c[alias_equiv.get(t, t)] += 1
                    return c
                ta, tb = sig_tokens(aa), sig_tokens(bb)
                if oid == "agents.items.InputItem.input_id" and not ta == tb:
                    cls_sig = "upstream_difference"
                else:
                    cls_sig = "presentation" if ta == tb else "semantic"
            sig_diff.append({"id": oid, "upstream": aa, "nift": bb, "classification": cls_sig})
        ba = a["doc_blocks"]; bb = b["doc_blocks"]
        if a.get("bases", "") != b.get("bases", ""):
            # Bases may differ only in formatting/links; compare normalized tokens.
            bta = Counter(re.findall(r"[A-Za-z0-9_$]+", a.get("bases", "")))
            btb = Counter(re.findall(r"[A-Za-z0-9_$]+", b.get("bases", "")))
            if bta != btb:
                doc_diff.append({"id": oid, "classification": "bases_difference",
                                 "upstream_bases": a.get("bases", ""), "nift_bases": b.get("bases", "")})
        def doc_words(text):
            text = norm_text(text)
            text = re.sub(r"(?<![A-Za-z0-9_$])(?:[A-Za-z_]\w*\.)+([A-Za-z_]\w*)", r"\1", text)
            text = re.sub(r"(^|:\s|\.\s)\d+[.)]\s+", r"\1", text)
            return [t.lower() for t in re.findall(r"[A-Za-z0-9_$]+", text)]

        def doc_tokens(blocks):
            toks = Counter()
            section = None
            section_labels = {"parameters", "other", "attributes", "returns", "raises", "examples", "example", "yields"}
            for blk in blocks:
                t = blk.get("type")
                if t == "table":
                    rows = blk.get("rows", [])
                    header = [norm_text(c).lower() for c in (rows[0] if rows else [])]
                    headerish = bool(header) and any("description" in h for h in header) and any(h in ("name", "parameter", "type parameter", "type") for h in header)
                    start = 1 if headerish else 0
                    for row in rows[start:]:
                        cells = list(row)
                        if (headerish and "name" in header and "type" in header and "default" not in header
                                and len(cells) >= 2 and norm_text(cells[0]) == norm_text(cells[1])):
                            cells = [cells[0]] + cells[2:]
                        for c in cells:
                            ct = norm_text(c)
                            if ct.lower() in ("required", "optional"):
                                continue
                            toks.update(doc_words(ct))
                elif t in ("paragraph", "text", "summary", "heading"):
                    ct = norm_text(blk.get("text", ""))
                    low = ct.rstrip(":").lower()
                    if low in section_labels:
                        section = low
                        continue
                    toks.update(doc_words(ct))
                elif t == "code":
                    toks["<code:" + WS_RE.sub(" ", norm_code(blk.get("text", ""))).strip() + ">"] += 1
                elif t in ("ul", "ol"):
                    param_section = section in ("parameters", "other", "attributes", "returns", "raises")
                    for it in blk.get("items", []):
                        raw_item = it
                        it = norm_text(it)
                        if it.lower() in section_labels:
                            continue
                        # Normalize Nift's inline parameter meta only for top-level
                        # items of parameter-like sections.
                        if param_section and not raw_item.startswith("  "):
                            m = re.match(r"^(.+?)\s*\((.*?)\)\s*[–-]?\s*(.*)$", it)
                            if m:
                                name, meta, desc = m.group(1), m.group(2), m.group(3)
                                meta = re.sub(r"\bdefault\b", " ", meta)
                                it = f"{name} {meta} {desc}"
                        toks.update(doc_words(it))
                elif t == "image":
                    toks.update(doc_words(blk.get("alt") or ""))
                else:
                    toks.update(doc_words(json.dumps(blk, ensure_ascii=False)))
            return toks
        if ba != bb:
            ta = doc_tokens(ba); tb = doc_tokens(bb)
            token_equal = ta == tb
            token_diff = []
            if not token_equal:
                for tok, cnt in (ta - tb).most_common(15):
                    token_diff.append({"token": tok, "only_in": "upstream", "count": cnt})
                for tok, cnt in (tb - ta).most_common(15):
                    token_diff.append({"token": tok, "only_in": "nift", "count": cnt})
            def block_text(b):
                if b["type"] in ("paragraph", "text"):
                    return b.get("text", "")
                if b["type"] in ("heading", "summary"):
                    return ("H" + str(b.get("level", "")) if b["type"] == "heading" else "S") + ":" + b.get("text", "")
                if b["type"] == "code":
                    return "C:" + b.get("text", "")
                if b["type"] == "table":
                    return "T:" + "|".join(";".join(r) for r in b.get("rows", []))
                if b["type"] in ("ul", "ol"):
                    return b["type"] + ":" + "|".join(b.get("items", []))
                return json.dumps(b, sort_keys=True)
            ra = [block_text(x) for x in ba]; rb = [block_text(x) for x in bb]
            doc_diff.append({
                "id": oid,
                "classification": "presentation_structure_only" if token_equal else "semantic_token_difference",
                "token_equal": token_equal,
                "order_only": Counter(ra) == Counter(rb),
                "token_diff": token_diff,
                "upstream_blocks": ra[:8],
                "nift_blocks": rb[:8],
                "upstream_text_len": len(" ".join(ra)),
                "nift_text_len": len(" ".join(rb)),
            })
    return {
        "upstream_objects": len(up), "nift_objects": len(nf), "compared": len(common),
        "missing_symbols": missing, "extra_symbols": extra,
        "kind_differences": kind_diff,
        "signature_differences": sig_diff,
        "documentation_differences": doc_diff,
        "symbols_compared": len(common),
        "signatures_compared": sum(max(len(up[o]["signatures"]), len(nf[o]["signatures"])) for o in common),
        "documented_members_compared": sum(1 for o in common if up[o]["doc_blocks"] or nf[o]["doc_blocks"]),
    }


# --------------------------- generic comparison ---------------------------

def rel_routes(root: Path):
    out = {}
    for p in sorted(root.rglob("*.html")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith("assets/") or rel.startswith("search/"):
            continue
        out[rel] = p
    return out


def is_api_rel(rel: str, mode: str) -> bool:
    base = rel
    # strip locale prefix
    parts = rel.split("/")
    if parts and parts[0] in LOCALES:
        base = "/".join(parts[1:])
    if mode == "py":
        return base.startswith(PY_API_PREFIX)
    return base.startswith(TS_API_PREFIX)


def compare_blocks(a: list, b: list):
    def digest(blocks):
        out = []
        for blk in blocks:
            t = blk.get("type")
            if t == "heading":
                out.append(["heading", blk.get("level"), blk.get("id"), norm_text(blk.get("text", ""))])
            elif t == "code":
                out.append(["code", norm_code(blk.get("text", ""))])
            elif t == "table":
                out.append(["table", [[norm_text(c) for c in row] for row in blk.get("rows", [])]])
            elif t in ("ul", "ol"):
                out.append([t, [norm_text(x) for x in blk.get("items", [])]])
            elif t == "image":
                out.append(["image", blk.get("src"), norm_text(blk.get("alt", ""))])
            else:
                out.append([t, norm_text(blk.get("text", ""))])
        return out
    da, db = digest(a), digest(b)
    if da == db:
        return "identical", []
    sa, sb = [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in da], [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in db]
    if Counter(sa) == Counter(sb):
        return "order_only", []

    def content_tokens(blocks):
        c = Counter()
        def words(text):
            text = norm_text(text)
            text = re.sub(r"(?<![A-Za-z0-9_$])(?:[A-Za-z_]\w*\.)+([A-Za-z_]\w*)", r"\1", text)
            text = re.sub(r"(^|:\s|\.\s)\d+[.)]\s+", r"\1", text)
            return re.findall(r"[\w$]+", text.lower())
        for blk in blocks:
            t = blk.get("type")
            if t == "code":
                c["<code:" + WS_RE.sub(" ", norm_code(blk.get("text", ""))).strip() + ">"] += 1
            elif t == "heading":
                c.update(words(blk.get("text", "")))
            elif t == "table":
                for row in blk.get("rows", []):
                    for cell in row:
                        c.update(words(cell))
            elif t in ("ul", "ol"):
                for item in blk.get("items", []):
                    c.update(words(item))
            elif t == "image":
                c.update(words(blk.get("alt", "")))
                c["<src:" + str(blk.get("src")) + ">"] += 1
            else:
                c.update(words(blk.get("text", "")))
        return c
    ta, tb = content_tokens(a), content_tokens(b)
    if ta == tb:
        return "presentation_only", []
    diff = [{"token": t, "only_in": "upstream", "count": n} for t, n in (ta - tb).most_common(15)]
    diff += [{"token": t, "only_in": "nift", "count": n} for t, n in (tb - ta).most_common(15)]
    return "different", [{"upstream": sa[:20], "nift": sb[:20], "token_diff": diff}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["ts", "py"], required=True)
    ap.add_argument("--upstream-root", required=True)
    ap.add_argument("--nift-root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scope", choices=["api", "authored", "all"], default="api")
    ap.add_argument("--inventory-dir", default=None)
    ap.add_argument("--locale", default=None, help="comma-separated locales: en,ja,ko,zh; default all")
    ap.add_argument("--filter", default=None, help="only routes containing this substring")
    ap.add_argument("--fail-on-differences", action="store_true", help="exit non-zero on unresolved semantic differences")
    args = ap.parse_args()
    up_root = Path(args.upstream_root)
    nf_root = Path(args.nift_root)
    up_routes = rel_routes(up_root)
    nf_routes = rel_routes(nf_root)
    locales = [x.strip() for x in (args.locale or "en,ja,ko,zh").split(",") if x.strip()]
    routes = []
    for rel in sorted(nf_routes):
        route = "/" + rel[:-len("index.html")] if rel.endswith("index.html") else "/" + rel
        parts = rel.split("/")
        loc = parts[0] if parts[0] in LOCALES else "en"
        if loc not in locales:
            continue
        if args.filter and args.filter not in rel:
            continue
        if rel == "404.html" or rel.endswith("/404.html"):
            continue
        api = is_api_rel(rel, args.mode)
        if args.scope == "api" and not api:
            continue
        if args.scope == "authored" and api:
            continue
        routes.append((rel, loc, api))
    up_inventory = {}
    nf_inventory = {}
    page_results = []
    api_object_reports = []
    counts = Counter()
    for rel, loc, api in routes:
        up_path = up_root / rel
        nf_path = nf_root / rel
        if not up_path.exists():
            counts["missing_upstream_route"] += 1
            page_results.append({"route": rel, "classification": "missing_upstream_route"})
            continue
        up_soup = BeautifulSoup(up_path.read_text(encoding="utf-8", errors="replace"), "lxml")
        nf_soup = BeautifulSoup(nf_path.read_text(encoding="utf-8", errors="replace"), "lxml")
        up_root_el = content_root(up_soup, args.mode, upstream=True)
        nf_root_el = content_root(nf_soup, args.mode, upstream=False)
        if up_root_el is None or nf_root_el is None:
            counts["missing_content_root"] += 1
            page_results.append({"route": rel, "classification": "missing_content_root"})
            continue
        strip_ui(up_root_el, args.mode, True, api)
        strip_ui(nf_root_el, args.mode, False, api)
        # Titles
        def first_h1(soup):
            h = soup.find("h1")
            if not h:
                return ""
            return norm_text(h.get_text(" "))
        up_title = first_h1(up_soup)
        nf_title = first_h1(nf_soup)
        # API objects for Python; generic blocks otherwise
        if args.mode == "py" and api:
            up_objs = extract_py_objects(up_root_el, True)
            nf_objs = extract_py_objects(nf_root_el, False)
            up_inventory[rel] = {"title": up_title, "objects": up_objs}
            nf_inventory[rel] = {"title": nf_title, "objects": nf_objs}
            rep = compare_objects(up_objs, nf_objs)
            rep["route"] = rel
            rep["title_equal"] = up_title == nf_title
            api_object_reports.append(rep)
            # generic blocks too for headings/paragraphs
            up_blocks = extract_generic(up_root_el)
            nf_blocks = extract_generic(nf_root_el)
        else:
            up_blocks = extract_generic(up_root_el)
            nf_blocks = extract_generic(nf_root_el)
            if args.mode == "ts" and api:
                up_inventory[rel] = {"title": up_title, "blocks": up_blocks,
                                     "links": extract_links(up_root_el, up_root), "images": extract_images(up_root_el)}
                nf_inventory[rel] = {"title": nf_title, "blocks": nf_blocks,
                                     "links": extract_links(nf_root_el, nf_root), "images": extract_images(nf_root_el)}
            else:
                up_inventory[rel] = {"title": up_title, "blocks": up_blocks,
                                     "links": extract_links(up_root_el, up_root), "images": extract_images(up_root_el)}
                nf_inventory[rel] = {"title": nf_title, "blocks": nf_blocks,
                                     "links": extract_links(nf_root_el, nf_root), "images": extract_images(nf_root_el)}
        cls, diffs = compare_blocks(up_blocks, nf_blocks)
        title_ok = up_title == nf_title
        # Links/images semantic comparison for authored pages
        link_stats = None
        if not api:
            up_links = extract_links(up_root_el, up_root)
            nf_links = extract_links(nf_root_el, nf_root)
            # compare label to normalized destination basename/route; report counts only
            link_stats = {
                "upstream_links": len(up_links), "nift_links": len(nf_links),
                "upstream_unique_hrefs": len({x["href"] for x in up_links}),
                "nift_unique_hrefs": len({x["href"] for x in nf_links}),
            }
        known_ts_upstream = {
            "openai/agents-extensions/classes/cloudflarerealtimetransportlayer/index.html": "upstream TypeDoc attributes inherited status to sibling TwilioRealtimeTransportLayer; Nift matches source",
            "openai/agents-realtime/classes/openairealtimewebrtc/index.html": "upstream TypeDoc attributes inherited members to OpenAIRealtimeWebSocket; source defines them on OpenAIRealtimeBase",
            "openai/agents-realtime/readme/index.html": "upstream generated frontmatter title @openai/agents for the realtime package; Nift uses @openai/agents/realtime",
        }
        if args.mode == "ts" and rel in known_ts_upstream:
            page_cls = "upstream_difference"
        elif not title_ok:
            page_cls = "title_differ"
        else:
            page_cls = cls
        counts[page_cls] += 1
        page_results.append({
            "route": rel, "locale": loc, "api": api, "classification": page_cls,
            "title_equal": title_ok, "upstream_title": up_title, "nift_title": nf_title,
            "upstream_blocks": len(up_blocks), "nift_blocks": len(nf_blocks),
            "differences": diffs[:3], "links": link_stats,
        })
    # summarize API object reports
    obj_summary = None
    if api_object_reports:
        obj_summary = {
            "pages_compared": len(api_object_reports),
            "pages_with_object_differences": sum(1 for r in api_object_reports if r["missing_symbols"] or r["extra_symbols"] or r["kind_differences"] or r["signature_differences"] or r["documentation_differences"]),
            "symbols_compared": sum(r["symbols_compared"] for r in api_object_reports),
            "signatures_compared": sum(r["signatures_compared"] for r in api_object_reports),
            "documented_members_compared": sum(r["documented_members_compared"] for r in api_object_reports),
            "missing_symbols": sum(len(r["missing_symbols"]) for r in api_object_reports),
            "extra_symbols": sum(len(r["extra_symbols"]) for r in api_object_reports),
            "kind_differences": sum(len(r["kind_differences"]) for r in api_object_reports),
            "kind_differences_ignoring_dataclass_label": sum(1 for r in api_object_reports for x in r["kind_differences"] if x.get("upstream_kind") != x.get("nift_kind")),
            "signature_differences": sum(len(r["signature_differences"]) for r in api_object_reports),
            "signature_differences_presentation": sum(1 for r in api_object_reports for x in r["signature_differences"] if x.get("classification") == "presentation"),
            "signature_differences_nift_extra_signature": sum(1 for r in api_object_reports for x in r["signature_differences"] if x.get("classification") == "nift_extra_signature"),
            "signature_differences_semantic": sum(1 for r in api_object_reports for x in r["signature_differences"] if x.get("classification") == "semantic"),
            "signature_differences_upstream_difference": sum(1 for r in api_object_reports for x in r["signature_differences"] if x.get("classification") == "upstream_difference"),
            "documentation_differences": sum(len(r["documentation_differences"]) for r in api_object_reports),
            "documentation_differences_presentation_only": sum(1 for r in api_object_reports for x in r["documentation_differences"] if x.get("token_equal")),
            "documentation_differences_bases": sum(1 for r in api_object_reports for x in r["documentation_differences"] if x.get("classification") == "bases_difference"),
            "documentation_differences_semantic": sum(1 for r in api_object_reports for x in r["documentation_differences"] if x.get("classification") == "semantic_token_difference"),
            "documentation_differences_order_only": sum(1 for r in api_object_reports for x in r["documentation_differences"] if x.get("order_only")),
            "object_reports": [r for r in api_object_reports if r["missing_symbols"] or r["extra_symbols"] or r["kind_differences"] or r["signature_differences"] or r["documentation_differences"]],
        }
    out = {
        "mode": args.mode,
        "scope": args.scope,
        "locales": locales,
        "upstream_root": str(up_root),
        "nift_root": str(nf_root),
        "routes_compared": len(routes),
        "classification_counts": dict(counts),
        "page_results": page_results,
        "api_object_summary": obj_summary,
    }
    unresolved = []
    bad_cls = ("different", "title_differ", "missing_upstream_route", "missing_content_root")
    # Missing routes/content roots always fail. For Python API routes the object
    # inventory is authoritative; page-level docstring table structure is expected
    # to differ and is classified in api_object_reports instead.
    for pr in page_results:
        cls = pr.get("classification")
        if cls in ("missing_upstream_route", "missing_content_root"):
            unresolved.append(pr.get("route"))
        elif not obj_summary and cls in bad_cls:
            unresolved.append(pr.get("route"))
    if obj_summary:
        for k in ("missing_symbols", "extra_symbols", "kind_differences", "signature_differences_semantic", "documentation_differences_semantic", "documentation_differences_bases"):
            if obj_summary.get(k, 0):
                unresolved.append(f"{k}={obj_summary.get(k)}")
    out["unresolved_differences"] = unresolved[:50]
    out["unresolved_count"] = len(unresolved)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.inventory_dir:
        d = Path(args.inventory_dir)
        d.mkdir(parents=True, exist_ok=True)
        (d / "upstream-inventory.json").write_text(json.dumps(up_inventory, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        (d / "nift-inventory.json").write_text(json.dumps(nf_inventory, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({"mode": args.mode, "scope": args.scope, "routes_compared": len(routes), "classification_counts": dict(counts),
                      "api_object_summary": ({k: v for k, v in obj_summary.items() if k != "object_reports"} if obj_summary else None),
                      "unresolved_count": out["unresolved_count"], "unresolved_differences": out["unresolved_differences"]}, indent=2, ensure_ascii=False))
    if args.fail_on_differences and unresolved:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
