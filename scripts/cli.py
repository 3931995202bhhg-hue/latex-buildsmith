#!/usr/bin/env python3
"""latex-buildsmith command line interface.

Commands
  probe    discover the project (root file, engine, packages, figures)
  static   run the engine-free rule set
  build    compile to convergence and classify the log
  fix      static + runtime repairs, each verified by a rebuild
  audit    number / citation / cross-reference provenance
  run      the whole pipeline -> /app/output/result.json (use this one)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from texforge import build as buildmod          # noqa: E402
from texforge import checks, patch, provenance, report   # noqa: E402
from texforge import project as projectmod      # noqa: E402
from texforge import textext                    # noqa: E402

SKIP_COPY_DIRS = {".git", "__pycache__", "node_modules", ".ipynb_checkpoints"}
SKIP_COPY_EXT = (".aux", ".log", ".out", ".toc", ".lof", ".lot", ".fls", ".fdb_latexmk",
                 ".synctex.gz", ".blg", ".bbl")


def jwrite(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)


def copy_input(src, dst, exclude=()):
    """Copy the case input tree into the writable work area.

    `exclude` holds absolute paths (the work tree, the output tree) that must not be
    copied even when they sit inside the input directory - otherwise the copy walks
    into its own destination.
    """
    src_abs = os.path.abspath(src)
    dst_abs = os.path.abspath(dst)
    excl = [os.path.abspath(e) for e in exclude]
    if src_abs == dst_abs:
        return dst
    if os.path.exists(dst):
        shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst, exist_ok=True)

    def _skip(path):
        ap = os.path.abspath(path)
        if ap == dst_abs or ap.startswith(dst_abs + os.sep):
            return True
        for e in excl:
            if ap == e or ap.startswith(e + os.sep):
                return True
        return False

    for dirpath, dirnames, filenames in os.walk(src):
        if _skip(dirpath):
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d not in SKIP_COPY_DIRS and not _skip(os.path.join(dirpath, d))]
        rel = os.path.relpath(dirpath, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for fn in filenames:
            if fn.endswith(SKIP_COPY_EXT):
                continue
            s = os.path.join(dirpath, fn)
            if os.path.getsize(s) > 64 * 1024 * 1024:
                continue
            shutil.copy2(s, os.path.join(target, fn))
    return dst


def find_tex_root(root):
    """The directory that contains the .tex tree (may be the root itself)."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_COPY_DIRS]
        if any(fn.endswith(".tex") for fn in filenames):
            return dirpath
    return root


def cmd_probe(args):
    root = args.input
    engines = buildmod.discover_engines()
    proj = projectmod.probe(root, engines, main=getattr(args, "root", None))
    if args.engine:
        proj.engine = args.engine
        proj.engine_reason = "engine forced on the command line"
    data = proj.to_dict()
    if args.out:
        jwrite(args.out, data)
    print(json.dumps({k: data[k] for k in ("main_tex", "engine", "document_class",
                                           "bib_backend", "shell_escape")}, indent=1))
    print(f"{len(data['packages'])} packages, {len(data['graphics'])} figure references, "
          f"{len(data['template_files'])} template files")
    return 0


def cmd_static(args):
    engines = buildmod.discover_engines()
    proj = projectmod.probe(args.input, engines)
    diags = checks.run(args.input, proj)
    if args.out:
        jwrite(args.out, {"diagnostics": diags,
                          "summary": {s: sum(1 for d in diags if d["severity"] == s)
                                      for s in ("error", "warning", "info")}})
    for d in diags[:40]:
        print(f"{d['severity']:7s} {d['code']} {d['file']}:{d['line']} {d['message']}")
    print(f"{len(diags)} diagnostics")
    return 0


def cmd_build(args):
    engines = buildmod.discover_engines()
    proj = projectmod.probe(args.input, engines)
    if args.engine:
        proj.engine = args.engine
    out = args.out or os.path.join(args.input, "_build")
    rec = buildmod.compile_project(proj, out, max_passes=args.passes,
                                   timeout=args.timeout, budget_s=args.budget)
    if args.json:
        jwrite(args.json, rec)
    print(f"status={rec['status']} engine={rec['engine']} converged={rec['converged']} "
          f"passes={len(rec['passes'])}")
    if rec.get("diagnostics"):
        for e in rec["diagnostics"]["root_causes"][:10]:
            print(f"  {e['code']} {e['file']}:{e['line']} {e['message'][:120]}")
    if rec.get("notes"):
        for n in rec["notes"]:
            print("  note:", n)
    return 0


