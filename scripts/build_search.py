#!/usr/bin/env python3
"""Build compact per-locale static search indexes from prepared page records."""
from __future__ import annotations
import json, time
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg

GEN = cfg.GENERATED
PUBLIC = cfg.PUBLIC


def build(locales=None, report=True, force=False):
    t0 = time.perf_counter()
    out_dir = PUBLIC / "search"
    out_dir.mkdir(parents=True, exist_ok=True)
    only = set(locales) if locales is not None else None
    if not force and only is not None and not only:
        return {"seconds": round(time.perf_counter() - t0, 4), "skipped": True, "records": {}, "bytes": 0}
    total_bytes = 0
    counts = {}
    changed = False
    for locale in cfg.LOCALES:
        p = out_dir / f"{locale}.json"
        if only is not None and locale not in only and p.exists():
            counts[locale] = None
            total_bytes += p.stat().st_size
            continue
        src = GEN / "search" / "records" / f"{locale}.json"
        records_map = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}
        recs = []
        compact = getattr(cfg, "COMPACT_SEARCH", False)
        for name, r in records_map.items():
            if compact:
                recs.append([r.get("t", ""), r.get("u", ""), r.get("h", []), r.get("x", "")])
            else:
                recs.append({"t": r.get("t", ""), "u": r.get("u", ""), "h": r.get("h", []), "x": r.get("x", "")})
        recs.sort(key=lambda r: r[1] if compact else r["u"])
        data = {"version": 1, "locale": locale, "records": recs}
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        old = p.read_text(encoding="utf-8") if p.exists() else None
        if old != text:
            tmp = p.with_name(f".{p.name}.tmp{__import__('os').getpid()}")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(p)
            changed = True
        total_bytes += p.stat().st_size
        counts[locale] = len(recs)
    result = {"seconds": round(time.perf_counter() - t0, 3), "records": counts, "bytes": total_bytes,
              "changed": changed, "skipped": False}
    if report:
        (GEN / "search-report.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
