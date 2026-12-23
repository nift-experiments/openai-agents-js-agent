#!/usr/bin/env python3
"""Incremental documentation preparation for the TypeScript Agents SDK Nift migration.

Pipeline:
  upstream docs + SDK sources
    -> TypeDoc API extraction (per SDK package group, only when sources change)
    -> deterministic Markdown/MDX -> HTML + route contexts
    -> Nift tracked registry + navigation + search records

Nift renders every published page from compact injected JSON contexts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg  # noqa: E402
from mdrender import (  # noqa: E402
    MDXRenderer,
    extract_plain_text,
    process_headings,
    rewrite_html_links,
    source_to_route,
    split_frontmatter,
)

GEN = cfg.GENERATED
STATE = GEN / "state"
ROUTES_DIR = GEN / "data" / "routes"
API_DIR = GEN / "api"
BODIES_DIR = GEN / "bodies"
SITE_DIR = GEN / "site"
SEARCH_DIR = GEN / "search"
TYPEdoc_DIR = GEN / "typedoc"
TRACKED = ROOT / ".nift" / "tracked.json"
MANIFEST_PATH = STATE / "manifest.json"
API_CURRENT = STATE / "api-current.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


RENDERER_VERSION = (sha256_file(ROOT / "scripts" / "mdrender.py") + sha256_file(ROOT / "scripts" / "prepare.py"))[:16]


def write_if_changed(path: Path, text: str) -> bool:
    data = text.encode("utf-8")
    if path.exists():
        try:
            if path.read_bytes() == data:
                return False
        except OSError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp{os.getpid()}")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return True


def minify_html_light(html_text: str) -> str:
    if cfg.VARIANT != "agent":
        return html_text
    parts = re.split(r'(<pre\b.*?</pre>|<code\b.*?</code>|<script\b.*?</script>|<style\b.*?</style>)', html_text, flags=re.S | re.I)
    for i in range(0, len(parts), 2):
        t = parts[i]
        t = re.sub(r'>\s+<', '><', t)
        t = re.sub(r'[ \t]{2,}', ' ', t)
        t = re.sub(r'\s*\n\s*', ' ', t)
        parts[i] = t.strip()
    return ''.join(parts)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, obj) -> bool:
    return write_if_changed(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def run_cmd(args, timeout=None, env=None):
    t0 = time.perf_counter()
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout, env=env)
    elapsed = round(time.perf_counter() - t0, 3)
    if proc.returncode != 0:
        sys.stderr.write(f"command failed ({proc.returncode}): {' '.join(map(str,args))}\n")
        sys.stderr.write(proc.stdout[-4000:] + "\n" + proc.stderr[-4000:] + "\n")
        raise SystemExit(proc.returncode)
    return elapsed, proc.stdout, proc.stderr


def ensure_toolchain():
    nm = ROOT / "node_modules"
    if not (nm / "typedoc").exists():
        raise SystemExit("node_modules missing: run `npm install --ignore-scripts` and link workspace packages first")
    for pkg in ["agents", "agents-core", "agents-openai", "agents-realtime", "agents-extensions"]:
        link = nm / "@openai" / pkg
        target = ROOT / "upstream" / "packages" / pkg
        if not link.exists():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(os.path.relpath(target, link.parent))


def package_source_hash(packages: list[str]) -> str:
    h = hashlib.sha256()
    for pkg in packages:
        base = cfg.UPSTREAM / "packages" / pkg
        files = []
        for sub in ["src", "package.json", "tsconfig.json"]:
            p = base / sub
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                files.extend(x for x in p.rglob("*") if x.is_file())
        for p in sorted(files, key=lambda x: str(x)):
            h.update(str(p.relative_to(cfg.UPSTREAM)).encode())
            h.update(sha256_file(p).encode())
    h.update(sha256_file(ROOT / "package.json").encode())
    return h.hexdigest()


def phase_api(manifest: dict, force: bool = False) -> dict:
    ensure_toolchain()
    api_groups_state = manifest.setdefault("api_groups", {})
    timings = {}
    changed_groups = []
    for group, info in cfg.API_GROUPS.items():
        sh = package_source_hash(info["packages"])
        prev = api_groups_state.get(group, {})
        outputs_present = all((TYPEdoc_DIR / o).exists() for o in info["outputs"])
        if force or prev.get("source_hash") != sh or not outputs_present:
            changed_groups.append(group)
            api_groups_state[group] = {"source_hash": sh, "outputs": info["outputs"]}
    if changed_groups:
        elapsed, out, err = run_cmd(["node", "scripts/extract_api.mjs", *changed_groups])
        timings["extract_api"] = elapsed
    # Build current API file map from generated markdown
    current = {}
    for group, info in cfg.API_GROUPS.items():
        for out_dir in info["outputs"]:
            base = TYPEdoc_DIR / out_dir
            if not base.exists():
                continue
            for p in sorted(base.rglob("*.md")):
                rel = p.relative_to(TYPEdoc_DIR).as_posix()
                # Match Starlight's published route set: namespace README files are omitted.
                if "@openai/namespaces/" in rel and rel.endswith("/README.md"):
                    continue
                mount = rel[:-3]
                if mount.endswith("/README"):
                    mount = mount[: -len("/README")] + "/readme"
                route_rel = mount.lower().replace("@", "")
                if not route_rel.endswith("/index"):
                    route_rel += "/index"
                route_url = "/" + route_rel[: -len("index")]
                if not route_url.endswith("/"):
                    route_url += "/"
                current[rel] = {
                    "rel": rel,
                    "group": group,
                    "output": out_dir,
                    "route_name": route_rel,
                    "route": route_url,
                    "hash": sha256_file(p),
                    "title": api_title_for(rel),
                }
    save_json(API_CURRENT, current)
    return {"changed_groups": changed_groups, "api_files": len(current), "timings": timings}


def api_title_for(rel: str) -> str:
    p = Path(rel)
    if p.name == "README.md":
        parts = p.parts[1:]
        pkg = "/".join(parts[:-1])
        return "@openai/" + pkg
    stem = p.stem
    return re.sub(r"-\d+$", "", stem)


def api_run_node_placeholder():
    pass


def page_name_for_route(route: str) -> str:
    r = route.strip("/")
    return "index" if not r else r + "/index"


def route_for_page_name(name: str) -> str:
    if name == "index":
        return "/"
    base = name[: -len("/index")] if name.endswith("/index") else name
    return "/" + base + "/"


def docs_source_files():
    out = []
    if not cfg.DOCS_ROOT.exists():
        return out
    for p in sorted(cfg.DOCS_ROOT.rglob("*.md*")):
        if not p.is_file():
            continue
        rel = p.relative_to(cfg.DOCS_ROOT).as_posix()
        if rel.startswith("openai/"):
            continue
        out.append((p, rel))
    return out


def page_locale_from_rel(rel: str) -> str:
    first = rel.split("/", 1)[0]
    return first if first in ("ja", "ko", "zh") else "en"


IMPORT_RAW_RE = re.compile(r"^import\s+.+?from\s+['\"]([^'\"]+)['\"];?\s*$", re.M)


def docs_source_hash(path: Path, rel: str, docs_root: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    text = path.read_text(encoding="utf-8", errors="replace")
    _, body = split_frontmatter(text)
    deps = []
    # local imports (raw snippets/assets) that affect rendered output
    for line in IMPORT_RAW_RE.findall(body):
        pass
    for m in IMPORT_RAW_RE.finditer(body):
        spec = m.group(1)
        if not spec.startswith("."):
            continue
        target = (path.parent / spec.split("?")[0]).resolve()
        try:
            trel = target.relative_to(cfg.UPSTREAM).as_posix()
        except Exception:
            trel = str(target)
        deps.append((spec, trel, sha256_file(target) if target.exists() else "MISSING"))
    for spec, trel, fh in sorted(deps):
        h.update(spec.encode()); h.update(trel.encode()); h.update(fh.encode())
    return h.hexdigest()


def parse_ts_nav(manifest: dict) -> dict:
    """Extract Starlight sidebar, localize, and flatten for Nift templates."""
    if not (ROOT / "node_modules" / "typedoc").exists():
        raise SystemExit("node_modules missing")
    _, out, _ = run_cmd(["node", "scripts/extract_nav.mjs"], timeout=60)
    raw = json.loads(out)

    def fix_api_placeholder(node, locale):
        if isinstance(node, dict) and "__typedoc_group__" in node:
            g = node["__typedoc_group__"]
            mapping = {
                "mainTypeDocSidebarGroup": ("API index", "/openai/agents/readme/"),
                "mainRealtimeTypeDocSidebarGroup": ("Realtime API", "/openai/agents/realtime/readme/"),
                "coreTypeDocSidebarGroup": ("API index", "/openai/agents-core/readme/"),
                "openaiTypeDocSidebarGroup": ("API index", "/openai/agents-openai/readme/"),
                "realtimeTypeDocSidebarGroup": ("API index", "/openai/agents-realtime/readme/"),
                "extensionsTypeDocSidebarGroup": ("API index", "/openai/agents-extensions/readme/"),
                "a2aTypeDocSidebarGroup": ("A2A API", "/openai/agents-extensions/a2a/readme/"),
            }
            label, path = mapping.get(g, ("API index", "/openai/agents/readme/"))
            return {"label": label, "link": path}
        return node

    def localize_href(path: str, locale: str) -> str:
        path = "/" + path.lstrip("/")
        if path != "/" and not path.endswith("/"):
            path += "/"
        prefix = cfg.BASE + ("" if locale == "en" else "/" + locale)
        if path == "/":
            return prefix + "/"
        return prefix + path

    def localize_tree(node, locale):
        if isinstance(node, list):
            res = []
            for x in node:
                y = fix_api_placeholder(x, locale)
                if isinstance(y, dict) and "items" in y:
                    y = dict(y)
                    y["items"] = localize_tree(y["items"], locale)
                res.append(y)
            return res
        if isinstance(node, dict):
            if "link" in node:
                return dict(node, href=localize_href(node["link"], locale))
            if "items" in node:
                return dict(node, items=localize_tree(node["items"], locale))
        return node

    navs = {}
    for locale in cfg.LOCALES:
        tree = localize_tree(raw, locale)

        def label_of(item):
            label = item.get("label") or ""
            tr = item.get("translations")
            if locale != "en" and isinstance(tr, dict) and tr.get(locale):
                return str(tr[locale])
            if locale == "en" and isinstance(tr, dict) and tr.get("en"):
                return str(tr["en"])
            return str(label)

        flat = []
        order = []

        def walk(items, depth):
            for it in items:
                if not isinstance(it, dict):
                    continue
                if "items" in it:
                    title = label_of(it)
                    flat.append({"kind": "group", "title": title, "depth": depth})
                    walk(it["items"], depth + 1)
                elif "href" in it:
                    title = label_of(it)
                    href = it["href"]
                    flat.append({"kind": "link", "title": title, "href": href, "depth": depth})
                    order.append((href, title))
        walk(tree, 0)
        navs[locale] = {"locale": locale, "items": flat}
        manifest.setdefault("nav_order", {})[locale] = order
    return navs


def ui_payload(locale: str) -> dict:
    return cfg.UI[locale]


def build_translations(route_rel: str, locale: str) -> list[dict]:
    # route_rel is route without locale prefix, e.g. "guides/agents/" or "" for home
    if route_rel == "404":
        return []
    out = []
    for loc in cfg.LOCALES:
        if loc == locale:
            continue
        label = cfg.LOCALE_LABELS[loc]
        prefix = cfg.BASE + ("" if loc == "en" else "/" + loc)
        href = prefix + ("/" + route_rel.lstrip("/") if route_rel else "/")
        if not href.endswith("/"):
            href += "/"
        out.append({"lang": loc, "label": label, "href": href})
    return out


def canonical_url(route: str) -> str:
    return cfg.SITE_ORIGIN.rstrip("/") + cfg.BASE + route


def write_api_body(rel: str, info: dict, route_lookup: dict) -> dict:
    src = TYPEdoc_DIR / rel
    text = src.read_text(encoding="utf-8")
    meta, body = split_frontmatter(text)
    html = markdown_to_html_safe(body)
    html = rewrite_html_links(html, rel, "en", route_lookup, cfg.MODE, cfg.BASE, cfg.LOCALES)
    html, headings = process_headings(html)
    title = meta.get("title") or info["title"]
    desc = meta.get("description") or ""
    plain = extract_plain_text(html)
    if not desc:
        first = plain.split(title, 1)[-1].strip() if title and plain.startswith(title) else plain
        desc = re.sub(r"\s+", " ", first)[:180].strip()
    return {"title": str(title), "description": str(desc), "body": html, "headings": headings}


def markdown_to_html_safe(text: str) -> str:
    from mdrender import markdown_to_html
    return markdown_to_html(text)


def localize_body(body: str, locale: str) -> str:
    if locale == "en":
        return body
    prefix = cfg.BASE + "/"
    repl_prefix = cfg.BASE + "/" + locale + "/"
    def repl(m):
        attr, val = m.group(1), m.group(2)
        if val.startswith(prefix) and not val.startswith(repl_prefix) and not val.startswith(cfg.BASE + "/assets/"):
            return f'{attr}="{repl_prefix}{val[len(prefix):]}"'
        return m.group(0)
    return re.sub(r'\b(href|src)="([^"]*)"', repl, body)


def make_context(*, name, locale, route_rel, route_url, title, description, body, headings, layout,
                 source_rel, prev=None, next_link=None, ui=None, font_light=False, body_file=None):
    lang = cfg.LANG_CODES[locale]
    base = cfg.BASE
    home_href = "/" if locale == "en" else f"/{locale}/"
    toc = [{"id": h["id"], "text": h["text"], "depth": h["depth"]} for h in headings if h["depth"] <= 3]
    return {
        "name": name,
        "locale": locale,
        "lang": lang,
        "route": route_url,
        "href": base + route_url,
        "title": title,
        "description": description or "",
        "layout": layout,
        "body": body,
        "body_file": body_file or "",
        "headings": headings,
        "toc": toc,
        "source": source_rel,
        "prev": prev,
        "next": next_link,
        "canonical": canonical_url(route_url),
        "alternates": build_translations(route_rel, locale),
        "translations": build_translations(route_rel, locale),
        "ui": ui or ui_payload(locale),
        "home_href": home_href,
        "base": base,
        "site_title": cfg.SITE_TITLE,
        "site_subtitle": cfg.SITE_SUBTITLE,
    }


def write_context(name: str, ctx: dict) -> bool:
    return save_json(ROUTES_DIR / f"{name}.json", ctx)


def write_body_file(name: str, html_text: str) -> str:
    rel = f"generated/bodies/{name}.html"
    write_if_changed(ROOT / rel, html_text)
    return rel


def search_record(ctx: dict) -> dict:
    return search_record_parts(ctx["locale"], ctx["title"], cfg.BASE + ctx["route"],
                               ctx.get("headings") or [], ctx.get("body") or "")


def search_record_parts(locale: str, title: str, url: str, headings: list, body_html: str) -> dict:
    text = extract_plain_text(body_html or "")
    return {
        "t": title,
        "u": url,
        "l": locale,
        "h": [[h["depth"], h["text"]] for h in headings][:40],
        "x": text[:2000 if cfg.VARIANT == "agent" else 2500],
    }


def update_search_records(updates: dict, removals: dict):
    # per-locale record maps keyed by page name
    by_locale = {loc: load_json(SEARCH_DIR / "records" / f"{loc}.json", {}) for loc in cfg.LOCALES}
    changed = False
    for name, rec in updates.items():
        loc = rec["l"]
        by_locale[loc][name] = rec
        changed = True
    for name, loc in removals.items():
        if name in by_locale.get(loc, {}):
            del by_locale[loc][name]
            changed = True
    if changed:
        for loc in cfg.LOCALES:
            save_json(SEARCH_DIR / "records" / f"{loc}.json", by_locale[loc])
    return changed


def phase_content(manifest: dict, force: bool = False, report_path: Path | None = None) -> dict:
    t0 = time.perf_counter()
    timings = {}
    api_current = load_json(API_CURRENT, {})
    if not API_CURRENT.exists():
        api_current = {}

    api_route_lookup = {}
    for rel, info in api_current.items():
        api_route_lookup[rel] = info["route"]
    # TypeDoc emits links to namespace README files which Starlight omits entirely.
    # Point those links at the first published page in the same namespace.
    ns_first = {}
    for rel, info in sorted(api_current.items()):
        if "/@openai/namespaces/" not in rel:
            continue
        prefix = rel.split("/@openai/namespaces/", 1)[0] + "/@openai/namespaces/" + rel.split("/@openai/namespaces/", 1)[1].split("/", 1)[0] + "/"
        ns_first.setdefault(prefix, info["route"])
    for prefix, route in ns_first.items():
        api_route_lookup[prefix + "README.md"] = route

    # Local navigation (also refreshes per-locale nav files)
    t_nav = time.perf_counter()
    navs = parse_ts_nav(manifest)
    for loc, nav in navs.items():
        save_json(SITE_DIR / "nav" / f"{loc}.json", nav)
    # site config and asset manifest
    save_json(SITE_DIR / "site.json", {
        "base": cfg.BASE,
        "title": cfg.SITE_TITLE,
        "subtitle": cfg.SITE_SUBTITLE,
        "locales": cfg.LOCALES,
        "locale_labels": cfg.LOCALE_LABELS,
        "variant": cfg.VARIANT,
        "upstream_commit": cfg.UPSTREAM_COMMIT,
    })
    asset_version = ""
    for asset_name in ("site.css", "site.js"):
        ap = cfg.PUBLIC / "assets" / asset_name
        if ap.exists():
            asset_version += sha256_file(ap)
    asset_version = sha256_text(asset_version)[:12]
    save_json(SITE_DIR / "assets.json", {
        "version": asset_version,
        "css_url": cfg.BASE + "/assets/site.css?v=" + asset_version,
        "js_url": cfg.BASE + "/assets/site.js?v=" + asset_version,
    })
    timings["nav"] = round(time.perf_counter() - t_nav, 3)

    prev_pages = manifest.get("pages", {})
    new_pages = {}
    search_updates = {}
    search_removals = {}
    rendered = 0
    skipped = 0
    failed = []

    # ---- map docs pages per locale and source ----
    docs_entries = docs_source_files()
    # Pre-render English docs to derive canonical heading IDs for locale pages
    english_docs = [(p, rel) for p, rel in docs_entries if page_locale_from_rel(rel) == "en"]
    docs_pages = []
    for p, rel in docs_entries:
        locale = page_locale_from_rel(rel)
        route = source_to_route(rel)
        # strip locale in route? source_to_route keeps it; route_rel for alternates excludes locale
        if locale != "en" and rel.startswith(locale + "/"):
            route_rel = source_to_route(rel[len(locale) + 1:], strip_locale=True)
        else:
            route_rel = route
        name = page_name_for_route(route)
        docs_pages.append({"path": p, "rel": rel, "locale": locale, "route": route, "route_rel": route_rel,
                           "name": name, "kind": "doc"})

    # ---- API pages setup ----
    api_previous_files = manifest.get("api_files", {})
    api_bodies_dir = API_DIR
    api_changed_rel = set()

    def api_render_hash(info):
        return sha256_text(info["hash"] + RENDERER_VERSION)

    for rel, info in api_current.items():
        prev = api_previous_files.get(rel)
        body_path = api_bodies_dir / (info["route_name"] + ".json")
        body_exists = body_path.exists()
        if force or not prev or prev.get("render_hash") != api_render_hash(info) or not body_exists:
            api_changed_rel.add(rel)
    removed_api_rels = set(api_previous_files) - set(api_current)

    # map of api source rel -> body data
    api_body_meta = manifest.get("api_bodies", {})
    for rel in sorted(api_changed_rel):
        info = api_current[rel]
        body = write_api_body(rel, info, api_route_lookup)
        save_json(api_bodies_dir / (info["route_name"] + ".json"), body)
        api_body_meta[rel] = {"hash": info["hash"], "render_hash": api_render_hash(info), "route_name": info["route_name"], "title": body["title"]}
    # remove stale api body files
    for rel in removed_api_rels:
        old = api_previous_files.get(rel) or {}
        rn = old.get("route_name")
        if rn:
            try:
                (api_bodies_dir / (rn + ".json")).unlink()
            except FileNotFoundError:
                pass
        api_body_meta.pop(rel, None)
    manifest["api_bodies"] = api_body_meta
    manifest["api_files"] = {
        rel: {"hash": info["hash"], "render_hash": api_render_hash(info), "route_name": info["route_name"], "route": info["route"], "title": info["title"]}
        for rel, info in api_current.items()
    }

    # previous page set includes docs + api pages for all locales
    all_page_specs = list(docs_pages)
    # API page specs: for each API rel and each locale, derive localized route/name
    api_page_specs = []
    for rel, info in api_current.items():
        for loc in cfg.LOCALES:
            en_route = info["route"]  # /openai/.../
            if loc == "en":
                route = en_route
                route_rel = en_route
            else:
                route = "/" + loc + en_route
                route_rel = en_route
            name = page_name_for_route(route)
            api_page_specs.append({"rel": rel, "locale": loc, "route": route, "route_rel": route_rel,
                                   "name": name, "kind": "api", "info": info})
    all_page_specs.extend(api_page_specs)

    current_names = {s["name"] for s in all_page_specs}
    # Built-in 404 route
    notfound_name = "404"
    current_names.add(notfound_name)

    # Remove stale pages from manifest/search
    for old_name, old_meta in list(prev_pages.items()):
        if old_name not in current_names:
            try:
                (ROUTES_DIR / f"{old_name}.json").unlink()
            except FileNotFoundError:
                pass
            try:
                (BODIES_DIR / f"{old_name}.html").unlink()
            except FileNotFoundError:
                pass
            search_removals[old_name] = old_meta.get("locale", "en")
            del prev_pages[old_name]

    # ---- render docs pages (English first for heading canonicalization) ----
    docs_pages_sorted = sorted(docs_pages, key=lambda s: (s["locale"] != "en", s["rel"]))
    rendered_english = {}  # english rel -> headings list/dict
    for spec in docs_pages_sorted:
        rel = spec["rel"]
        locale = spec["locale"]
        path: Path = spec["path"]
        name = spec["name"]
        route = spec["route"]
        route_rel = spec["route_rel"]
        source_hash = docs_source_hash(path, rel, cfg.DOCS_ROOT) + RENDERER_VERSION
        prev_meta = prev_pages.get(name)
        context_path = ROUTES_DIR / f"{name}.json"
        # Prev/next based on nav order for this locale
        order = [href for href, _ in manifest.get("nav_order", {}).get(locale, [])]
        full_href = cfg.BASE + route
        prev_link = None
        next_link = None
        if full_href in order:
            i = order.index(full_href)
            titles = {href: title for href, title in manifest["nav_order"][locale]}
            if i > 0:
                href = order[i - 1]
                prev_link = {"href": href, "title": titles.get(href, href)}
            if i + 1 < len(order):
                href = order[i + 1]
                next_link = {"href": href, "title": titles.get(href, href)}
        # render if source changed, context missing, or metadata ordering changed
        body_file_path = BODIES_DIR / f"{name}.html"
        need_render = (
            force
            or prev_meta is None
            or prev_meta.get("source_hash") != source_hash
            or not context_path.exists()
            or (cfg.SHARED_API_BODIES and not body_file_path.exists())
        )
        if not need_render and prev_meta:
            # If nav ordering changed, update prev/next in existing context cheaply
            ctx = load_json(context_path, None)
            if ctx is None:
                need_render = True
            elif ctx.get("prev") != prev_link or ctx.get("next") != next_link:
                ctx["prev"] = prev_link
                ctx["next"] = next_link
                write_context(name, ctx)
                search_updates[name] = search_record(ctx)
                new_pages[name] = prev_meta
                skipped += 1
                continue
            else:
                new_pages[name] = prev_meta
                skipped += 1
                continue
        if need_render:
            text = path.read_text(encoding="utf-8")
            meta, _ = split_frontmatter(text)
            renderer = MDXRenderer(path, cfg.UPSTREAM, locale=locale)
            _, html, _ = renderer.render(text)
            html = rewrite_html_links(html, rel, locale, api_route_lookup, cfg.MODE, cfg.BASE, cfg.LOCALES)
            # canonical heading ids: source English mapping first, fallback stored metadata
            tmp_html, raw_headings = process_headings(html)
            source_canonical = None
            if locale != "en":
                en_rel = rel[len(locale) + 1 :] if rel.startswith(locale + "/") else rel
                if en_rel in rendered_english:
                    source_canonical = [{"depth": h["depth"], "id": h["id"], "aliases": []} for h in rendered_english[en_rel]]
            stored = meta.get("canonicalHeadingIds") if isinstance(meta, dict) else None
            stored_valid = None
            if isinstance(stored, list) and len(stored) == len(raw_headings) and all(
                isinstance(x, dict) and x.get("depth") == h["depth"] and x.get("id") for x, h in zip(stored, raw_headings)
            ):
                stored_valid = stored
            canonical = None
            if source_canonical and len(source_canonical) == len(raw_headings) and all(
                a["depth"] == b["depth"] for a, b in zip(source_canonical, raw_headings)
            ):
                canonical = []
                for idx, sc in enumerate(source_canonical):
                    aliases = []
                    if stored_valid:
                        aliases.extend(stored_valid[idx].get("aliases") or [])
                        if stored_valid[idx].get("id") and stored_valid[idx]["id"] != sc["id"]:
                            aliases.append(stored_valid[idx]["id"])
                    canonical.append({"depth": sc["depth"], "id": sc["id"], "aliases": aliases})
            elif stored_valid:
                canonical = stored_valid
            if canonical:
                html, headings = process_headings(html, canonical=canonical)
            else:
                html, headings = tmp_html, raw_headings
            if locale == "en":
                rendered_english[rel] = headings
            if isinstance(meta, dict) and meta.get("title"):
                title = str(meta["title"])
            elif raw_headings:
                title = raw_headings[0]["text"]
            else:
                title = rel
            description = str(meta.get("description") or "") if isinstance(meta, dict) else ""
            layout = "home" if route_rel == "/" else "guide"
            html = minify_html_light(html)
            body_for_ctx = html
            body_file = None
            if cfg.SHARED_API_BODIES:
                body_file = write_body_file(name, html)
                body_for_ctx = ""
            ctx = make_context(name=name, locale=locale, route_rel=route_rel, route_url=route,
                               title=title, description=description, body=body_for_ctx, headings=headings,
                               layout=layout, source_rel=rel, prev=prev_link, next_link=next_link,
                               body_file=body_file)
            changed = write_context(name, ctx)
            search_updates[name] = search_record_parts(locale, title, cfg.BASE + route, headings, html)
            new_pages[name] = {"source_hash": source_hash, "locale": locale, "route": route,
                               "title": title, "family": "doc", "source": rel}
            rendered += 1

    # ---- render API pages ----
    for spec in api_page_specs:
        rel = spec["rel"]; locale = spec["locale"]; route = spec["route"]; route_rel = spec["route_rel"]
        name = spec["name"]; info = spec["info"]
        prev_meta = prev_pages.get(name)
        context_path = ROUTES_DIR / f"{name}.json"
        body_path = API_DIR / (info["route_name"] + ".json")
        body_data = load_json(body_path, None)
        if body_data is None:
            # regenerate missing body
            body_data = write_api_body(rel, info, api_route_lookup)
            save_json(body_path, body_data)
        body_hash = api_render_hash(info)
        need_render = (
            force or prev_meta is None or prev_meta.get("source_hash") != body_hash or not context_path.exists()
            or (cfg.SHARED_API_BODIES and not (BODIES_DIR / f"{name}.html").exists())
        )
        if not need_render and prev_meta:
            new_pages[name] = prev_meta
            skipped += 1
            continue
        body_html = minify_html_light(localize_body(body_data["body"], locale))
        body_for_ctx = body_html
        body_file = None
        if cfg.SHARED_API_BODIES:
            body_file = write_body_file(name, body_html)
            body_for_ctx = ""
        ctx = make_context(
            name=name, locale=locale, route_rel=route_rel, route_url=route,
            title=body_data["title"], description=body_data.get("description", ""),
            body=body_for_ctx, headings=body_data.get("headings", []), layout="api",
            source_rel=rel, prev=None, next_link=None, body_file=body_file,
        )
        write_context(name, ctx)
        search_updates[name] = search_record_parts(locale, body_data["title"], cfg.BASE + route,
                                                   body_data.get("headings", []), body_html)
        new_pages[name] = {"source_hash": body_hash, "locale": locale, "route": route,
                           "title": body_data["title"], "family": "api", "source": rel}
        rendered += 1

    # ---- built-in 404 ----
    ctx404 = load_json(ROUTES_DIR / "404.json", None)
    notfound_meta = prev_pages.get(notfound_name)
    if True:
        headings = []
        body = ('<p>This page was not found. The documentation route may have moved or no longer exists.</p>'
                '<p><a href="' + cfg.BASE + '/">Return to the documentation home</a></p>')
        ctx = make_context(name="404", locale="en", route_rel="404", route_url="/404.html",
                           title="Page not found", description="Page not found",
                           body=body, headings=headings, layout="notfound", source_rel="")
        write_context("404", ctx)
        new_pages[notfound_name] = {"source_hash": sha256_text(body), "locale": "en", "route": "/404.html",
                                    "title": "Page not found", "family": "notfound", "source": ""}
        rendered += 1
    else:
        new_pages[notfound_name] = notfound_meta
        skipped += 1

    manifest["pages"] = new_pages

    # ---- tracked registry ----
    entries = []
    for name in sorted(new_pages):
        meta = new_pages[name]
        entries.append({
            "name": name,
            "title": meta.get("title", name),
            "template": "templates/page.html",
        })
    write_if_changed(TRACKED, json.dumps({"tracked": entries}, ensure_ascii=False, separators=(",", ":")))

    # routes inventory
    rows = []
    for name in sorted(new_pages):
        meta = new_pages[name]
        rows.append({"name": name, "route": meta.get("route"), "locale": meta.get("locale"),
                     "family": meta.get("family"), "title": meta.get("title"), "source": meta.get("source")})
    write_if_changed(GEN / "routes.jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")

    # search records update
    t_s = time.perf_counter()
    update_search_records(search_updates, search_removals)
    timings["search_records"] = round(time.perf_counter() - t_s, 3)

    timings["render"] = round(time.perf_counter() - (t_nav), 3)
    timings["total"] = round(time.perf_counter() - t0, 3)
    result = {
        "pages": len(new_pages), "rendered": rendered, "skipped": skipped,
        "api_files": len(api_current), "api_rendered": len(api_changed_rel),
        "timings": timings,
    }
    if report_path:
        save_json(report_path, result)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["all", "api", "content"], default="all")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--force-api", action="store_true")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    manifest = load_json(MANIFEST_PATH, {})
    manifest.setdefault("pages", {})
    manifest.setdefault("api_groups", {})
    overall = {"phase": args.phase}
    if args.phase in ("all", "api"):
        res = phase_api(manifest, force=args.force_api or args.force)
        overall["api"] = res
        save_json(MANIFEST_PATH, manifest)
    if args.phase in ("all", "content"):
        res = phase_content(manifest, force=args.force, report_path=Path(args.report) if args.report else None)
        overall["content"] = res
        save_json(MANIFEST_PATH, manifest)
    print(json.dumps(overall, ensure_ascii=False))


if __name__ == "__main__":
    main()
