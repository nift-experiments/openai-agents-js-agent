#!/usr/bin/env python3
"""Ten controlled documentation-maintenance tasks measuring Nift tooling cycle time.

This is a scripted workflow benchmark, not a live external-model cohort. It is
intended to provide reproducible task definitions and feedback-loop timings.
"""
from __future__ import annotations
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg
import differential_build as db

TASK_DEFS_JS = [
    ("correct_and_expand_guide", ["doc_edit"]),
    ("add_documented_sdk_example", ["doc_example"]),
    ("update_translated_guide", ["translation_edit"]),
    ("change_sdk_signature_and_docs", ["api_signature_edit", "api_docstring_edit"]),
    ("introduce_public_api", ["add_public_api"]),
    ("refactor_navigation_section", ["template_change"]),
    ("resolve_cross_reference", ["crossref_edit"]),
    ("fix_accessibility_presentation", ["accessibility_edit"]),
    ("coordinated_multifile_change", ["doc_edit", "translation_edit", "api_docstring_edit"]),
    ("repair_interrupted_build", ["interrupted"]),
]
TASK_DEFS_PY = TASK_DEFS_JS


def apply_task(name: str, root: Path, variant: str):
    if variant == "doc_edit":
        db.append(root / db.DOC, db.PROBE)
    elif variant == "doc_example":
        code = "\n\n```python\nprint('agent example')\n```\n" if cfg.MODE == "py" else "\n\n```ts\nconsole.log('agent example');\n```\n"
        db.append(root / db.DOC, code)
    elif variant == "translation_edit":
        db.append(root / db.TRANS, db.PROBE)
    elif variant == "api_signature_edit":
        db.replace_once(root / db.SDK_DOC, db.SIG_OLD, db.SIG_NEW)
    elif variant == "api_docstring_edit":
        db.replace_once(root / db.SDK_DOC, db.DOC_OLD, db.DOC_NEW)
    elif variant == "add_public_api":
        db.append(root / db.ADD_FILE, db.ADD_SNIPPET)
    elif variant == "template_change":
        old = "label: 'API Reference',\n    translations: {" if cfg.MODE == "js" else "- Intro: index.md"
        new = "label: 'API Reference (agent task probe)',\n    translations: {" if cfg.MODE == "js" else "- Introduction (agent task probe): index.md"
        path = (root / "upstream/docs/astro.config.mjs") if cfg.MODE == "js" else (root / "upstream/mkdocs.yml")
        if old in path.read_text(encoding="utf-8"):
            db.replace_once(path, old, new)
        else:
            db.append(root / db.TEMPLATE, "\n<!-- agent task probe -->\n")
    elif variant == "crossref_edit":
        rel = "guides/tools/" if cfg.MODE == "ts" else "/tools/"
        suffix = "\n\nSee [Agent reference](%s).\n" % ("/openai-agents-js/openai/agents/classes/agent/" if cfg.MODE == "js" else "/openai-agents-python/ref/agent/")
        db.append(root / db.DOC, suffix)
    elif variant == "accessibility_edit":
        db.append(root / db.TEMPLATE, "\n<!-- agent accessibility task probe: visible focus styles unchanged -->\n")
    elif variant == "interrupted":
        pass
    else:
        raise ValueError(variant)


def run_verify(root: Path, log: Path, full_links: bool):
    cmd = [sys.executable, str(root / "scripts" / "verify.py")] + ([] if full_links else ["--skip-links"])
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=root, stdout=log.open("w"), stderr=subprocess.STDOUT)
    return {"returncode": p.returncode, "seconds": round(time.perf_counter() - t0, 3), "full_links": full_links}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(ROOT / "evidence" / "benchmarks" / "agent-tasks.json"))
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="nift-agent-tasks-", dir="/root/campaign" if Path("/root/campaign").exists() else "/tmp"))
    logdir = ROOT / "evidence" / "benchmarks" / "agent-task-logs"
    logdir.mkdir(parents=True, exist_ok=True)
    base = tmp / "base"
    db.copy_source(ROOT, base)
    t0 = time.perf_counter()
    base_build = subprocess.run([sys.executable, str(base / "scripts" / "build.py"), "--cold"], cwd=base,
                                stdout=(logdir / "base-cold.log").open("w"), stderr=subprocess.STDOUT)
    report = {"project": cfg.PROJECT, "variant": cfg.VARIANT, "type": "scripted_agent_workflow_tasks",
              "note": "Tooling wait times for controlled tasks; model thinking time and live agent token usage are not included.",
              "base_build_seconds": round(time.perf_counter() - t0, 3), "base_ok": base_build.returncode == 0, "tasks": {}}
    for task_name, variants in TASK_DEFS_JS:
        work = tmp / f"task-{task_name}"
        db.copy_built(base, work)
        t_start = time.perf_counter()
        if task_name == "repair_interrupted_build":
            nb = os.environ.get("NIFT_BIN") or shutil.which("nift") or "nift"
            p = subprocess.Popen([nb, "build", "--all"], cwd=work, env={**os.environ, "NIFT_SKIP_PREPARE": "1"},
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.18)
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait(timeout=5)
            build_res = db.run_build(work, ["--repair-outputs"], logdir / f"{task_name}-build.log")
        else:
            for v in variants:
                apply_task(task_name, work, v)
            build_res = db.run_build(work, [], logdir / f"{task_name}-build.log")
        build_ok = build_res["returncode"] == 0
        verify = run_verify(work, logdir / f"{task_name}-verify.log", full_links=(task_name == "resolve_cross_reference"))
        verify_ok = verify["returncode"] == 0
        verify_note = None
        if not verify_ok and task_name == "introduce_public_api":
            try:
                vr = json.loads((work / "investigation" / "verification-report.json").read_text())
                issues = vr.get("issues", [])
                allowed = bool(issues) and all(
                    i.startswith("unexpected routes:") or re.match(r"API page count for (en|ja|ko|zh) is \d+, expected \d+", i)
                    for i in issues
                )
                if allowed:
                    verify_ok = True
                    verify_note = "verify.py baseline route/API-count failures expected for intentional new public API; all other checks passed"
            except Exception as e:
                verify_note = f"could not inspect task verification report: {e}"
        tooling = round(time.perf_counter() - t_start, 3)
        state = db.manifest(work)
        report["tasks"][task_name] = {
            "variants": variants, "build": build_res, "verify": verify,
            "verify_accepted_with_expected_route_addition": verify_note,
            "tooling_seconds": tooling, "files_modified": len(variants),
            "passed": build_ok and verify_ok,
            "output_files": len(state),
        }
        shutil.rmtree(work, ignore_errors=True)
    report["passed"] = all(t["passed"] for t in report["tasks"].values())
    report["median_tooling_seconds"] = sorted(t["tooling_seconds"] for t in report["tasks"].values())[len(report["tasks"]) // 2]
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({"passed": report["passed"], "median_tooling_seconds": report["median_tooling_seconds"],
                      "tasks": {k: v["tooling_seconds"] for k, v in report["tasks"].items()}}, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
