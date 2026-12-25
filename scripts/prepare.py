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
import concurrent.futures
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
def split_frontmatter(text: str):
    import mdrender
    return mdrender.split_frontmatter(text)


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

GEN = cfg.GENERATED
STATE = GEN / "state"
ROUTES_DIR = GEN / "data" / "routes"
API_DIR = GEN / "api"
BODIES_DIR = GEN / "bodies"
SITE_DIR = GEN / "site"
SEARCH_DIR = GEN / "search"
EXPORT_PLAIN_DIR = GEN / "exports" / "plain"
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


def renderer_context_hash() -> str:
    h = hashlib.sha256()
    h.update(b"nift-docs-renderer-cache-v2\0")
    for rel in ("scripts/mdrender.py", "scripts/prepare.py", "scripts/siteconfig.py",
                "requirements.txt", "requirements-verify.txt", "requirements.lock",
                "package.json", "package-lock.json"):
        fp = ROOT / rel
        if fp.is_file():
            h.update(rel.encode() + b"\0")
            h.update(sha256_file(fp).encode())
    try:
        from importlib import metadata
        for dist in ("markdown", "pymdown-extensions", "Pygments", "PyYAML"):
            try:
                version = metadata.version(dist)
            except Exception:
                version = "MISSING"
            h.update(dist.encode() + b"=" + version.encode() + b"\0")
    except Exception:
        h.update(b"metadata-unavailable\0")
    return h.hexdigest()[:16]


