#!/usr/bin/env python3
"""Benchmark for the diagnosis layer.

Two suites, both driven by `bench/cases.json`:

* log suite   — 16 recorded engine logs (real TeX message formats). For each, the
                classifier must name the right error class, must not lose a root cause,
                and must suppress the cascade that follows a fatal error.
* static suite — 6 small projects with known defects. The static pass must report the
                expected rule codes (extra warnings are allowed).

The point is regression detection: `scripts/cli.py` is only as good as its ability to keep
these answers. Run it after any change to `logparse.py`, `checks.py` or `patch.py`.

Exit code 0 when every case passes.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from texforge import checks, logparse          # noqa: E402
from texforge import project as projectmod     # noqa: E402

BENCH = os.path.join(os.path.dirname(HERE), "bench")


def _writable_tmp(prefix="lbs-bench-"):
    """tempfile.mkdtemp creates 0700 directories that restricted runtimes refuse."""
    base = tempfile.gettempdir()
    for i in range(10000):
        path = os.path.join(base, f"{prefix}{os.getpid()}_{i}")
        if not os.path.exists(path):
            os.makedirs(path)
            return path
    raise RuntimeError("cannot create a work directory")


def run_log_suite(cases):
    rows = []
    for case in cases:
        d = logparse.parse_log(case["text"], "main.tex")
        codes = [e["code"] for e in d["root_causes"]]
        want = case["codes"]
        missing = [c for c in want if c not in codes]
        extra_root = max(0, len(codes) - case.get("max_root", len(want)))
        ok = not missing and extra_root == 0
        rows.append({"id": case["id"], "want": want, "got": codes, "missing": missing,
                     "extra_root": extra_root, "ok": ok, "why": case.get("why", "")})
    return rows


def run_static_suite(cases):
    rows = []
    for case in cases:
        tmp = _writable_tmp()
        try:
            with io.open(os.path.join(tmp, "main.tex"), "w", encoding="utf-8", newline="\n") as f:
                f.write(case["tex"])
            for name, text in (case.get("extra_files") or {}).items():
                with io.open(os.path.join(tmp, name), "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            proj = projectmod.probe(tmp, {})
            diags = checks.run(tmp, proj)
            got = {d["code"] for d in diags}
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
        want = case["expect_codes"]
        missing = [c for c in want if c not in got]
        ok = not missing
        rows.append({"id": case["id"], "want": want, "got": sorted(got),
                     "missing": missing, "ok": ok, "note": case.get("note", "")})
    return rows


def main():
    cases = json.load(io.open(os.path.join(BENCH, "cases.json"), encoding="utf-8"))
    logs = run_log_suite(cases["log_cases"])
    statics = run_static_suite(cases["static_cases"])

    print("log suite (classifier)")
    print(f"{'case':26} {'pass':5} expected            got")
    for r in logs:
        print(f"{r['id']:26} {'PASS' if r['ok'] else 'FAIL':5} "
              f"{','.join(r['want']) or '-':18} {','.join(r['got']) or '-'}")
        if not r["ok"]:
            print(f"    expected: {r['why']}")

    print("\nstatic suite (rule engine)")
    print(f"{'case':26} {'pass':5} expected        missing")
    for r in statics:
        print(f"{r['id']:26} {'PASS' if r['ok'] else 'FAIL':5} "
              f"{','.join(r['want']) or '-':15} {','.join(r['missing']) or '-'}")

    n_log, n_log_ok = len(logs), sum(1 for r in logs if r["ok"])
    n_st, n_st_ok = len(statics), sum(1 for r in statics if r["ok"])
    summary = {
        "log_cases": n_log, "log_passed": n_log_ok,
        "log_accuracy": round(n_log_ok / n_log, 4) if n_log else 0.0,
        "static_cases": n_st, "static_passed": n_st_ok,
        "static_accuracy": round(n_st_ok / n_st, 4) if n_st else 0.0,
        "cascade_control": "asserted: root-cause count per log case",
    }
    print("\n" + json.dumps(summary, indent=1))
    out = os.path.join(BENCH, "results.json")
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"summary": summary, "log": logs, "static": statics}, f,
                  ensure_ascii=False, indent=1)
    print("written", out)
    return 0 if (n_log_ok == n_log and n_st_ok == n_st) else 1


if __name__ == "__main__":
    sys.exit(main())
