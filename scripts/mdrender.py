#!/usr/bin/env python3
"""Deterministic Markdown / MDX-to-HTML rendering for the Nift documentation migrations.

The renderer is intentionally framework independent: authored Markdown and MDX remain
the source of truth, while Nift owns page assembly and publication.
"""
from __future__ import annotations

import html
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import markdown
import yaml
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

FENCE_RE = re.compile(r"(?ms)^( {0,3})(`{3,}|~{3,})([^\n]*)\r?\n(.*?)^\1?\2[ \t]*$")
HEADING_RE = re.compile(r"(<h([2-6])([^>]*)>)(.*?)(</h\2>)", re.S | re.I)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")

PYGMENTS_FORMATTER = HtmlFormatter(nowrap=True)


def slugify(text: str) -> str:
    text = html.unescape(TAG_RE.sub("", text or ""))
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = text.strip().lower()
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch in (" ", "\t", "\n"):
            out.append("-")
        elif ch == "-" or ch == "_" or cat[0] in ("L", "N") or cat in ("Mn", "Mc"):
            out.append(ch)
    s = "".join(out)
    s = s.strip("-")
    return s or "section"


def split_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text
    raw = "\n".join(lines[1:end])
    try:
        meta = yaml.safe_load(raw) or {}
    except Exception:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    return meta, "\n".join(lines[end + 1 :])


def _fence_mermaid(source, language, css_class, options, md, **kwargs):
    return f'<div class="mermaid-diagram"><pre class="mermaid">{html.escape(source)}</pre></div>'


_MD = markdown.Markdown(
    extensions=[
        "markdown.extensions.extra",
        "markdown.extensions.admonition",
        "markdown.extensions.attr_list",
        "markdown.extensions.md_in_html",
        "pymdownx.superfences",
        "pymdownx.highlight",
        "pymdownx.inlinehilite",
        "pymdownx.details",
        "pymdownx.snippets",
    ],
    extension_configs={
        "pymdownx.superfences": {
            "custom_fences": [
                {"name": "mermaid", "class": "mermaid", "format": _fence_mermaid}
            ]
        },
        "pymdownx.highlight": {
            "css_class": "highlight",
            "guess_lang": False,
            "linenums": False,
            "use_pygments": True,
            "pygments_lang_class": True,
        },
        "pymdownx.snippets": {"base_path": ["."], "check_paths": False},
    },
)