RENDERER_VERSION = renderer_context_hash()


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
    # Protect only <pre> blocks; collapse tag-boundary whitespace and newlines elsewhere.
    parts = re.split(r'(<pre\b.*?</pre>)', html_text, flags=re.S | re.I)
    for i in range(0, len(parts), 2):
        t = parts[i]
        t = re.sub(r'>\s+<', '><', t)
        t = re.sub(r'\n\s*', ' ', t)
        parts[i] = t.strip()
    return ''.join(parts)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, obj) -> bool:
    return write_if_changed(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def api_index_valid(current) -> bool:
    if not isinstance(current, dict) or not current:
        return False
    for rel, info in current.items():
        if not isinstance(rel, str) or not rel.endswith(".md") or not isinstance(info, dict):
            return False
        if info.get("rel") != rel:
            return False
        for key in ("route_name", "route", "hash", "output"):
            if not isinstance(info.get(key), str) or not info.get(key):
                return False
    return True


def context_content_digest(ctx: dict) -> str:
    payload = {k: v for k, v in ctx.items() if k != "content_digest"}
    return sha256_text(json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def api_tool_context_hash() -> str:
    h = hashlib.sha256()
    h.update(b"nift-typedoc-api-cache-v2\0")
    for rel in ("scripts/extract_api.mjs", "scripts/siteconfig.py", "package.json", "package-lock.json",
                "node_modules/typedoc/package.json", "node_modules/typedoc-plugin-markdown/package.json",
                "node_modules/typedoc-plugin-frontmatter/package.json", "node_modules/typedoc-plugin-zod/package.json"):
        fp = ROOT / rel
        if fp.is_file():
            h.update(rel.encode() + b"\0")
            h.update(sha256_file(fp).encode())
    return h.hexdigest()


def valid_cached_context(path: Path, *, name: str, locale: str, route: str, source: str):
    ctx = load_json(path, None)
    if not isinstance(ctx, dict):
        return None
    if ctx.get("name") != name or ctx.get("locale") != locale or ctx.get("route") != route:
        return None
    if ctx.get("source") != source:
        return None
    if not isinstance(ctx.get("body"), str) or not isinstance(ctx.get("headings"), list):
        return None
    if not isinstance(ctx.get("toc"), list):
        return None
    headings = ctx.get("headings") or []
    if not all(isinstance(h, dict) and isinstance(h.get("depth"), int)
               and isinstance(h.get("id"), str) and isinstance(h.get("text"), str) for h in headings):
        return None
    if ctx.get("content_digest") != context_content_digest(ctx):
        return None
    return ctx


def page_meta_ok(meta, *, locale: str, route: str, family: str, source: str) -> bool:
    return (isinstance(meta, dict) and meta.get("locale") == locale and meta.get("route") == route
            and meta.get("family") == family and meta.get("source") == source)


def translation_headings_hash(headings) -> str:
    return sha256_text(json.dumps(headings or [], sort_keys=True, ensure_ascii=False))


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


TS_IMPORT_RE = re.compile(r"""(?:from\s+|import\s*\(\s*|import\s+)['"]([^'"]+)['"]""")
TS_PKGS = ["agents-core", "agents-openai", "agents-realtime", "agents", "agents-extensions"]
TS_PKG_DEPS = {
    "agents-core": [],
    "agents-openai": ["agents-core"],
    "agents-realtime": ["agents-core"],
    "agents": ["agents-core", "agents-openai", "agents-realtime"],
    "agents-extensions": ["agents-core", "agents"],
}
# Packages whose emitted declarations are required for TypeDoc type resolution.
TS_DECL_NEEDED = ["agents-core", "agents-openai", "agents-realtime", "agents"]


def package_files(pkg: str) -> dict[str, str]:
    base = cfg.UPSTREAM / "packages" / pkg
    out = {}
    for sub in ["src", "package.json", "tsconfig.json"]:
        pth = base / sub
        if pth.is_file():
            out[pth.relative_to(cfg.UPSTREAM).as_posix()] = sha256_file(pth)
        elif pth.is_dir():
            for f in sorted(pth.rglob("*")):
                if f.is_file():
                    out[f.relative_to(cfg.UPSTREAM).as_posix()] = sha256_file(f)
    return out


def resolve_ts_file(base: Path) -> Path | None:
    cands = [base]
    if base.suffix == ".js":
        cands.insert(0, base.with_suffix(".ts"))
        cands.append(base.with_suffix(".tsx"))
    if base.suffix not in (".ts", ".tsx", ".d.ts", ".json"):
        cands.extend([Path(str(base) + ".ts"), Path(str(base) + ".tsx"), base / "index.ts", base / "index.tsx"])
    for c in cands:
        if c.is_file():
            return c
    return None


def ts_config_closure(entry_rel: str) -> set[str]:
    entry = cfg.UPSTREAM / entry_rel
    seen = set()
    stack = [entry]
    while stack:
        f = stack.pop()
        if not f.is_file():
            f2 = resolve_ts_file(f)
            if not f2:
                continue
            f = f2
        try:
            rel = f.relative_to(cfg.UPSTREAM).as_posix()
        except Exception:
            continue
        if rel in seen:
            continue
        seen.add(rel)
        if f.suffix not in (".ts", ".tsx"):
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for m in TS_IMPORT_RE.finditer(text):
            spec = m.group(1)
            if not spec.startswith("."):
                continue
            target = (f.parent / spec.split("?")[0]).resolve()
            t = resolve_ts_file(target)
            if t is not None:
                stack.append(t)
    return seen


def compile_declarations(pkgs: set[str]) -> dict:
    tsc = ROOT / "node_modules" / ".bin" / "tsc"
    done = set()
    timings = {}
    pending = set(pkgs)
    while pending:
        ready = sorted(p for p in pending if all(d in done or d not in pkgs for d in TS_PKG_DEPS.get(p, [])))
        if not ready:
            ready = sorted(pending)
        t0 = time.perf_counter()
        def run_one(pkg):
            tsconfig = cfg.UPSTREAM / "packages" / pkg / "tsconfig.json"
            buildinfo = STATE / f"tsbuildinfo-{pkg}.json"
            args = [str(tsc), "-p", str(tsconfig), "--emitDeclarationOnly", "--noCheck",
                    "--incremental", "--tsBuildInfoFile", str(buildinfo), "--pretty", "false"]
            proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            marker = cfg.UPSTREAM / "packages" / pkg / "dist" / "index.d.ts"
            if not marker.exists():
                raise RuntimeError(f"declaration emit failed for {pkg}: {proc.stdout[-2000:]}{proc.stderr[-2000:]}")
            return pkg, proc.returncode
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(ready))) as ex:
            for pkg, rc in ex.map(run_one, ready):
                done.add(pkg)
                pending.discard(pkg)
        timings["compile_" + "_".join(ready)] = round(time.perf_counter() - t0, 3)
    return timings


