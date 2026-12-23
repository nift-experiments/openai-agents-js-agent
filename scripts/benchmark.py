#!/usr/bin/env python3
"""Reproducible warm/incremental benchmark and feedback-loop scenarios for this migration.

This script mutates documented upstream inputs temporarily and restores them. Do not run
concurrently with other benchmarks. Raw logs are written under evidence/benchmarks/logs/.
"""
from __future__ import annotations
import argparse, contextlib, json, os, re, shutil, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg

EVID = ROOT / "evidence" / "benchmarks"
LOGS = EVID / "logs"
TIME_RE = re.compile(r"Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([0-9:.]+)")
RSS_RE = re.compile(r"Maximum resident set size \(kbytes\): (\d+)")


def parse_time_line(s: str) -> float:
    parts = [float(x) for x in s.split(":")]
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def file_count(path: Path, pattern="*") -> int:
    if not path.exists():
        return 0
    return sum(1 for p in path.rglob(pattern) if p.is_file())



def _read_cgroup_current():
    try:
        suffix = Path("/proc/self/cgroup").read_text().strip().split(":", 2)[2]
        p = Path("/sys/fs/cgroup" + suffix) / "memory.current"
        return int(p.read_text()) if p.exists() else None
    except Exception:
        return None


def _tree_rss_kb(root_pid):
    procs = {}
    try:
        names = os.listdir("/proc")
    except Exception:
        return 0
    for name in names:
        if not name.isdigit():
            continue
        try:
            parts = Path(f"/proc/{name}/stat").read_text().rsplit(")", 1)[1].split()
            procs[int(name)] = (int(parts[1]), int(parts[21]) * (os.sysconf("SC_PAGE_SIZE") // 1024))
        except Exception:
            pass
    total = 0
    stack = [root_pid]
    seen = set()
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        ent = procs.get(pid)
        if not ent:
            continue
        total += ent[1]
        for child, (ppid, _) in procs.items():
            if ppid == pid:
                stack.append(child)
    return total


def timed(cmd, label: str, env: dict | None = None, timeout: int = 1200):
    LOGS.mkdir(parents=True, exist_ok=True)
    log_path = LOGS / f"{label}.log"
    cg0 = _read_cgroup_current()
    t0 = time.perf_counter()
    peak_tree = 0
    peak_cg_delta = 0
    peak_cg_abs = 0
    samples = 0
    with log_path.open("w", encoding="utf-8") as f:
        proc = subprocess.Popen(["/usr/bin/time", "-v", *cmd], cwd=ROOT, env={**os.environ, **(env or {})},
                                stdout=f, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + timeout
        while proc.poll() is None:
            if time.monotonic() > deadline:
                proc.kill()
                proc.wait()
                raise subprocess.TimeoutExpired(cmd, timeout)
            time.sleep(0.05)
            tree = _tree_rss_kb(proc.pid)
            if tree > peak_tree:
                peak_tree = tree
            cur = _read_cgroup_current()
            if cur is not None:
                samples += 1
                if cg0 is not None and cur - cg0 > peak_cg_delta:
                    peak_cg_delta = cur - cg0
                if cur > peak_cg_abs:
                    peak_cg_abs = cur
        proc.wait()
    elapsed = round(time.perf_counter() - t0, 3)
    text = log_path.read_text(encoding="utf-8", errors="replace")
    m = TIME_RE.search(text)
    r = RSS_RE.search(text)
    elsec = parse_time_line(m.group(1)) if m else elapsed
    rss_mb = round(int(r.group(1)) / 1024.0, 2) if r else None
    return {"label": label, "exit": proc.returncode, "wall_seconds": round(elsec, 3),
            "wall_measured_seconds": elapsed, "peak_rss_mb": rss_mb,
            "peak_tree_rss_mb": round(peak_tree / 1024.0, 2),
            "cgroup_delta_mb": round(peak_cg_delta / 1024.0 / 1024.0, 2),
            "cgroup_peak_mb": round(peak_cg_abs / 1024.0 / 1024.0, 2),
            "memory_samples": samples,
            "log": str(log_path.relative_to(ROOT))}


def build(label: str, args: list[str] | None = None):
    return timed([sys.executable, "scripts/build.py", *(args or [])], label)


def nift_direct(label: str, args: list[str] | None = None, env: dict | None = None):
    nb = os.environ.get("NIFT_BIN") or shutil.which("nift") or "nift"
    return timed([nb, "build", *(args or [])], label, env=env)


def html_mtimes():
    return {p.relative_to(cfg.PUBLIC).as_posix(): p.stat().st_mtime_ns for p in cfg.PUBLIC.rglob("*.html")}


def changed_html(before: dict) -> dict:
    after = html_mtimes()
    changed = [k for k, v in after.items() if before.get(k) != v]
    return {"changed": len(changed), "added": len(set(after) - set(before)), "removed": len(set(before) - set(after)),
            "sample": sorted(changed)[:12]}


@contextlib.contextmanager
def edited(path: Path, old: str | None, new: str):
    original = path.read_text(encoding="utf-8")
    if old is None:
        updated = original + new
    else:
        if old not in original:
            raise RuntimeError(f"anchor not found in {path}: {old[:60]!r}")
        updated = original.replace(old, new, 1)
    path.write_text(updated, encoding="utf-8")
    try:
        yield
    finally:
        path.write_text(original, encoding="utf-8")


def restore_build(tag: str):
    r = build(f"restore-{tag}")
    return r


def has_text(path: Path, text: str) -> bool:
    return path.exists() and text in path.read_text(encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(EVID / "nift-v420.json"))
    ap.add_argument("--repeats", type=int, default=3)
    args = ap.parse_args()
    EVID.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    result = {
        "project": cfg.PROJECT, "variant": cfg.VARIANT, "nift": subprocess.run(
            [os.environ.get("NIFT_BIN") or shutil.which("nift") or "nift", "--version"], capture_output=True, text=True).stdout.strip(),
        "python": sys.version.split()[0], "node": subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip(),
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "uname": subprocess.run(["uname", "-a"], capture_output=True, text=True).stdout.strip(),
        "nproc": os.cpu_count(),
        "memory_methodology": "per-scenario /usr/bin/time -v max RSS plus 50ms process-tree RSS and cgroup memory.current sampling",
        "scenarios": {},
        "sizes": {},
    }
    # Cold clean build
    result["scenarios"]["cold_clean"] = build("cold-clean", ["--cold"])
    # Warm full repeats
    warm = [build(f"warm-full-{i+1}", ["--full"]) for i in range(args.repeats)]
    result["scenarios"]["warm_full"] = warm
    # No-change incremental repeats
    noop = [build(f"no-change-{i+1}") for i in range(args.repeats)]
    result["scenarios"]["no_change"] = noop

    # Project-specific anchors
    if cfg.MODE == "js":
        doc = cfg.DOCS_ROOT / "guides/agents.mdx"
        trans = cfg.DOCS_ROOT / "zh/guides/agents.mdx"
        nav = cfg.UPSTREAM / "docs/astro.config.mjs"
        nav_old = "label: 'API Reference',\n    translations: {"
        nav_new = "label: 'API Reference (bench)',\n    translations: {"
        nav_marker = "API Reference (bench)"
        nav_verify = cfg.PUBLIC / "guides/agents/index.html"
        jsdoc = cfg.UPSTREAM / "packages/agents-extensions/src/TwilioRealtimeTransport.ts"
        jsdoc_old = "export class TwilioRealtimeTransportLayer"
        jsdoc_new = "/** Benchmark docstring probe. */\nexport class TwilioRealtimeTransportLayer"
        jsdoc_marker = "Benchmark docstring probe."
        jsdoc_verify = cfg.PUBLIC / "openai/agents-extensions/classes/twiliorealtimetransportlayer/index.html"
        sig = cfg.UPSTREAM / "packages/agents-extensions/src/TwilioRealtimeTransport.ts"
        sig_old = "export class TwilioRealtimeTransportLayer extends OpenAIRealtimeWebSocket {"
        sig_new = "export class TwilioRealtimeTransportLayer<BenchmarkProbe = unknown> extends OpenAIRealtimeWebSocket {"
        sig_marker = "BenchmarkProbe"
        sig_verify = cfg.PUBLIC / "openai/agents-extensions/classes/twiliorealtimetransportlayer/index.html"
        add_file = cfg.UPSTREAM / "packages/agents-extensions/src/TwilioRealtimeTransport.ts"
        add_snippet = "\nexport function benchmarkProbe(): string {\n  return 'ok';\n}\n"
        add_marker = "benchmarkProbe"
        add_verify = cfg.PUBLIC / "openai/agents-extensions/functions/benchmarkprobe/index.html"
        base_routes = 5153
        doc_marker = "Benchmark probe paragraph."
    else:
        doc = cfg.DOCS_ROOT / "agents.md"
        trans = cfg.DOCS_ROOT / "zh/agents.md"
        nav = cfg.UPSTREAM / "mkdocs.yml"
        nav_old = "- Intro: index.md"
        nav_new = "- Introduction: index.md"
        nav_marker = "Introduction"
        nav_verify = cfg.PUBLIC / "index.html"
        jsdoc = cfg.UPSTREAM / "src/agents/agent.py"
        jsdoc_old = "Make a copy of the agent, with the given arguments changed."
        jsdoc_new = "Make a copy of the agent, with the given arguments changed. Benchmark docstring probe."
        jsdoc_marker = "Benchmark docstring probe."
        jsdoc_verify = cfg.PUBLIC / "ref/agent/index.html"
        sig = cfg.UPSTREAM / "src/agents/agent.py"
        sig_old = "def clone(self, **kwargs: Any) -> Agent[TContext]:"
        sig_new = "def clone(self, *, benchmark_probe: bool = False, **kwargs: Any) -> Agent[TContext]:"
        sig_marker = "benchmark_probe"
        sig_verify = cfg.PUBLIC / "ref/agent/index.html"
        add_file = cfg.UPSTREAM / "src/agents/agent_output.py"
        add_snippet = "\n\ndef benchmark_probe() -> str:\n    \"\"\"Benchmark probe function.\"\"\"\n    return \"ok\"\n"
        add_marker = "benchmark_probe"
        add_verify = cfg.PUBLIC / "ref/agent_output/index.html"
        base_routes = 1173
        doc_marker = "Benchmark probe paragraph."

    # Shared edit scenarios
    for name, target, marker, verify_path in [
        ("doc_edit", doc, doc_marker, None),
        ("translation_edit", trans, doc_marker, None),
        ("template_change", ROOT / "templates/page.html", None, None),
        ("css_change", ROOT / "public/assets/site.css", None, None),
        ("navigation_change", nav, nav_marker, nav_verify),
    ]:
        if name == "template_change":
            before = html_mtimes()
            with edited(ROOT / "templates/page.html", None, "\n<!-- benchmark template probe -->\n"):
                r = build(f"{name}")
                r["rebuilt"] = changed_html(before)
                # marker must appear in all page outputs after template change
                probe = cfg.PUBLIC / "index.html"
                r["verified"] = has_text(probe, "benchmark template probe")
            restore_build(name)
        elif name == "css_change":
            before_html = (cfg.PUBLIC / "guides/agents/index.html").read_text(encoding="utf-8") if cfg.MODE == "js" else (cfg.PUBLIC / "index.html").read_text(encoding="utf-8")
            css_before = (ROOT / "public/assets/site.css").read_text(encoding="utf-8")
            before = html_mtimes()
            with edited(ROOT / "public/assets/site.css", None, "\n/* benchmark css probe */\n"):
                r = build(f"{name}")
                r["rebuilt"] = changed_html(before)
                after_html = (cfg.PUBLIC / ("guides/agents/index.html" if cfg.MODE == "js" else "index.html")).read_text(encoding="utf-8")
                m1 = re.search(r"site\.css\?v=([0-9a-f]+)", before_html)
                m2 = re.search(r"site\.css\?v=([0-9a-f]+)", after_html)
                r["verified"] = bool(m1 and m2 and m1.group(1) != m2.group(1))
            restore_build(name)
        elif name == "navigation_change":
            before = html_mtimes()
            with edited(nav, nav_old, nav_new):
                r = build(f"{name}")
                r["rebuilt"] = changed_html(before)
                r["verified"] = has_text(nav_verify, nav_marker)
            restore_build(name)
        else:
            prod = cfg.PUBLIC / ("guides/agents/index.html" if "agents" in target.name else "zh/guides/agents/index.html") if name == "translation_edit" and cfg.MODE == "js" else None
            if name == "doc_edit":
                prod = cfg.PUBLIC / ("guides/agents/index.html" if cfg.MODE == "js" else "agents/index.html")
            if name == "translation_edit":
                prod = cfg.PUBLIC / ("zh/guides/agents/index.html" if cfg.MODE == "js" else "zh/agents/index.html")
            before = html_mtimes()
            with edited(target, None, f"\n\n{doc_marker}\n"):
                r = build(f"{name}")
                r["rebuilt"] = changed_html(before)
                r["verified"] = has_text(prod, doc_marker)
            restore_build(name)
        result["scenarios"][name] = r

    # API docstring / signature / add / remove
    for name, path, old, new, marker, verify in [
        ("api_docstring_edit", jsdoc, jsdoc_old, jsdoc_new, jsdoc_marker, jsdoc_verify),
        ("api_signature_edit", sig, sig_old, sig_new, sig_marker, sig_verify),
    ]:
        before = html_mtimes()
        with edited(path, old, new):
            r = build(name)
            r["rebuilt"] = changed_html(before)
            r["verified"] = has_text(verify, marker)
        r["restore"] = restore_build(name)
        result["scenarios"][name] = r

    # Add public API then remove it (renaming/removal semantics)
    before = html_mtimes()
    with edited(add_file, None, add_snippet):
        r = build("api_add_public")
        r["rebuilt"] = changed_html(before)
        r["verified"] = has_text(add_verify, add_marker)
        r["routes_increased"] = file_count(cfg.PUBLIC, "*.html") - base_routes
    r["restore"] = restore_build("api_add_public")
    r["routes_after_remove"] = file_count(cfg.PUBLIC, "*.html")
    r["stale_output_removed"] = not add_verify.exists()
    r["restored_output_clean"] = not has_text(add_verify, add_marker)
    result["scenarios"]["api_add_public"] = r

    # Repeated incremental edits for variance estimates
    for name, target, prod in [
        ("doc_edit", doc, cfg.PUBLIC / ("guides/agents/index.html" if cfg.MODE == "js" else "agents/index.html")),
        ("translation_edit", trans, cfg.PUBLIC / ("zh/guides/agents/index.html" if cfg.MODE == "js" else "zh/agents/index.html")),
    ]:
        runs = []
        for i in range(args.repeats):
            before = html_mtimes()
            with edited(target, None, f"\n\n{doc_marker}\n"):
                rr = build(f"{name}-repeat-{i + 1}")
                rr["rebuilt"] = changed_html(before)
                rr["verified"] = has_text(prod, doc_marker)
            rr["restore"] = restore_build(f"{name}-repeat-{i + 1}")
            runs.append(rr)
        result["scenarios"][name + "_repeats"] = runs

    for name, path, old, new, marker, verify in [
        ("api_docstring_edit", jsdoc, jsdoc_old, jsdoc_new, jsdoc_marker, jsdoc_verify),
        ("api_signature_edit", sig, sig_old, sig_new, sig_marker, sig_verify),
    ]:
        runs = []
        for i in range(args.repeats):
            before = html_mtimes()
            with edited(path, old, new):
                rr = build(f"{name}-repeat-{i + 1}")
                rr["rebuilt"] = changed_html(before)
                rr["verified"] = has_text(verify, marker)
            rr["restore"] = restore_build(f"{name}-repeat-{i + 1}")
            runs.append(rr)
        result["scenarios"][name + "_repeats"] = runs

    # Interrupted build recovery
    before = html_mtimes()
    with edited(doc, None, f"\n\n{doc_marker}\n"):
        # prepare then start a full Nift build and terminate it mid-flight
        if cfg.MODE == "py":
            subprocess.run([sys.executable, "scripts/prepare.py", "--phase", "api"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([sys.executable, "scripts/prepare.py", "--phase", "content"], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        nb = os.environ.get("NIFT_BIN") or shutil.which("nift") or "nift"
        p = subprocess.Popen([nb, "build", "--all"], cwd=ROOT, env={**os.environ, "NIFT_SKIP_PREPARE": "1"},
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.18)
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait(timeout=5)
        repair = nift_direct("interrupted-repair", ["--repair"], env={"NIFT_SKIP_PREPARE": "1"})
        r = build("interrupted-recovery")
        r["repair"] = repair
        r["verified"] = has_text(cfg.PUBLIC / ("guides/agents/index.html" if cfg.MODE == "js" else "agents/index.html"), doc_marker)
    r["restore"] = restore_build("interrupted-recovery")
    result["scenarios"]["interrupted_recovery"] = r

    # Incremental modes
    modes = {}
    cfg_path = ROOT / ".nift/config.json"
    original_cfg = cfg_path.read_text(encoding="utf-8")
    try:
        for mode in ["modified", "hash", "hybrid"]:
            data = json.loads(original_cfg)
            data["config"]["incremental-mode"] = mode
            cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            # settle state after config change
            build(f"mode-{mode}-settle")
            mres = {"mode": mode}
            for scen, target in [("single_doc", doc), ("single_translation", trans)]:
                before = html_mtimes()
                with edited(target, None, f"\n\n{doc_marker}\n"):
                    rr = build(f"mode-{mode}-{scen}")
                    rr["rebuilt"] = changed_html(before)
                restore_build(f"mode-{mode}-{scen}")
                mres[scen] = rr
            modes[mode] = mres
    finally:
        cfg_path.write_text(original_cfg, encoding="utf-8")
        build("mode-restore-config")
    result["scenarios"]["incremental_modes"] = modes

    # Sizes and counts
    result["sizes"] = {
        "node_modules_bytes": dir_size(ROOT / "node_modules"),
        "venv_bytes": dir_size(ROOT / ".venv"),
        "generated_bytes": dir_size(ROOT / "generated"),
        "contexts_bytes": dir_size(ROOT / "generated/data/routes"),
        "api_cache_bytes": dir_size(ROOT / "generated/api"),
        "bodies_bytes": dir_size(ROOT / "generated/bodies"),
        "typedoc_bytes": dir_size(ROOT / "generated/typedoc"),
        "search_bytes": dir_size(ROOT / "public/search"),
        "public_bytes": dir_size(ROOT / "public"),
        "html_pages": file_count(ROOT / "public", "*.html"),
        "intermediate_files": sum(1 for p in (ROOT / "generated").rglob("*") if p.is_file()) if (ROOT / "generated").exists() else 0,
        "css_bytes": (ROOT / "public/assets/site.css").stat().st_size,
        "js_bytes": (ROOT / "public/assets/site.js").stat().st_size,
    }
    result["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out), "finished": result["finished"]}, indent=2))


if __name__ == "__main__":
    main()
