#!/usr/bin/env python3
"""Differential incremental-vs-clean build verification harness.

Creates isolated copies of this repository, applies representative source
mutations, compares incremental output hashes with a clean build of the same
mutation, and tests corruption/partial-cache/interruption recovery paths.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg

IGNORE = shutil.ignore_patterns(".git", ".venv", "node_modules", "generated", "public", ".nift")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_source(src: Path, dst: Path):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=IGNORE, symlinks=True)
    # Static assets and Nift project configuration are authored inputs.
    if (src / "public" / "assets").exists():
        shutil.copytree(src / "public" / "assets", dst / "public" / "assets", symlinks=True)
    for p in (src / "public").iterdir() if (src / "public").exists() else []:
        if p.is_file() and p.name not in ("sitemap.xml", "llms.txt", "llms-full.txt") and not p.name.endswith(".html"):
            shutil.copy2(p, dst / "public" / p.name)
    (dst / ".nift").mkdir(exist_ok=True)
    for name in ("config.json", "tracked.json"):
        sp = src / ".nift" / name
        if sp.exists():
            shutil.copy2(sp, dst / ".nift" / name)
    if (src / "node_modules").exists():
        subprocess.run(["cp", "-al", str(src / "node_modules"), str(dst / "node_modules")], check=True)
    if (src / ".venv").exists():
        try:
            os.symlink(src / ".venv", dst / ".venv")
        except FileExistsError:
            pass
    if (src / "generated").exists():
        # Never copy generated state for a clean source template.
        pass


def copy_built(src: Path, dst: Path):
    """Copy an already-built tree for an incremental experiment."""
    if dst.exists():
        shutil.rmtree(dst)
    subprocess.run(["cp", "-a", str(src), str(dst)], check=True)


def run_build(root: Path, args: list[str], log: Path):
    cmd = [sys.executable, str(root / "scripts" / "build.py"), *args]
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=root, stdout=log.open("w"), stderr=subprocess.STDOUT)
    return {"cmd": cmd, "args": args, "returncode": proc.returncode,
            "seconds": round(time.perf_counter() - t0, 3), "log": str(log)}


def manifest(root: Path):
    pub = root / "public"
    out = {}
    if pub.exists():
        for p in sorted(pub.rglob("*")):
            if p.is_file() and not p.is_symlink():
                out[p.relative_to(pub).as_posix()] = sha256_file(p)
    return out


def compare_manifests(base: dict, other: dict):
    added = sorted(set(other) - set(base))
    removed = sorted(set(base) - set(other))
    changed = sorted(k for k in set(base) & set(other) if base[k] != other[k])
    return {
        "identical": not (added or removed or changed),
        "added": added[:20], "removed": removed[:20], "changed": changed[:20],
        "counts": {"added": len(added), "removed": len(removed), "changed": len(changed),
                   "files": len(other)},
    }


def replace_once(path: Path, old: str, new: str):
    s = path.read_text(encoding="utf-8")
    if old not in s:
        raise RuntimeError(f"mutation anchor not found in {path}: {old[:80]!r}")
    path.write_text(s.replace(old, new, 1), encoding="utf-8")


def append(path: Path, text: str):
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


if cfg.MODE == "js":
    DOC = "upstream/docs/src/content/docs/guides/agents.mdx"
    TRANS = "upstream/docs/src/content/docs/zh/guides/agents.mdx"
    TEMPLATE = "templates/page.html"
    RENDERER = "scripts/mdrender.py"
    SDK_DOC = "upstream/packages/agents-extensions/src/TwilioRealtimeTransport.ts"
    DOC_OLD = "export class TwilioRealtimeTransportLayer"
    DOC_NEW = "/** Differential docstring probe. */\nexport class TwilioRealtimeTransportLayer"
    SIG_OLD = "export class TwilioRealtimeTransportLayer extends OpenAIRealtimeWebSocket {"
    SIG_NEW = "export class TwilioRealtimeTransportLayer<DiffProbe = unknown> extends OpenAIRealtimeWebSocket {"
    ADD_FILE = "upstream/packages/agents-extensions/src/TwilioRealtimeTransport.ts"
    ADD_SNIPPET = "\nexport function differentialProbe(): string {\n  return 'ok';\n}\n"
    PROBE = "\n\nDifferential probe paragraph.\n"
    HTML_PROBE = "guides/agents/index.html"
else:
    DOC = "upstream/docs/agents.md"
    TRANS = "upstream/docs/zh/agents.md"
    TEMPLATE = "templates/page.html"
    RENDERER = "scripts/mdrender.py"
    SDK_DOC = "upstream/src/agents/agent.py"
    DOC_OLD = "Make a copy of the agent, with the given arguments changed."
    DOC_NEW = "Make a copy of the agent, with the given arguments changed. Differential docstring probe."
    SIG_OLD = "reset_tool_choice: bool = True"
    SIG_NEW = "reset_tool_choice: bool = False"
    ADD_FILE = "upstream/src/agents/agent_output.py"
    ADD_SNIPPET = '\n\ndef differential_probe() -> str:\n    """Differential probe API."""\n    return "ok"\n'
    PROBE = "\n\nDifferential probe paragraph.\n"
    HTML_PROBE = "agents/index.html"


def apply_mutation(name: str, root: Path):
    if name == "doc_edit":
        append(root / DOC, PROBE)
    elif name == "translation_edit":
        append(root / TRANS, PROBE)
    elif name == "template_change":
        append(root / TEMPLATE, "\n<!-- differential template probe -->\n")
    elif name == "renderer_change":
        append(root / RENDERER, "\n# differential renderer probe\n")
    elif name == "api_docstring_edit":
        replace_once(root / SDK_DOC, DOC_OLD, DOC_NEW)
    elif name == "api_signature_edit":
        replace_once(root / SDK_DOC, SIG_OLD, SIG_NEW)
    elif name == "add_public_api":
        append(root / ADD_FILE, ADD_SNIPPET)
    elif name == "same_mtime_doc_edit":
        p = root / DOC
        st = p.stat()
        append(p, PROBE)
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    else:
        raise ValueError(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(ROOT / "evidence" / "benchmarks" / "differential.json"))
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--mutations", default="doc_edit,translation_edit,template_change,api_docstring_edit,api_signature_edit,add_public_api,same_mtime_doc_edit,renderer_change")
    ap.add_argument("--recovery-only", action="store_true")
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="nift-diff-", dir="/root/campaign" if Path("/root/campaign").exists() else "/tmp"))
    logdir = ROOT / "evidence" / "benchmarks" / "differential-logs"
    logdir.mkdir(parents=True, exist_ok=True)
    template = tmp / "template"
    copy_source(ROOT, template)

    # Base clean build for incremental and recovery tests
    inc_base = tmp / "inc-base"
    copy_source(ROOT, inc_base)
    base_build = run_build(inc_base, ["--cold"], logdir / "base-cold.log")
    base_manifest = manifest(inc_base)
    report = {
        "project": cfg.PROJECT, "variant": cfg.VARIANT, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "base_build": base_build, "base_files": len(base_manifest),
        "mutations": {}, "recovery": {},
    }
    if base_build["returncode"] != 0:
        report["error"] = "base build failed"
        Path(args.output).write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({"error": "base build failed"}))
        return 1

    if not args.recovery_only:
        for name in [x.strip() for x in args.mutations.split(",") if x.strip()]:
            if name == "same_mtime_doc_edit":
                apply_mutation(name, template)
            # Incremental run on a copy of the built base state
            inc = tmp / f"inc-{name}"
            copy_built(inc_base, inc)
            apply_mutation(name, inc)
            # template needs mutation for next clean if same_mtime was applied; reset below
            r = run_build(inc, [], logdir / f"{name}-incremental.log")
            inc_manifest = manifest(inc)
            # Fresh clean build with same mutation
            clean = tmp / f"clean-{name}"
            copy_source(ROOT, clean)
            apply_mutation(name, clean)
            r_clean = run_build(clean, ["--cold"], logdir / f"{name}-clean.log")
            clean_manifest = manifest(clean)
            comp = compare_manifests(clean_manifest, inc_manifest)
            report["mutations"][name] = {
                "incremental": r, "clean": r_clean, "comparison": comp,
                "passed": r["returncode"] == 0 and r_clean["returncode"] == 0 and comp["identical"],
            }
            shutil.rmtree(inc, ignore_errors=True)
            shutil.rmtree(clean, ignore_errors=True)
            # Undo same_mtime mutation on template copy
            if name == "same_mtime_doc_edit":
                p = template / DOC
                p.write_text(p.read_text(encoding="utf-8")[:-len(PROBE)], encoding="utf-8")
        # add/remove stale cleanup check using base incremental state
        inc = tmp / "inc-add-remove"
        copy_built(inc_base, inc)
        apply_mutation("add_public_api", inc)
        r_add = run_build(inc, [], logdir / "add-remove-add.log")
        m_add = manifest(inc)
        (inc / ADD_FILE).write_text((ROOT / ADD_FILE).read_text(encoding="utf-8"), encoding="utf-8")
        r_remove = run_build(inc, [], logdir / "add-remove-remove.log")
        m_remove = manifest(inc)
        comp_remove = compare_manifests(base_manifest, m_remove)
        report["mutations"]["add_then_remove_public_api"] = {
            "add": r_add, "remove": r_remove, "restored_comparison": comp_remove,
            "passed": r_add["returncode"] == 0 and r_remove["returncode"] == 0 and comp_remove["identical"],
        }
        shutil.rmtree(inc, ignore_errors=True)

    # Recovery tests on a built copy
    def recovery_copy(tag):
        d = tmp / f"rec-{tag}"
        copy_built(inc_base, d)
        return d

    target_html = inc_base / "public" / HTML_PROBE
    rel_html = target_html.relative_to(inc_base / "public").as_posix()
    # 1. Corrupted HTML: verify only detects, repair repairs, normal path self-heals
    d = recovery_copy("corrupt")
    t = d / "public" / rel_html
    t.write_text(t.read_text(encoding="utf-8") + "<!-- corrupted output -->", encoding="utf-8")
    v = run_build(d, ["--verify-outputs", "--no-report"], logdir / "corrupt-verify.log")
    repair = run_build(d, ["--repair-outputs"], logdir / "corrupt-repair.log")
    comp = compare_manifests(base_manifest, manifest(d))
    report["recovery"]["corrupted_output_verify_and_repair"] = {
        "verify_returncode": v["returncode"], "repair": repair, "comparison": comp,
        "passed": v["returncode"] == 1 and repair["returncode"] == 0 and comp["identical"],
    }
    shutil.rmtree(d, ignore_errors=True)
    d = recovery_copy("corrupt-normal")
    t = d / "public" / rel_html
    t.write_text(t.read_text(encoding="utf-8") + "<!-- corrupted output -->", encoding="utf-8")
    r = run_build(d, [], logdir / "corrupt-normal.log")
    comp = compare_manifests(base_manifest, manifest(d))
    report["recovery"]["corrupted_output_fast_path"] = {"build": r, "comparison": comp,
        "passed": r["returncode"] == 0 and comp["identical"]}
    shutil.rmtree(d, ignore_errors=True)
    # 2. Missing HTML
    d = recovery_copy("missing")
    (d / "public" / rel_html).unlink()
    r = run_build(d, [], logdir / "missing-html.log")
    comp = compare_manifests(base_manifest, manifest(d))
    report["recovery"]["missing_output"] = {"build": r, "comparison": comp,
        "passed": r["returncode"] == 0 and comp["identical"]}
    shutil.rmtree(d, ignore_errors=True)
    # 3. Deleted preparation cache and corrupted search index
    d = recovery_copy("partial-cache")
    contexts = sorted((d / "generated" / "data" / "routes").glob("*.json"))
    if contexts:
        contexts[0].unlink()
    search_files = sorted((d / "public" / "search").glob("*.json"))
    if search_files:
        search_files[0].write_text("{corrupt", encoding="utf-8")
    r = run_build(d, [], logdir / "partial-cache.log")
    comp = compare_manifests(base_manifest, manifest(d))
    report["recovery"]["partial_cache_and_search"] = {"build": r, "comparison": comp,
        "passed": r["returncode"] == 0 and comp["identical"]}
    shutil.rmtree(d, ignore_errors=True)
    # 4. Interrupted full Nift build then normal wrapper recovery
    d = recovery_copy("interrupted")
    nift = os.environ.get("NIFT_BIN") or shutil.which("nift") or "nift"
    proc = subprocess.Popen([nift, "build", "--all"], cwd=d, env={**os.environ, "NIFT_SKIP_PREPARE": "1"},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.18)
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait(timeout=5)
    r = run_build(d, [], logdir / "interrupted-recovery.log")
    comp = compare_manifests(base_manifest, manifest(d))
    report["recovery"]["interrupted_build"] = {"build": r, "comparison": comp,
        "passed": r["returncode"] == 0 and comp["identical"]}
    shutil.rmtree(d, ignore_errors=True)

    passed = all(x["passed"] for x in report["mutations"].values()) and all(x["passed"] for x in report["recovery"].values())
    report["passed"] = passed
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not args.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({"passed": passed,
                      "mutations": {k: v["passed"] for k, v in report["mutations"].items()},
                      "recovery": {k: v["passed"] for k, v in report["recovery"].items()}},
                     indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