def phase_api(manifest: dict, force: bool = False) -> dict:
    ensure_toolchain()
    timings = {}
    t_all = time.perf_counter()
    tool_hash = api_tool_context_hash()
    tool_changed = manifest.get("api_tool_hash") != tool_hash
    stored_api_index = load_json(API_CURRENT, None) if API_CURRENT.exists() else None
    api_index_corrupt = API_CURRENT.exists() and not api_index_valid(stored_api_index)
    prev_files = manifest.get("api_package_files", {})
    current_files = {}
    changed_by_pkg = {}
    for pkg in TS_PKGS:
        cf = package_files(pkg)
        current_files[pkg] = cf
        pf = prev_files.get(pkg, {})
        changed = sorted(k for k in set(cf) | set(pf) if cf.get(k) != pf.get(k))
        changed_by_pkg[pkg] = changed
    pkg_changed = {p: bool(changed_by_pkg[p]) for p in TS_PKGS}
    tsconfig_changed = {p: any(not rel.startswith("src/") for rel in changed_by_pkg[p]) for p in TS_PKGS}

    # Decide which TypeDoc entry configurations need to run.
    closures = {}
    selected_outs = []
    selected_groups = {}
    any_missing_out = False
    for group, info in cfg.API_GROUPS.items():
        group_changed_pkgs = [p for p in info["packages"] if pkg_changed.get(p)]
        out_missing = any(not (TYPEdoc_DIR / o).exists() for o in info["outputs"])
        if force or out_missing:
            any_missing_out = True
        if not (force or api_index_corrupt or tool_changed or out_missing or group_changed_pkgs):
            continue
        for c in info["configs"]:
            out = c["out"]; own = c["pkg"]; out_dir = TYPEdoc_DIR / out
            run = bool(force or api_index_corrupt or tool_changed or not out_dir.exists())
            dep_changed = any(pkg_changed.get(p) for p in info["packages"] if p != own)
            if dep_changed or tsconfig_changed.get(own):
                run = True
            elif pkg_changed.get(own):
                if len(info["configs"]) == 1:
                    run = True
                else:
                    if out not in closures:
                        closures[out] = ts_config_closure(c["entry"])
                    changed_own = set(changed_by_pkg[own])
                    if any(rel in closures[out] for rel in changed_own):
                        run = True
            if run:
                selected_outs.append(out)
                selected_groups.setdefault(group, []).append(out)

    if selected_outs:
        # Emit declarations only for packages changed (or missing) whose declarations are inputs.
        to_compile = set()
        for p in TS_DECL_NEEDED:
            if pkg_changed.get(p) or force or not (cfg.UPSTREAM / "packages" / p / "dist" / "index.d.ts").exists():
                to_compile.add(p)
        if to_compile:
            timings.update(compile_declarations(to_compile))
        # Run one TypeDoc process per affected group (nested outputs stay within one process).
        t0 = time.perf_counter()
        def run_group(item):
            group, outs = item
            args = ["node", "scripts/extract_api.mjs", *[f"--only={o}" for o in outs]]
            proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"TypeDoc extraction failed for {group}: {proc.stdout[-2000:]}{proc.stderr[-4000:]}")
            return group
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(selected_groups))) as ex:
            list(ex.map(run_group, sorted(selected_groups.items())))
        timings["extract_api"] = round(time.perf_counter() - t0, 3)

    # Refresh API file map. On the no-change path reuse the existing map.
    current_map = None
    if selected_outs or force or api_index_corrupt or not API_CURRENT.exists() or any_missing_out:
        current = {}
        for group, info in cfg.API_GROUPS.items():
            for out_dir in info["outputs"]:
                base = TYPEdoc_DIR / out_dir
                if not base.exists():
                    continue
                for f in sorted(base.rglob("*.md")):
                    rel = f.relative_to(TYPEdoc_DIR).as_posix()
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
                    current[rel] = {"rel": rel, "group": group, "output": out_dir,
                                    "route_name": route_rel, "route": route_url,
                                    "hash": sha256_file(f), "title": api_title_for(rel)}
        saved = save_json(API_CURRENT, current)
        current_map = current
    else:
        current = load_json(API_CURRENT, {})
        current_map = current
        saved = False

    pkg_state_changed = current_files != prev_files
    if pkg_state_changed:
        manifest["api_package_files"] = current_files
    if tool_changed:
        manifest["api_tool_hash"] = tool_hash
    changed = bool(selected_outs or saved or pkg_state_changed or tool_changed or api_index_corrupt)
    timings["total"] = round(time.perf_counter() - t_all, 3)
    return {"changed": changed, "changed_groups": sorted(selected_groups), "ran_outputs": selected_outs,
            "api_files": len(current_map), "timings": timings}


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