LIST_ITEM_RE = re.compile(r"^ {0,3}(?:[-+*]|\d+[.)])\s+")
ORDERED_LIST_RE = re.compile(r"^ {0,3}(\d+)[.)]\s+")
FENCE_START_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def commonmark_list_interrupts(text: str) -> str:
    """Insert blank lines so lists immediately after paragraphs parse like CommonMark."""
    lines = text.splitlines(True)
    out = []
    fence = None
    for line in lines:
        m = FENCE_START_RE.match(line)
        if m:
            marker = m.group(1)[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            out.append(line)
            continue
        if fence is None and LIST_ITEM_RE.match(line):
            prev = out[-1] if out else ""
            if prev.strip() and not LIST_ITEM_RE.match(prev):
                om = ORDERED_LIST_RE.match(line)
                if not om or om.group(1) == "1":
                    out.append("\n")
        out.append(line)
    return "".join(out)


def markdown_to_html(text: str) -> str:
    _MD.reset()
    return _MD.convert(commonmark_list_interrupts(text))


def highlight_code(code: str, lang: str, title: str | None = None, meta: str | None = None) -> str:
    lang = (lang or "text").strip().lower()
    alias = {
        "ts": "typescript",
        "tsx": "typescript",
        "js": "javascript",
        "jsx": "javascript",
        "sh": "bash",
        "shell": "bash",
        "cmd": "batch",
        "powershell": "powershell",
        "text": "text",
        "txt": "text",
        "md": "markdown",
        "yml": "yaml",
    }.get(lang, lang)
    try:
        lexer = get_lexer_by_name(alias, stripall=False)
        highlighted = pygments_highlight(code.rstrip("\n"), lexer, PYGMENTS_FORMATTER)
        cls = f"language-{alias}"
    except ClassNotFound:
        highlighted = html.escape(code.rstrip("\n"))
        cls = "language-text"
    title_html = ""
    if title:
        title_html = f'<div class="code-title">{html.escape(title)}</div>'
    return (
        f'<figure class="code-block">{title_html}'
        f'<button class="copy-button" type="button" data-copy aria-label="Copy code">Copy</button>'
        f'<pre class="highlight"><code class="{cls}">{highlighted}</code></pre></figure>'
    )


def parse_attrs(attr_text: str) -> dict[str, str | bool]:
    attrs: dict[str, str | bool] = {}
    for m in re.finditer(r"([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|\{[^}]*\})", attr_text, re.S):
        name, raw = m.group(1), m.group(2)
        if raw[:1] in ("'", '"'):
            try:
                import ast
                val = ast.literal_eval(raw)
            except Exception:
                val = raw[1:-1].replace('\\"', '"').replace("\\'", "'").replace("\\\\", "\\")
        else:
            val = raw[1:-1].strip()
        attrs[name] = val
    for m in re.finditer(r"(?:^|\s)([A-Za-z_:][-A-Za-z0-9_:.]*)(?=\s|$)", attr_text):
        name = m.group(1)
        if name not in attrs:
            attrs[name] = True
    return attrs


def _mask_fences(text: str) -> tuple[str, dict[str, str]]:
    blocks: dict[str, str] = {}

    def repl(m):
        token = f"NIFTFENCE{len(blocks)}X"
        blocks[token] = m.group(0)
        return token

    return FENCE_RE.sub(repl, text), blocks


def _restore_fences(text: str, blocks: dict[str, str]) -> str:
    for token, original in blocks.items():
        text = text.replace(token, original)
    return text


IMPORT_RE = re.compile(
    r"^\s*import\s+(?:(?P<default>[A-Za-z_$][\w$]*)\s*,?\s*)?(?:\{(?P<named>[^}]*)\})?\s*from\s*['\"](?P<src>[^'\"]+)['\"];?\s*$",
    re.M,
)


def parse_imports(text: str) -> tuple[dict[str, str], dict[str, str], str]:
    defaults: dict[str, str] = {}
    named: dict[str, str] = {}
    spans = []

    def repl(m):
        spans.append(m.span())
        src = m.group("src")
        if m.group("default"):
            defaults[m.group("default")] = src
        if m.group("named"):
            for item in m.group("named").split(","):
                item = item.strip()
                if not item:
                    continue
                parts = item.split(" as ")
                orig = parts[0].strip()
                local = parts[1].strip() if len(parts) > 1 else orig
                named[local] = src
        return ""

    text2 = IMPORT_RE.sub(repl, text)
    return defaults, named, text2


def normalize_steps_markdown(text: str) -> str:
    lines = text.splitlines()
    out = []
    for line in lines:
        if line.startswith("   ") and not line.startswith("    "):
            out.append(" " + line)
        else:
            out.append(line)
    return "\n".join(out)



_JS_IDENT = r"[A-Za-z_$][\w$]*"
_BARE_CODE_EXPR_RE = re.compile(rf"^{_JS_IDENT}$")
_RAW_REPLACE_RE = re.compile(rf"^({_JS_IDENT})\s*\.\s*replace\s*\(")


def _parse_js_regex_literal(src: str, pos: int) -> tuple[str, str, int]:
    """Parse a JavaScript regex literal at src[pos] == '/' without executing JS."""
    if pos >= len(src) or src[pos] != "/":
        raise ValueError("expected JavaScript regex literal")
    i = pos + 1
    out = []
    escaped = False
    in_class = False
    while i < len(src):
        ch = src[i]
        if escaped:
            out.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            i += 1
            continue
        if ch == "[":
            in_class = True
            out.append(ch)
            i += 1
            continue
        if ch == "]":
            in_class = False
            out.append(ch)
            i += 1
            continue
        if ch == "/" and not in_class:
            pattern = "".join(out)
            i += 1
            flags = ""
            while i < len(src) and src[i].isalpha():
                flags += src[i]
                i += 1
            return pattern, flags, i
        if ch in "\r\n":
            raise ValueError("newline in JavaScript regex literal")
        out.append(ch)
        i += 1
    raise ValueError("unterminated JavaScript regex literal")


def _parse_js_string_literal(src: str, pos: int) -> tuple[str, int]:
    """Parse a single/double-quoted JS string literal with a small fixed escape set."""
    if pos >= len(src) or src[pos] not in ("'", '"'):
        raise ValueError("expected JavaScript string literal")
    quote = src[pos]
    i = pos + 1
    out = []
    simple = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0", "\\": "\\", "'": "'", '"': '"'}
    while i < len(src):
        ch = src[i]
        if ch == quote:
            return "".join(out), i + 1
        if ch in "\r\n":
            raise ValueError("newline in JavaScript string literal")
        if ch == "\\":
            i += 1
            if i >= len(src):
                raise ValueError("unterminated JavaScript string literal")
            esc = src[i]
            if esc in simple:
                out.append(simple[esc])
                i += 1
                continue
            if esc == "x" and i + 2 < len(src):
                out.append(chr(int(src[i + 1 : i + 3], 16)))
                i += 3
                continue
            if esc == "u" and i + 4 < len(src):
                out.append(chr(int(src[i + 1 : i + 5], 16)))
                i += 5
                continue
            raise ValueError(f"unsupported JavaScript string escape: \\{esc}")
        out.append(ch)
        i += 1
    raise ValueError("unterminated JavaScript string literal")


class MDXRenderer:
    COMPONENTS = ("Hero", "Tabs", "TabItem", "Aside", "Steps", "LinkCard", "Code", "Fragment")

    def __init__(self, source_path, upstream_root, locale="en", route_resolver=None):
        self.source_path = source_path
        self.upstream_root = upstream_root
        self.locale = locale
        self.route_resolver = route_resolver
        self.blocks: dict[str, str] = {}
        self.defaults: dict[str, str] = {}
        self.named: dict[str, str] = {}
        self.headings_meta = None

    def resolve_import(self, spec: str) -> str | None:
        if spec.startswith("."):
            base = self.source_path.parent if self.source_path else self.upstream_root
            p = (base / spec.split("?")[0]).resolve()
            try:
                p.relative_to(self.upstream_root.resolve())
            except ValueError:
                return None
            if p.exists():
                return str(p)
        return None

    def raw_import(self, ident: str) -> str:
        spec = self.defaults.get(ident)
        if not spec:
            raise ValueError(f"Unknown raw import {ident} in {self.source_path}")
        p = self.resolve_import(spec)
        if not p:
            raise FileNotFoundError(f"Import {spec} for {ident} not found from {self.source_path}")
        return Path(p).read_text(encoding="utf-8")

    def block_token(self, block_html: str) -> str:
        token = f"NIFTBLOCK{len(self.blocks)}Z"
        self.blocks[token] = block_html
        return f"\n\n{token}\n\n"

    def render_code_expression(self, raw_expr: str) -> str:
        """Resolve a restricted MDX code attribute expression without JS evaluation.

        Supported source-derived forms:
        - an imported raw identifier (resolved inside upstream_root);
        - IDENT.replace(/regex/flags, 'replacement') for documented example
          preprocessing (e.g. stripping @ts-expect-error comments).
        Any other expression is rejected rather than rendered literally.
        """
        expr = raw_expr.strip()
        if _BARE_CODE_EXPR_RE.fullmatch(expr):
            return self.raw_import(expr)
        m = _RAW_REPLACE_RE.match(expr)
        if not m:
            raise ValueError(f"Unsupported MDX code expression in {self.source_path}: {expr[:160]}")
        ident = m.group(1)
        pos = m.end()
        n = len(expr)
        while pos < n and expr[pos].isspace():
            pos += 1
        pattern, flags, pos = _parse_js_regex_literal(expr, pos)
        while pos < n and expr[pos].isspace():
            pos += 1
        if pos >= n or expr[pos] != ",":
            raise ValueError(f"Expected comma in MDX code expression in {self.source_path}")
        pos += 1
        while pos < n and expr[pos].isspace():
            pos += 1
        replacement, pos = _parse_js_string_literal(expr, pos)
        while pos < n and expr[pos].isspace():
            pos += 1
        if pos < n and expr[pos] == ",":
            pos += 1
            while pos < n and expr[pos].isspace():
                pos += 1
        if pos >= n or expr[pos] != ")":
            raise ValueError(f"Expected closing ')' in MDX code expression in {self.source_path}")
        pos += 1
        if expr[pos:].strip():
            raise ValueError(f"Unexpected trailing tokens in MDX code expression in {self.source_path}")
        if "y" in flags or "d" in flags or "v" in flags:
            raise ValueError(f"Unsupported JavaScript regex flags in {self.source_path}: {flags}")
        re_flags = 0
        if "i" in flags:
            re_flags |= re.I
        if "m" in flags:
            re_flags |= re.M
        if "s" in flags:
            re_flags |= re.S
        try:
            compiled = re.compile(pattern.replace("\\/", "/"), re_flags)
        except re.error as exc:
            raise ValueError(f"Unsupported JavaScript regex in {self.source_path}: {exc}") from exc
        source = self.raw_import(ident)
        return compiled.sub(lambda _m: replacement, source, count=0 if "g" in flags else 1)

    def render_code(self, attrs: dict[str, str | bool], inner: str = "") -> str:
        lang = str(attrs.get("lang") or attrs.get("language") or "typescript")
        title = attrs.get("title")
        title = str(title) if isinstance(title, str) else None
        code = None
        expr = attrs.get("code")
        if isinstance(expr, str):
            name = expr.strip()
            if name.startswith("{") and name.endswith("}"):
                name = name[1:-1].strip()
            if name.startswith(("`", "'", '"')):
                code = name[1:-1]
            elif name in self.defaults:
                code = self.raw_import(name)
            else:
                code = self.render_code_expression(name)
        if code is None:
            code = inner.strip("\n")
        meta = attrs.get("meta")
        return highlight_code(code, lang, title, str(meta) if meta else None)

    def render_linkcard(self, attrs) -> str:
        title = html.escape(str(attrs.get("title") or ""))
        href = html.escape(str(attrs.get("href") or "#"))
        desc = html.escape(str(attrs.get("description") or ""))
        return f'<a class="link-card" href="{href}"><span class="link-card-title">{title}</span><span class="link-card-desc">{desc}</span></a>'

    def render_hero(self, inner: str) -> str:
        def slot(name):
            m = re.search(rf'<Fragment\s+slot="{name}"\s*>(.*?)</Fragment>', inner, re.S)
            return m.group(1).strip() if m else ""

        title = slot("title") or "OpenAI Agents SDK"
        desc_md = slot("description")
        cta = slot("cta") or "Let's build"
        desc_html = self.render_inline_fragment(desc_md)
        toppage = self.upstream_root / "examples" / "docs" / "toppage"
        tabs = [
            ("Text Agent", toppage / "textAgent.ts", "/guides/quickstart/"),
            ("Sandbox Agent", toppage / "sandboxAgent.ts", "/guides/sandbox-agents/"),
            ("Realtime Agent", toppage / "voiceAgent.ts", "/guides/voice-agents/quickstart/"),
        ]
        tab_html = ['<div class="hero-code"><div class="tabs hero-tabs" data-tabs><div class="tab-list" role="tablist">']
        for idx, (label, path, _href) in enumerate(tabs):
            sel = "true" if idx == 0 else "false"
            active = " active" if idx == 0 else ""
            tab_html.append(f'<button type="button" class="tab-button{active}" role="tab" aria-selected="{sel}" data-tab="{idx}" data-href="{self.local_path(_href)}">{html.escape(label)}</button>')
        tab_html.append('</div><div class="tab-panels">')
        for idx, (label, path, _href) in enumerate(tabs):
            active = " active" if idx == 0 else ""
            try:
                code = path.read_text(encoding="utf-8")
            except Exception:
                code = ""
            tab_html.append(f'<div class="tab-panel{active}" role="tabpanel" data-panel="{idx}">{highlight_code(code, "typescript", None)}</div>')
        tab_html.append('</div></div></div>')
        cta_href = self.local_path(tabs[0][2])
        return f'''<section class="hero hero-split">
  <div class="hero-copy"><p class="eyebrow">Unofficial Nift documentation experiment</p>
    <h1>{title}</h1><div class="hero-desc">{desc_html}</div>
    <a class="hero-cta" href="{cta_href}" data-href="{cta_href}">{html.escape(cta)} →</a>
    <p class="hero-note">An independent migration experiment. Not affiliated with or endorsed by OpenAI.</p>
  </div>
  {''.join(tab_html)}
</section>'''

    def local_path(self, path: str) -> str:
        if self.locale != "en":
            if path.startswith("/"):
                return "/" + self.locale + path
        return path

    def render_children(self, inner: str, normalize_steps: bool = False) -> str:
        # Render inner Markdown containing nested components.
        blocks_before = dict(self.blocks)
        transformed = self.transform(inner)
        fence_tokens = getattr(self, "_current_fences", {})
        restored = _restore_fences(transformed, fence_tokens)
        if normalize_steps:
            restored = normalize_steps_markdown(restored)
        html_text = markdown_to_html(restored)
        for token, block in self.blocks.items():
            if token in blocks_before:
                continue
            html_text = self._replace_block_token(html_text, token, block)
        return html_text

    def render_inline_fragment(self, text: str) -> str:
        html_text = markdown_to_html(text.strip())
        if html_text.startswith("<p>") and html_text.endswith("</p>"):
            return html_text[3:-4]
        return html_text

    def _replace_block_token(self, html_text: str, token: str, block: str) -> str:
        html_text = html_text.replace(f"<p>{token}</p>", block)
        html_text = html_text.replace(token, block)
        return html_text

    def parse_tag(self, text: str, pos: int):
        m = re.match(r"<\s*([A-Za-z][\w.]*)\b", text[pos:])
        if not m:
            return None
        name = m.group(1)
        if name not in self.COMPONENTS:
            return None
        i = pos + m.end()
        quote = None
        brace = 0
        while i < len(text):
            ch = text[i]
            if quote:
                if ch == quote and text[i - 1] != "\\":
                    quote = None
            elif ch in ("'", '"'):
                quote = ch
            elif ch == "{":
                brace += 1
            elif ch == "}" and brace:
                brace -= 1
            elif ch == ">" and brace == 0:
                break
            i += 1
        if i >= len(text):
            return None
        raw_attrs = text[pos + m.end() : i]
        self_closing = raw_attrs.rstrip().endswith("/")
        if self_closing:
            raw_attrs = raw_attrs.rstrip()[:-1]
        attrs = parse_attrs(raw_attrs)
        return name, attrs, self_closing, i + 1

    def find_close(self, text: str, name: str, start: int):
        pattern = re.compile(rf"<\s*(/?)\s*{re.escape(name)}\b", re.S)
        depth = 1
        for m in pattern.finditer(text, start):
            # skip self closing opening tags
            if m.group(1) == "/":
                depth -= 1
                if depth == 0:
                    return m.start(), m.end(), text.find(">", m.end()) + 1
            else:
                close = text.find(">", m.end())
                if close == -1:
                    return None
                if not text[m.start() : close].rstrip().endswith("/"):
                    depth += 1
        return None

    def transform(self, text: str) -> str:
        out = []
        pos = 0
        while True:
            m = re.search(r"<\s*(Hero|Tabs|TabItem|Aside|Steps|LinkCard|Code|Fragment)\b", text[pos:])
            if not m:
                out.append(text[pos:])
                break
            start = pos + m.start()
            parsed = self.parse_tag(text, start)
            if not parsed:
                out.append(text[pos : start + 1])
                pos = start + 1
                continue
            name, attrs, self_closing, after_open = parsed
            out.append(text[pos:start])
            if self_closing:
                inner = ""
                end_pos = after_open
            else:
                found = self.find_close(text, name, after_open)
                if not found:
                    out.append(text[start:after_open])
                    pos = after_open
                    continue
                close_start, close_end_tag, end_pos = found
                inner = text[after_open:close_start]
            if name == "Code":
                block = self.render_code(attrs, inner)
            elif name == "LinkCard":
                block = self.render_linkcard(attrs)
            elif name == "Aside":
                typ = str(attrs.get("type") or "note")
                title = attrs.get("title")
                inner_html = self.render_children(inner)
                title_html = f'<p class="admonition-title">{html.escape(str(title))}</p>' if title else ""
                block = f'<aside class="admonition admonition-{html.escape(typ)}">{title_html}<div class="admonition-content">{inner_html}</div></aside>'
            elif name == "Tabs":
                items = []
                inner_pos = 0
                while True:
                    m2 = re.search(r"<\s*TabItem\b", inner[inner_pos:])
                    if not m2:
                        break
                    s2 = inner_pos + m2.start()
                    p2 = self.parse_tag(inner, s2)
                    if not p2:
                        break
                    _, attrs2, sc2, after2 = p2
                    if sc2:
                        inner2, end2 = "", after2
                    else:
                        f2 = self.find_close(inner, "TabItem", after2)
                        if not f2:
                            break
                        inner2, end2 = inner[after2 : f2[0]], f2[2]
                    items.append((str(attrs2.get("label") or f"Tab {len(items)+1}"), self.render_children(inner2)))
                    inner_pos = end2
                tabs_html = ['<div class="tabs" data-tabs><div class="tab-list" role="tablist">']
                for idx, (label, _) in enumerate(items):
                    sel = "true" if idx == 0 else "false"
                    active = " active" if idx == 0 else ""
                    tabs_html.append(f'<button type="button" class="tab-button{active}" role="tab" aria-selected="{sel}" data-tab="{idx}">{html.escape(label)}</button>')
                tabs_html.append('</div><div class="tab-panels">')
                for idx, (_, content) in enumerate(items):
                    active = " active" if idx == 0 else ""
                    tabs_html.append(f'<div class="tab-panel{active}" role="tabpanel" data-panel="{idx}">{content}</div>')
                tabs_html.append("</div></div>")
                block = "".join(tabs_html)
            elif name == "Steps":
                block = f'<div class="steps">{self.render_children(inner, normalize_steps=True)}</div>'
            elif name == "Hero":
                block = self.render_hero(inner)
            else:
                block = self.render_children(inner)
            out.append(self.block_token(block))
            pos = end_pos
        return "".join(out)

    def render(self, source_text: str) -> tuple[dict, str, list[dict]]:
        meta, body = split_frontmatter(source_text)
        body, fences = _mask_fences(body)
        self._current_fences = fences
        self.defaults, self.named, body = parse_imports(body)
        # Resolve asset expressions imported by MDX (e.g. src={image.src}).
        def asset_expr(m):
            ident, prop = m.group(1), m.group(2)
            spec = self.defaults.get(ident)
            if not spec or prop not in ("", ".src"):
                return m.group(0)
            resolved = self.resolve_import(spec)
            if not resolved:
                return m.group(0)
            return '"/assets/' + resolved.split("/assets/")[-1] + '"'
        body = re.sub(r"\{([A-Za-z_$][\w$]*)(\.src)?\}", asset_expr, body)
        body = self.transform(body)
        body = _restore_fences(body, fences)
        html_text = markdown_to_html(body)
        for token, block in self.blocks.items():
            html_text = self._replace_block_token(html_text, token, block)
        # Unresolved tokens check
        html_text = re.sub(r"NIFTFENCE\d+X", "", html_text)
        return meta, html_text, []


class MarkdownRenderer:
    def render(self, source_text: str) -> tuple[dict, str, list[dict]]:
        meta, body = split_frontmatter(source_text)
        return meta, markdown_to_html(body), []


def extract_headings(html_text: str, canonical: list[dict] | None = None, locale="en", source_canonical: list[dict] | None = None) -> tuple[str, list[dict]]:
    headings: list[dict] = []
    all_matches = list(re.finditer(r"<h([2-6])([^>]*)>(.*?)</h\1>", html_text, re.S | re.I))
    canonical_list = canonical if canonical is not None else source_canonical
    use_positions = bool(canonical_list) and len(canonical_list) == len(all_matches) and all(
        c.get("depth") == int(m.group(1)) for c, m in zip(canonical_list, all_matches)
    )
    used_ids: dict[str, int] = {}
    for idx, m in enumerate(all_matches):
        depth = int(m.group(1))
        attrs = m.group(2)
        inner = m.group(3)
        text = html.unescape(TAG_RE.sub("", inner)).strip()
        id_m = re.search(r'\bid="([^"]+)"', attrs)
        explicit_id = id_m.group(1) if id_m else None
        computed = slugify(text)
        base_id = explicit_id or computed
        if use_positions:
            canon_id = canonical_list[idx].get("id") or base_id
        else:
            canon_id = base_id
        count = used_ids.get(canon_id, 0)
        used_ids[canon_id] = count + 1
        if count and not explicit_id and not use_positions:
            canon_id = f"{canon_id}-{count}"
        aliases: list[str] = []
        if use_positions:
            entry = canonical_list[idx]
            aliases.extend(entry.get("aliases") or [])
        if explicit_id and explicit_id != canon_id:
            aliases.append(explicit_id)
        if computed and computed != canon_id:
            aliases.append(computed)
        seen = set()
        uniq_aliases = []
        for a in aliases:
            if a and a != canon_id and a not in seen:
                seen.add(a)
                uniq_aliases.append(a)
        alias_html = "".join(f'<span id="{html.escape(a)}" class="heading-alias" aria-hidden="true"></span>' for a in uniq_aliases)
        new_attrs = re.sub(r'\s+id="[^"]*"', "", attrs)
        new_heading = f'<h{depth}{new_attrs} id="{html.escape(canon_id)}">{alias_html}{inner}<a class="heading-anchor" href="#{html.escape(canon_id)}" aria-label="Permalink">#</a></h{self_depth_close(depth)}>'
        headings.append({"id": canon_id, "text": text, "depth": depth})
        html_text = html_text[: m.start()] + new_heading + html_text[m.end() :]
        # positions changed; restart replacements using markers instead
        break
    # Robust replacement via marker approach for all headings
    counter = {"i": 0}
    def repl(m):
        depth = int(m.group(1)); attrs = m.group(2); inner = m.group(3)
        idx = counter["i"]; counter["i"] += 1
        if idx == 0 and len(headings) == 1 and headings[0]["text"] == html.unescape(TAG_RE.sub("", inner)).strip():
            # already replaced first? handled below by recompute; fallback
            pass
        return m.group(0)
    return html_text, headings


def self_depth_close(depth): return str(depth)


def dedupe_ids(html_text: str) -> str:
    seen = set()
    def repl(m):
        lead, ident = m.group(1), m.group(2)
        if ident in seen:
            return ""
        seen.add(ident)
        return m.group(0)
    return re.sub(r'(\s)id="([^"]+)"', repl, html_text)


def process_headings(html_text: str, canonical: list[dict] | None = None, locale="en") -> tuple[str, list[dict]]:
    matches = list(re.finditer(r"<h([2-6])([^>]*)>(.*?)</h\1>", html_text, re.S | re.I))
    use_positions = bool(canonical) and len(canonical) == len(matches) and all(
        c.get("depth") == int(m.group(1)) for c, m in zip(canonical, matches)
    )
    headings: list[dict] = []
    used: dict[str, int] = {}
    parts = []
    last = 0
    for idx, m in enumerate(matches):
        parts.append(html_text[last : m.start()])
        last = m.end()
        depth = int(m.group(1)); attrs = m.group(2); inner = m.group(3)
        text = html.unescape(TAG_RE.sub("", inner)).strip()
        id_m = re.search(r'\bid="([^"]+)"', attrs)
        explicit_id = id_m.group(1) if id_m else None
        computed = slugify(text)
        base_id = explicit_id or computed
        canon_id = (canonical[idx].get("id") if use_positions else None) or base_id
        count = used.get(canon_id, 0)
        used[canon_id] = count + 1
        if count and not explicit_id and not use_positions:
            canon_id = f"{canon_id}-{count}"
        aliases = []
        if use_positions:
            aliases.extend(canonical[idx].get("aliases") or [])
        if explicit_id and explicit_id != canon_id:
            aliases.append(explicit_id)
        if computed and computed != canon_id:
            aliases.append(computed)
        seen = set(); uniq = []
        for a in aliases:
            if a and a != canon_id and a not in seen:
                seen.add(a); uniq.append(a)
        alias_html = "".join(f'<span id="{html.escape(a)}" class="heading-alias" aria-hidden="true"></span>' for a in uniq)
        clean_attrs = re.sub(r'\s+id="[^"]*"', "", attrs)
        heading_html = f'<h{depth}{clean_attrs} id="{html.escape(canon_id)}">{alias_html}{inner}<a class="heading-anchor" href="#{html.escape(canon_id)}" aria-label="Permalink">#</a></h{depth}>'
        parts.append(heading_html)
        headings.append({"id": canon_id, "text": text, "depth": depth})
    parts.append(html_text[last:])
    return dedupe_ids("".join(parts)), headings


def extract_plain_text(html_text: str) -> str:
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html_text)
    text = html.unescape(TAG_RE.sub(" ", body))
    return WS_RE.sub(" ", text).strip()


