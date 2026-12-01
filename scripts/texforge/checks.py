"""Static checks that run without a TeX engine.

Each diagnostic carries a stable code, a file:line locator, a short message,
and (for mechanical problems) a machine-applicable fix hint.  Severity is
``error`` (will very likely fail the build), ``warning`` (compiles but the
result is wrong or unstable) or ``info``.
"""
from __future__ import annotations

import difflib
import os
import re

from . import textext

MATH_ENVS = ("equation", "equation*", "align", "align*", "gather", "gather*", "multline",
             "multline*", "eqnarray", "eqnarray*", "displaymath", "math", "split", "aligned")

FLOAT_ENVS = ("figure", "figure*", "table", "table*", "algorithm", "listing")

DEPRECATED = {
    r"\bf": r"\bfseries",
    r"\it": r"\itshape",
    r"\tt": r"\ttfamily",
    r"\sl": r"\slshape",
    r"\sc": r"\scshape",
    r"\rm": r"\rmfamily",
}

UNICODE_MAP = {
    "\u2014": "---", "\u2013": "--", "\u2018": "`", "\u2019": "'",
    "\u201c": "``", "\u201d": "''", "\u2026": r"\ldots{}",
    "\u00b5": r"\textmu{}", "\u03bc": r"\textmu{}", "\u00b0": r"\textdegree{}",
    "\u00d7": r"\texttimes{}", "\u00b1": r"\textpm{}", "\u2264": r"\textless= ",
    "\u2265": r"\textgreater= ", "\u2192": r"\textrightarrow{}", "\u00a7": r"\S{}",
    "\u00a0": "~",
}


def _d(code, severity, path, line, message, hint="", **kw):
    d = {"code": code, "severity": severity, "file": path, "line": line,
         "message": message, "hint": hint}
    d.update(kw)
    return d


def _labels(lines):
    labels = {}
    dups = []
    for ln in lines:
        for m in re.finditer(r"\\label\{([^}]+)\}", ln.masked):
            key = m.group(1).strip()
            if key in labels:
                dups.append((key, labels[key], ln.no))
            else:
                labels[key] = ln.no
    return labels, dups


def _cites(lines):
    keys = []
    for ln in lines:
        for m in re.finditer(r"\\(?:no)?cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}", ln.masked):
            for key in m.group(1).split(","):
                if key.strip():
                    keys.append((key.strip(), ln.no))
        for m in re.finditer(r"\\(?:paren|text|foot|auto|super|smart)cite(?:\[[^\]]*\])*\{([^}]+)\}", ln.masked):
            for key in m.group(1).split(","):
                if key.strip():
                    keys.append((key.strip(), ln.no))
    return keys


def _refs(lines):
    out = []
    pat = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref|nameref|pageref|vref)\{([^}]+)\}")
    for ln in lines:
        for m in pat.finditer(ln.masked):
            for key in m.group(1).split(","):
                if key.strip():
                    out.append((key.strip(), ln.no))
    return out


def _bib_keys(root, bib_files):
    keys = set()
    for b in bib_files:
        p = os.path.join(root, b)
        if not os.path.exists(p):
            if not os.path.splitext(b)[1]:
                p = p + ".bib"
        if not os.path.exists(p):
            continue
        text = open(p, "rb").read().decode("utf-8", "replace")
        for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", text):
            keys.add(m.group(1))
    return keys


def _column_spec(spec):
    spec = re.sub(r"\{[^}]*\}", "", spec)          # p{3cm} -> p
    spec = re.sub(r"[@!<>]", "", spec)
    return sum(1 for ch in spec if ch.isalpha())


def check_braces(lines, path, diags):
    depth, _ = textext.brace_balance(lines)
    if depth != 0:
        # find the line where depth first goes negative, else the last line
        cur = 0
        bad = None
        for ln in lines:
            i = 0
            while i < len(ln.masked):
                ch = ln.masked[i]
                if ch == "\\":
                    i += 2
                    continue
                if ch == "{":
                    cur += 1
                elif ch == "}":
                    cur -= 1
                    if cur < 0 and bad is None:
                        bad = ln.no
                i += 1
        diags.append(_d("S001", "error", path, bad or lines[-1].no,
                        f"unbalanced braces (final depth {depth})",
                        "a missing } usually shows up as 'Runaway argument' in the log",
                        fixable=False))


def check_environments(lines, path, diags):
    seen = {}
    for name, start, end in textext.environments(lines):
        if end is None:
            diags.append(_d("S002", "error", path, start,
                            f"\\begin{{{name}}} is never closed", f"add \\end{{{name}}}"))
            seen[name] = start
        elif end < 0:
            diags.append(_d("S002", "error", path, -end,
                            f"\\end{{{name}}} has no matching \\begin", "check nesting order"))
    return seen


