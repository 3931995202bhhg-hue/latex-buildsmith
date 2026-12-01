"""Provenance audit: every number, citation and cross-reference in the output
manuscript is traced back to the input material or flagged.

This is the part a general-purpose agent usually skips.  It is mechanical:
a number either occurs in the supplied material or it does not.
"""
from __future__ import annotations

import os
import re

from . import textext

TEXT_EXT = (".md", ".markdown", ".txt", ".tex", ".rst", ".csv", ".tsv", ".json",
            ".yaml", ".yml", ".bib", ".html", ".htm", ".xml")
MAX_FILE = 4 * 1024 * 1024


def read_pdf_text(path):
    """Extract text from a PDF using whatever is available, else return None."""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(path)
        pages = [p.get_text("text") for p in doc]
        return "\n".join(pages), "pymupdf"
    except Exception:
        pass
    try:
        import pypdf
        reader = pypdf.PdfReader(path)
        return "\n".join((p.extract_text() or "") for p in reader.pages), "pypdf"
    except Exception:
        pass
    # command line fallback: pdftotext ships with poppler-utils on most images
    import shutil
    import subprocess
    exe = shutil.which("pdftotext")
    if exe:
        try:
            out = subprocess.run([exe, "-layout", path, "-"], capture_output=True,
                                 timeout=120, encoding="utf-8", errors="replace")
            if out.returncode == 0 and (out.stdout or "").strip():
                return out.stdout, "pdftotext"
        except Exception:
            pass
    return None, None


