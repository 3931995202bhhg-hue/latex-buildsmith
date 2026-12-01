"""Small, dependency-free LaTeX text utilities.

Everything here is deliberately conservative: comments, verbatim-like
environments and escaped characters are masked before a rule looks at the
text, so a brace inside ``\\verb|{|`` or after ``%`` never produces a
false positive.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

VERBATIM_ENVS = ("verbatim", "verbatim*", "Verbatim", "lstlisting", "minted", "alltt", "comment")

# arguments of these commands are file names, not text
FILE_ARG_COMMANDS = ("input", "include", "includegraphics", "bibliography", "bibliographystyle",
                     "addbibresource", "usepackage", "documentclass", "graphicspath", "inputminted")


def read_lines(path):
    """Read a text file as a list of lines, tolerant of encodings."""
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc).splitlines()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace").splitlines()


@dataclass
class Line:
    no: int          # 1-based
    raw: str         # original text
    masked: str      # comments masked out, verbatim replaced by spaces


def mask_source(text):
    """Return lines with comments removed and verbatim bodies blanked.

    Braces, $ and & inside comments or verbatim do not count as syntax.
    """
    lines = text.splitlines()
    out = []
    env_stack = []
    for i, raw in enumerate(lines, start=1):
        keep = []
        j = 0
        n = len(raw)
        while j < n:
            ch = raw[j]
            if ch == "\\" and j + 1 < n:
                keep.append(raw[j:j + 2])
                j += 2
                continue
            if ch == "%":
                break
            keep.append(ch)
            j += 1
        masked = "".join(keep)
        stripped = masked.strip()
        # verbatim environment tracking (open and close on their own line)
        m = re.match(r"\\(begin|end)\{([A-Za-z*]+)\}", stripped)
        if m:
            kind, env = m.group(1), m.group(2)
            if env in VERBATIM_ENVS:
                if kind == "begin":
                    env_stack.append(env)
                elif env_stack and env_stack[-1] == env:
                    env_stack.pop()
                masked = " " * len(masked)
        elif env_stack:
            masked = " " * len(masked)
        out.append(Line(i, raw, masked))
    return out


def strip_comment(line):
    """Remove a trailing comment from one line, honouring backslash escapes."""
    out = []
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            out.append(line[i:i + 2])
            i += 2
            continue
        if ch == "%":
            break
        out.append(ch)
        i += 1
    return "".join(out)


def find_documentclass(lines):
    for ln in lines:
        m = re.search(r"\\documentclass(\[[^\]]*\])?\{([^}]+)\}", ln.masked)
        if m:
            return m.group(2).strip(), ln.no, (m.group(1) or "")
    return None, None, None


def environments(lines):
    """Yield (name, begin_line, end_line) for balanced environment pairs."""
    stack = []
    for ln in lines:
        for m in re.finditer(r"\\(begin|end)\{([A-Za-z*]+)\}", ln.masked):
            kind, name = m.group(1), m.group(2)
            if kind == "begin":
                stack.append((name, ln.no))
            else:
                if stack and stack[-1][0] == name:
                    name0, start = stack.pop()
                    yield name0, start, ln.no
                elif stack:
                    # mismatched close: record as unbalanced
                    yield name, -(ln.no), ln.no
                    stack.pop()
    for name, start in stack:
        yield name, start, None


def brace_balance(lines):
    """Per-line running brace depth, ignoring escaped braces."""
    depth = 0
    depths = []
    for ln in lines:
        i = 0
        s = ln.masked
        while i < len(s):
            ch = s[i]
            if ch == "\\":
                i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            i += 1
        depths.append((ln.no, depth))
    return depth, depths


def math_outside(lines):
    """Count unescaped $ per line (inline math delimiters)."""
    counts = []
    for ln in lines:
        s = ln.masked
        i = 0
        c = 0
        while i < len(s):
            if s[i] == "\\":
                i += 2
                continue
            if s[i] == "$":
                # $$ counts as two, which keeps the parity check valid
                c += 1
            i += 1
        counts.append((ln.no, c))
    return counts


def numbers_with_units(text):
    """Extract numeric literals with an optional unit from prose/LaTeX.

    Returns dicts: value (float or None for ranges), raw, unit, kind.
    """
    t = text
    t = t.replace("\u2212", "-").replace("\u2013", "-").replace("\u00a0", " ")
    t = re.sub(r"\\(?:,|;|!| )", " ", t)          # thin spaces
    t = re.sub(r"\\,?mathrm\{([^}]*)\}", r"\1", t)
    t = re.sub(r"\\(?:text|textrm|mbox)\{([^}]*)\}", r"\1", t)
    out = []
    pat = re.compile(
        r"(?P<num>-?\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)"
        r"(?:\s*(?:\\times|脳|x)\s*10\^?\{?(-?\d+)\}?)?"
        r"\s*(?P<unit>%|鈥皘掳C|K|km|cm|mm|碌m|um|nm|m|kg|mg|碌g|ug|g|mol|mmol|碌mol|M|mM|碌M|uM|"
        r"s|ms|碌s|us|ns|min|h|Hz|kHz|MHz|GHz|eV|keV|MeV|GeV|V|mV|A|mA|nA|惟|ohm|"
        r"Pa|kPa|MPa|GPa|bar|mbar|atm|L|mL|碌L|uL|dL|J|kJ|MJ|W|kW|mW|"
        r"cells|cell|replicates|samples|patients|mice|days|weeks|months|years|"
        r"脜|angstrom|bp|kbp|kb|Da|kDa|rpm|g/mol|kg/mol|kcal|kcal/mol|kJ/mol|"
        r"ppm|ppb|wt%|vol%|mol%|at%|wt\.%|vol\.%)?"
    )
    for m in pat.finditer(t):
        raw = m.group(0).strip()
        num = m.group("num")
        exp = m.group(2)
        unit = (m.group("unit") or "").strip()
        try:
            val = float(num.replace(" ", "").replace(",", ""))
            if exp:
                val *= 10 ** int(exp)
        except ValueError:
            val = None
        out.append({"raw": raw, "num": num, "value": val, "unit": unit})
    return out

