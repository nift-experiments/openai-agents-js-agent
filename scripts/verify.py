#!/usr/bin/env python3
"""Functional verification for the Nift documentation migration."""
from __future__ import annotations
import argparse, html as htmlmod, json, re, sys, time, urllib.parse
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
LEAK_RE = re.compile(r"\$\[|\bhtml_escape\(|\battr_escape\(|@if\(|@for\(|NIFTBLOCK|NIFTFENCE|NIFTPLACEHOLDER|object at 0x[0-9a-fA-F]+|griffe\._internal")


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
        if LEAK_RE.search(raw):
            reasons.append("unresolved-placeholder")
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
    heading_mismatch_pages = []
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
                if len(heading_mismatch_pages) < 20:
                    heading_mismatch_pages.append({"route": r, "english_route": en_route,
                                                   "english_headings": [x[1] for x in heading_seq[en_route][:20]],
                                                   "translated_headings": [x[1] for x in seq[:20]]})
            if meta["title"] and seq:
                translated += 1
    report["checks"]["translations"] = {"translated_pages_checked": translated, "heading_id_mismatches": mismatched_headings,
                                         "heading_mismatch_pages": heading_mismatch_pages}
    if mismatched_headings:
        warnings.append(f"translated pages whose rendered heading sequence/ids differ from English: {mismatched_headings} (inspect heading_mismatch_pages; not necessarily a link defect)")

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

    # URL contract: canonical URLs, hreflang alternates, sitemap and base paths
    origin_base = cfg.SITE_ORIGIN.rstrip("/") + BASE
    site_host = urllib.parse.urlsplit(cfg.SITE_ORIGIN).netloc
    alt_tag_re = re.compile(r"<link\b[^>]*>", re.I)
    attr_re = re.compile(r'([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*"([^"]*)"')
    localizable = ("en", "ja", "ko", "zh")

    def english_route(route: str) -> str:
        parts = route.strip("/").split("/") if route.strip("/") else []
        if parts and parts[0] in ("ja", "ko", "zh"):
            parts = parts[1:]
        return "/" + "/".join(parts) + ("/" if parts else "")

    url_contract = {
        "canonical_checked": 0, "canonical_mismatches": [],
        "hreflang_tags_checked": 0, "hreflang_missing": 0, "hreflang_wrong_url": 0,
        "hreflang_target_missing": 0, "hreflang_nonexpected_locale": 0,
        "hreflang_nonreciprocal": 0, "sitemap_expected": 0, "sitemap_actual": 0,
        "sitemap_missing": 0, "sitemap_extra": 0, "sitemap_duplicate": 0,
        "not_found_present": (PUBLIC / "404.html").exists(),
        "not_found_locale_variants": sum(1 for p in PUBLIC.rglob("404.html") if p != PUBLIC / "404.html"),
    }
    expected_canonicals = set()
    alt_map = {}
    for hp, meta in page_meta.items():
        route = meta["route"]
        url_contract["canonical_checked"] += 1
        expected_canonical = origin_base + route
        if meta["canonical"] != expected_canonical:
            if len(url_contract["canonical_mismatches"]) < 20:
                url_contract["canonical_mismatches"].append(
                    {"route": route, "expected": expected_canonical, "actual": meta["canonical"]}
                )
        if route.endswith("/404.html"):
            continue
        expected_canonicals.add(expected_canonical)
        raw = hp.read_text(encoding="utf-8", errors="replace")
        found = {}
        for tag in alt_tag_re.findall(raw):
            attrs = dict(attr_re.findall(tag))
            if attrs.get("rel", "").lower() != "alternate" or not attrs.get("hreflang"):
                continue
            url_contract["hreflang_tags_checked"] += 1
            found[attrs["hreflang"]] = htmlmod.unescape(attrs.get("href", ""))
        alt_map[route] = found
        base_route = english_route(route)
        cur_locale = meta["locale"]
        for loc in localizable:
            if loc == cur_locale:
                continue
            loc_route = base_route if loc == "en" else "/" + loc + base_route
            expected_href = origin_base + loc_route
            actual = found.get(loc)
            if actual is None:
                url_contract["hreflang_missing"] += 1
                continue
            if actual != expected_href:
                url_contract["hreflang_wrong_url"] += 1
            if file_for_url(urllib.parse.urlsplit(actual).path) is None:
                url_contract["hreflang_target_missing"] += 1
        for loc in found:
            if loc not in localizable:
                url_contract["hreflang_nonexpected_locale"] += 1
    # Reciprocal hreflang relationship check
    for route, found in alt_map.items():
        loc = route.split("/")[1] if route.split("/")[1:2] and route.split("/")[1] in ("ja", "ko", "zh") else "en"
        base_route = english_route(route)
        for target_loc, href in found.items():
            if target_loc not in localizable:
                continue
            target_route = base_route if target_loc == "en" else "/" + target_loc + base_route
            back = alt_map.get(target_route, {})
            if loc not in back:
                url_contract["hreflang_nonreciprocal"] += 1
    if (PUBLIC / "sitemap.xml").exists():
        sm_urls = [htmlmod.unescape(u) for u in re.findall(r"<loc>([^<]+)</loc>", (PUBLIC / "sitemap.xml").read_text(encoding="utf-8", errors="replace"))]
        url_contract["sitemap_expected"] = len(expected_canonicals)
        url_contract["sitemap_actual"] = len(sm_urls)
        urls_set = set(sm_urls)
        url_contract["sitemap_missing"] = len(expected_canonicals - urls_set)
        url_contract["sitemap_extra"] = len(urls_set - expected_canonicals)
        url_contract["sitemap_duplicate"] = len(sm_urls) - len(urls_set)
    report["checks"]["url_contract"] = url_contract
    if url_contract["canonical_mismatches"]:
        issues.append(f"canonical URL mismatches in {len(url_contract['canonical_mismatches'])} pages")
    if url_contract["hreflang_missing"] or url_contract["hreflang_wrong_url"] or url_contract["hreflang_target_missing"] or url_contract["hreflang_nonreciprocal"]:
        issues.append(f"hreflang issues: missing={url_contract['hreflang_missing']} wrong={url_contract['hreflang_wrong_url']} targets={url_contract['hreflang_target_missing']} nonreciprocal={url_contract['hreflang_nonreciprocal']}")
    if url_contract["sitemap_missing"] or url_contract["sitemap_extra"] or url_contract["sitemap_duplicate"]:
        issues.append(f"sitemap mismatch: missing={url_contract['sitemap_missing']} extra={url_contract['sitemap_extra']} duplicate={url_contract['sitemap_duplicate']}")
    if not url_contract["not_found_present"] or url_contract["not_found_locale_variants"]:
        issues.append("404 route/locale placement is wrong")

    # Internal links and anchors (all occurrences categorized; same-origin absolute URLs included)
    if not args.skip_links:
        pages = list(html_files)
        if args.sample_links:
            step = max(1, len(pages) // args.sample_links)
            pages = pages[::step][: args.sample_links]
        counts = Counter()
        missing_links = []
        missing_anchors = []
        base_violations = []
        unique_destinations = set()
        unique_paths = set()
        anchor_targets = set()
        external_hosts = Counter()
        anchor_occurrences = 0
        resolved_occurrences = 0
        for hp in pages:
            raw = hp.read_text(encoding="utf-8", errors="replace")
            current_route = route_from_file(hp)
            current_url = "https://local" + BASE + current_route
            for attr, val in re.findall(r'\b(href|src)="([^"]+)"', raw):
                val = htmlmod.unescape(val)
                if not val:
                    continue
                counts["occurrences_total"] += 1
                counts[attr + "_occurrences"] += 1
                if val.startswith("#"):
                    counts["fragment_only_occurrences_checked"] += 1
                    resolved_occurrences += 1
                    frag = urllib.parse.urlsplit(val).fragment
                    if frag:
                        anchor_occurrences += 1
                        target_id = current_route + "#" + frag
                        anchor_targets.add(target_id)
                        if frag not in id_cache.get(hp, set()):
                            missing_anchors.append((current_route, val))
                    continue
                parsed = urllib.parse.urlsplit(val)
                scheme = parsed.scheme.lower()
                if scheme in ("mailto", "data", "javascript", "tel"):
                    counts["non_navigational_ignored"] += 1
                    continue
                if scheme in ("http", "https") or val.startswith("//"):
                    if parsed.netloc != site_host:
                        counts["external_occurrences_inventoried"] += 1
                        external_hosts[parsed.netloc] += 1
                        continue
                    counts["same_origin_absolute_occurrences_checked"] += 1
                    final = parsed
                else:
                    counts["local_internal_occurrences_checked"] += 1
                    if val.startswith("/") and not val.startswith(BASE + "/") and val != BASE:
                        if len(base_violations) < 20:
                            base_violations.append((current_route, val))
                        counts["base_path_violations"] += 1
                    final = urllib.parse.urlsplit(urllib.parse.urljoin(current_url, val))
                resolved_occurrences += 1
                path = final.path
                frag = final.fragment
                unique_paths.add(path)
                unique_destinations.add((path, frag))
                target = file_for_url(path)
                if target is None:
                    if len(missing_links) < 100:
                        missing_links.append((current_route, val))
                    counts["missing_targets"] += 1
                    continue
                if frag and target.suffix == ".html":
                    anchor_occurrences += 1
                    anchor_targets.add(str(target.relative_to(PUBLIC)) + "#" + frag)
                    ids = id_cache.get(target)
                    if ids is None:
                        raw2 = target.read_text(encoding="utf-8", errors="replace")
                        ids = set(ID_RE.findall(raw2))
                        id_cache[target] = ids
                    if frag not in ids:
                        if len(missing_anchors) < 100:
                            missing_anchors.append((current_route, val))
                        counts["missing_anchors"] += 1
        report["checks"]["links"] = {
            "pages_checked": len(pages),
            "link_occurrences_total": counts["occurrences_total"],
            "href_occurrences": counts["href_occurrences"],
            "src_occurrences": counts["src_occurrences"],
            "local_internal_occurrences_checked": counts["local_internal_occurrences_checked"],
            "same_origin_absolute_occurrences_checked": counts["same_origin_absolute_occurrences_checked"],
            "fragment_only_occurrences_checked": counts["fragment_only_occurrences_checked"],
            "external_occurrences_inventoried": counts["external_occurrences_inventoried"],
            "external_unique_hosts": len(external_hosts),
            "non_navigational_ignored": counts["non_navigational_ignored"],
            "links_checked": resolved_occurrences,
            "unique_local_paths_inspected": len(unique_paths),
            "unique_local_destinations_inspected": len(unique_destinations),
            "anchor_occurrences_checked": anchor_occurrences,
            "unique_anchor_targets_inspected": len(anchor_targets),
            "missing_targets": counts["missing_targets"],
            "missing_anchors": counts["missing_anchors"],
            "base_path_violations": counts["base_path_violations"],
            "missing_target_sample": missing_links[:20],
            "missing_anchor_sample": missing_anchors[:20],
            "base_path_violation_sample": base_violations[:20],
            "external_hosts_top": external_hosts.most_common(20),
        }
        if missing_links:
            issues.append(f"{len(missing_links)} internal links point to missing targets (e.g. {missing_links[:3]})")
        if missing_anchors:
            issues.append(f"{len(missing_anchors)} internal links point to missing anchors (e.g. {missing_anchors[:3]})")
        if base_violations:
            issues.append(f"{counts['base_path_violations']} root-relative links omit the base path (e.g. {base_violations[:3]})")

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
