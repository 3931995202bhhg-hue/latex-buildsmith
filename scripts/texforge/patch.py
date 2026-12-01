"""Minimal, reversible source repairs.

Policy: a patch is only applied automatically when it is *mechanical* and can
be verified by recompiling.  Content-level problems (a missing citation, an
undefined reference, a figure that does not exist) are reported as proposals
for a human/agent decision and are never invented here.

Every applied batch is followed by a rebuild; a batch that makes the build
worse is reverted and recorded as rejected.
"""
from __future__ import annotations

import difflib
import os
import re
import shutil

from . import textext

UNICODE_PATCH = {
    "\u2014": "---", "\u2013": "--", "\u2019": "'", "\u2018": "`",
    "\u201c": "``", "\u201d": "''", "\u2026": r"\ldots{}",
    "\u00b5": r"\textmu{}", "\u03bc": r"\textmu{}", "\u00b0": r"\textdegree{}",
    "\u00d7": r"\texttimes{}", "\u00b1": r"\textpm{}", "\u2192": r"\textrightarrow{}",
    "\u2264": r"$\le$", "\u2265": r"$\ge$", "\u00a0": "~", "\u00a7": r"\S{}",
}

DEPRECATED_PATCH = {
    r"\bf": r"\bfseries", r"\it": r"\itshape", r"\tt": r"\ttfamily",
    r"\sl": r"\slshape", r"\sc": r"\scshape", r"\rm": r"\rmfamily",
}

# undefined control sequence -> package that defines it
COMMAND_TO_PACKAGE = {
    "toprule": "booktabs", "midrule": "booktabs", "bottomrule": "booktabs",
    "cmidrule": "booktabs", "multirow": "multirow", "makecell": "makecell",
    "checkmark": "amssymb", "mathbb": "amssymb", "mathfrak": "amssymb",
    "bm": "bm", "SI": "siunitx", "si": "siunitx", "num": "siunitx",
    "includegraphics": "graphicx", "textcolor": "xcolor", "colorbox": "xcolor",
    "href": "hyperref", "url": "url", "autoref": "hyperref", "nameref": "hyperref",
    "cref": "cleveref", "Cref": "cleveref", "tikz": "tikz", "draw": "tikz",
    "citep": "natbib", "citet": "natbib", "bibliographystyle": "natbib",
    "rowcolor": "colortbl", "cellcolor": "colortbl", "lipsum": "lipsum",
    "ce": "mhchem", "qty": "siunitx", "ang": "siunitx", "sisetup": "siunitx",
    "captionsetup": "caption", "subcaptionbox": "subcaption",
    "setlist": "enumitem", "geometry": "geometry", "newgeometry": "geometry",
    "pagestyle": "fancyhdr", "fancyhead": "fancyhdr", "fancyfoot": "fancyhdr",
    "hypersetup": "hyperref", "floatname": "float", "listof": None,
}


def _read(path):
    return textext.read_lines(path)


def _write(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))


def _in_tabular(lines, line_no):
    """True when the 1-based line sits inside a tabular/align environment."""
    depth = 0
    for ln in lines[:line_no]:
        for m in re.finditer(r"\\(begin|end)\{(tabular\*?|tabularx|longtable|array|align\*?|aligned)\}", ln):
            depth += 1 if m.group(1) == "begin" else -1
    return depth > 0


class Patch:
    def __init__(self, rule, tier, file, line, before, after, rationale, kind="replace"):
        self.rule = rule
        self.tier = tier          # "A" auto-apply+verify, "B" propose only
        self.file = file
        self.line = line          # 1-based, 0 = whole file / append
        self.before = before
        self.after = after
        self.rationale = rationale
        self.kind = kind

    def as_dict(self):
        return {"rule": self.rule, "tier": self.tier, "file": self.file, "line": self.line,
                "before": self.before, "after": self.after, "rationale": self.rationale,
                "kind": self.kind}


