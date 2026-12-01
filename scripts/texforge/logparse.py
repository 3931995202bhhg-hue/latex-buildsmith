"""Parse a LaTeX .log file into structured, classified diagnostics.

The classifier names the *kind* of failure, the likely root cause and the
minimal repair, and marks errors that are consequences of an earlier one so
the agent fixes causes instead of symptoms.
"""
from __future__ import annotations

import re

# code -> (type, cause, fix)
TAXONOMY = [
    ("E001", r"Undefined control sequence",
     "a command is not defined: typo, missing \\usepackage, or a macro used outside its scope",
     "check spelling; if the command comes from a package, load it; otherwise define it"),
    ("E002", r"Missing \$ inserted",
     "math-only material (_, ^, \\alpha, ...) appears in text mode",
     "wrap the expression in $...$ or escape the character"),
    ("E003", r"(Extra \}|Too many \}'s|Missing \} inserted|Missing \{ inserted|has an extra \})",
     "brace imbalance, usually one missing or extra } in the preceding paragraph",
     "recount braces in the reported line and the two lines before it"),
    ("E004", r"Runaway argument",
     "a macro argument never closed: missing } before the next paragraph",
     "look for an unclosed \\command{...} above the reported line"),
    ("E005", r"File `([^']+)' not found",
     "a package, class or input file is absent from the TeX installation or the project",
     "install the package (tlmgr install ...) or vendor the file next to the main .tex"),
    ("E006", r"Missing \\begin\{document\}",
     "text appears before \\begin{document}",
     "move the content inside the document body"),
    ("E007", r"Emergency stop",
     "TeX gave up: usually a fatal file or brace problem earlier in the log",
     "fix the first non-cascade error in the log"),
    ("E008", r"TeX capacity exceeded",
     "recursive macro, runaway loop, or an insanely long line",
     "look for self-referencing \\def/\\newcommand and for a missing \\end"),
    ("E009", r"Missing number, treated as zero",
     "a length or counter argument is empty or contains a macro that expands to nothing",
     "check the optional arguments of the command on that line"),
    ("E010", r"Illegal unit of measure",
     "a length is missing its unit (cm, pt, \\textwidth ...)",
     "add the unit or use \\dimexpr"),
    ("E011", r"Misplaced alignment tab character &",
     "& used outside tabular/align (often in running text)",
     "write \\& in text, or move the row into the table/math environment"),
    ("E012", r"(Double superscript|Double subscript)",
     "x^a^b or x_a_b without braces",
     "group the exponent/subscript: x^{a+b}"),
    ("E013", r"LaTeX Error: Environment (\w+) undefined",
     "an environment from a package that is not loaded",
     "load the package that defines it (e.g. amsmath for align)"),
    ("E014", r"LaTeX Error: \\?([A-Za-z@]+) already defined",
     "a macro is defined twice, or a package conflicts with another",
     "use \\providecommand or \\renewcommand, or rename the macro"),
    ("E015", r"Font .* not (loadable|found)|Font shape .* undefined",
     "the requested font or shape is missing from the installation",
     "use a font that ships with the distribution, or install the font package"),
    ("E016", r"I can't find file `([^']+)'",
     "an \\input/\\include target does not exist relative to the main file",
     "fix the path or add the missing file"),
    ("E017", r"LaTeX Error: \\caption outside float",
     "\\caption used outside figure/table",
     "move it into a float environment"),
    ("E018", r"Something's wrong--perhaps a missing \\item",
     "list environment content without \\item",
     "add \\item or check that the list environment was opened"),
    ("E019", r"LaTeX Error: File `([^']+)' not found",
     "class/style/package file missing",
     "install it or place the .cls/.sty in the project and load it by filename"),
    ("E020", r"Bad math environment delimiter",
     "mismatched \\( \\) or \\[ \\] delimiters, or $ inside an equation",
     "match delimiters; do not nest $ in display math"),
    ("E021", r"Limit controls must follow a math operator",
     "\\limits/\\nolimits after a non-operator",
     "move \\limits directly after \\sum/\\int or drop it"),
    ("E022", r"Package (\w+) Error: ?(.*)",
     "a package reported an error; the package name identifies the subsystem",
     "read the package message; frequently a missing option, key or file"),
    ("E023", r"Class (\w+) Error: ?(.*)",
     "the document class rejected an option or a required field is missing",
     "check the class documentation for required options/fields"),
    ("E024", r"Package inputenc Error|Unicode character",
     "a character is not available in the current encoding/font",
     "use a LaTeX equivalent (\\textmu, ---, ...), or switch to XeLaTeX/LuaLaTeX"),
    ("E025", r"Missing \\(end|\\}|endgroup) ",
     "an environment or group was not closed",
     "close the environment before the reported line"),
    ("E027", r"\\begin\{(\w+)\} on input line (\d+) ended by \\end\{document\}",
     "an environment was never closed before the end of the document",
     "add the missing \\end{...}; TeX reports it at \\end{document}, far from the real line"),
    ("E026", r"Paragraph ended before \\?([A-Za-z@]+) was complete",
     "a command argument ran into a paragraph break: a closing brace is missing",
     "add the missing } before the blank line; the argument swallowed the following text"),
]

