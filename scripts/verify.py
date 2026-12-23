#!/usr/bin/env python3
"""Functional verification for the Nift documentation migration."""
from __future__ import annotations
import argparse, json, re, sys, time, urllib.parse
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg

PUBLIC = cfg.PUBLIC
GEN = cfg.GENERATED
BASE = cfg.BASE
LOCALES = cfg.LOCALES

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
DESC_RE = re.compile(r'<meta[^>]+name="description"[^>]*content="([^"]*)"', re.I)
CANON_RE = re.compile(r'<link[^>]+rel="canonical"[^>]*href="([^"]*)"', re.I)
LANG_RE = re.compile(r'<html[^>]+lang="([^"]+)"', re.I)
H1_RE = re.compile(r"<h1[\s>]", re.I)
ID_RE = re.compile(r'\bid="([^"]+)"')
LINK_RE = re.compile(r'\b(?:href|src)="([^"]+)"')
WS_RE = re.compile(r"\s+")


def strip_html(s):
    return WS_RE.sub(" ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def rec_get(r, key):
    if isinstance(r, list):
        idx = {"t": 0, "u": 1, "h": 2, "x": 3}.get(key)
        return r[idx] if idx is not None and idx < len(r) else ""
    return r.get(key, "")


def route_from_file(path: Path) -> str:
    rel = path.relative_to(PUBLIC).as_posix()
    if rel.endswith("index.html"):
        r = "/" + rel[: -len("index.html")]
    else:
        r = "/" + rel
    return r


def file_for_url(url_path: str) -> Path | None:
    p = url_path
    if p.startswith(BASE + "/"):
        p = p[len(BASE) :]
    elif p == BASE:
        p = "/"
    if not p.startswith("/"):
        p = "/" + p
    if p.startswith("/assets/") or p.startswith("/search/"):
        return PUBLIC / p.lstrip("/")
    if p.endswith(".html"):
        cand = PUBLIC / p.lstrip("/")
        return cand if cand.exists() else None
    rel = p.lstrip("/")
    if rel == "":
        return PUBLIC / "index.html"
    if not rel.endswith("/"):
        cand = PUBLIC / rel / "index.html"
        if cand.exists():
            return cand
        cand2 = PUBLIC / rel
        return cand2 if cand2.exists() else None
    cand = PUBLIC / rel.rstrip("/") / "index.html"
    if cand.exists():
        return cand
    cand2 = PUBLIC / (rel.rstrip("/") + ".html")
    return cand2 if cand2.exists() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(ROOT / "investigation" / "verification-report.json"))
    ap.add_argument("--skip-links", action="store_true")
    ap.add_argument("--sample-links", type=int, default=0, help="verify links for N evenly spaced pages (0=all)")
    args = ap.parse_args()
    t0 = time.perf_counter()
    issues = []
    warnings = []
    report = {"project": cfg.PROJECT, "variant": cfg.VARIANT, "base": BASE, "checks": {}}
    html_files = sorted(PUBLIC.rglob("*.html"))
    routes = sorted(route_from_file(p) for p in html_files)
    report["html_pages"] = len(html_files)

    # Route inventory
    baseline = ROOT / "baseline" / "routes.txt"
    if baseline.exists():
        def norm_route(r):
            r = "/" + r.lstrip("/")
            if r.endswith("/index.html"):
                return r[: -len("index.html")]
            return r
        expected = sorted(norm_route(l.strip()) for l in baseline.read_text().splitlines() if l.strip())
        missing = sorted(set(expected) - set(routes))
        extra = sorted(set(routes) - set(expected))
        report["checks"]["routes"] = {"expected": len(expected), "actual": len(routes), "missing": len(missing), "extra": len(extra)}
        if missing: issues.append(f"missing routes: {missing[:10]}")
        if extra: issues.append(f"unexpected routes: {extra[:10]}")
    else:
        report["checks"]["routes"] = {"actual": len(routes), "baseline": None}
        warnings.append("baseline/routes.txt not present; route parity not checked")

    # Per-page checks
    id_cache = {}
    page_meta = {}
    bad = Counter()
    for idx, hp in enumerate(html_files):
        raw = hp.read_text(encoding="utf-8", errors="replace")
        rel_route = route_from_file(hp)
        reasons = []
        if len(raw) < 100:
            reasons.append("too-short")
        title_m = TITLE_RE.search(raw)
        if not title_m or not title_m.group(1).strip():
            reasons.append("missing-title")
        desc_m = DESC_RE.search(raw)
        if not desc_m:
            reasons.append("missing-description")
        canon_m = CANON_RE.search(raw)
        if not canon_m or not canon_m.group(1).startswith("http"):
            reasons.append("bad-canonical")
        lang_m = LANG_RE.search(raw)
        if not lang_m:
            reasons.append("missing-lang")
        if len(H1_RE.findall(raw)) != 1:
            reasons.append(f"h1-count-{len(H1_RE.findall(raw))}")
        if "NIFTBLOCK" in raw or "NIFTFENCE" in raw or "$[" in raw or "NIFTPLACEHOLDER" in raw:
            reasons.append("unresolved-placeholder")
        if "undefined" in raw and "Passing a list property as <code>undefined</code>" not in raw:
            pass
        if "href=\"/openai-agents-js/assets/" in raw:
            pass
        # asset references exist
        for m in re.finditer(r'(?:href|src)="(/openai-agents-js/assets/[^"?#]+)', raw):
            if not (PUBLIC / "assets" / m.group(1).split("/assets/", 1)[1]).exists():
                reasons.append("missing-asset")
                break
        ids = ID_RE.findall(raw)
        dup = [x for x, c in Counter(ids).items() if c > 1]
        if dup:
            reasons.append("duplicate-id")
        # meta for later checks
        txt = strip_html(re.search(r"<article[^>]*>(.*?)</article>", raw, re.S).group(1) if re.search(r"<article[^>]*>(.*?)</article>", raw, re.S) else raw)
        page_meta[hp] = {
            "route": rel_route, "title": title_m.group(1).strip() if title_m else "",
            "lang": lang_m.group(1) if lang_m else "", "ids": set(ids), "text_len": len(txt),
            "canonical": canon_m.group(1) if canon_m else "", "has_code": "<pre" in raw,
            "locale": (rel_route.split("/")[1] if rel_route.split("/")[1:2] and rel_route.split("/")[1] in ("ja", "ko", "zh") else "en"),
        }
        if reasons:
            for r in reasons:
                bad[r] += 1
            if len(issues) < 40:
                issues.append(f"{rel_route}: {', '.join(reasons)}")
        id_cache[hp] = page_meta[hp]["ids"]

    report["checks"]["page_structure"] = {"issues": dict(bad), "checked": len(html_files)}
    if bad:
        warnings.append(f"page structure issues: {dict(bad)}")

    # Locale coverage and heading canonical identifiers
    fam = Counter()
    for hp, meta in page_meta.items():
        r = meta["route"]
        loc = meta["locale"]
        rest = r
        if loc != "en":
            rest = "/" + "/".join(r.strip("/").split("/")[1:]) + ("/" if r.endswith("/") else "")
        if rest == "/404.html":
            continue
        if cfg.MODE == "js":
            f = "api" if rest.startswith("/openai/") else ("guide" if rest.startswith("/guides/") or rest.startswith("/extensions/") else ("home" if rest == "/" else "other"))
        else:
            f = "api" if rest.startswith("/ref/") else ("guide" if rest != "/" else "home")
        fam[(loc, f)] += 1
    report["checks"]["locale_coverage"] = {f"{k[0]}:{k[1]}": v for k, v in sorted(fam.items())}
    en_count = sum(v for (loc, f), v in fam.items() if loc == "en")
    for loc in ("ja", "ko", "zh"):
        c = sum(v for (l, f), v in fam.items() if l == loc)
        if c != en_count:
            issues.append(f"locale {loc} page count {c} != en {en_count}")

    # Translation content sample and canonical heading ids
    heading_seq = {}
    for hp, meta in page_meta.items():
        if meta["locale"] == "en":
            raw = hp.read_text(encoding="utf-8", errors="replace")
            heading_seq[meta["route"]] = re.findall(r'<h([2-6])[^>]*id="([^"]+)"', raw)
    translated = 0
    mismatched_headings = 0
    for hp, meta in page_meta.items():
        if meta["locale"] == "en":
            continue
        loc = meta["locale"]
        r = meta["route"]
        rest = "/" + "/".join(r.strip("/").split("/")[1:])
        if not r.endswith("/"):
            rest = rest.rstrip("/")
        # compute English route
        en_route = "/" + "/".join(r.strip("/").split("/")[1:])
        if r.endswith("/"):
            en_route = "/" + "/".join(r.strip("/").split("/")[1:]) + "/"
        if en_route in heading_seq:
            raw = hp.read_text(encoding="utf-8", errors="replace")
            seq = re.findall(r'<h([2-6])[^>]*id="([^"]+)"', raw)
            if seq and seq != heading_seq[en_route]:
                mismatched_headings += 1
            if meta["title"] and seq:
                translated += 1
    report["checks"]["translations"] = {"translated_pages_checked": translated, "heading_id_mismatches": mismatched_headings}
    if mismatched_headings:
        warnings.append(f"canonical heading id mismatches in {mismatched_headings} translated pages")

    # API reference content checks
    api_pages = [(hp, m) for hp, m in page_meta.items() if m["route"].startswith("/openai/") or re.match(r"^/(ja|ko|zh)/openai/", m["route"])]
    api_by_locale = Counter(m["locale"] for _, m in api_pages)
    report["checks"]["api_reference"] = {"pages": len(api_pages), "by_locale": dict(api_by_locale)}
    for loc, count in api_by_locale.items():
        if count != 1253:
            issues.append(f"API page count for {loc} is {count}, expected 1253")
    markers_ok = 0
    checks = [
        ("/openai/agents/classes/agent/", ["The class representing an AI agent", "constructors", "properties"]),
        ("/openai/agents/interfaces/agentconfiguration/", ["AgentConfiguration", "instructions"]),
        ("/openai/agents/functions/run/", ["run"]),
        ("/openai/agents-core/classes/agent/", ["Agent"]),
    ]
    for route, needles in checks:
        hp = PUBLIC / route.strip("/") / "index.html"
        raw = hp.read_text(encoding="utf-8", errors="replace") if hp.exists() else ""
        if all(n.lower() in raw.lower() for n in needles):
            markers_ok += 1
        else:
            issues.append(f"API marker check failed for {route}")
    report["checks"]["api_reference"]["marker_checks"] = {"passed": markers_ok, "total": len(checks)}
    # mass check: every API page has substantial rendered content
    thin = [m["route"] for hp, m in api_pages if m["text_len"] < 120]
    report["checks"]["api_reference"]["thin_pages"] = len(thin)
    if thin:
        warnings.append(f"{len(thin)} API pages have short text; first: {thin[:5]}")

    # Search index checks
    search_counts = {}
    search_queries = {}
    for loc in LOCALES:
        sp = PUBLIC / "search" / f"{loc}.json"
        if not sp.exists():
            issues.append(f"missing search index {loc}")
            continue
        data = json.loads(sp.read_text(encoding="utf-8"))
        recs = data.get("records", [])
        search_counts[loc] = len(recs)
        bad_urls = 0
        for r in recs[:50]:
            u = rec_get(r, "u")
            if not file_for_url(urllib.parse.urlsplit(u).path):
                bad_urls += 1
        if bad_urls:
            issues.append(f"search index {loc} has {bad_urls} invalid sample URLs")
        q = "Runner" if loc == "en" else ("エージェント" if loc == "ja" else ("에이전트" if loc == "ko" else "智能体"))
        hits = [r for r in recs if q.lower() in (rec_get(r, "t") + " " + rec_get(r, "x")).lower()]
        search_queries[loc] = {"query": q, "hits": len(hits)}
        if not hits:
            issues.append(f"search query failed for {loc}: {q}")
    report["checks"]["search"] = {"counts": search_counts, "queries": search_queries}

    # Sitemap / machine-readable exports
    exports = {}
    for f in ["sitemap.xml", "llms.txt", "llms-full.txt"]:
        p = PUBLIC / f
        exports[f] = p.stat().st_size if p.exists() else None
        if not p.exists():
            issues.append(f"missing export {f}")
    if (PUBLIC / "sitemap.xml").exists():
        urls = re.findall(r"<loc>([^<]+)</loc>", (PUBLIC / "sitemap.xml").read_text())
        exports["sitemap_urls"] = len(urls)
        if len(urls) != len(html_files) - 1:
            warnings.append(f"sitemap URL count {len(urls)} vs pages {len(html_files)-1}")
    report["checks"]["exports"] = exports

    # Internal links and anchors
    if not args.skip_links:
        pages = list(html_files)
        if args.sample_links:
            step = max(1, len(pages) // args.sample_links)
            pages = pages[::step][: args.sample_links]
        link_count = 0
        missing_links = []
        missing_anchors = []
        for hp in pages:
            raw = hp.read_text(encoding="utf-8", errors="replace")
            for attr, val in re.findall(r'\b(href|src)="([^"]+)"', raw):
                val = val.replace("&amp;", "&")
                if not val or val.startswith(("#", "http://", "https://", "mailto:", "data:", "javascript:", "//")):
                    continue
                if attr == "src" and val.startswith("data:"):
                    continue
                link_count += 1
                parts = urllib.parse.urlsplit(val)
                path = parts.path
                frag = parts.fragment
                # allow known upstream external-style paths? all internal must resolve
                target = file_for_url(path)
                if target is None:
                    missing_links.append((route_from_file(hp), val))
                    continue
                if frag and target.suffix == ".html":
                    ids = id_cache.get(target)
                    if ids is None:
                        raw2 = target.read_text(encoding="utf-8", errors="replace")
                        ids = set(ID_RE.findall(raw2))
                        id_cache[target] = ids
                    if frag not in ids:
                        missing_anchors.append((route_from_file(hp), val))
        report["checks"]["links"] = {
            "pages_checked": len(pages), "links_checked": link_count,
            "missing_targets": len(missing_links), "missing_anchors": len(missing_anchors),
            "missing_target_sample": missing_links[:20], "missing_anchor_sample": missing_anchors[:20],
        }
        if missing_links:
            issues.append(f"{len(missing_links)} internal links point to missing targets (e.g. {missing_links[:3]})")
        if missing_anchors:
            issues.append(f"{len(missing_anchors)} internal links point to missing anchors (e.g. {missing_anchors[:3]})")

    report["issues"] = issues
    report["warnings"] = warnings
    report["seconds"] = round(time.perf_counter() - t0, 3)
    report["passed"] = not issues
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "issues": len(issues), "warnings": len(warnings), "seconds": report["seconds"], "html_pages": len(html_files)}, indent=2))
    for i in issues[:10]:
        print("ISSUE:", i)
    for w in warnings[:10]:
        print("WARN:", w)
    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