def from_static(root, project, diags):
    """Turn static diagnostics into candidate patches."""
    patches = []
    main = project["main_tex"] if isinstance(project, dict) else project.main_tex
    main_path = os.path.join(root, main)
    lines = _read(main_path)

    # unicode -> LaTeX equivalents
    for ln_no, raw in enumerate(lines, start=1):
        new = raw
        for ch, rep in UNICODE_PATCH.items():
            if ch in new:
                new = new.replace(ch, rep)
        if new != raw:
            patches.append(Patch("F001", "A", main, ln_no, raw, new,
                                 "replace characters that pdflatex cannot typeset with LaTeX equivalents"))

    # deprecated two-letter font commands
    for ln_no, raw in enumerate(lines, start=1):
        new = raw
        for cmd, rep in DEPRECATED_PATCH.items():
            new = re.sub(re.escape(cmd) + r"(?![A-Za-z])", lambda m, r=rep: r, new)
        if new != raw:
            patches.append(Patch("F002", "A", main, ln_no, raw, new,
                                 "replace deprecated font commands with the LaTeX2e equivalents"))

    # missing \end{document}
    if not any(r"\end{document}" in ln for ln in lines):
        patches.append(Patch("F003", "A", main, len(lines),
                             lines[-1] if lines else "", (lines[-1] if lines else "") + "\n\\end{document}",
                             "the file ends inside the document; TeX aborts with Emergency stop",
                             kind="append"))

    # package order: hyperref last
    for d in diags:
        if d["code"] == "S011" and "hyperref" in d["message"]:
            idx = [i for i, ln in enumerate(lines) if re.search(r"\\usepackage(\[[^\]]*\])?\{[^}]*hyperref", ln)]
            if idx:
                i = idx[0]
                block = lines[i]
                rest = lines[:i] + lines[i + 1:]
                # insert before \begin{document}
                j = next((k for k, ln in enumerate(rest) if r"\begin{document}" in ln), len(rest))
                rest.insert(j, block)
                patches.append(Patch("F004", "A", main, i + 1, block, "\n".join(rest),
                                     "hyperref must be loaded last; loading it early breaks references",
                                     kind="rebuild"))
                break

    # \graphicspath when figures live in a subdirectory
    missing = [g for g in (project["graphics"] if isinstance(project, dict) else project.graphics)
               if not g["found"]]
    if missing:
        dirs = set()
        for dirpath, _, filenames in os.walk(root):
            for fn in filenames:
                if fn.lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".eps")):
                    dirs.add(os.path.relpath(dirpath, root).replace(os.sep, "/"))
        dirs.discard(".")
        if dirs:
            spec = "".join("{" + d.strip("/") + "/}" for d in sorted(dirs))
            j = next((k for k, ln in enumerate(lines) if r"\begin{document}" in ln), len(lines))
            patches.append(Patch("F005", "A", main, j + 1, "", "\\graphicspath{" + spec + "}",
                                 "figures are in subdirectories but no \\graphicspath is declared",
                                 kind="insert"))

    # mechanical fixes for a *unique* near miss: rewrite the key, then let the rebuild
    # decide (a wrong guess is reverted by the verification loop like any other patch)
    for d in diags:
        if d["code"] == "S003" and "did you mean" in (d.get("hint") or ""):
            m = re.search(r"did you mean '([^']+)'", d["hint"])
            if m and 1 <= d["line"] <= len(lines):
                key = re.search(r"label '([^']+)'", d["message"])
                if key:
                    raw = lines[d["line"] - 1]
                    fixed = re.sub(r"(\\(?:ref|eqref|autoref|cref|Cref|nameref|pageref|vref)\{)"
                                   + re.escape(key.group(1)) + r"(\})",
                                   lambda mm: mm.group(1) + m.group(1) + mm.group(2), raw)
                    if fixed != raw:
                        patches.append(Patch("F106", "A", d["file"], d["line"], raw, fixed,
                                             f"reference key '{key.group(1)}' has exactly one close "
                                             f"label '{m.group(1)}'; rewrite and verify by rebuild"))
        if d["code"] == "S008" and "exists:" in (d.get("hint") or ""):
            m = re.search(r"exists: (.+?) —", d["hint"])
            g = re.search(r"figure file for '([^']+)'", d["message"])
            if m and g and 1 <= d["line"] <= len(lines):
                raw = lines[d["line"] - 1]
                target = g.group(1)
                fixed = raw.replace("{" + target + "}", "{" + m.group(1) + "}")
                if fixed != raw:
                    patches.append(Patch("P108", "B", d["file"], d["line"], raw, fixed,
                                         f"figure '{target}' is missing but '{m.group(1)}' exists "
                                         f"in the project; rewrite the path relative to this file "
                                         f"and rebuild"))

    # proposals only -------------------------------------------------------
    for d in diags:
        if d["code"] in ("S003", "S005", "S014"):
            patches.append(Patch("P001", "B", d["file"], d["line"], "", d["hint"],
                                 d["message"] + " -- needs a human/agent decision, not a mechanical fix"))
        if d["code"] == "S007":
            patches.append(Patch("P002", "B", d["file"], d["line"], "", d["hint"],
                                 "table cell count mismatch; restructure the table rather than shrink the font"))
        if d["code"] == "S020":
            patches.append(Patch("P106", "B", d["file"], d["line"], "", d["hint"],
                                 "CJK text without ctex/xeCJK: the PDF compiles but characters "
                                 "are missing; add the package (and a CJK font) rather than "
                                 "accepting a blank-glyph PDF"))
        if d["code"] == "S008":
            patches.append(Patch("P003", "B", d["file"], d["line"], "", d["hint"],
                                 "a figure file is missing; do not invent a placeholder image"))
    return patches