def docs_source_hash(path: Path, rel: str, docs_root: Path, file_hash_cache: dict | None = None,
                     upstream_root: Path | None = None) -> str:
    import mdrender
    upstream = (upstream_root or cfg.UPSTREAM).resolve()
    h = hashlib.sha256()
    raw = path.read_bytes()
    h.update(raw)
    text = raw.decode("utf-8", errors="replace")
    body = text
    if text.startswith("---"):
        lines = text.splitlines()
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                body = "\n".join(lines[i + 1:])
                break
    masked, _fences = mdrender._mask_fences(body)
    defaults, named, _ = mdrender.parse_imports(masked)
    specs = sorted(set(defaults.values()) | set(named.values()))
    deps = []
    for spec in specs:
        if not spec.startswith("."):
            continue
        target = (path.parent / spec.split("?")[0]).resolve()
        try:
            trel = target.relative_to(upstream).as_posix()
        except ValueError as exc:
            raise ValueError(f"Imported local source escapes upstream root: {spec} from {rel}") from exc
        if not target.is_file():
            raise FileNotFoundError(f"Imported local source not found: {spec} from {rel}")
        key = str(target)
        if file_hash_cache is not None and key in file_hash_cache:
            fh = file_hash_cache[key]
        else:
            fh = sha256_file(target)
            if file_hash_cache is not None:
                file_hash_cache[key] = fh
        deps.append((spec, trel, fh))
    for spec, trel, fh in sorted(deps):
        h.update(spec.encode()); h.update(b"\0"); h.update(trel.encode()); h.update(b"\0"); h.update(fh.encode())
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