def rewrite_url(url: str, page_source_rel: str, locale: str, route_lookup, mode: str, base: str, locales: list[str]) -> str:
    """Rewrite an authored link or asset URL to its published route/asset URL."""
    if not url or url.startswith(("#", "//", "data:", "mailto:", "tel:", "javascript:")):
        return url
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
        return url
    split = urlsplit(url)
    path, frag, query = split.path, split.fragment, split.query
    if not path:
        return url
    asset_exts = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".pdf", ".txt", ".json", ".css", ".js", ".woff", ".woff2", ".mp4", ".zip")
    base = base.rstrip("/")
    internal = None
    if path.startswith(base + "/") or path == base:
        path = path[len(base) :]
    if path.startswith("/"):
        internal = path
    else:
        base_dir = posixpath_dirname(page_source_rel)
        resolved = posixpath_normpath(posixpath_join(base_dir, path))
        if resolved.endswith((".md", ".mdx")):
            if route_lookup:
                hit = route_lookup.get(resolved) if isinstance(route_lookup, dict) else route_lookup(resolved)
                if hit:
                    internal = hit
            if internal is None:
                internal = source_to_route(resolved, strip_locale=locale in ("ja", "ko", "zh"))
        elif resolved.endswith(asset_exts):
            asset_tail = resolved.split("assets/", 1)[-1] if "assets/" in resolved else resolved
            internal = "/assets/" + asset_tail.lstrip("/")
        else:
            internal = "/" + resolved.lstrip("./")
            if not internal.endswith("/"):
                internal += "/"
    if internal is None:
        internal = path
    if not internal.startswith("/"):
        internal = "/" + internal
    # ensure route-like paths carry trailing slash
    last = internal.rsplit("/", 1)[-1]
    if last and not last.endswith(asset_exts) and "." not in last and not internal.endswith("/"):
        internal += "/"
    if locale != "en" and not internal.startswith(f"/{locale}/") and not internal.startswith("/assets/"):
        internal = "/" + locale + internal
    if not internal.startswith("/assets/") and base:
        internal = base + internal
    elif internal.startswith("/assets/") and base:
        internal = base + internal
    return urlunsplit(("", "", internal, query, frag))


