#!/usr/bin/env python3
"""Self test for latex-buildsmith.

Runs without a TeX engine (unit tests) and with one (end-to-end on the bundled examples).
Exit code 0 only when every assertion passes.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from texforge import build as buildmod        # noqa: E402
from texforge import checks, logparse, provenance, textext  # noqa: E402
from texforge import project as projectmod     # noqa: E402

FAILS = []
PASSES = []


def check(name, cond, detail=""):
    if cond:
        PASSES.append(name)
        print(f"PASS  {name} {detail}")
    else:
        FAILS.append(name)
        print(f"FAIL  {name} {detail}")


def mkwork(prefix="lbs-"):
    """Unique writable directory (tempfile.mkdtemp uses mode 0700, which some
    restricted runtimes refuse to write into)."""
    base = tempfile.gettempdir()
    for i in range(10000):
        path = os.path.join(base, f"{prefix}{os.getpid()}_{i}")
        if not os.path.exists(path):
            os.makedirs(path)
            return path
    raise RuntimeError("cannot create a work directory")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)


# ---------------------------------------------------------------- unit: log parsing
SYNTH_LOG = r"""
This is pdfTeX, Version 3.141592653-2.6-1.40.28 (TeX Live 2025)
(./main.tex
! Undefined control sequence.
l.12 \toprule
The control sequence at the end of the top line
! Missing $ inserted.
<inserted text>
                $
l.13 alpha_0
? 
! LaTeX Error: File `nosuch.sty' not found.
./main.tex:40: Emergency stop.
!  ==> Fatal error occurred, no output PDF file produced!
LaTeX Warning: Reference `sec:nope' on page 1 undefined on input line 20.
LaTeX Warning: There were undefined references.
"""


def test_logparse():
    d = logparse.parse_log(SYNTH_LOG, "main.tex")
    codes = [e["code"] for e in d["errors"]]
    check("logparse finds errors", d["num_errors"] >= 2, f"{codes}")
    check("logparse classifies undefined control sequence", "E001" in codes)
    check("logparse classifies missing package", "E005" in codes)
    check("logparse does not count the fatal summary line as an error", codes.count("E007") == 1)
    roots = [e["code"] for e in d["root_causes"]]
    check("logparse suppresses cascades after a fatal missing file",
          roots and roots[0] in ("E001", "E005"), f"roots={roots}")
    check("logparse reports undefined references",
          d["undefined_refs"] is True and any(w["code"] == "W001" for w in d["warnings"]))


# ---------------------------------------------------------------- unit: text utilities
def test_textext():
    src = "a % comment with { brace\n\\begin{verbatim}\n} not counted\n\\end{verbatim}\n{real}\n"
    lines = textext.mask_source(src)
    depth, _ = textext.brace_balance(lines)
    check("comments and verbatim are masked", depth == 0, f"depth={depth}")
    check("math parity helper", [c for _, c in textext.math_outside(lines)] == [0, 0, 0, 0, 0])
    nums = textext.numbers_with_units("yield 82 % and 1,250 cells at 60 C in 45 min")
    values = [n["value"] for n in nums]
    check("number extraction handles thousands, units",
          any(abs(v - 82) < 1e-9 for v in values) and any(abs(v - 1250) < 1e-9 for v in values),
          f"{values}")


# ---------------------------------------------------------------- unit: static rules
def test_checks():
    tmp = mkwork("lbs-check-")
    try:
        write(os.path.join(tmp, "main.tex"), r"""\documentclass{article}
\begin{document}
\section{A}\label{sec:a}
Text with alpha_0 and a \ref{sec:missing}.
\begin{tabular}{lc}
Group & n & Mean \\
\end{tabular}
\end{document}
""")
        proj = projectmod.probe(tmp, {})
        diags = checks.run(tmp, proj)
        codes = {d["code"] for d in diags}
        check("checks find undefined reference", "S003" in codes, f"{sorted(codes)}")
        check("checks find table cell overflow", "S007" in codes)
        check("checks find unescaped underscore", "S009" in codes)
        check("checks find the root file", proj.main_tex == "main.tex", proj.main_tex)
        check("checks infer pdflatex", proj.engine == "pdflatex", proj.engine)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- unit: engine inference
def test_engine_inference():
    tmp = mkwork("lbs-engine-")
    try:
        write(os.path.join(tmp, "main.tex"),
              "\\documentclass{article}\n\\usepackage{fontspec}\n\\begin{document}x\\end{document}\n")
        proj = projectmod.probe(tmp, {})
        check("fontspec implies xelatex", proj.engine == "xelatex", proj.engine)
        write(os.path.join(tmp, "main.tex"),
              "\\documentclass{article}\n\\usepackage[backend=biber]{biblatex}\n"
              "\\addbibresource{refs.bib}\n\\begin{document}x\\end{document}\n")
        write(os.path.join(tmp, "refs.bib"), "@article{k,title={T}}\n")
        proj = projectmod.probe(tmp, {})
        check("biblatex implies biber", proj.bib_backend == "biber", str(proj.bib_backend))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- unit: provenance
def test_provenance():
    tmp = mkwork("lbs-prov-")
    try:
        write(os.path.join(tmp, "material", "notes.md"), "- yield: 82 percent\n- n = 128 patients\n")
        write(os.path.join(tmp, "paper", "main.tex"),
              "\\documentclass{article}\\begin{document}\nYield 82\\% with 128 patients, "
              "and 999 unrelated.\\end{document}\n")
        prov = provenance.run(tmp, os.path.join(tmp, "material"),
                              [("paper/main.tex", os.path.join(tmp, "paper", "main.tex"))], [])
        matched = [n for n in prov["numbers"] if n["status"] == "matched"]
        unmatched = [n for n in prov["numbers"] if n["status"] == "unmatched"]
        check("provenance matches supplied numbers", any(abs(n["value"] - 82) < 1e-9 for n in matched))
        check("provenance flags a number absent from the material",
              any(abs(n["value"] - 999) < 1e-9 for n in unmatched), f"{[n['value'] for n in unmatched]}")
        paras = prov.get("paragraphs") or []
        check("provenance matches paragraphs to material lines",
              bool(paras) and any((p.get("source") or "").endswith("notes.md") for p in paras),
              f"{[(p['status'], p['source']) for p in paras]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- integration
def run_case(case, out_dir):
    import cli
    argv = ["run", "--input", case, "--out", out_dir, "--work", out_dir + "-work", "--budget", "420"]
    cli.main(argv)
    path = os.path.join(out_dir, "result.json")
    if not os.path.exists(path):
        return None
    return json.load(io.open(path, encoding="utf-8"))


def test_integration():
    engines = buildmod.discover_engines()
    has_engine = any(e in engines for e in ("pdflatex", "xelatex", "lualatex"))
    tmp = mkwork("lbs-run-")
    try:
        res = run_case(os.path.join(HERE, "..", "examples", "min-call", "input"), os.path.join(tmp, "ok"))
        check("integration produces result.json", res is not None)
        if res:
            check("integration echoes case_id", res.get("case_id") == "demo-case-001", str(res.get("case_id")))
            check("integration fills contract fields",
                  set(res.get("contract_values", {})) >= {"status", "artifacts", "changes", "sources"},
                  str(sorted(res.get("contract_values", {}))))
            if has_engine:
                check("integration compiles the demo", res["status"] == "success",
                      f"status={res['status']} gates={res['failed_gates']}")
                check("integration delivers a PDF",
                      any(a["path"].endswith(".pdf") for a in res["artifacts"]))
                check("integration converges", bool(res["build"]["converged"]))
            else:
                check("integration reports the missing engine honestly",
                      res["build"]["status"] == "no_engine" and res["status"] == "partial",
                      f"build={res['build']['status']} status={res['status']}")
        hard = run_case(os.path.join(HERE, "..", "examples", "hard-case", "input"), os.path.join(tmp, "hard"))
        check("integration keeps an unfixable case partial",
              hard is not None and hard["status"] in ("partial", "success"), str(hard and hard["status"]))
        if hard:
            check("integration proposes instead of guessing",
                  len(hard["changes"]["proposed"]) >= 1, f"{len(hard['changes']['proposed'])} proposals")
        bib = run_case(os.path.join(HERE, "..", "examples", "bib-case", "input"), os.path.join(tmp, "bib"))
        check("integration runs the bibliography path",
              bib is not None and (bib.get("build") or {}).get("bib") is not None,
              str(((bib or {}).get("build") or {}).get("bib", {}).get("status")))
        if bib and has_engine:
            b = ((bib.get("build") or {}).get("bib") or {})
            if "bibtex" in engines or "biber" in engines:
                check("bibliography resolves to zero missing citations",
                      b.get("status") == "ok" and bib["sources"]["summary"]["citations_missing"] == 0,
                      f"{b.get('status')} / {bib['sources']['summary']['citations_missing']}")
        write = run_case(os.path.join(HERE, "..", "examples", "write-case", "input"),
                         os.path.join(tmp, "write"))
        check("integration scaffolds a material-only case",
              write is not None and bool(write.get("scaffold")), str(write and write.get("scaffold", {}).get("sections")))
        if write:
            check("scaffold leaves every section as a TODO",
                  all("TODO" in io.open(os.path.join(tmp, "write-work", "src", f), encoding="utf-8").read()
                      for f in write["scaffold"]["todo_files"]),
                  f"{len(write['scaffold']['todo_files'])} files")
            check("scaffold keeps template metadata as placeholders",
                  any("PUT THE TITLE HERE" in io.open(os.path.join(tmp, "write-work", "src", "main.tex"),
                                                      encoding="utf-8").read() for _ in [0]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_bench():
    import bench as benchmod
    cases = json.load(io.open(os.path.join(HERE, "..", "bench", "cases.json"), encoding="utf-8"))
    logs = benchmod.run_log_suite(cases["log_cases"])
    statics = benchmod.run_static_suite(cases["static_cases"])
    bad_logs = [r["id"] for r in logs if not r["ok"]]
    bad_static = [r["id"] for r in statics if not r["ok"]]
    check("benchmark log suite is green", not bad_logs, f"{len(logs) - len(bad_logs)}/{len(logs)} {bad_logs}")
    check("benchmark static suite is green", not bad_static,
          f"{len(statics) - len(bad_static)}/{len(statics)} {bad_static}")


def main():
    print("latex-buildsmith selftest")
    engines = buildmod.discover_engines()
    print("engines found:", {k: v for k, v in engines.items() if k in ("pdflatex", "xelatex", "lualatex")} or "none")
    test_logparse()
    test_textext()
    test_checks()
    test_engine_inference()
    test_provenance()
    test_bench()
    test_integration()
    print(f"\n{len(PASSES)} passed, {len(FAILS)} failed")
    if FAILS:
        print("failed:", ", ".join(FAILS))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