def _nearest(key, candidates, n=2):
    return difflib.get_close_matches(key, list(candidates), n=n, cutoff=0.75)


def check_labels_refs(lines, path, labels, dups, diags):
    for key, first, second in dups:
        diags.append(_d("S004", "warning", path, second,
                        f"duplicate label '{key}' (first defined on line {first})",
                        "LaTeX keeps the last definition; a \\ref may point at the wrong object"))
    defined = set(labels)
    for key, line_no in _refs(lines):
        if key not in defined:
            near = _nearest(key, defined)
            hint = ("compile twice; if it persists the label is missing or misspelled")
            if near:
                hint += f" — did you mean {' or '.join(repr(x) for x in near)}?"
            diags.append(_d("S003", "warning", path, line_no,
                            f"\\ref to undefined label '{key}'", hint))


def check_cites(lines, path, bib_keys, diags, has_bib):
    for key, line_no in _cites(lines):
        if has_bib and key not in bib_keys:
            near = _nearest(key, bib_keys)
            hint = "add the entry to the .bib file or fix the key; never invent a reference"
            if near:
                hint += f" — did you mean {' or '.join(repr(x) for x in near)}?"
            diags.append(_d("S005", "warning", path, line_no,
                            f"citation key '{key}' is not in the bibliography", hint))
        elif not has_bib:
            diags.append(_d("S005", "warning", path, line_no,
                            f"\\cite{{{key}}} but no bibliography database is declared",
                            "add \\bibliography{...} plus a .bib file, or remove the citation"))


def check_math(lines, path, diags):
    for no, count in textext.math_outside(lines):
        if count % 2:
            diags.append(_d("S006", "error", path, no,
                            "odd number of $ delimiters on this line",
                            "an unescaped $ opens math mode that is never closed"))
    balance = 0
    for ln in lines:
        balance += len(re.findall(r"\\left", ln.masked))
        balance -= len(re.findall(r"\\right", ln.masked))
    if balance:
        diags.append(_d("S015", "error", path, lines[-1].no,
                        f"\\left and \\right are unbalanced (difference {balance})"))


def check_tabular(lines, path, diags):
    """Cell count vs declared column count, per physical row."""
    stack = []
    for ln in lines:
        m = re.search(r"\\begin\{(tabular\*?|tabularx|longtable|array)\}", ln.masked)
        if m:
            env = m.group(1)
            rest = ln.masked[m.end():]
            groups = re.findall(r"\{([^{}]*)\}", rest)
            spec = groups[-1] if groups else ""
            # \begin{tabularx}{\textwidth}{lX}: width then spec; \begin{tabular}{lc}: spec only
            cols = _column_spec(spec)
            stack.append({"env": env, "cols": cols, "line": ln.no})
            continue
        if re.search(r"\\end\{(tabular\*?|tabularx|longtable|array)\}", ln.masked):
            if stack:
                stack.pop()
            continue
        if not stack:
            continue
        top = stack[-1]
        if top["cols"] <= 0:
            continue
        body = ln.masked.strip()
        if not body or body.startswith(("\\hline", "\\toprule", "\\midrule", "\\bottomrule",
                                        "\\cline", "\\cmidrule", "\\end{", "\\begin{")):
            continue
        amps = len(re.findall(r"(?<!\\)&", body))
        if amps + 1 > top["cols"]:
            diags.append(_d("S007", "error", path, ln.no,
                            f"row has {amps + 1} cells but the {top['env']} on line "
                            f"{top['line']} declares {top['cols']} columns",
                            "an extra & produces 'Extra alignment tab' at compile time; "
                            "restructure the row or the column spec"))


def check_graphics(root, graphics, diags, path="<main>"):
    for g in graphics:
        if not g["found"]:
            stem = os.path.splitext(os.path.basename(g["target"]))[0].lower()
            cands = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__"}]
                for fn in filenames:
                    if os.path.splitext(fn)[0].lower() == stem:
                        cands.append(os.path.relpath(os.path.join(dirpath, fn), root))
            hint = "add the file, or declare \\graphicspath{{figures/}}"
            if cands:
                hint = f"a file with the same stem exists: {cands[0]} — fix the path"
            diags.append(_d("S008", "warning", path, g["line"],
                            f"figure file for '{g['target']}' was not found in the project", hint))