def cmd_fix(args):
    """Repair only: compile, patch, verify. No report, no output artefacts."""
    work = args.work or os.path.join(args.input, "_work")
    src = copy_input(args.input, work, exclude=(work,))
    root = find_tex_root(src)
    engines = buildmod.discover_engines()
    proj = projectmod.probe(root, engines, main=getattr(args, "root", None))
    if args.engine:
        proj.engine = args.engine
    deadline = time.time() + args.budget
    rec, diags, changes = repair_rounds(root, proj, os.path.join(work, "_out"), deadline,
                                        max_rounds=args.rounds)
    print(json.dumps({"status": rec.get("status"), "converged": rec.get("converged"),
                      "applied": [c["rule"] for c in changes["applied"]],
                      "rejected": [c["rule"] for c in changes["rejected"]],
                      "proposed": len(changes["proposed"])}, ensure_ascii=False, indent=1))
    if args.json:
        jwrite(args.json, {"build": rec, "diagnostics": diags, "changes": changes})
    return 0


def scaffold_project(root, work=None, cls=None, cjk=False):
    """Create a compilable skeleton from the material. Structure only: every section
    body is a TODO marker, so no text, number or citation is invented."""
    import re
    work = work or os.path.join(root, "scaffold")
    os.makedirs(work, exist_ok=True)
    classes = []
    bibs = []
    materials = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_COPY_DIRS]
        for fn in filenames:
            low = fn.lower()
            if low.endswith(".cls"):
                classes.append(os.path.splitext(fn)[0])
            elif low.endswith(".bib"):
                bibs.append(fn)
            elif low.endswith((".md", ".txt")) and fn not in ("task.md",):
                materials.append(os.path.join(dirpath, fn))
    cls = cls or (classes[0] if classes else "article")
    engine = "xelatex" if cjk else "pdflatex"

    tools = buildmod.discover_engines()
    kp = tools.get("kpsewhich")

    def has_pkg(name):
        if not kp:
            return True            # no kpsewhich: assume a full distribution
        try:
            import subprocess
            out = subprocess.run([kp, name + ".sty"], capture_output=True, text=True,
                                 timeout=20, encoding="utf-8", errors="replace")
            return bool((out.stdout or "").strip())
        except Exception:
            return True

    material_text = ""
    for path in materials:
        try:
            material_text += open(path, "rb").read().decode("utf-8", "replace")
        except Exception:
            pass
    cjk = bool(re.search(r"[\u4e00-\u9fff]", material_text)) or any(
        re.search(r"[\u4e00-\u9fff]", open(os.path.join(root, t), "rb").read().decode("utf-8", "replace"))
        for t in [] )
    engine = "xelatex" if (cjk or engine == "xelatex") else engine
    if cjk and not classes and has_pkg("ctex"):
        cls = "ctexart"        # the CJK-aware article class, when the distribution has it
    wanted = ["amsmath", "amssymb", "graphicx", "booktabs", "hyperref"]
    if cjk:
        wanted = ["ctex"] + wanted
    preamble_pkgs = [p for p in wanted if has_pkg(p)]
    skipped = [p for p in wanted if p not in preamble_pkgs]

    sections = []
    for path in sorted(materials):
        text = open(path, "rb").read().decode("utf-8", "replace")
        for m in re.finditer(r"^#{1,3}\s+(.+)$", text, re.M):
            heading = m.group(1).strip()
            slug = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", "_", heading).strip("_")[:40] or "section"
            sections.append((slug, heading, os.path.relpath(path, root)))
    if not sections:
        sections = [("introduction", "Introduction", "(material)")]

    cls_file = None
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_COPY_DIRS]
        for fn in filenames:
            if fn.lower() == cls.lower() + ".cls":
                cls_file = os.path.relpath(os.path.join(dirpath, fn), root)
                break
        if cls_file:
            break
    try:
        from texforge.project import class_required_fields
        required = class_required_fields(root, cls_file)
    except Exception:
        required = []
    placeholders = {
        "affiliation": "\\affil{PUT AFFILIATION HERE}",
        "keywords": "\\keywords{PUT KEYWORDS HERE}",
        "email": "\\email{PUT EMAIL HERE}",
    }

    lines = [
        f"\\documentclass[11pt]{{{cls}}}",
    ]
    if preamble_pkgs:
        lines.append("\\usepackage{" + ",".join(preamble_pkgs) + "}")
    lines += [
        "\\graphicspath{{figures/}}",
        "\\title{PUT THE TITLE HERE}",
        "\\author{PUT THE AUTHORS HERE}",
        "\\date{\\today}",
        "\\begin{document}",
        "\\maketitle",
    ]
    for req in required:
        field = req["field"] if isinstance(req, dict) else req
        cmd = req.get("command") if isinstance(req, dict) else field
        if field == "abstract":
            lines += ["\\begin{abstract}", "PUT THE ABSTRACT HERE", "\\end{abstract}"]
        else:
            label = {"affiliation": "AFFILIATION", "keywords": "KEYWORDS",
                     "email": "EMAIL"}.get(field, field.upper())
            lines.append("\\" + cmd + "{PUT " + label + " HERE}")
    lines += [
        "",
        "% Sections are generated as one file each; every file starts with a TODO",
        "% marker naming the material it must be written from.",
    ]
    for i, (slug, heading, src) in enumerate(sections, start=1):
        rel = f"sections/{i:02d}_{slug}"
        lines.append(f"\\input{{{rel}}}")
        os.makedirs(os.path.join(work, "sections"), exist_ok=True)
        with open(os.path.join(work, rel + ".tex"), "w", encoding="utf-8", newline="\n") as f:
            f.write(f"% TODO: write this section from {src} -> \"{heading}\"\n"
                    f"% Keep every number and citation traceable; do not invent either.\n"
                    f"\\section{{{heading}}}\\label{{sec:{slug}}}\n\n")
    if bibs:
        lines += ["", f"\\bibliographystyle{{plain}}",
                  f"\\bibliography{{{', '.join(os.path.splitext(b)[0] for b in bibs)}}}"]
    lines += ["", "\\end{document}", ""]
    with open(os.path.join(work, "main.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    meta = {"documentclass": cls, "engine": engine, "packages": preamble_pkgs, "cjk": cjk,
            "packages_skipped_not_installed": skipped, "sections": [s[0] for s in sections],
            "materials": [os.path.relpath(m, root) for m in materials],
            "work": work, "main_tex": os.path.join(work, "main.tex"),
            "class_file": cls_file, "class_required": required,
            "todo_files": [f"sections/{i:02d}_{s[0]}.tex" for i, s in enumerate(sections, start=1)],
            "bib": bibs, "note": "structure only: every section body is a TODO marker, no text invented"}
    if cjk and "ctex" not in preamble_pkgs:
        meta["warnings"] = ["CJK material detected but the ctex package is not installed in "
                            "this TeX distribution; Chinese text will not compile until it is"]
    jwrite(os.path.join(work, "scaffold.json"), meta)
    return meta


def cmd_new(args):
    meta = scaffold_project(args.input, args.work, cls=args.cls, cjk=args.cjk)
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    print("wrote", meta["main_tex"])
    return 0


def cmd_audit(args):
    engines = buildmod.discover_engines()
    proj = projectmod.probe(args.input, engines)
    root = args.input
    tex_files = [(rel, os.path.join(root, rel)) for rel in proj.tex_files]
    prov = provenance.run(root, args.material or args.input, tex_files, proj.bib_files)
    if args.out:
        jwrite(args.out, prov)
    print(json.dumps(prov["summary"], indent=1))
    return 0


def repair_rounds(work, proj, out_dir, deadline, max_rounds=3, engine=None,
                  log=print):
    """Compile / repair loop. Returns (build_record, diagnostics, changes)."""
    changes = {"applied": [], "rejected": [], "proposed": [], "diffs": {}}
    backup = {}

    def snapshot():
        snap = {}
        for rel in proj.tex_files:
            p = os.path.join(work, rel)
            if os.path.exists(p):
                snap[rel] = open(p, "rb").read()
        return snap

    def restore(snap):
        for rel, data in snap.items():
            p = os.path.join(work, rel)
            with open(p, "wb") as f:
                f.write(data)

    deadline_s = deadline
    diags = checks.run(work, proj)
    build_dir = os.path.join(out_dir, "build")
    rec = buildmod.compile_project(proj, build_dir, max_passes=4,
                                   timeout=min(180, max(30, deadline - time.time())),
                                   budget_s=min(420, max(30, deadline - time.time())))
    log(f"initial build: status={rec['status']} errors="
        f"{(rec.get('diagnostics') or {}).get('num_errors')} converged={rec['converged']}")

    rejected_rules = set()
    for rnd in range(1, max_rounds + 1):
        if time.time() > deadline_s - 20:
            changes["stopped"] = "time budget"
            break
        cand_err = [p for p in patch.from_errors(work, proj, rec) if p.tier == "A"]
        cand_static = [p for p in patch.from_static(work, proj, diags) if p.tier == "A"]
        # runtime failures first: they are what stops the build
        candidates = [p for p in cand_err + cand_static if p.rule not in rejected_rules]
        if before_err := (rec.get("diagnostics") or {}).get("num_errors", 0):
            # reference-typo repair is verified by the warning stream, which is only
            # meaningful once the document compiles
            candidates = [p for p in candidates if p.rule != "F106"]
        # one rule per round keeps attribution honest
        by_rule = {}
        for p in candidates:
            by_rule.setdefault(p.rule, []).append(p)
        if not by_rule:
            break
        order = sorted(by_rule, key=lambda r: (0 if r.startswith("F1") else 1, r))
        rule = order[0]
        batch = by_rule[rule]
        before_err = (rec.get("diagnostics") or {}).get("num_errors", 0)
        snap = snapshot()
        applied, _ = patch.apply_batch(work, batch)
        new_rec = buildmod.compile_project(proj, build_dir, max_passes=4,
                                           timeout=min(180, max(30, deadline - time.time())),
                                           budget_s=min(420, max(30, deadline - time.time())))
        after_err = (new_rec.get("diagnostics") or {}).get("num_errors", 0)
        safe_cosmetic = rule in ("F001", "F002")
        before_diag = rec.get("diagnostics") or {}
        after_diag = new_rec.get("diagnostics") or {}
        warnings_dropped = (after_diag.get("num_warnings", 0) <
                            before_diag.get("num_warnings", 0))
        refs_resolved = (before_diag.get("undefined_refs") and
                         not after_diag.get("undefined_refs"))
        improved = ((new_rec.get("status") == "ok") or (after_err < before_err)
                    or (safe_cosmetic and after_err == before_err)
                    or ((warnings_dropped or refs_resolved) and after_err <= before_err))
        entry = {
            "round": rnd, "rule": rule, "n_patches": len(applied),
            "errors_before": before_err, "errors_after": after_err,
            "verified": bool(improved),
            "patches": [p.as_dict() for p in batch if isinstance(p, patch.Patch)][:50],
        }
        if improved:
            now = snapshot()
            for rel in snap:
                if rel in now and now[rel] != snap[rel]:
                    changes["diffs"][rel] = patch.diff_text(rel, snap[rel], now[rel])
            rec = new_rec
            diags = checks.run(work, proj)
            changes["applied"].append(entry)
            log(f"round {rnd}: {rule} applied ({len(applied)} patches), "
                f"errors {before_err} -> {after_err}")
        else:
            restore(snap)
            entry["reverted_reason"] = "rebuild showed no improvement"
            changes["rejected"].append(entry)
            rejected_rules.add(rule)
            log(f"round {rnd}: {rule} reverted (errors {before_err} -> {after_err})")
        if rec.get("status") == "ok" and (rec.get("diagnostics") or {}).get("num_errors", 0) == 0:
            break

    # cosmetic, behaviour-preserving fixes are worth applying even when the build is clean
    if rec.get("status") == "ok":
        cosmetic = [p for p in patch.from_static(work, proj, diags)
                    if p.tier == "A" and p.rule in ("F001", "F002")]
        if cosmetic:
            snap = snapshot()
            applied, _ = patch.apply_batch(work, cosmetic)
            chk = buildmod.compile_project(proj, build_dir, max_passes=2,
                                           timeout=min(120, max(20, deadline_s - time.time())),
                                           budget_s=min(240, max(20, deadline_s - time.time())))
            ok = chk.get("status") == "ok"
            if ok:
                now = snapshot()
                for rel in snap:
                    if rel in now and now[rel] != snap[rel]:
                        changes["diffs"][rel] = patch.diff_text(rel, snap[rel], now[rel])
                rec = chk
                diags = checks.run(work, proj)
                changes["applied"].append({"round": "cosmetic", "rule": "F001/F002",
                                           "n_patches": len(applied),
                                           "errors_before": 0, "errors_after": 0,
                                           "verified": True,
                                           "patches": [p.as_dict() for p in cosmetic][:50]})
                log(f"cosmetic pass: {len(applied)} patches applied")
            else:
                restore(snap)

    proposed = [p.as_dict() for p in patch.from_static(work, proj, diags) if p.tier == "B"]
    proposed += [p.as_dict() for p in patch.from_errors(work, proj, rec) if p.tier == "B"]
    bib_parsed = ((rec.get("bib") or {}).get("parsed") or {})
    for key in (bib_parsed.get("missing_entries") or [])[:20]:
        proposed.append({
            "rule": "P109", "tier": "B", "file": proj.main_tex, "line": 0,
            "before": "", "after": "", "kind": "proposal",
            "rationale": (f"citation key '{key}' is not in the bibliography database: add the real "
                          f"entry from the material, or remove the citation. The skill will not "
                          f"invent a reference."),
        })
    for item in ((rec.get("diagnostics") or {}).get("overfull_items") or [])[:12]:
        proposed.append({
            "rule": "P107", "tier": "B", "file": proj.main_tex, "line": item["line_start"],
            "before": "", "after": "", "kind": "proposal",
            "rationale": (f"{item['kind']} box, {item['pt']}pt too large, at "
                          f"lines {item['line_start']}-{item['line_end']}: restructure the "
                          f"paragraph or table; do not scale the page or shrink the font to hide it"),
        })
    changes["proposed"] = proposed
    return rec, diags, changes


def _write_provenance_md(out_dir, prov):
    """Human-readable provenance table: paragraph -> material line, number -> material line."""
    lines = ["# Provenance", "",
             "Paragraphs and numbers of the delivered source, each with the material line it was",
             "matched to. A match is a pointer for a reviewer, not a claim of correctness.", ""]
    summ = (prov or {}).get("summary", {})
    if not summ.get("corpus_readable", True):
        lines += ["**The supplied material could not be read**, so nothing was verified.", ""]
    lines += ["## Corpus", ""]
    for c in (prov or {}).get("corpus", []) or [{"source": "(none)", "kind": "-", "chars": 0}]:
        lines.append(f"- `{c['source']}` ({c['kind']}, {c['chars']} chars)")
    lines += ["", "## Paragraphs", ""]
    paras = (prov or {}).get("paragraphs") or []
    if paras:
        lines += ["| file:line | status | score | source | excerpt |",
                  "|---|---|---|---|---|"]
        for p in paras:
            src = f"{p['source']}:{p['source_line']}" if p.get("source") else "-"
            excerpt = (p.get("excerpt") or "").replace("|", "\\|")[:110]
            lines.append(f"| `{p['file']}:{p['line']}` | {p['status']} | {p['score']} | "
                         f"`{src}` | {excerpt} |")
    else:
        lines.append("_No prose paragraphs found in the delivered source._")
    lines += ["", "## Numbers", ""]
    nums = (prov or {}).get("numbers") or []
    if nums:
        lines += ["| file:line | value | status | first source |", "|---|---|---|---|"]
        for n in nums:
            src = (n["sources"][0]["source"] + ":" + str(n["sources"][0]["line"])) \
                if n.get("sources") else "-"
            lines.append(f"| `{n['file']}:{n['line']}` | {n['raw']} | {n['status']} | `{src}` |")
    else:
        lines.append("_No numeric literals found (or the material was unreadable)._")
    lines.append("")
    with open(os.path.join(out_dir, "PROVENANCE.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def write_artifacts(work, proj, out_dir, rec, diags, prov, changes, case, task_md,
                    started, scaffold_meta=None):
    art_dir = os.path.join(out_dir, "artifacts")
    os.makedirs(art_dir, exist_ok=True)
    artifacts = []
    # editable sources (the deliverable), preserving sub-directories
    src_dir = os.path.join(art_dir, "src")
    os.makedirs(src_dir, exist_ok=True)
    for dirpath, dirnames, filenames in os.walk(work):
        dirnames[:] = [d for d in dirnames if d not in SKIP_COPY_DIRS and d not in ("build", "artifacts")]
        rel = os.path.relpath(dirpath, work)
        for fn in filenames:
            if fn.endswith((".tex", ".bib", ".cls", ".sty", ".bst", ".bbx", ".cbx")) or \
               fn in ("case.json", "task.md"):
                target = src_dir if rel == "." else os.path.join(src_dir, rel)
                os.makedirs(target, exist_ok=True)
                shutil.copy2(os.path.join(dirpath, fn), os.path.join(target, fn))
    artifacts.append({"path": "artifacts/src", "type": "latex-source",
                      "description": "editable LaTeX sources after repair (project tree)"})
    if rec.get("pdf") and os.path.exists(rec["pdf"]):
        shutil.copy2(rec["pdf"], os.path.join(art_dir, "main.pdf"))
        artifacts.append({"path": "artifacts/main.pdf", "type": "pdf",
                          "description": "PDF produced by the recorded build"})
    if rec.get("log") and os.path.exists(rec["log"]):
        shutil.copy2(rec["log"], os.path.join(art_dir, "main.log"))
        artifacts.append({"path": "artifacts/main.log", "type": "log",
                          "description": "engine log of the final pass"})

    jwrite(os.path.join(out_dir, "project.json"), proj.to_dict())
    jwrite(os.path.join(out_dir, "diagnostics.json"), {"static": diags})
    jwrite(os.path.join(out_dir, "build_record.json"), rec)
    jwrite(os.path.join(out_dir, "provenance.json"), prov)
    _write_provenance_md(out_dir, prov)
    jwrite(os.path.join(out_dir, "changes.json"), changes)
    artifacts += [
        {"path": "build_record.json", "type": "json",
         "description": "engine, version, passes, convergence, log"},
        {"path": "provenance.json", "type": "json",
         "description": "number / citation / cross-reference traceability"},
        {"path": "changes.json", "type": "json",
         "description": "applied, rejected and proposed edits with diffs"},
        {"path": "diagnostics.json", "type": "json",
         "description": "static diagnostics with file:line locators"},
    ]

    extra_limits = []
    if scaffold_meta:
        extra_limits.append(
            "No .tex existed, so a compilable skeleton was scaffolded from the material "
            f"({len(scaffold_meta.get('todo_files', []))} section files). Each section body is a "
            "TODO marker: the prose still has to be written from the material.")
    payload = report.assemble(case, task_md, rec, diags, changes, prov, artifacts, out_dir,
                              started, project=proj.to_dict(), limits=extra_limits)
    if scaffold_meta:
        payload["scaffold"] = scaffold_meta
    jwrite(os.path.join(out_dir, "result.json"), payload)

    md = [f"# Build report ({payload['status']})", ""]
    md.append(f"- root file: `{proj.main_tex}`")
    md.append(f"- engine: `{rec.get('engine')}` {rec.get('engine_version', '')}")
    md.append(f"- passes: {len(rec.get('passes') or [])}, converged: {rec.get('converged')}")
    md.append(f"- errors: {(rec.get('diagnostics') or {}).get('num_errors', '?')}, "
              f"warnings: {(rec.get('diagnostics') or {}).get('num_warnings', '?')}")
    md.append("")
    md.append("## Gates")
    for g in payload["checks"]:
        md.append(f"- {'PASS' if g['passed'] else 'FAIL'} {g['id']} {g['gate']} ({g['detail']})")
    if changes["applied"] or changes["proposed"]:
        md.append("")
        md.append("## Changes")
        for a in changes["applied"]:
            md.append(f"- applied {a['rule']} ({a['n_patches']} patches), errors "
                      f"{a['errors_before']} -> {a['errors_after']}")
        for p in changes["proposed"][:20]:
            md.append(f"- proposed {p['rule']} `{p['file']}:{p['line']}` {p['rationale']}")
    if prov.get("summary"):
        md.append("")
        md.append("## Provenance")
        md.append(f"- numbers matched: {prov['summary']['numbers_matched']}/"
                  f"{prov['summary']['numbers_total']}")
        md.append(f"- missing citations: {prov['summary']['citations_missing']}, "
                  f"missing labels: {prov['summary']['references_missing']}")
    with open(os.path.join(out_dir, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    return payload


def cmd_run(args):
    started = time.time()
    deadline = started + args.budget
    input_dir = args.input
    out_dir = args.out
    work = args.work or os.path.join(os.path.dirname(out_dir.rstrip("/\\")), "work")
    os.makedirs(out_dir, exist_ok=True)
    case, task_md = report.load_case(input_dir)

    src = copy_input(input_dir, os.path.join(work, "src"),
                     exclude=(work, out_dir))
    root = find_tex_root(src)
    engines = buildmod.discover_engines()
    scaffold_meta = None
    try:
        proj = projectmod.probe(root, engines, main=getattr(args, "root", None))
    except SystemExit as exc:
        if "no .tex" in str(exc) and not getattr(args, "no_scaffold", False):
            # writing case: material supplied, no source yet -> structure, then compile
            scaffold_meta = scaffold_project(root, work=root)
            print(f"scaffolded {len(scaffold_meta.get('todo_files', []))} sections "
                  f"from the material (structure only)", flush=True)
            proj = projectmod.probe(root, engines)
        else:
            payload = report.assemble(case, task_md, None, [],
                                      {"applied": [], "rejected": [], "proposed": []},
                                      {"summary": {}}, [], out_dir, started,
                                      limits=[str(exc)])
            payload["status"] = "unable"
            jwrite(os.path.join(out_dir, "result.json"), payload)
            print(json.dumps({"status": "unable", "reason": str(exc)}, ensure_ascii=False))
            return 0
    if args.engine:
        proj.engine = args.engine
        proj.engine_reason = "engine forced on the command line"

    rec, diags, changes = repair_rounds(root, proj, out_dir, deadline,
                                        max_rounds=args.rounds, log=lambda m: print(m, flush=True))

    tex_files = [(rel, os.path.join(root, rel)) for rel in proj.tex_files]
    prov = provenance.run(root, src, tex_files, proj.bib_files)
    payload = write_artifacts(root, proj, out_dir, rec, diags, prov, changes, case, task_md,
                              started, scaffold_meta=scaffold_meta)
    print(json.dumps({"status": payload["status"],
                      "case_id": payload["case_id"],
                      "failed_gates": payload["failed_gates"],
                      "pdf": payload["pdf"],
                      "numbers": prov["summary"]}, ensure_ascii=False, indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="latex-buildsmith", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe"); p.add_argument("--input", required=True); p.add_argument("--out")
    p.add_argument("--engine", default=None); p.add_argument("--root", default=None)
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("static"); p.add_argument("--input", required=True); p.add_argument("--out")
    p.set_defaults(func=cmd_static)

    p = sub.add_parser("build"); p.add_argument("--input", required=True); p.add_argument("--out")
    p.add_argument("--root", default=None)
    p.add_argument("--engine", default=None); p.add_argument("--passes", type=int, default=4)
    p.add_argument("--timeout", type=int, default=180); p.add_argument("--budget", type=int, default=420)
    p.add_argument("--json"); p.set_defaults(func=cmd_build)

    p = sub.add_parser("fix"); p.add_argument("--input", required=True)
    p.add_argument("--work", default=None); p.add_argument("--engine", default=None)
    p.add_argument("--rounds", type=int, default=3); p.add_argument("--budget", type=int, default=300)
    p.add_argument("--json"); p.set_defaults(func=cmd_fix)

    p = sub.add_parser("new"); p.add_argument("--input", required=True)
    p.add_argument("--work", default=None); p.add_argument("--cls", default=None)
    p.add_argument("--engine", default=None); p.add_argument("--cjk", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("audit"); p.add_argument("--input", required=True)
    p.add_argument("--material", default=None); p.add_argument("--out")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("run"); p.add_argument("--input", required=True); p.add_argument("--out", required=True)
    p.add_argument("--work", default=None); p.add_argument("--engine", default=None)
    p.add_argument("--root", default=None); p.add_argument("--no-scaffold", action="store_true")
    p.add_argument("--rounds", type=int, default=3); p.add_argument("--budget", type=int, default=600)
    p.set_defaults(func=cmd_run)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except Exception:
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    sys.exit(main())