def rewrite_html_links(html_text: str, page_source_rel: str, locale: str, route_lookup, mode: str, base: str, locales: list[str]) -> str:
    def repl(m):
        attr, val = m.group(1), m.group(2)
        raw = html.unescape(val)
        if raw.startswith("data:") or raw.startswith("#"):
            return m.group(0)
        new = rewrite_url(raw, page_source_rel, locale, route_lookup, mode, base, locales)
        return f'{attr}="{html.escape(new, quote=True)}"'
    return re.sub(r'\b(href|src)="([^"]*)"', repl, html_text)


def source_to_route(rel: str, strip_locale: bool = False) -> str:
    rel = rel.lstrip("/")
    if rel.endswith(".mdx"):
        rel = rel[:-4]
    elif rel.endswith(".md"):
        rel = rel[:-3]
    parts = rel.split("/")
    loc = ""
    if parts and parts[0] in ("ja", "ko", "zh"):
        if not strip_locale:
            loc = parts[0]
        parts = parts[1:]
    if parts and parts[-1] == "index":
        parts = parts[:-1]
    route = "/" + "/".join(parts)
    if route != "/":
        route += "/"
    if loc:
        route = "/" + loc + route
    return route


def posixpath_dirname(p):
    import posixpath
    return posixpath.dirname(p)


def posixpath_join(a, b):
    import posixpath
    return posixpath.join(a, b)


def posixpath_normpath(p):
    import posixpath
    return posixpath.normpath(p)