def unescape_typedoc_angles(text: str) -> str:
    """TypeDoc escapes angle brackets as \< and \>; Python-Markdown leaves the backslash."""
    out = []
    fence = None
    for line in text.splitlines(True):
        stripped = line.lstrip()
        m = re.match(r"(\`{3,}|~{3,})", stripped)
        if m:
            marker = m.group(1)[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            out.append(line)
            continue
        if fence is not None:
            out.append(line)
        else:
            out.append(line.replace("\\<", "&lt;").replace("\\>", "&gt;"))
    return "".join(out)


HTML_TABLE_RE = re.compile(r"(<table\b[^>]*>)(.*?)(</table>)", re.S | re.I)
HTML_CELL_RE = re.compile(r"(<(td|th)\b[^>]*>)(.*?)(</\2>)", re.S | re.I)


def render_typedoc_html_tables(text: str) -> str:
    """TypeDoc emits raw HTML tables containing Markdown in cells; render cell Markdown explicitly."""
    if "<table" not in text.lower():
        return text

    def render_cell(m):
        open_tag, tag, inner, close_tag = m.group(1), m.group(2), m.group(3), m.group(4)
        stripped = inner.strip()
        if not stripped:
            return open_tag + inner + close_tag
        rendered = markdown_to_html_safe(stripped)
        return open_tag + "\n" + rendered.strip() + "\n" + close_tag

    def render_table(m):
        return m.group(1) + HTML_CELL_RE.sub(render_cell, m.group(2)) + m.group(3)

    return HTML_TABLE_RE.sub(render_table, text)


def write_api_body(rel: str, info: dict, route_lookup: dict) -> dict:
    from mdrender import extract_plain_text, markdown_to_html, process_headings, rewrite_html_links
    src = TYPEdoc_DIR / rel
    text = src.read_text(encoding="utf-8")
    meta, body = split_frontmatter(text)
    body = unescape_typedoc_angles(body)
    body = render_typedoc_html_tables(body)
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
    ctx["content_digest"] = context_content_digest(ctx)
    return save_json(ROUTES_DIR / f"{name}.json", ctx)


def write_body_file(name: str, html_text: str) -> str:
    rel = f"generated/bodies/{name}.html"
    write_if_changed(ROOT / rel, html_text)
    return rel


def write_export_plain(name: str, title: str, url: str, body_html: str) -> None:
    from mdrender import extract_plain_text
    text = f"\n# {title}\nURL: {url}\n\n{extract_plain_text(body_html)}\n"
    write_if_changed(EXPORT_PLAIN_DIR / (name.replace("/", "__") + ".txt"), text)


def search_record(ctx: dict) -> dict:
    return search_record_parts(ctx["locale"], ctx["title"], cfg.BASE + ctx["route"],
                               ctx.get("headings") or [], ctx.get("body") or "")


def search_record_parts(locale: str, title: str, url: str, headings: list, body_html: str) -> dict:
    from mdrender import extract_plain_text
    text = extract_plain_text(body_html or "")
    return {
        "t": title,
        "u": url,
        "l": locale,
        "h": [[h["depth"], h["text"]] for h in headings][:40],
        "x": text[:2000 if cfg.VARIANT == "agent" else 2500],
    }


def update_search_records(updates: dict, removals: dict) -> set[str]:
    if not updates and not removals:
        return set()
    dirty = set()
    by_locale = {}
    for name, rec in updates.items():
        loc = rec["l"]
        dirty.add(loc)
        if loc not in by_locale:
            by_locale[loc] = load_json(SEARCH_DIR / "records" / f"{loc}.json", {})
        by_locale[loc][name] = rec
    for name, loc in removals.items():
        dirty.add(loc)
        if loc not in by_locale:
            by_locale[loc] = load_json(SEARCH_DIR / "records" / f"{loc}.json", {})
        if name in by_locale[loc]:
            del by_locale[loc][name]
    for loc in sorted(dirty):
        save_json(SEARCH_DIR / "records" / f"{loc}.json", by_locale[loc])
    return dirty


def ts_nav_stamp() -> str:
    h = hashlib.sha256()
    h.update((cfg.UPSTREAM / "docs" / "astro.config.mjs").read_bytes())
    h.update(sha256_file(ROOT / "scripts" / "extract_nav.mjs").encode())
    h.update(repr((cfg.LOCALES, cfg.LOCALE_LABELS, cfg.BASE)).encode())
    return h.hexdigest()


_API_WORK_INFO = None
_API_WORK_LOOKUP = None


def _api_body_worker(rel):
    info = _API_WORK_INFO[rel]
    body = write_api_body(rel, info, _API_WORK_LOOKUP)
    save_json(API_DIR / (info["route_name"] + ".json"), body)
    return rel, body["title"]


def phase_content(manifest: dict, force: bool = False, report_path: Path | None = None) -> dict:
    t0 = time.perf_counter()
    timings = {}
    api_current = load_json(API_CURRENT, None)
    if API_CURRENT.exists() and not api_index_valid(api_current):
        raise SystemExit("generated/state/api-current.json is corrupt or incomplete; re-run scripts/build.py or scripts/prepare.py --phase api")
    if not API_CURRENT.exists() or not isinstance(api_current, dict):
        api_current = {}
    prev_pages = manifest.get("pages", {})
    notfound_name = "404"
    old_names = set(prev_pages.keys())
    new_pages = {}
    search_updates = {}
    search_removals = {}
    rendered = 0
    skipped = 0
    english_changed = False
    manifest_changed = False

    api_route_lookup = {rel: info["route"] for rel, info in api_current.items()}
    ns_first = {}
    for rel, info in sorted(api_current.items()):
        if "/@openai/namespaces/" not in rel:
            continue
        prefix = rel.split("/@openai/namespaces/", 1)[0] + "/@openai/namespaces/" + rel.split("/@openai/namespaces/", 1)[1].split("/", 1)[0] + "/"
        ns_first.setdefault(prefix, info["route"])
    for prefix, route in ns_first.items():
        api_route_lookup[prefix + "README.md"] = route

    # Site metadata and assets version (write only when changed)
    if save_json(SITE_DIR / "site.json", {
        "base": cfg.BASE,
        "origin": cfg.SITE_ORIGIN, "title": cfg.SITE_TITLE, "subtitle": cfg.SITE_SUBTITLE,
        "locales": cfg.LOCALES, "locale_labels": cfg.LOCALE_LABELS,
        "variant": cfg.VARIANT, "upstream_commit": cfg.UPSTREAM_COMMIT,
    }):
        manifest_changed = True
    asset_version = ""
    for asset_name in ("site.css", "site.js"):
        ap = cfg.PUBLIC / "assets" / asset_name
        if ap.exists():
            asset_version += sha256_file(ap)
    asset_version = sha256_text(asset_version)[:12]
    if save_json(SITE_DIR / "assets.json", {
        "version": asset_version,
        "css_url": cfg.BASE + "/assets/site.css?v=" + asset_version,
        "js_url": cfg.BASE + "/assets/site.js?v=" + asset_version,
    }):
        manifest_changed = True

    # Navigation cache
    t_nav = time.perf_counter()
    nstamp = ts_nav_stamp()
    nav_files_ok = all((SITE_DIR / "nav" / f"{loc}.json").exists() for loc in cfg.LOCALES)
    if force or not nav_files_ok or manifest.get("nav_stamp") != nstamp or not manifest.get("nav_order"):
        navs = parse_ts_nav(manifest)
        for loc, nav in navs.items():
            save_json(SITE_DIR / "nav" / f"{loc}.json", nav)
        manifest["nav_stamp"] = nstamp
        manifest_changed = True
    orders = manifest.get("nav_order", {})
    timings["nav"] = round(time.perf_counter() - t_nav, 4)

    nav_neighbors = {}
    for loc in cfg.LOCALES:
        order = orders.get(loc) or []
        hrefs = [h for h, _ in order]
        titles = {h: t for h, t in order}
        mp = {}
        for i, h in enumerate(hrefs):
            prev_link = {"href": hrefs[i - 1], "title": titles.get(hrefs[i - 1], hrefs[i - 1])} if i > 0 else None
            next_link = {"href": hrefs[i + 1], "title": titles.get(hrefs[i + 1], hrefs[i + 1])} if i + 1 < len(hrefs) else None
            mp[h] = (prev_link, next_link)
        nav_neighbors[loc] = mp

    # Docs specs
    docs_entries = docs_source_files()
    docs_pages = []
    for pth, rel in docs_entries:
        locale = page_locale_from_rel(rel)
        route = source_to_route(rel)
        if locale != "en" and rel.startswith(locale + "/"):
            route_rel = source_to_route(rel[len(locale) + 1:], strip_locale=True)
        else:
            route_rel = route
        docs_pages.append({"path": pth, "rel": rel, "locale": locale, "route": route, "route_rel": route_rel,
                           "name": page_name_for_route(route), "kind": "doc"})

    # API spec/body setup
    api_previous_files = manifest.get("api_files", {})
    api_bodies_dir = API_DIR
    api_changed_rel = set()
    prev_api_bodies = manifest.get("api_bodies", {})

    def api_render_hash(info):
        return sha256_text(info["hash"] + RENDERER_VERSION)

    for rel, info in api_current.items():
        prev = api_previous_files.get(rel)
        body_path = api_bodies_dir / (info["route_name"] + ".json")
        if force or not prev or prev.get("render_hash") != api_render_hash(info) or not body_path.exists():
            api_changed_rel.add(rel)
    removed_api_rels = set(api_previous_files) - set(api_current)
    if api_changed_rel or removed_api_rels:
        manifest_changed = True
    if api_changed_rel:
        import mdrender  # preload parser before any fork pool
        titles = {}
        if len(api_changed_rel) > 4 and hasattr(os, "fork"):
            global _API_WORK_INFO, _API_WORK_LOOKUP
            _API_WORK_INFO = api_current
            _API_WORK_LOOKUP = api_route_lookup
            import multiprocessing as mp
            ctxa = mp.get_context("fork")
            with ctxa.Pool(processes=min(6, os.cpu_count() or 2, len(api_changed_rel))) as pool:
                for rel, title in pool.map(_api_body_worker, sorted(api_changed_rel)):
                    titles[rel] = title
        else:
            for rel in sorted(api_changed_rel):
                info = api_current[rel]
                body = write_api_body(rel, info, api_route_lookup)
                save_json(api_bodies_dir / (info["route_name"] + ".json"), body)
                titles[rel] = body["title"]
        for rel in sorted(api_changed_rel):
            info = api_current[rel]
            prev_api_bodies[rel] = {"hash": info["hash"], "render_hash": api_render_hash(info), "route_name": info["route_name"], "title": titles.get(rel, info.get("title", rel))}
    for rel in removed_api_rels:
        old = api_previous_files.get(rel) or {}
        rn = old.get("route_name")
        if rn:
            try:
                (api_bodies_dir / (rn + ".json")).unlink()
            except FileNotFoundError:
                pass
        prev_api_bodies.pop(rel, None)
    manifest["api_bodies"] = prev_api_bodies
    new_api_files = {rel: {"hash": info["hash"], "render_hash": api_render_hash(info),
                           "route_name": info["route_name"], "route": info["route"], "title": info["title"]}
                     for rel, info in api_current.items()}
    if new_api_files != api_previous_files:
        manifest["api_files"] = new_api_files
        manifest_changed = True

    api_page_specs = []
    for rel, info in api_current.items():
        en_route = info["route"]
        for loc in cfg.LOCALES:
            route = en_route if loc == "en" else "/" + loc + en_route
            api_page_specs.append({"rel": rel, "locale": loc, "route": route, "route_rel": en_route,
                                   "name": page_name_for_route(route), "info": info})
    current_names = {s["name"] for s in docs_pages} | {s["name"] for s in api_page_specs} | {"404"}

    for old_name, old_meta in list(prev_pages.items()):
        if old_name not in current_names:
            for fp in (ROUTES_DIR / f"{old_name}.json", BODIES_DIR / f"{old_name}.html",
                       EXPORT_PLAIN_DIR / (old_name.replace("/", "__") + ".txt")):
                try:
                    fp.unlink()
                except FileNotFoundError:
                    pass
            search_removals[old_name] = old_meta.get("locale", "en")
            if old_meta.get("locale", "en") == "en":
                english_changed = True
            del prev_pages[old_name]
            manifest_changed = True
    route_set_changed = old_names != current_names

    # Docs rendering
    t_docs = time.perf_counter()
    docs_pages_sorted = sorted(docs_pages, key=lambda x: (x["locale"] != "en", x["rel"]))
    rendered_english = {}
    file_hash_cache = {}
    for spec in docs_pages_sorted:
        rel = spec["rel"]; locale = spec["locale"]; path = spec["path"]
        name = spec["name"]; route = spec["route"]; route_rel = spec["route_rel"]
        source_hash = docs_source_hash(path, rel, cfg.DOCS_ROOT, file_hash_cache) + RENDERER_VERSION
        if locale != "en":
            en_rel = rel[len(locale) + 1 :] if rel.startswith(locale + "/") else rel
            source_hash += translation_headings_hash(rendered_english.get(en_rel) or [])
        prev_meta = prev_pages.get(name)
        context_path = ROUTES_DIR / f"{name}.json"
        body_file_path = BODIES_DIR / f"{name}.html"
        full_href = cfg.BASE + route
        prev_link, next_link = nav_neighbors.get(locale, {}).get(full_href, (None, None))
        cached_ctx = valid_cached_context(context_path, name=name, locale=locale, route=route, source=rel) if context_path.exists() else None
        prev_ok = page_meta_ok(prev_meta, locale=locale, route=route, family="doc", source=rel)
        need_render = bool(force or not prev_ok or prev_meta.get("source_hash") != source_hash
                           or cached_ctx is None
                           or (cfg.SHARED_API_BODIES and not body_file_path.exists()))
        if not need_render and prev_ok:
            if prev_meta.get("prev") != prev_link or prev_meta.get("next") != next_link:
                ctx = cached_ctx
                ctx["prev"] = prev_link; ctx["next"] = next_link
                write_context(name, ctx)
                search_updates[name] = search_record(ctx)
                meta = dict(prev_meta); meta["prev"] = prev_link; meta["next"] = next_link
                new_pages[name] = meta
                if locale == "en":
                    rendered_english[rel] = ctx.get("headings") or []
                manifest_changed = True
                skipped += 1
                continue
            else:
                new_pages[name] = prev_meta
                if locale == "en":
                    rendered_english[rel] = cached_ctx.get("headings") or []
                skipped += 1
                continue
        if need_render:
            from mdrender import MDXRenderer, process_headings, rewrite_html_links, split_frontmatter as _split_fm
            text = path.read_text(encoding="utf-8")
            meta, _ = _split_fm(text)
            renderer = MDXRenderer(path, cfg.UPSTREAM, locale=locale)
            _, html, _ = renderer.render(text)
            html = rewrite_html_links(html, rel, locale, api_route_lookup, cfg.MODE, cfg.BASE, cfg.LOCALES)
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
            html = minify_html_light(html)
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
            body_for_ctx = html
            body_file = None
            if cfg.SHARED_API_BODIES:
                body_file = write_body_file(name, html)
                body_for_ctx = ""
            ctx = make_context(name=name, locale=locale, route_rel=route_rel, route_url=route,
                               title=title, description=description, body=body_for_ctx, headings=headings,
                               layout=layout, source_rel=rel, prev=prev_link, next_link=next_link,
                               body_file=body_file)
            write_context(name, ctx)
            if locale == "en":
                write_export_plain(name, title, cfg.BASE + route, html)
                english_changed = True
            search_updates[name] = search_record_parts(locale, title, cfg.BASE + route, headings, html)
            new_pages[name] = {"source_hash": source_hash, "locale": locale, "route": route, "title": title,
                               "family": "doc", "source": rel, "prev": prev_link, "next": next_link}
            rendered += 1
            manifest_changed = True
    timings["docs"] = round(time.perf_counter() - t_docs, 3)

    # API pages
    t_api = time.perf_counter()
    api_body_cache = {}
    for spec in api_page_specs:
        rel = spec["rel"]; locale = spec["locale"]; route = spec["route"]; route_rel = spec["route_rel"]
        name = spec["name"]; info = spec["info"]
        prev_meta = prev_pages.get(name)
        context_path = ROUTES_DIR / f"{name}.json"
        body_file_path = BODIES_DIR / f"{name}.html"
        body_hash = api_render_hash(info)
        cached_ctx = valid_cached_context(context_path, name=name, locale=locale, route=route, source=rel) if context_path.exists() else None
        prev_ok = page_meta_ok(prev_meta, locale=locale, route=route, family="api", source=rel)
        need_render = bool(force or not prev_ok or prev_meta.get("source_hash") != body_hash
                           or cached_ctx is None
                           or (cfg.SHARED_API_BODIES and not body_file_path.exists()))
        if not need_render and prev_ok:
            new_pages[name] = prev_meta
            skipped += 1
            continue
        if rel not in api_body_cache:
            body_json_path = API_DIR / (info["route_name"] + ".json")
            body_data = load_json(body_json_path, None)
            if body_data is None:
                body_data = write_api_body(rel, info, api_route_lookup)
                save_json(body_json_path, body_data)
            api_body_cache[rel] = body_data
        body_data = api_body_cache[rel]
        body_html = minify_html_light(localize_body(body_data["body"], locale))
        body_for_ctx = body_html
        body_file = None
        if cfg.SHARED_API_BODIES:
            body_file = write_body_file(name, body_html)
            body_for_ctx = ""
        title = body_data["title"]
        ctx = make_context(
            name=name, locale=locale, route_rel=route_rel, route_url=route,
            title=title, description=body_data.get("description", ""), body=body_for_ctx,
            headings=body_data.get("headings", []), layout="api", source_rel=rel, prev=None,
            next_link=None, body_file=body_file,
        )
        write_context(name, ctx)
        if locale == "en":
            write_export_plain(name, title, cfg.BASE + route, body_html)
            english_changed = True
        search_updates[name] = search_record_parts(locale, title, cfg.BASE + route,
                                                   body_data.get("headings", []), body_html)
        new_pages[name] = {"source_hash": body_hash, "locale": locale, "route": route,
                           "title": title, "family": "api", "source": rel}
        rendered += 1
        manifest_changed = True
    timings["api_render"] = round(time.perf_counter() - t_api, 3)

    # 404 page
    body404 = ('<p>This page was not found. The documentation route may have moved or no longer exists.</p>'
               '<p><a href="' + cfg.BASE + '/">Return to the documentation home</a></p>')
    h404 = sha256_text(body404) + RENDERER_VERSION
    prev404 = prev_pages.get(notfound_name)
    prev404_ok = page_meta_ok(prev404, locale="en", route="/404.html", family="notfound", source="")
    ctx404 = valid_cached_context(ROUTES_DIR / "404.json", name="404", locale="en", route="/404.html", source="") if (ROUTES_DIR / "404.json").exists() else None
    if force or not prev404_ok or prev404.get("source_hash") != h404 or ctx404 is None:
        ctx = make_context(name="404", locale="en", route_rel="404", route_url="/404.html",
                           title="Page not found", description="Page not found", body=body404,
                           headings=[], layout="notfound", source_rel="")
        write_context("404", ctx)
        new_pages[notfound_name] = {"source_hash": h404, "locale": "en", "route": "/404.html",
                                    "title": "Page not found", "family": "notfound", "source": ""}
        rendered += 1
        english_changed = True
        manifest_changed = True
    else:
        new_pages[notfound_name] = prev404
        skipped += 1

    manifest["pages"] = new_pages
    if rendered or route_set_changed or force or not TRACKED.exists() or not (GEN / "routes.jsonl").exists():
        entries = [{"name": name, "title": new_pages[name].get("title", name), "template": "templates/page.html"}
                   for name in sorted(new_pages)]
        write_if_changed(TRACKED, json.dumps({"tracked": entries}, ensure_ascii=False, separators=(",", ":")))
        rows = [{"name": name, "route": new_pages[name].get("route"), "locale": new_pages[name].get("locale"),
                 "family": new_pages[name].get("family"), "title": new_pages[name].get("title"),
                 "source": new_pages[name].get("source")} for name in sorted(new_pages)]
        write_if_changed(GEN / "routes.jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")

    t_s = time.perf_counter()
    search_locales = update_search_records(search_updates, search_removals)
    timings["search_records"] = round(time.perf_counter() - t_s, 4)
    timings["total"] = round(time.perf_counter() - t0, 4)
    result = {
        "pages": len(new_pages), "rendered": rendered, "skipped": skipped,
        "api_files": len(api_current), "api_rendered": len(api_changed_rel),
        "route_set_changed": route_set_changed, "english_changed": english_changed,
        "manifest_changed": manifest_changed, "search_locales": sorted(search_locales),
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