WARN_PATTERNS = [
    ("W001", r"LaTeX Warning: Reference `([^']+)' on page (\d+) undefined",
     "undefined cross-reference", "compile again; if it persists the \\label is missing"),
    ("W002", r"LaTeX Warning: Citation `([^']+)' .*undefined",
     "undefined citation", "add the key to the .bib file or fix the key"),
    ("W003", r"LaTeX Warning: There were undefined references",
     "at least one \\ref/\\cite did not resolve", "see W001/W002 entries"),
    ("W004", r"LaTeX Warning: Label\(s\) may have changed",
     "auxiliary data changed; another pass is required", "run the engine again"),
    ("W005", r"Overfull \\hbox \(([\d.]+)pt too wide\)",
     "content overflows the text block", "rephrase, use a smaller font, or fix the table layout"),
    ("W006", r"Underfull \\hbox",
     "bad line breaking (usually cosmetic)", "ignore or rephrase"),
    ("W007", r"Package (\w+) Warning: (.*)",
     "package-level warning", "read the package message"),
    ("W008", r"Font shape `[^']+' undefined",
     "the requested font shape was substituted", "choose another shape or font"),
    ("W009", r"Missing character: There is no (.+?) in font",
     "the font has no glyph for this character; the PDF will show a blank/tofu",
     "load ctex/xeCJK (CJK) or a font that covers the character, or replace it"),
]

FILE_LINE = re.compile(r"^(?P<file>[^:\n]+\.(?:tex|sty|cls|bbl|aux|def|cfg)):(?P<line>\d+):\s*(?P<msg>.*)$")
BANG = re.compile(r"^!\s*(?P<msg>.*)$")
L_CONTEXT = re.compile(r"^l\.(?P<line>\d+)\s*(?P<ctx>.*)$")


def _classify(message):
    for code, pat, cause, fix in TAXONOMY:
        m = re.search(pat, message)
        if m:
            detail = ""
            if m.groups():
                detail = ", ".join(g for g in m.groups() if g)
            return code, cause, fix, detail
    return "E999", "unclassified TeX error", "read the surrounding log lines", ""


def _warn_classify(message):
    for code, pat, cause, fix in WARN_PATTERNS:
        if re.search(pat, message):
            return code, cause, fix
    return None


BLG_PATTERNS = [
    ("W010", r"Warning--I didn't find a database entry for \"([^\"]+)\"",
     "citation key absent from the .bib", "add the real entry or fix the key; never invent one"),
    ("W011", r"WARN - I didn't find a database entry for '([^']+)'",
     "citation key absent from the .bib", "add the real entry or fix the key"),
    ("E028", r"I couldn't open (?:database file|style file) ([^\s]+)",
     "the .bib or .bst file named in the manuscript does not exist",
     "fix the path or add the file next to the main .tex"),
    ("E029", r"^(?:Error--|ERROR - )(.+)$",
     "the bibliography tool reported an error", "read the .blg log; usually a malformed entry"),
]