FILE_ARG_RE = re.compile(
    r"\\(?:input|include|subfile|includegraphics|bibliography|addbibresource|bibliographystyle|"
    r"usepackage|documentclass|graphicspath|inputminted|url|href|label|ref|eqref|autoref|cref|"
    r"Cref|nameref|pageref|vref|no)?(?:cite[a-zA-Z]*)?(?:\[[^\]]*\])?\{[^}]*\}")


def check_specials(lines, path, diags):
    """Unescaped _ # & outside math / tables / macro definitions / file arguments."""
    in_tabular = 0
    for ln in lines:
        s = ln.masked
        if re.search(r"\\begin\{(tabular|tabularx|longtable|array)", s):
            in_tabular += 1
        if re.search(r"\\end\{(tabular|tabularx|longtable|array)", s):
            in_tabular = max(0, in_tabular - 1)
        if "$" in s or in_tabular:
            continue
        code = FILE_ARG_RE.sub("", s)                  # file names are not text
        code = re.sub(r"\\[A-Za-z@]+\*?(\[[^\]]*\])?", "", code)
        code = re.sub(r"\\.", "", code)
        if re.search(r"(?<!\\)#", code) and not re.search(r"\\(?:newcommand|renewcommand|def|DeclareMathOperator)", s):
            diags.append(_d("S009", "error", path, ln.no,
                            "unescaped # outside a macro definition", "write \\#"))
        if re.search(r"(?<!\\)_", code):
            diags.append(_d("S009", "error", path, ln.no,
                            "unescaped _ in text mode", "write \\_ or move the token into math mode"))


def check_deprecated(lines, path, diags):
    for ln in lines:
        for cmd, repl in DEPRECATED.items():
            if re.search(re.escape(cmd) + r"(?![A-Za-z])", ln.masked):
                diags.append(_d("S016", "warning", path, ln.no,
                                f"deprecated font command {cmd}", f"use {repl}", fixable=True))


def check_structure(lines, path, diags, is_root=True):
    has_begin = any(r"\begin{document}" in ln.masked for ln in lines)
    has_end = any(r"\end{document}" in ln.masked for ln in lines)
    if is_root and not has_begin:
        diags.append(_d("S012", "error", path, 1, "no \\begin{document}", "the root file is incomplete"))
    if is_root and not has_end:
        diags.append(_d("S012", "error", path, len(lines), "no \\end{document}",
                        "TeX stops with 'Emergency stop' when the file ends inside the document"))
    classes = [(i, ln.masked) for i, ln in enumerate(lines) if r"\documentclass" in ln.masked]
    if len(classes) > 1:
        diags.append(_d("S022", "error", path, classes[1][0].no,
                        "more than one \\documentclass", "an \\input file must not declare a class"))
    if not is_root and has_begin and path != "main.tex":
        diags.append(_d("S022", "error", path, 1,
                        "sub-file declares \\begin{document}",
                        "an \\input file must contain a fragment, not a full document"))


def check_floats(lines, path, diags):
    stack = []
    for ln in lines:
        for m in re.finditer(r"\\begin\{((?:figure|table)\*?|algorithm|listing)\}", ln.masked):
            stack.append({"env": m.group(1), "line": ln.no, "caption": None, "label": None})
        if stack:
            if r"\caption" in ln.masked and stack[-1]["caption"] is None:
                stack[-1]["caption"] = ln.no
            if r"\label" in ln.masked and stack[-1]["label"] is None:
                stack[-1]["label"] = ln.no
        for m in re.finditer(r"\\end\{((?:figure|table)\*?|algorithm|listing)\}", ln.masked):
            if stack:
                item = stack.pop()
                if item["label"] and item["caption"] and item["label"] < item["caption"]:
                    diags.append(_d("S019", "warning", path, item["label"],
                                    "\\label comes before \\caption inside a float",
                                    "\\ref will point at the section number instead of the float"))


def check_nonascii(lines, path, engine, diags):
    if engine != "pdflatex":
        return
    for ln in lines:
        for ch in ln.masked:
            if ord(ch) > 127:
                hint = (f"replace with {UNICODE_MAP[ch]}" if ch in UNICODE_MAP
                        else "modern LaTeX reads UTF-8, but the glyph may be missing in the font")
                diags.append(_d("S018", "info", path, ln.no,
                                f"non-ASCII character U+{ord(ch):04X} ({ch!r}) with pdflatex", hint))
                break


