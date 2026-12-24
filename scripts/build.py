#!/usr/bin/env python3
"""Complete production-equivalent publication pipeline for the Nift documentation migration.

Fast path goals:
- preparation runs in-process (single interpreter, no phase subprocesses)
- unchanged inputs do no page, search or export work
- search indexes and llms/sitemap exports update only when their inputs change
- stale output pruning runs only when the route set changes
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg
import build_search
import prepare

GEN = cfg.GENERATED
PUBLIC = cfg.PUBLIC
STATE = GEN / "state"
EXPORTS_PLAIN = GEN / "exports" / "plain"


def nift_bin():
    return os.environ.get("NIFT_BIN") or shutil.which("nift") or "nift"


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


def plain_path(name: str) -> Path:
    return EXPORTS_PLAIN / (name.replace("/", "__") + ".txt")


def write_export_plain(name: str, title: str, url: str, body_html: str) -> None:
    from mdrender import extract_plain_text
    text = f"\n# {title}\nURL: {url}\n\n{extract_plain_text(body_html)}\n"
    write_if_changed(plain_path(name), text)


def run(cmd, env=None, check=True):
    print("+", " ".join(map(str, cmd)), flush=True)
    e = os.environ.copy()
    if env:
        e.update(env)
    return subprocess.run(cmd, cwd=ROOT, env=e, check=check)


def clean_cold():
    t0 = time.perf_counter()
    for p in [GEN, ROOT / ".nift" / "public", ROOT / ".nift" / "identity-stage1", PUBLIC / "search"]:
        if p.exists():
            shutil.rmtree(p)
    for p in (ROOT / ".nift").glob("*"):
        if p.name in ("config.json", "tracked.json"):
            continue
        if p.is_file():
            p.unlink()
    for hp in list(PUBLIC.rglob("*.html")):
        hp.unlink()
    for f in ["sitemap.xml", "sitemap-index.xml", "sitemap-0.xml", "llms.txt", "llms-full.txt"]:
        p = PUBLIC / f
        if p.exists():
            p.unlink()
    for d in sorted((p for p in PUBLIC.rglob("*") if p.is_dir()), key=lambda x: len(x.parts), reverse=True):
        if d == PUBLIC / "assets" or (PUBLIC / "assets") in d.parents:
            continue
        try:
            d.rmdir()
        except OSError:
            pass
    return round(time.perf_counter() - t0, 3)


def publish_assets():
    t0 = time.perf_counter()
    src = cfg.UPSTREAM / "docs" / "src" / "assets" / "images"
    dst = PUBLIC / "assets" / "images"
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    if src.exists():
        for p in src.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(src)
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            if not out.exists() or out.stat().st_size != p.stat().st_size or out.read_bytes() != p.read_bytes():
                out.write_bytes(p.read_bytes())
                copied += 1
    return {"seconds": round(time.perf_counter() - t0, 3), "copied": copied}


def prune_stale_html():
    t0 = time.perf_counter()
    names = set()
    routes = GEN / "routes.jsonl"
    if routes.exists():
        for line in routes.read_text(encoding="utf-8").splitlines():
            if line.strip():
                names.add(json.loads(line)["name"])
    removed = 0
    for hp in list(PUBLIC.rglob("*.html")):
        rel = hp.relative_to(PUBLIC).as_posix()
        if rel.startswith("assets/"):
            continue
        name = rel[:-5]
        if name not in names:
            hp.unlink()
            removed += 1
    return {"seconds": round(time.perf_counter() - t0, 3), "removed": removed}


def publish_exports(routes_changed: bool, full_export: bool, force: bool = False):
    t0 = time.perf_counter()
    out_sitemap = PUBLIC / "sitemap.xml"
    out_llms = PUBLIC / "llms.txt"
    out_full = PUBLIC / "llms-full.txt"
    need_full = force or full_export or routes_changed or not out_full.exists()
    need_index = force or routes_changed or not out_sitemap.exists() or not out_llms.exists()
    if not need_full and not need_index:
        return {"seconds": round(time.perf_counter() - t0, 4), "skipped": True}
    routes = []
    if (GEN / "routes.jsonl").exists():
        for line in (GEN / "routes.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                routes.append(json.loads(line))
    routes.sort(key=lambda r: r.get("route") or "")
    base_url = cfg.SITE_ORIGIN.rstrip("/") + cfg.BASE
    urls = []
    llms_lines = [f"# {cfg.SITE_TITLE} ({cfg.SITE_SUBTITLE})", "",
                  f"Unofficial Nift migration experiment. Upstream source: {'openai/openai-agents-python' if cfg.MODE == 'py' else 'openai/openai-agents-js'}@{cfg.UPSTREAM_COMMIT}.", ""]
    full_parts = [llms_lines[0], "", llms_lines[2], ""]
    missing_plain = []
    for r in routes:
        if r.get("family") == "notfound":
            continue
        route = r.get("route") or "/"
        url = base_url + route
        urls.append(url)
        if r.get("locale") == "en":
            llms_lines.append(f"- [{r['title']}]({url})")
            pp = plain_path(r["name"])
            if pp.exists():
                if need_full:
                    full_parts.append(pp.read_text(encoding="utf-8"))
            else:
                missing_plain.append(r)
    if need_full and missing_plain:
        from mdrender import extract_plain_text
        # Recovery path for deleted intermediate caches: reconstruct from contexts.
        for r in missing_plain:
            ctx_path = GEN / "data" / "routes" / (r["name"] + ".json")
            if not ctx_path.exists():
                continue
            ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
            raw_body = ctx.get("body", "")
            if not raw_body and ctx.get("body_file"):
                bp = ROOT / ctx["body_file"]
                if bp.exists():
                    raw_body = bp.read_text(encoding="utf-8", errors="replace")
            text = f"\n# {r['title']}\nURL: {base_url + (r.get('route') or '/')}\n\n{extract_plain_text(raw_body)}\n"
            write_export_plain(r["name"], r["title"], base_url + (r.get("route") or "/"), raw_body)
            full_parts.append(text)
    if need_index:
        sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u in urls:
            sitemap.append(f"<url><loc>{escape(u)}</loc></url>")
        sitemap.append("</urlset>")
        write_if_changed(out_sitemap, "\n".join(sitemap) + "\n")
        write_if_changed(out_llms, "\n".join(llms_lines) + "\n")
    if need_full:
        write_if_changed(out_full, "".join(full_parts))
    return {"seconds": round(time.perf_counter() - t0, 3), "urls": len(urls), "skipped": False}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def nift_fingerprint() -> str:
    h = hashlib.sha256()
    h.update(b"nift-4.20.0")
    nb = nift_bin()
    p = Path(nb)
    if p.exists():
        st = p.stat(); h.update(str(st.st_mtime_ns).encode()); h.update(str(st.st_size).encode())
    h.update(nb.encode())
    files = []
    tdir = ROOT / "templates"
    if tdir.exists():
        files += sorted(x for x in tdir.rglob("*") if x.is_file())
    files += [ROOT / ".nift" / "config.json", GEN / "site" / "site.json", GEN / "site" / "assets.json"]
    ndir = GEN / "site" / "nav"
    if ndir.exists():
        files += sorted(x for x in ndir.rglob("*") if x.is_file())
    sdir = ROOT / "scripts"
    if sdir.exists():
        files += sorted(x for x in sdir.rglob("*") if x.is_file() and "__pycache__" not in x.parts)
    for extra in ("package.json", "requirements.txt", "upstream/pnpm-lock.yaml", "upstream/uv.lock"):
        ep = ROOT / extra
        if ep.is_file():
            files.append(ep)
    for f in files:
        if f.is_file():
            h.update(str(f.relative_to(ROOT)).encode())
            h.update(f.read_bytes())
    return h.hexdigest()


def public_file_stats():
    out = {}
    if not PUBLIC.exists():
        return out
    for p in sorted(PUBLIC.rglob("*")):
        if p.is_file() and not p.is_symlink():
            st = p.stat()
            out[p.relative_to(PUBLIC).as_posix()] = [st.st_size, st.st_mtime_ns]
    return out


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_outputs(marker: dict, check_hashes: bool = False):
    stats = public_file_stats()
    prev_stats = marker.get("output_stats") or {}
    prev_hashes = marker.get("output_hashes") or {}
    mismatched = set()
    for rel, val in prev_stats.items():
        if stats.get(rel) != val:
            mismatched.add(rel)
    if check_hashes:
        for rel, val in prev_hashes.items():
            if rel in mismatched:
                continue
            p = PUBLIC / rel
            if not p.is_file():
                mismatched.add(rel)
            elif hash_file(p) != val:
                mismatched.add(rel)
    return {
        "checked_files": len(prev_stats),
        "hashed_files": len(prev_hashes) if check_hashes else 0,
        "mismatched": sorted(mismatched),
        "mismatched_count": len(mismatched),
        "extra_files": sorted(set(stats) - set(prev_stats)),
    }


def update_output_marker(prev_marker: dict, fingerprint: str) -> dict:
    stats = public_file_stats()
    prev_stats = prev_marker.get("output_stats") or {}
    prev_hashes = prev_marker.get("output_hashes") or {}
    hashes = {}
    rehashed = 0
    for rel, stat in stats.items():
        old_stat = prev_stats.get(rel)
        old_hash = prev_hashes.get(rel)
        if old_hash and old_stat == stat:
            hashes[rel] = old_hash
        else:
            hashes[rel] = hash_file(PUBLIC / rel)
            rehashed += 1
    return {
        "fingerprint": fingerprint,
        "timestamp": time.time(),
        "output_stats": stats,
        "output_hashes": hashes,
        "rehashed_files": rehashed,
    }


def outputs_present() -> bool:
    routes = GEN / "routes.jsonl"
    if not routes.exists():
        return False
    for line in routes.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        name = json.loads(line).get("name")
        if name and not (PUBLIC / (name + ".html")).is_file():
            return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cold", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--skip-prepare", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--skip-search", action="store_true")
    ap.add_argument("--skip-exports", action="store_true")
    ap.add_argument("--no-report", action="store_true")
    ap.add_argument("--profile", action="store_true", help="emit detailed stage timings")
    ap.add_argument("--verify-outputs", action="store_true", help="verify published output hashes against the cached output marker")
    ap.add_argument("--repair-outputs", action="store_true", help="verify outputs and repair mismatched or corrupted published files")
    args = ap.parse_args()
    total0 = time.perf_counter()
    report = {"pipeline": cfg.VARIANT, "project": cfg.PROJECT, "nift_manifest": "r2"}
    if args.cold:
        report["clean"] = clean_cold()
    report["assets"] = publish_assets()
    manifest_path = GEN / "state" / "manifest.json"
    manifest = prepare.load_json(manifest_path, {})
    manifest.setdefault("pages", {})
    route_set_changed = False
    english_changed = False
    search_locales = set()
    if not args.skip_prepare:
        t0 = time.perf_counter()
        api_res = prepare.phase_api(manifest, force=args.force or args.cold)
        report["api_extract_seconds"] = round(time.perf_counter() - t0, 3)
        report["api"] = api_res
        t0 = time.perf_counter()
        content_res = prepare.phase_content(manifest, force=args.force or args.cold,
                                            report_path=(GEN / "state" / "content-report.json") if args.profile else None)
        report["prepare_seconds"] = round(time.perf_counter() - t0, 3)
        report["prepare"] = content_res
        route_set_changed = bool(content_res.get("route_set_changed"))
        english_changed = bool(content_res.get("english_changed"))
        search_locales = set(content_res.get("search_locales") or [])
        if api_res.get("changed") or content_res.get("manifest_changed") or args.cold or args.force:
            prepare.save_json(manifest_path, manifest)
    if args.cold:
        # clean_cold removed all HTML; nothing can be stale.
        report["prune"] = {"seconds": 0.0, "removed": 0, "skipped": True}
    elif args.force or route_set_changed:
        report["prune"] = prune_stale_html()
    else:
        report["prune"] = {"seconds": 0.0, "removed": 0, "skipped": True}
    nift_marker = GEN / "state" / "nift-ok.json"
    fp = None
    nift_skipped = False
    recovery_needed = False
    search_recovery = False
    exports_recovery = False
    marker = prepare.load_json(nift_marker, {}) if hasattr(prepare, "load_json") else {}
    prev_marker = dict(marker) if isinstance(marker, dict) else {}
    if args.verify_outputs or args.repair_outputs:
        verification = verify_outputs(marker, check_hashes=True)
        report["output_verification"] = verification
        if verification["mismatched"] and args.repair_outputs:
            for rel in verification["mismatched"]:
                try:
                    (PUBLIC / rel).unlink()
                except FileNotFoundError:
                    pass
            recovery_needed = True
            search_recovery = any(rel.startswith("search/") for rel in verification["mismatched"])
            exports_recovery = any(rel in ("sitemap.xml", "llms.txt", "llms-full.txt") for rel in verification["mismatched"])
        if args.verify_outputs and not args.repair_outputs:
            if not args.no_report:
                STATE.mkdir(parents=True, exist_ok=True)
                write_if_changed(GEN / "build-report.json", json.dumps(report, indent=2) + "\n")
            print(json.dumps(report, indent=2))
            return 1 if verification["mismatched"] else 0
    prep_changed = bool(report.get("prepare", {}).get("rendered", 0) or route_set_changed
                        or report.get("prepare", {}).get("manifest_changed"))
    # Cheap output-stat validation runs on every non-cold build, including builds
    # where preparation changed other pages, so externally modified/corrupted
    # outputs are repaired rather than silently retained.
    if not args.cold and not recovery_needed and marker.get("output_stats"):
        verification = verify_outputs(marker, check_hashes=False)
        if verification["mismatched"]:
            report["output_recovery"] = {"mode": "fast-stat-mismatch", "mismatched": verification["mismatched"][:50],
                                         "mismatched_count": verification["mismatched_count"]}
            for rel in verification["mismatched"]:
                try:
                    (PUBLIC / rel).unlink()
                except FileNotFoundError:
                    pass
            recovery_needed = True
            search_recovery = any(rel.startswith("search/") for rel in verification["mismatched"])
            exports_recovery = any(rel in ("sitemap.xml", "llms.txt", "llms-full.txt") for rel in verification["mismatched"])
    if not (args.cold or args.full or args.force or args.skip_prepare or recovery_needed):
        fp = nift_fingerprint()
        if (not prep_changed and marker.get("fingerprint") == fp
                and (ROOT / ".nift" / "public").exists() and outputs_present()):
            nift_skipped = True
    if nift_skipped:
        report["nift_build_seconds"] = 0.0
        report["nift_skipped"] = True
    else:
        t0 = time.perf_counter()
        force_all = args.full or args.cold or recovery_needed
        proc = run([nift_bin(), "build", *(["--all"] if force_all else [])],
                   env={"NIFT_SKIP_PREPARE": "1"}, check=False)
        if proc.returncode != 0:
            sys.exit(proc.returncode)
        report["nift_build_seconds"] = round(time.perf_counter() - t0, 3)
        if recovery_needed:
            report["nift_recovery_full_republish"] = True
        if fp is None:
            fp = nift_fingerprint()
    if not args.skip_search:
        if search_recovery:
            report["search"] = build_search.build(force=True, report=False)
        else:
            report["search"] = build_search.build(locales=search_locales if not (args.force or args.cold) else None, report=False)
    else:
        report["search"] = {"seconds": 0.0, "skipped": True}
    if not args.skip_exports:
        report["exports"] = publish_exports(routes_changed=route_set_changed,
                                            full_export=english_changed or args.cold or args.force or recovery_needed,
                                            force=args.force or args.cold or exports_recovery or recovery_needed)
    else:
        report["exports"] = {"seconds": 0.0, "skipped": True}
    if not nift_skipped or recovery_needed:
        if fp is None:
            fp = nift_fingerprint()
        updated = update_output_marker(prev_marker, fp)
        report["output_marker"] = {"files": len(updated["output_stats"]), "rehashed_files": updated["rehashed_files"]}
        if hasattr(prepare, "save_json"):
            prepare.save_json(nift_marker, updated)
        else:
            STATE.mkdir(parents=True, exist_ok=True)
            nift_marker.write_text(json.dumps(updated, separators=(",", ":")))
    report["total_seconds"] = round(time.perf_counter() - total0, 3)
    if args.profile or args.cold or args.full or args.force:
        files = sum(1 for p in PUBLIC.rglob("*") if p.is_file()) if PUBLIC.exists() else 0
        report["output_files"] = files
        report["output_bytes"] = sum(p.stat().st_size for p in PUBLIC.rglob("*") if p.is_file()) if PUBLIC.exists() else 0
        report["html_pages"] = sum(1 for p in PUBLIC.rglob("*.html")) if PUBLIC.exists() else 0
    if not args.no_report:
        STATE.mkdir(parents=True, exist_ok=True)
        write_if_changed(GEN / "build-report.json", json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