def parse_blg(text):
    """Classify a bibtex/biber log (.blg) into the same shape as parse_log."""
    lines = text.splitlines()
    errors, warnings = [], []
    for i, line in enumerate(lines):
        stripped = line.strip()
        for code, pat, cause, fix in BLG_PATTERNS:
            m = re.search(pat, stripped)
            if not m:
                continue
            item = {"code": code, "message": stripped[:240], "cause": cause, "fix": fix,
                    "detail": m.group(1) if m.groups() else "", "log_line": i + 1}
            if code.startswith("E"):
                errors.append(item)
            else:
                warnings.append(item)
            break
    return {"errors": errors, "warnings": warnings,
            "missing_entries": sorted({w["detail"] for w in warnings if w["code"] in ("W010", "W011")}),
            "num_errors": len(errors), "num_warnings": len(warnings)}


def parse_log(text, main_tex="main.tex"):
    lines = text.splitlines()
    errors, warnings = [], []
    current = None

    for i, line in enumerate(lines):
        m = FILE_LINE.match(line.strip())
        if m and not line.strip().startswith("("):
            msg = m.group("msg")
            code, cause, fix, detail = _classify(msg)
            current = {"code": code, "file": m.group("file"), "line": int(m.group("line")),
                       "message": msg.strip(), "cause": cause, "fix": fix,
                       "detail": detail, "log_line": i + 1, "cascade": False}
            errors.append(current)
            continue
        b = BANG.match(line.strip())
        if b:
            msg = b.group("msg")
            if "Fatal error occurred" in msg or "no output PDF" in msg:
                continue
            code, cause, fix, detail = _classify(msg)
            current = {"code": code, "file": main_tex, "line": None,
                       "message": msg.strip(), "cause": cause, "fix": fix,
                       "detail": detail, "log_line": i + 1, "cascade": False}
            errors.append(current)
            continue
        lc = L_CONTEXT.match(line.strip())
        if lc and current is not None and current.get("line") is None:
            current["line"] = int(lc.group("line"))
            current["context"] = lc.group("ctx").strip()
            continue
        w = _warn_classify(line)
        if w:
            code, cause, fix = w
            warnings.append({"code": code, "message": line.strip()[:240],
                             "cause": cause, "fix": fix, "log_line": i + 1})

    # cascade suppression: an error within 3 log lines and same file as a
    # previous error is likely a consequence, not an independent cause
    last = None
    for e in errors:
        if last is not None:
            if e["file"] == last["file"] and (e["log_line"] - last["log_line"]) <= 3:
                e["cascade"] = True
        if not e["cascade"]:
            last = e

    # "Emergency stop" is TeX giving up: when any earlier root error exists in the
    # same file it is always the consequence, never an independent cause.
    for e in errors:
        if e["code"] != "E007" or e["cascade"]:
            continue
        if any((not o["cascade"]) and o["file"] == e["file"] and o["log_line"] < e["log_line"]
               for o in errors):
            e["cascade"] = True

    # a fatal "Emergency stop" or a missing file usually owns everything after it
    fatal = [e for e in errors if e["code"] in ("E005", "E006", "E007", "E016", "E019")]
    if fatal:
        first_fatal = fatal[0]
        for e in errors:
            if e["log_line"] > first_fatal["log_line"]:
                e["cascade"] = True

    overfull_items = []
    for i, line in enumerate(lines):
        m = re.search(r"(Overfull|Underfull) \\[hv]box \(([\d.]+)pt too (?:wide|high)\)"
                      r"(?: in paragraph)? at lines? (\d+)(?:--(\d+))?", line)
        if m:
            overfull_items.append({
                "kind": m.group(1).lower(),
                "pt": float(m.group(2)),
                "line_start": int(m.group(3)),
                "line_end": int(m.group(4) or m.group(3)),
                "log_line": i + 1,
            })

    roots = [e for e in errors if not e["cascade"]]
    warn_counts = {}
    for w in warnings:
        warn_counts[w["code"]] = warn_counts.get(w["code"], 0) + 1

    return {
        "errors": errors,
        "root_causes": roots,
        "warnings": warnings,
        "warning_counts": warn_counts,
        "num_errors": len(errors),
        "num_root_causes": len(roots),
        "num_warnings": len(warnings),
        "rerun_requested": bool(re.search(r"Rerun to get|Label\(s\) may have changed", text)),
        "undefined_refs": bool(re.search(r"There were undefined references", text)),
        "overfull": len(re.findall(r"Overfull \\hbox", text)),
        "missing_glyphs": len(re.findall(r"Missing character: There is no", text)),
        "overfull_items": overfull_items,
    }

