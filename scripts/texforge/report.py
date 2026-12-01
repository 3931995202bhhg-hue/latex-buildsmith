"""Assemble result.json: honest status, artifacts, provenance, changes, gates."""
from __future__ import annotations

import json
import os
import platform
import sys
import time

SKILL = {"name": "latex-buildsmith", "version": "1.0.0"}

CONTRACT_ALIASES = {
    "artifacts": ("artifacts", "files", "outputs", "deliverables"),
    "changes": ("changes", "diff", "modifications", "edits", "change_log"),
    "diagnostics": ("diagnostics", "errors", "problems", "issues"),
    "sources": ("sources", "provenance", "citations", "references", "evidence"),
    "uncertainty": ("uncertainty", "limits", "open_questions", "notes"),
    "build": ("build", "compile", "compilation", "reproducibility", "build_record"),
    "checks": ("checks", "verification", "gates", "validation"),
    "status": ("status", "state"),
    "pdf": ("pdf", "compiled_pdf", "output_pdf"),
    "tex": ("tex", "source", "manuscript", "latex"),
}


def load_case(input_dir):
    case_path = os.path.join(input_dir, "case.json")
    case = {}
    if os.path.exists(case_path):
        try:
            case = json.loads(open(case_path, "rb").read().decode("utf-8-sig", "replace"))
        except Exception:
            case = {"_parse_error": case_path}
    task_md = ""
    p = os.path.join(input_dir, "task.md")
    if os.path.exists(p):
        task_md = open(p, "rb").read().decode("utf-8", "replace")
    return case, task_md


def gates(build, diags, prov, project=None):
    """Mechanical pass/fail gates shown to the reviewer and the agent."""
    d = (build or {}).get("diagnostics") or {}
    errs = [x for x in (diags or []) if x.get("severity") == "error"]
    out = []

    def add(gid, label, ok, detail=""):
        out.append({"id": gid, "gate": label, "passed": bool(ok), "detail": detail})

    add("G1", "project discovered (root .tex + engine)",
        bool(build and build.get("main_tex")), (build or {}).get("main_tex", ""))
    add("G2", "engine available", bool((build or {}).get("engine_available")),
        (build or {}).get("engine_version", ""))
    add("G3", "compiles with 0 errors", (build or {}).get("status") == "ok",
        f"{d.get('num_errors', '?')} errors")
    add("G4", "reached convergence (aux stable, no rerun request)", bool((build or {}).get("converged")),
        f"{(build or {}).get('passes') and len(build.get('passes'))} pass(es)")
    bib_missing = ((((build or {}).get("bib") or {}).get("parsed") or {}).get("missing_entries") or [])
    add("G5", "no undefined references/citations",
        (not d.get("undefined_refs") and not bib_missing
         and not (prov or {}).get("summary", {}).get("citations_missing")
         and not (prov or {}).get("summary", {}).get("references_missing")),
        json.dumps({"provenance": (prov or {}).get("summary", {}),
                    "bib_missing_entries": bib_missing[:5]}))
    add("G6", "no static error-level diagnostics", not errs, f"{len(errs)} error diagnostics")
    nums = (prov or {}).get("summary", {})
    readable = nums.get("corpus_readable", True)
    if not readable:
        add("G7", "number traceability", False,
            f"material unreadable ({nums.get('corpus_chars', 0)} chars extracted) — numbers not verified")
    else:
        add("G7", "every number traceable to source material",
            nums.get("numbers_total", 0) == 0 or nums.get("numbers_unmatched", 1) == 0,
            f"{nums.get('numbers_matched', 0)}/{nums.get('numbers_total', 0)} matched")
    add("G8", "editable .tex delivered (not only a PDF)",
        bool((build or {}).get("main_tex")), "")

    meta = ((project or {}).get("metadata") or {})
    present = meta.get("present") or {}
    missing_required = meta.get("missing_required") or []
    missing_ta = meta.get("missing_title_author") or []
    needs_ta = bool(present.get("maketitle"))
    ok9 = (not missing_required) and (not (needs_ta and missing_ta))
    detail9 = []
    if missing_required:
        detail9.append("class requires: " + ", ".join(missing_required))
    if needs_ta and missing_ta:
        detail9.append("\\maketitle without " + ", ".join(missing_ta))
    add("G9", "template metadata complete", ok9,
        "; ".join(detail9) or "title/author and class-required fields present")

    passes = (build or {}).get("passes") or []
    glyphs = int(build.get("missing_glyphs_total") or (passes[-1].get("missing_glyphs", 0) if passes else 0)) if build else 0
    has_pdf = bool((build or {}).get("pdf"))
    add("G11", "no missing glyphs in the produced PDF", (not has_pdf) or glyphs == 0,
        f"{glyphs} missing character warning(s)" if has_pdf else "no PDF produced")

    ptot = nums.get("paragraphs_total", 0)
    pung = nums.get("paragraphs_ungrounded", 0)
    if not readable:
        add("G10", "paragraph provenance", False, "material unreadable — paragraphs not verified")
    elif ptot == 0:
        add("G10", "paragraph provenance", True, "no prose paragraphs to trace")
    else:
        add("G10", "every prose paragraph is grounded in the material",
            (pung / ptot) <= 0.25,
            f"{nums.get('paragraphs_grounded', 0)} grounded, {nums.get('paragraphs_weak', 0)} weak, "
            f"{pung} ungrounded of {ptot}")
    return out