def from_errors(root, project, build_record):
    """Turn runtime errors into candidate patches."""
    patches = []
    diag = (build_record or {}).get("diagnostics") or {}
    main = project["main_tex"] if isinstance(project, dict) else project.main_tex
    main_path = os.path.join(root, main)
    if not os.path.exists(main_path):
        return patches
    lines = _read(main_path)

    for e in diag.get("root_causes", []):
        code = e.get("code")
        if code == "E001":
            m = re.search(r"Undefined control sequence", e.get("message", ""))
            # the offending control sequence is usually in the context line
            ctx = e.get("context", "") or ""
            cmd = None
            mm = re.search(r"\\([A-Za-z@]+)", ctx)
            if mm:
                cmd = mm.group(1)
            pkg = COMMAND_TO_PACKAGE.get(cmd) if cmd else None
            if pkg:
                j = next((k for k, ln in enumerate(lines) if r"\begin{document}" in ln), len(lines))
                patches.append(Patch("F101", "A", main, j + 1, "",
                                     "\\usepackage{" + pkg + "}",
                                     f"\\{cmd} is undefined; it is provided by the {pkg} package",
                                     kind="insert"))
            else:
                patches.append(Patch("P101", "B", e.get("file", main), e.get("line") or 0, "",
                                     "define or correct the command",
                                     f"undefined control sequence {('\\\\' + cmd) if cmd else ''}: "
                                     "typo, missing package, or command used outside its scope"))
        elif code in ("E005", "E019"):
            m = re.search(r"(?:File `|file `)([^']+)'", e.get("message", ""))
            name = m.group(1) if m else "?"
            patches.append(Patch("P102", "B", main, 0, "", f"install or vendor {name}",
                                 f"{name} is not in the TeX installation and not in the project; "
                                 "install it (tlmgr/mpm) or place it next to the main .tex"))
        elif code == "E002":
            patches.append(Patch("P103", "B", e.get("file", main), e.get("line") or 0, "",
                                 "wrap the math token in $...$ or escape it",
                                 "math-only material appears in text mode; a blind auto-wrap can "
                                 "change the meaning, so this is left to the agent/human"))
        elif code == "E011":
            line_no = e.get("line") or 0
            if 1 <= line_no <= len(lines):
                raw = lines[line_no - 1]
                if _in_tabular(lines, line_no):
                    patches.append(Patch("P105", "B", main, line_no, raw, "",
                                         "& inside a tabular row means 'next cell'; fix the column "
                                         "count or the row structure, do not escape it"))
                elif "&" in raw:
                    fixed = re.sub(r"(?<!\\)&", r"\\&", raw)
                    patches.append(Patch("F102", "A", main, line_no, raw, fixed,
                                         "a bare & is a tabular separator; in running text it must be "
                                         "written \\&"))
        elif code in ("E003", "E004"):
            patches.append(Patch("P104", "B", e.get("file", main), e.get("line") or 0, "",
                                 "repair the brace balance in the preceding paragraph",
                                 "brace imbalance: automatic insertion is unsafe, inspect the context"))
    return patches


def apply_batch(root, patches, backup_dir=None):
    """Apply a batch of patches; returns (applied, snapshot)."""
    applied = []
    snapshot = {}
    for p in patches:
        path = os.path.join(root, p.file)
        if not os.path.exists(path):
            continue
        if p.file not in snapshot:
            snapshot[p.file] = open(path, "rb").read()
        try:
            if p.kind == "rebuild":
                _write(path, p.after.splitlines())
            elif p.kind == "append":
                lines = _read(path)
                lines.append("\\end{document}")
                _write(path, lines)
            elif p.kind == "insert":
                lines = _read(path)
                idx = max(0, min(len(lines), p.line - 1))
                lines.insert(idx, p.after)
                _write(path, lines)
            else:
                lines = _read(path)
                if 1 <= p.line <= len(lines) and lines[p.line - 1] == p.before:
                    lines[p.line - 1] = p.after
                    _write(path, lines)
                else:
                    continue
            applied.append(p)
        except Exception as exc:
            applied.append({"error": f"{type(exc).__name__}: {exc}", "patch": p.as_dict()})
    return applied, snapshot


def revert(snapshot):
    for rel, data in snapshot.items():
        pass
    return


def revert_from(root, snapshot):
    for rel, data in snapshot.items():
        path = os.path.join(root, rel)
        with open(path, "wb") as f:
            f.write(data)


def diff_text(rel, before_bytes, after_bytes):
    a = before_bytes.decode("utf-8", "replace").splitlines(keepends=True)
    b = after_bytes.decode("utf-8", "replace").splitlines(keepends=True)
    return "".join(difflib.unified_diff(a, b, fromfile=f"a/{rel}", tofile=f"b/{rel}", n=2))

