#!/usr/bin/env python3
"""Complete production-equivalent publication pipeline for the Nift documentation migration."""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg
import build_search

GEN = cfg.GENERATED
PUBLIC = cfg.PUBLIC
STATE = GEN / "state"


def nift_bin():
    return os.environ.get("NIFT_BIN") or shutil.which("nift") or "nift"


def run(cmd, env=None, check=True):
    print("+", " ".join(map(str, cmd)), flush=True)
    e = os.environ.copy()
    if env:
        e.update(env)
    return subprocess.run(cmd, cwd=ROOT, env=e, check=check)


def clean_cold():
    t0 = time.perf_counter()
    # remove generated intermediates, Nift state, and generated public HTML/search/sitemap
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


def publish_exports():
    t0 = time.perf_counter()
    from html import escape
    from mdrender import extract_plain_text
    routes = []
    if (GEN / "routes.jsonl").exists():
        for line in (GEN / "routes.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                routes.append(json.loads(line))
    base_url = cfg.SITE_ORIGIN.rstrip("/") + cfg.BASE
    urls = []
    llms_lines = [f"# {cfg.SITE_TITLE} ({cfg.SITE_SUBTITLE})", "", f"Unofficial Nift migration experiment. Upstream source: openai/openai-agents-js@{cfg.UPSTREAM_COMMIT}.", ""]
    full_parts = [llms_lines[0], "", llms_lines[2], ""]
    for r in sorted(routes, key=lambda x: x["route"] or ""):
        if r["family"] == "notfound":
            continue
        route = r["route"] or "/"
        url = base_url + route
        urls.append(url)
        if r.get("locale") == "en":
            llms_lines.append(f"- [{r['title']}]({url})")
            ctx_path = GEN / "data" / "routes" / (r["name"] + ".json")
            if ctx_path.exists():
                try:
                    ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
                    raw_body = ctx.get("body", "")
                    if not raw_body and ctx.get("body_file"):
                        bp = ROOT / ctx["body_file"]
                        if bp.exists():
                            raw_body = bp.read_text(encoding="utf-8", errors="replace")
                    body = extract_plain_text(raw_body)
                    full_parts.append(f"\n# {r['title']}\nURL: {url}\n\n{body}\n")
                except Exception:
                    pass
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sitemap.append(f"<url><loc>{escape(u)}</loc></url>")
    sitemap.append("</urlset>")
    (PUBLIC / "sitemap.xml").write_text("\n".join(sitemap) + "\n", encoding="utf-8")
    (PUBLIC / "llms.txt").write_text("\n".join(llms_lines) + "\n", encoding="utf-8")
    (PUBLIC / "llms-full.txt").write_text("\n".join(full_parts), encoding="utf-8")
    return {"seconds": round(time.perf_counter() - t0, 3), "urls": len(urls)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cold", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--skip-prepare", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--skip-search", action="store_true")
    ap.add_argument("--skip-exports", action="store_true")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()
    total0 = time.perf_counter()
    report = {"pipeline": cfg.VARIANT, "project": cfg.PROJECT, "nift_bin": nift_bin()}
    if args.cold:
        report["clean"] = clean_cold()
    report["assets"] = publish_assets()
    if not args.skip_prepare:
        # Prepare phases are timed separately; Nift's pre-build hook is skipped here.
        t0 = time.perf_counter()
        p_api = subprocess.run([sys.executable, "scripts/prepare.py", "--phase", "api", *(["--force"] if args.force else [])], cwd=ROOT, capture_output=True, text=True)
        if p_api.returncode != 0:
            sys.stderr.write(p_api.stderr); sys.exit(p_api.returncode)
        report["api_extract_seconds"] = round(time.perf_counter() - t0, 3)
        t0 = time.perf_counter()
        p_content = subprocess.run([sys.executable, "scripts/prepare.py", "--phase", "content", *(["--force"] if args.force else []), "--report", str(STATE / "content-report.json")], cwd=ROOT, capture_output=True, text=True)
        if p_content.returncode != 0:
            sys.stderr.write(p_content.stderr); sys.exit(p_content.returncode)
        report["prepare_seconds"] = round(time.perf_counter() - t0, 3)
        try:
            report["prepare"] = json.loads(p_content.stdout)
        except Exception:
            report["prepare"] = {}
    t0 = time.perf_counter()
    proc = run([nift_bin(), "build", *(["--all"] if args.full or args.cold else [])], env={"NIFT_SKIP_PREPARE": "1"}, check=False)
    if proc.returncode != 0:
        sys.exit(proc.returncode)
    report["nift_build_seconds"] = round(time.perf_counter() - t0, 3)
    report["prune"] = prune_stale_html()
    if not args.skip_search:
        report["search"] = build_search.build(report=False)
    if not args.skip_exports:
        report["exports"] = publish_exports()
    report["total_seconds"] = round(time.perf_counter() - total0, 3)
    report["html_pages"] = sum(1 for p in PUBLIC.rglob("*.html")) if PUBLIC.exists() else 0
    report["output_bytes"] = sum(p.stat().st_size for p in PUBLIC.rglob("*") if p.is_file()) if PUBLIC.exists() else 0
    if not args.no_report:
        STATE.mkdir(parents=True, exist_ok=True)
        (GEN / "build-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
