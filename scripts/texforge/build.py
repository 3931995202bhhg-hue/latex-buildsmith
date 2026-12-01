"""Run a LaTeX build to convergence and return a machine-readable record."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time

from . import logparse

AUX_EXT = (".aux", ".bbl", ".toc", ".lof", ".lot", ".out", ".idx", ".ind", ".bcf", ".run.xml")
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".ipynb_checkpoints"}
SKIP_EXT = (".aux", ".log", ".pdf", ".bbl", ".blg", ".toc", ".lof", ".lot", ".out",
            ".fls", ".fdb_latexmk", ".synctex.gz", ".bcf", ".run.xml", ".idx", ".ind")

CANDIDATE_ENGINES = {
    "pdflatex": ["pdflatex", "pdftex"],
    "xelatex": ["xelatex"],
    "lualatex": ["lualatex"],
}
# common non-PATH locations (TeX Live, MiKTeX, TinyTeX, MacTeX)
SEARCH_DIRS = [
    "/usr/bin", "/usr/local/bin", "/usr/local/texlive/*/bin/*", "/opt/texlive/*/bin/*",
    "/Library/TeX/texbin", os.path.expanduser("~/bin"),
    os.path.expanduser("~/.TinyTeX/bin/*"),
    r"C:\texlive\*\bin\windows", r"C:\Program Files\MiKTeX\miktex\bin\x64",
]


def which(names):
    for name in names:
        p = shutil.which(name)
        if p:
            return p
    return None


def discover_engines():
    """Find TeX engines on PATH and in common install locations."""
    import glob
    found = {}
    for engine, names in CANDIDATE_ENGINES.items():
        path = which(names)
        if not path:
            for pattern in SEARCH_DIRS:
                for base in glob.glob(pattern):
                    for names_ in ([names[0]],):
                        cand = os.path.join(base, names_ + (".exe" if os.name == "nt" else ""))
                        if os.path.exists(cand):
                            path = cand
                            break
                    if path:
                        break
                if path:
                    break
        if path:
            found[engine] = path
    for tool in ("bibtex", "biber", "latexmk", "kpsewhich", "tlmgr", "makeindex"):
        p = shutil.which(tool)
        if p:
            found[tool] = p
    return found


def engine_version(path):
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
        first = (out.stdout or out.stderr or "").strip().splitlines()
        return first[0] if first else ""
    except Exception as exc:
        return f"unavailable ({type(exc).__name__})"


def prepare_tree(src, dst):
    """Copy the project into a build directory, excluding previous outputs."""
    if os.path.exists(dst):
        shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst, exist_ok=True)
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        rel = os.path.relpath(dirpath, src)
        target_dir = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target_dir, exist_ok=True)
        for fn in filenames:
            if fn.endswith(SKIP_EXT):
                continue
            shutil.copy2(os.path.join(dirpath, fn), os.path.join(target_dir, fn))
    return dst


def _hash_files(build_dir, main_stem):
    h = hashlib.sha256()
    for ext in AUX_EXT:
        p = os.path.join(build_dir, main_stem + ext)
        if os.path.exists(p):
            h.update(os.path.basename(p).encode())
            h.update(open(p, "rb").read())
    return h.hexdigest()


def _read_log(build_dir, main_stem):
    p = os.path.join(build_dir, main_stem + ".log")
    if not os.path.exists(p):
        return ""
    return open(p, "rb").read().decode("utf-8", "replace")


def _env(build_dir):
    env = dict(os.environ)
    # keep TeX caches inside the writable build tree
    env.setdefault("TEXMFVAR", os.path.join(build_dir, ".texmf-var"))
    env.setdefault("TEXMFCACHE", os.path.join(build_dir, ".texmf-cache"))
    env.setdefault("TEXMFHOME", os.path.join(build_dir, ".texmf-home"))
    # reproducible PDF metadata where supported
    env.setdefault("SOURCE_DATE_EPOCH", "1700000000")
    env.setdefault("FORCE_SOURCE_DATE", "1")
    env.setdefault("max_print_line", "10000")
    env.pop("TEXINPUTS", None)
    return env


def run_engine(engine_path, main_tex, build_dir, shell_escape, timeout):
    cmd = [engine_path, "-interaction=nonstopmode", "-file-line-error", "-halt-on-error"]
    if not shell_escape:
        cmd[1:1] = ["-no-shell-escape"]
    cmd.append(main_tex)
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, cwd=build_dir, capture_output=True, text=True,
                              timeout=timeout, env=_env(build_dir), encoding="utf-8", errors="replace")
        return {"rc": proc.returncode, "stdout": proc.stdout or "", "stderr": proc.stderr or "",
                "timed_out": False, "duration_s": round(time.time() - t0, 2)}
    except subprocess.TimeoutExpired:
        return {"rc": 124, "stdout": "", "stderr": f"engine timed out after {timeout}s",
                "timed_out": True, "duration_s": round(time.time() - t0, 2)}


def run_bib(engine_tools, backend, main_stem, build_dir, timeout=120):
    tool = engine_tools.get("biber") if backend == "biber" else engine_tools.get("bibtex")
    if not tool:
        return {"tool": backend, "status": "missing", "output": f"{backend} not found on PATH"}
    try:
        proc = subprocess.run([tool, main_stem], cwd=build_dir, capture_output=True,
                              text=True, timeout=timeout, env=_env(build_dir), encoding="utf-8", errors="replace")
        return {"tool": backend, "status": "ok" if proc.returncode == 0 else "error",
                "rc": proc.returncode, "output": (proc.stdout or proc.stderr or "")[-4000:]}
    except Exception as exc:
        return {"tool": backend, "status": "error", "output": f"{type(exc).__name__}: {exc}"}


BLG_EXT = {"bibtex": ".blg", "biber": ".blg"}


def compile_project(project, build_dir, max_passes=4, timeout=180, budget_s=420):
    """Compile to convergence.  Returns a build record (never raises)."""
    root = project["root"] if isinstance(project, dict) else project.root
    main_tex = project["main_tex"] if isinstance(project, dict) else project.main_tex
    engine = project["engine"] if isinstance(project, dict) else project.engine
    shell_escape = project["shell_escape"] if isinstance(project, dict) else project.shell_escape
    bib_backend = project["bib_backend"] if isinstance(project, dict) else project.bib_backend
    bib_files = project["bib_files"] if isinstance(project, dict) else project.bib_files

    engines = discover_engines()
    record = {
        "engine": engine, "engine_path": engines.get(engine), "engine_version": "",
        "engine_available": bool(engines.get(engine)),
        "engines_found": sorted(k for k in engines if k in CANDIDATE_ENGINES),
        "bib_tools": {k: engines.get(k) for k in ("bibtex", "biber", "latexmk", "tlmgr")},
        "build_dir": build_dir, "main_tex": main_tex, "passes": [], "converged": False,
        "pdf": None, "log": None, "diagnostics": None, "bib": None, "status": "unknown",
        "notes": [],
    }
    if not engines.get(engine):
        record["status"] = "no_engine"
        alt = [e for e in CANDIDATE_ENGINES if e != engine and engines.get(e)]
        record["notes"].append(
            f"{engine} is not installed in this environment; "
            + (f"available engine(s): {', '.join(alt)}" if alt else
               "no TeX engine was found on PATH (install TeX Live or MiKTeX)"))
        if alt:
            record["notes"].append(f"retry with --engine {alt[0]} if the source allows it")
        return record

    record["engine_version"] = engine_version(engines[engine])
    prepare_tree(root, build_dir)
    main_stem = os.path.splitext(main_tex)[0]
    main_rel = os.path.basename(main_tex)
    main_dir = os.path.dirname(main_tex)

    start = time.time()
    last_hash = None
    stable = 0
    for n in range(1, max_passes + 1):
        if time.time() - start > budget_s:
            record["notes"].append(f"time budget {budget_s}s reached after {n - 1} passes")
            break
        run = run_engine(engines[engine], main_rel, os.path.join(build_dir, main_dir), shell_escape, timeout)
        log = _read_log(os.path.join(build_dir, main_dir), main_stem.split("/")[-1])
        diag = logparse.parse_log(log, main_tex)
        h = _hash_files(os.path.join(build_dir, main_dir), main_stem.split("/")[-1])
        record["passes"].append({
            "n": n, "rc": run["rc"], "duration_s": run["duration_s"], "timed_out": run["timed_out"],
            "errors": diag["num_errors"], "warnings": diag["num_warnings"],
            "missing_glyphs": diag.get("missing_glyphs", 0),
            "aux_hash": h, "rerun": diag["rerun_requested"],
            "log_lines": len(log.splitlines()),
        })
        if n == 1 and bib_backend and bib_files:
            record["bib"] = run_bib(engines, bib_backend, main_stem.split("/")[-1],
                                    os.path.join(build_dir, main_dir))
            blg = os.path.join(build_dir, main_dir,
                               main_stem.split("/")[-1] + BLG_EXT.get(bib_backend, ".blg"))
            if os.path.exists(blg):
                record["bib"]["parsed"] = logparse.parse_blg(
                    open(blg, "rb").read().decode("utf-8", "replace"))
        if diag["num_errors"]:
            record["diagnostics"] = diag
            record["status"] = "error"
            break
        if h == last_hash and not diag["rerun_requested"]:
            stable += 1
            if stable >= 1:
                record["converged"] = True
                record["diagnostics"] = diag
                record["status"] = "ok"
                break
        else:
            stable = 0
        last_hash = h
        record["diagnostics"] = diag

    pdf_path = os.path.join(build_dir, main_dir, main_stem.split("/")[-1] + ".pdf")
    if os.path.exists(pdf_path):
        record["pdf"] = pdf_path
    else:
        base = os.path.join(build_dir, main_dir, os.path.splitext(main_rel)[0] + ".pdf")
        if os.path.exists(base):
            record["pdf"] = base
    log_path = os.path.join(build_dir, main_dir, main_stem.split("/")[-1] + ".log")
    if os.path.exists(log_path):
        record["log"] = log_path
    if record["status"] == "unknown":
        record["status"] = "ok" if record["pdf"] else "incomplete"
    return record