def read_docx_text(path):
    """Minimal .docx text extraction (a docx is a zip of XML), no dependencies."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
    except Exception:
        return None, None
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    import html
    return html.unescape(xml), "docx-xml"


NON_MATERIAL = {"case.json", "task.md"}          # instructions and metadata, not facts


def corpus_units(input_dir):
    """Yield (source_id, locator_prefix, text) for every readable *material* file.

    LaTeX sources are excluded: an output paragraph that matches the manuscript it was
    copied from proves nothing. `case.json` and `task.md` are excluded for the same reason
    (they are the brief, not the evidence).
    """
    units = []
    for dirpath, dirnames, filenames in os.walk(input_dir):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__"}]
        for fn in sorted(filenames):
            if fn in NON_MATERIAL or fn.lower().endswith((".tex", ".cls", ".sty", ".bst", ".bib")):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, input_dir).replace(os.sep, "/")
            if os.path.getsize(path) > MAX_FILE:
                continue
            low = fn.lower()
            if low.endswith(".pdf"):
                text, engine = read_pdf_text(path)
                if text:
                    units.append({"source": rel, "kind": "pdf", "engine": engine, "text": text})
                continue
            if low.endswith((".docx",)):
                text, engine = read_docx_text(path)
                if text:
                    units.append({"source": rel, "kind": "docx", "engine": engine, "text": text})
                continue
            if low.endswith(TEXT_EXT):
                try:
                    text = open(path, "rb").read().decode("utf-8-sig", "replace")
                except Exception:
                    continue
                units.append({"source": rel, "kind": "text", "text": text})
    return units


def _line_of(text, index):
    return text.count("\n", 0, index) + 1


def _number_index(units):
    """Index every numeric value in the corpus: value -> [(source, line, raw, unit)]."""
    index = {}
    for u in units:
        for m in textext.numbers_with_units(u["text"]):
            v = m["value"]
            if v is None:
                continue
            key = round(v, 10)
            index.setdefault(key, []).append({
                "source": u["source"], "line": _line_of(u["text"], 0), "raw": m["raw"],
                "unit": m["unit"],
            })
        # also index bare numbers (no unit captured) from the raw text
        for m in re.finditer(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", u["text"]):
            try:
                v = float(m.group(0))
            except ValueError:
                continue
            index.setdefault(round(v, 10), []).append({
                "source": u["source"], "line": _line_of(u["text"], m.start()),
                "raw": m.group(0), "unit": "",
            })
    return index


NON_TEXT_ARG = re.compile(
    r"\\(?:documentclass|usepackage|RequirePackage|label|ref|eqref|autoref|cref|Cref|nameref|"
    r"pageref|vref|input|include|subfile|includegraphics|graphicspath|bibliography|"
    r"addbibresource|bibliographystyle|begin|end|cite[a-zA-Z]*|nocite|setlength|vspace|hspace)"
    r"(?:\[[^\]]*\])?\{[^}]*\}")


def audit_numbers(tex_files, units):
    index = _number_index(units)
    results = []
    for rel, path in tex_files:
        lines = textext.mask_source("\n".join(textext.read_lines(path)))
        for ln in lines:
            # drop file names, keys, lengths and class options: they are not measurements
            body = NON_TEXT_ARG.sub(" ", ln.masked)
            body = re.sub(r"\\(?:label|ref|cite|input|include|begin|end)\{[^}]*\}", " ", body)
            for m in textext.numbers_with_units(body):
                v = m["value"]
                if v is None:
                    continue
                key = round(v, 10)
                hits = index.get(key, [])
                status = "matched" if hits else "unmatched"
                if not hits:
                    for k in index:
                        if abs(k - v) <= max(1e-9, abs(v) * 1e-9):
                            hits = index[k]
                            status = "matched"
                            break
                unit_conflict = None
                if hits and m["unit"]:
                    units_seen = {h["unit"] for h in hits if h["unit"]}
                    if units_seen and m["unit"] not in units_seen:
                        unit_conflict = sorted(units_seen)[:3]
                results.append({
                    "value": v, "raw": m["raw"], "unit": m["unit"],
                    "file": rel, "line": ln.no, "status": status,
                    "sources": hits[:3], "unit_conflict": unit_conflict,
                })
    return results


def audit_citations(root, tex_files, bib_files):
    bib_keys = {}
    for b in bib_files:
        p = os.path.join(root, b)
        for cand in (p, p + ".bib"):
            if os.path.exists(cand):
                text = open(cand, "rb").read().decode("utf-8", "replace")
                for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
                    bib_keys[m.group(2)] = {"type": m.group(1), "file": os.path.relpath(cand, root)}
                break
    cited = {}
    for rel, path in tex_files:
        lines = textext.mask_source("\n".join(textext.read_lines(path)))
        for ln in lines:
            for m in re.finditer(r"\\(?:no)?cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}", ln.masked):
                for key in m.group(1).split(","):
                    key = key.strip()
                    if key:
                        cited.setdefault(key, []).append({"file": rel, "line": ln.no})
    missing = [{"key": k, "uses": v} for k, v in cited.items() if k not in bib_keys]
    unused = [{"key": k, "entry": v} for k, v in bib_keys.items() if k not in cited]
    return {"n_bib_entries": len(bib_keys), "n_cited": len(cited),
            "missing_entries": missing, "uncited_entries": unused[:50],
            "bib_files": bib_files}


def audit_references(tex_files):
    labels = {}
    refs = {}
    for rel, path in tex_files:
        lines = textext.mask_source("\n".join(textext.read_lines(path)))
        for ln in lines:
            for m in re.finditer(r"\\label\{([^}]+)\}", ln.masked):
                labels.setdefault(m.group(1).strip(), {"file": rel, "line": ln.no})
            for m in re.finditer(r"\\(?:ref|eqref|autoref|cref|Cref|nameref|pageref|vref)\{([^}]+)\}", ln.masked):
                for key in m.group(1).split(","):
                    key = key.strip()
                    if key:
                        refs.setdefault(key, []).append({"file": rel, "line": ln.no})
    missing = [{"key": k, "uses": v} for k, v in refs.items() if k not in labels]
    unreferenced = [{"key": k, "where": v} for k, v in labels.items() if k not in refs]
    return {"n_labels": len(labels), "n_refs": len(refs),
            "missing_labels": missing, "unreferenced_labels": unreferenced[:50]}


def run(root, input_dir, tex_files, bib_files):
    from . import paragraphs as paragraphs_mod
    units = corpus_units(input_dir) if input_dir and os.path.isdir(input_dir) else []
    corpus_chars = sum(len(u["text"]) for u in units)
    readable = corpus_chars >= 20          # a real material file, not a stub
    numbers = audit_numbers(tex_files, units) if readable else []
    paras = paragraphs_mod.audit(tex_files, units if readable else [])
    citations = audit_citations(root, tex_files, bib_files)
    references = audit_references(tex_files)
    matched = sum(1 for n in numbers if n["status"] == "matched")
    conflicts = [n for n in numbers if n["unit_conflict"]]
    return {
        "corpus": [{"source": u["source"], "kind": u["kind"], "chars": len(u["text"]),
                    "engine": u.get("engine")} for u in units],
        "numbers": numbers,
        "paragraphs": paras["paragraphs"],
        "corpus_readable": readable,
        "corpus_chars": corpus_chars,
        "summary": {
            "numbers_total": len(numbers),
            "numbers_matched": matched,
            "numbers_unmatched": len(numbers) - matched,
            "unit_conflicts": len(conflicts),
            "citations_missing": len(citations["missing_entries"]),
            "references_missing": len(references["missing_labels"]),
            "corpus_readable": readable,
            "corpus_chars": corpus_chars,
            "paragraphs_total": paras["summary"]["paragraphs_total"],
            "paragraphs_grounded": paras["summary"]["paragraphs_grounded"],
            "paragraphs_weak": paras["summary"]["paragraphs_weak"],
            "paragraphs_ungrounded": paras["summary"]["paragraphs_ungrounded"],
            "ungrounded_ratio": paras["summary"]["ungrounded_ratio"],
        },
        "citations": citations,
        "references": references,
    }