def check_cjk(lines, path, engine, diags, packages=()):
    text = "\n".join(ln.masked for ln in lines)
    hits = len(re.findall(r"[\u4e00-\u9fff]", text))
    if hits < 8:
        return
    names = set(packages or ())
    if "ctex" in names or "xeCJK" in names or "CJK" in names:
        return
    if engine == "pdflatex":
        hint = ("pdfLaTeX cannot typeset CJK: compile with XeLaTeX and load ctex "
                r"(\usepackage[UTF8]{ctex}) or xeCJK")
    else:
        hint = ("CJK text needs a covering font: load ctex "
                r"(\usepackage[UTF8]{ctex}) or xeCJK with \setCJKmainfont; "
                "otherwise the PDF silently gets blank glyphs")
    diags.append(_d("S020", "error", path, 1,
                    f"{hits} CJK characters and no CJK package loaded", hint, fixable=True))


def check_class_options(root, project, diags):
    r"""Options passed to \documentclass that the class does not declare."""
    cls_file = getattr(project, "class_file", None)
    main = getattr(project, "main_tex", None)
    if not cls_file or not main:
        return
    cls_path = os.path.join(root, cls_file)
    tex_path = os.path.join(root, main)
    if not (os.path.exists(cls_path) and os.path.exists(tex_path)):
        return
    cls_text = open(cls_path, "rb").read().decode("utf-8", "replace")
    declared = set(re.findall(r"\\DeclareOption\*?\{([^}]+)\}", cls_text))
    inherited = set(re.findall(r"\\DeclareOption\*?\{\*?\}", cls_text))  # \DeclareOption*{}
    if not declared and not inherited:
        return
    lines = textext.mask_source("\n".join(textext.read_lines(tex_path)))
    for ln in lines:
        m = re.search(r"\\documentclass\[([^]]*)\]", ln.masked)
        if not m:
            continue
        for opt in [o.strip() for o in m.group(1).split(",") if o.strip()]:
            base = opt.split("=")[0].strip()
            if base and base not in declared and not inherited:
                diags.append(_d("S023", "warning", main, ln.no,
                                f"\\documentclass option '{base}' is not declared by {cls_file}",
                                f"{cls_file} declares: {', '.join(sorted(declared)[:8])}"))


def check_package_order(packages, path, diags):
    names = [p["name"] for p in packages]
    if "hyperref" in names:
        idx = names.index("hyperref")
        later = [n for n in names[idx + 1:] if n not in ("xurl", "bookmark")]
        if later:
            diags.append(_d("S011", "warning", path, packages[idx]["line"],
                            f"hyperref is loaded before {', '.join(sorted(set(later)))}",
                            "load hyperref last; loading it early silently breaks cross-references",
                            fixable=True))
    if "xcolor" in names and ("tikz" in names or "pgfplots" in names):
        t = "tikz" if "tikz" in names else "pgfplots"
        if names.index("xcolor") > names.index(t):
            diags.append(_d("S011", "warning", path, packages[names.index("xcolor")]["line"],
                            "xcolor is loaded after tikz/pgfplots", "load xcolor first"))


def run(root, project):
    """Run every static rule. Returns a list of diagnostics."""
    diags = []
    engine = project.engine
    bib_keys = _bib_keys(root, project.bib_files)
    has_bib = bool(project.bib_files)
    for b in project.bib_files:
        p = os.path.join(root, b)
        if not os.path.exists(p) and not os.path.exists(p + ".bib"):
            diags.append(_d("S014", "warning", project.main_tex, 0,
                            f"bibliography file '{b}' does not exist", "fix \\bibliography{...}"))

    for rel in project.tex_files:
        path = os.path.join(root, rel)
        lines = textext.mask_source("\n".join(textext.read_lines(path)))
        labels, dups = _labels(lines)
        is_root = (rel == project.main_tex)
        check_braces(lines, rel, diags)
        check_environments(lines, rel, diags)
        check_labels_refs(lines, rel, labels, dups, diags)
        check_cites(lines, rel, bib_keys, diags, has_bib)
        check_math(lines, rel, diags)
        check_tabular(lines, rel, diags)
        check_specials(lines, rel, diags)
        check_deprecated(lines, rel, diags)
        check_structure(lines, rel, diags, is_root=is_root)
        check_floats(lines, rel, diags)
        check_nonascii(lines, rel, engine, diags)
        check_cjk(lines, rel, engine, diags,
                  packages=[p['name'] for p in project.packages])

    check_graphics(root, project.graphics, diags)
    check_class_options(root, project, diags)
    check_package_order(project.packages, project.main_tex, diags)

    # de-duplicate identical (code,file,line,message)
    seen = set()
    unique = []
    for d in diags:
        k = (d["code"], d["file"], d["line"], d["message"])
        if k in seen:
            continue
        seen.add(k)
        unique.append(d)
    order = {"error": 0, "warning": 1, "info": 2}
    unique.sort(key=lambda d: (order.get(d["severity"], 3), d["file"], d["line"] or 0))
    return unique