def map_contract(case, payload):
    """Fill every field named by the case's output_contract."""
    contract = None
    if isinstance(case, dict):
        contract = case.get("output_contract") or case.get("outputContract")
    if not contract:
        return {}
    fields = []
    if isinstance(contract, dict):
        for key in ("fields", "required_fields", "outputs", "schema"):
            if key in contract:
                fields = contract[key]
                break
        if not fields:
            fields = list(contract.keys())
    elif isinstance(contract, list):
        fields = contract
    values = {}
    for f in fields or []:
        if isinstance(f, dict):
            name = f.get("name") or f.get("field") or f.get("key")
        else:
            name = str(f)
        if not name:
            continue
        val = None
        for canonical, aliases in CONTRACT_ALIASES.items():
            if name == canonical or name in aliases or any(a in name.lower() for a in aliases):
                val = payload.get(canonical)
                break
        values[name] = val
    return values


def _derived_limits(prov, project):
    out = []
    s = (prov or {}).get("summary", {})
    if not s.get("corpus_readable", True):
        out.append("No readable material was found, so number provenance was not verified "
                   "(gate G7 fails by design rather than passing silently).")
    meta = ((project or {}).get("metadata") or {})
    if meta.get("missing_required"):
        out.append("Template fields missing: " + ", ".join(meta["missing_required"]) +
                   " (inferred from the project's own .cls).")
    if meta.get("missing_title_author"):
        out.append("Missing document metadata: " + ", ".join(meta["missing_title_author"]) + ".")
    return out


def assemble(case, task_md, build, diags, changes, prov, artifacts, out_dir,
             started_at, notes=None, limits=None, project=None):
    status = "partial"
    if build and build.get("status") == "ok" and build.get("converged"):
        blocking = [d for d in diags if d.get("severity") == "error"]
        usable = all(x["passed"] for x in gates(build, diags, prov, project)
                     if x["id"] in ("G3", "G4", "G5", "G9", "G11"))
        status = "success" if (not blocking and usable) else "partial"
    elif build and build.get("status") == "no_engine":
        status = "partial"
    elif not build:
        status = "unable"

    g = gates(build, diags, prov, project)
    failed = [x["id"] for x in g if not x["passed"]]
    if any(x["id"] == "G11" and not x["passed"] for x in g):
        limits = list(limits or [])
        limits.append(
            "The PDF contains missing-glyph warnings: characters were dropped (typical for CJK "
            "text without ctex/xeCJK or a covering font). The build succeeded, the document is "
            "not typeset correctly.")

    payload = {
        "skill": SKILL,
        "case_id": (case or {}).get("case_id") or (case or {}).get("id") or
                   (case or {}).get("caseId") or None,
        "status": status,
        "task": (task_md or "").strip()[:4000] or (case or {}).get("task"),
        "artifacts": artifacts,
        "tex": build.get("main_tex") if build else None,
        "pdf": os.path.basename(build["pdf"]) if build and build.get("pdf") else None,
        "build": {k: build.get(k) for k in ("engine", "engine_version", "engine_available",
                                            "passes", "converged", "status", "bib", "notes",
                                            "engines_found", "bib_tools")} if build else None,
        "diagnostics": {
            "static": diags,
            "static_summary": {
                "errors": sum(1 for d in diags if d.get("severity") == "error"),
                "warnings": sum(1 for d in diags if d.get("severity") == "warning"),
                "info": sum(1 for d in diags if d.get("severity") == "info"),
            },
            "runtime": (build or {}).get("diagnostics"),
        },
        "changes": changes,
        "sources": prov,
        "checks": g,
        "failed_gates": failed,
        "uncertainty": build.get("notes", []) if build else [],
        "limits": (limits or []) + (_derived_limits(prov, project)) + [
            "Numbers are matched mechanically against the supplied material; a match is not a "
            "claim that the number is used with the correct meaning.",
            "Layout quality (overfull boxes, widow lines) is reported, not repaired.",
        ],
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "wall_s": round(time.time() - started_at, 1),
        },
    }
    payload["contract_values"] = map_contract(case, payload)
    payload["output_contract"] = (case or {}).get("output_contract")
    return payload

