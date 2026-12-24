#!/usr/bin/env python3
"""Audit TypeScript MDX sources and built HTML for unresolved code/JSX expressions.

Permanent regression gate for source-derived examples such as the Twilio/Tracing
`importedRaw.replace(...)` attributes. Does not execute JavaScript.
"""
from __future__ import annotations
import argparse, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mdrender  # noqa: E402

CODE_ATTR_RE = re.compile(r"<Code\b[^>]*\bcode=\{([^}]*)\}", re.S)
BAD_OUTPUT = [
    re.compile(r"NIFTFENCE|NIFTBLOCK|NIFTPLACEHOLDER"),
    re.compile(r"<Code\b|code=\{"),
    re.compile(r"\{harnessWithCompute\.src\}|@ts-expect-error"),
    re.compile(r"\b(?:twilioBasicExample|cloudflareWorkers|twilioConnectExample)\.replace\(/"),
]


def audit_sources():
    errors = []
    docs = ROOT / "upstream/docs/src/content/docs"
    files = sorted(docs.rglob("*.mdx"))
    for p in files:
        text = p.read_text(encoding="utf-8")
        fence = None
        for line in text.splitlines():
            m = re.match(r" {0,3}(`{3,}|~{3,})(.*)$", line)
            if not m:
                continue
            if fence is None:
                fence = m.group(1)[0]
            elif m.group(1)[0] == fence:
                fence = None
        if fence is not None:
            errors.append(f"{p.relative_to(docs)}: unclosed code fence")
            continue
        r = mdrender.MDXRenderer(p, ROOT / "upstream")
        try:
            _, out, _ = r.render(text)
        except Exception as exc:
            errors.append(f"{p.relative_to(docs)}: render failed: {exc}")
            continue
        for rx in BAD_OUTPUT:
            if rx.search(out):
                errors.append(f"{p.relative_to(docs)}: unresolved output marker {rx.pattern}")
        for expr in CODE_ATTR_RE.findall(text):
            expr = expr.strip()
            if mdrender._BARE_CODE_EXPR_RE.fullmatch(expr):
                continue
            try:
                transformed = r.render_code_expression(expr)
            except Exception as exc:
                errors.append(f"{p.relative_to(docs)}: unsupported code expression {expr[:80]!r}: {exc}")
                continue
            if "@ts-expect-error" in transformed or "\nreplace(" in transformed:
                errors.append(f"{p.relative_to(docs)}: code transformation left raw marker")
    return files, errors


def audit_public(public: Path):
    errors = []
    files = sorted(public.rglob("*.html"))
    for p in files:
        raw = p.read_text(encoding="utf-8", errors="replace")
        for rx in BAD_OUTPUT:
            if rx.search(raw):
                errors.append(f"{p.relative_to(public)}: published output matched {rx.pattern}")
        if len(re.findall(r"<figure\b", raw)) != raw.count("</figure>"):
            errors.append(f"{p.relative_to(public)}: unbalanced figure markup")
        if raw.count("<pre") != raw.count("</pre>"):
            errors.append(f"{p.relative_to(public)}: unbalanced pre markup")
    return files, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", default=str(ROOT / "public"))
    args = ap.parse_args()
    src, e1 = audit_sources()
    pub, e2 = audit_public(Path(args.public))
    errors = e1 + e2
    report = {"mdx_files": len(src), "html_pages": len(pub), "errors": errors, "passed": not errors}
    print(__import__("json").dumps(report, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
