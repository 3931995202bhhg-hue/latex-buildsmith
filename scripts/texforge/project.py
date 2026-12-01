"""Project discovery and engine inference for LaTeX source trees."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, asdict

from . import textext

GRAPHICS_EXTS = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".ps", ".svg")

ENGINE_TRIGGERS = (
    # (regex, engine, reason)
    (r"\\usepackage(\[[^\]]*\])?\{fontspec\}", "xelatex", "fontspec requires XeTeX or LuaTeX"),
    (r"\\usepackage(\[[^\]]*\])?\{unicode-math\}", "xelatex", "unicode-math requires XeTeX or LuaTeX"),
    (r"\\setmainfont|\\setsansfont|\\setmonofont", "xelatex", "font commands require XeTeX or LuaTeX"),
    (r"\\usepackage(\[[^\]]*\])?\{ctex\}", "xelatex", "ctex: XeLaTeX is the portable choice for CJK"),
    (r"\\usepackage(\[[^\]]*\])?\{xeCJK\}", "xelatex", "xeCJK requires XeTeX"),
    (r"\\usepackage(\[[^\]]*\])?\{polyglossia\}", "xelatex", "polyglossia requires XeTeX or LuaTeX"),
    (r"\\usepackage(\[[^\]]*\])?\{luacode\}|\\directlua", "lualatex", "Lua code requires LuaTeX"),
    (r"\\usepackage(\[[^\]]*\])?\{minted\}", "pdflatex", "minted needs -shell-escape with any engine"),
)

PACKAGE_HINTS = {
    "hyperref": "hyperref should normally be loaded last",
    "xcolor": "xcolor must be loaded before tikz/pgfplots",
    "babel": "load babel after font packages",
}


@dataclass
class Project:
    root: str
    main_tex: str
    engine: str
    engine_reason: str
    document_class: str | None
    class_file: str | None
    metadata: dict = field(default_factory=dict)
    packages: list = field(default_factory=list)
    tex_files: list = field(default_factory=list)
    bib_files: list = field(default_factory=list)
    bib_backend: str | None = None
    bib_styles: list = field(default_factory=list)
    graphics_paths: list = field(default_factory=list)
    graphics: list = field(default_factory=list)      # {"target","found","file","line"}
    template_files: list = field(default_factory=list)
    font_files: list = field(default_factory=list)
    shell_escape: bool = False
    cjk: bool = False
    warnings: list = field(default_factory=list)
    engines_available: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


def _rel(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def list_tex(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules"}]
        for fn in filenames:
            if fn.endswith(".tex"):
                out.append(os.path.join(dirpath, fn))
    return sorted(out)


def _included_targets(lines):
    targets = set()
    for ln in lines:
        for m in re.finditer(r"\\(?:input|include|subfile)\{([^}]+)\}", ln.masked):
            t = m.group(1).strip()
            targets.add(os.path.splitext(t)[0])
    return targets


def find_main(root, tex_files):
    """The root file is the one that is never \\input by another file."""
    if not tex_files:
        return None
    included = set()
    infos = {}
    for path in tex_files:
        lines = textext.mask_source("\n".join(textext.read_lines(path)))
        infos[path] = lines
        included |= _included_targets(lines)
    candidates = []
    for path in tex_files:
        lines = infos[path]
        cls, cls_line, _ = textext.find_documentclass(lines)
        if not cls:
            continue
        stem = os.path.splitext(os.path.basename(path))[0]
        rel_stem = _rel(root, os.path.splitext(path)[0])
        is_included = stem in included or rel_stem in included
        candidates.append((is_included, cls_line, path))
    if not candidates:
        return None
    candidates.sort(key=lambda t: (t[0], t[1]))
    return candidates[0][2]


def find_class_file(root, cls):
    if not cls:
        return None
    for dirpath, dirnames, filenames in os.walk(root):
        for fn in filenames:
            if fn == cls + ".cls":
                return _rel(root, os.path.join(dirpath, fn))
    return None


def parse_packages(lines):
    out = []
    for ln in lines:
        for m in re.finditer(r"\\usepackage(\[([^\]]*)\])?\{([^}]+)\}", ln.masked):
            opts = (m.group(2) or "").strip()
            for name in m.group(3).split(","):
                name = name.strip()
                if name:
                    out.append({"name": name, "options": opts, "file": None, "line": ln.no})
    return out


def parse_graphics_paths(lines):
    paths = []
    for ln in lines:
        for m in re.finditer(r"\\graphicspath\{((?:\{[^}]*\})+)\}", ln.masked):
            paths.extend(re.findall(r"\{([^}]*)\}", m.group(1)))
    return paths


def parse_graphics_refs(root, lines, main_dir, gpaths):
    out = []
    for ln in lines:
        for m in re.finditer(r"\\includegraphics(\[[^\]]*\])?\{([^}]+)\}", ln.masked):
            target = m.group(2).strip()
            base, ext = os.path.splitext(target)
            cands = []
            if ext:
                cands.append(target)
            else:
                cands.extend(target + e for e in GRAPHICS_EXTS)
            found = None
            search_dirs = [""] + [g.rstrip("/") + "/" for g in gpaths]
            for d in search_dirs:
                for c in cands:
                    p = os.path.normpath(os.path.join(main_dir, d + c))
                    if os.path.exists(p):
                        found = _rel(root, p)
                        break
                    p2 = os.path.normpath(os.path.join(root, d + c))
                    if os.path.exists(p2):
                        found = _rel(root, p2)
                        break
                if found:
                    break
            out.append({"target": target, "found": found, "file": None, "line": ln.no})
    return out


def bib_info(lines):
    bibs, styles, backend = [], [], None
    for ln in lines:
        for m in re.finditer(r"\\bibliography\{([^}]+)\}", ln.masked):
            bibs.extend(x.strip() for x in m.group(1).split(",") if x.strip())
        for m in re.finditer(r"\\bibliographystyle\{([^}]+)\}", ln.masked):
            styles.append(m.group(1).strip())
        for m in re.finditer(r"\\addbibresource(\[[^\]]*\])?\{([^}]+)\}", ln.masked):
            bibs.append(m.group(2).strip())
        if re.search(r"\\usepackage(\[[^\]]*\])?\{biblatex\}", ln.masked):
            opts = re.search(r"\\usepackage\[([^\]]*)\]\{biblatex\}", ln.masked)
            backend = "biber"
            if opts and "backend=bibtex" in opts.group(1).replace(" ", ""):
                backend = "bibtex"
    if bibs and backend is None:
        backend = "bibtex"
    return bibs, styles, backend


CJK_CHAR = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")


def has_cjk(text, threshold=0.002):
    """True when the manuscript really is CJK (a stray character does not count)."""
    if not text:
        return False
    hits = len(CJK_CHAR.findall(text))
    return hits >= 8 and hits / max(1, len(text)) >= threshold


def detect_engine(lines):
    joined = "\n".join(ln.masked for ln in lines)
    shell_escape = bool(re.search(r"\\usepackage(\[[^\]]*\])?\{minted\}|\\(?:write18|immediate\\write18)", joined))
    for pat, engine, reason in ENGINE_TRIGGERS:
        if re.search(pat, joined):
            if "minted" in pat:
                continue
            return engine, reason, shell_escape
    return "pdflatex", "default engine: no XeTeX/LuaTeX-only package found", shell_escape


METADATA_FIELDS = {
    "title": (r"\\title\b", "\\title{...}"),
    "author": (r"\\author\b", "\\author{...}"),
    "abstract": (r"\\begin\{abstract\}", "abstract environment"),
    "keywords": (r"\\(?:keywords|keyword|keyw)\b", "\\keywords{...}"),
    "affiliation": (r"\\(?:affil|affiliation|affiliations|institute|address)\b", "\\affil{...}"),
    "email": (r"\\(?:email|correspondence|corresp)\b", "\\email{...}"),
    "date": (r"\\date\b", "\\date{...}"),
    "bibliography": (r"\\(?:bibliography|bibliographystyle|printbibliography|addbibresource)\b",
                     "bibliography declaration"),
}


FIELD_COMMANDS = {
    "affiliation": {"affil", "affiliation", "affiliations", "institute", "address"},
    "keywords": {"keywords", "keyword", "keyw"},
    "email": {"email", "correspondence", "corresp"},
}


def class_required_fields(root, class_file):
    """Fields a template class expects, inferred from its own definitions.

    Returns a list of {"field": name, "command": the macro the class defines}, so the
    scaffold can emit the *right* command (`\\affil` vs `\\affiliation`).
    """
    if not class_file:
        return []
    path = os.path.join(root, class_file)
    if not os.path.exists(path):
        return []
    text = open(path, "rb").read().decode("utf-8", "replace")
    hits = re.findall(
        r"\\(?:newcommand|renewcommand|providecommand|def)\s*\{?\s*\\([A-Za-z@]+)", text)
    required = []
    for field, names in FIELD_COMMANDS.items():
        for cmd in hits:
            if cmd in names:
                required.append({"field": field, "command": cmd})
                break
    if re.search(r"\\begin\{abstract\}|\{abstract\}|\\renewenvironment\{abstract\}|\\abstract\b", text):
        required.append({"field": "abstract", "command": "abstract"})
    return required


def metadata_scan(lines, required):
    found = {}
    for key, (pattern, _label) in METADATA_FIELDS.items():
        found[key] = any(re.search(pattern, ln.masked) for ln in lines)
    found["maketitle"] = any(r"\maketitle" in ln.masked for ln in lines)
    fields = [r["field"] if isinstance(r, dict) else r for r in (required or [])]
    missing_required = [f for f in fields if not found.get(f)]
    missing_common = [k for k in ("title", "author") if not found.get(k)]
    return {"present": found, "class_required": fields,
            "class_commands": {r["field"]: r["command"] for r in (required or [])
                               if isinstance(r, dict)},
            "missing_required": missing_required, "missing_title_author": missing_common}


def probe(root, engines_available=None, main=None):
    tex_files = list_tex(root)
    if not tex_files:
        raise SystemExit(f"no .tex files under {root}")
    if main:
        candidate = os.path.join(root, main)
        if not os.path.exists(candidate):
            raise SystemExit(f"--root {main} does not exist under {root}")
        main = candidate
    else:
        main = find_main(root, tex_files)
    if main is None:
        raise SystemExit("no file with \\documentclass found; cannot identify the root document")
    main_dir = os.path.dirname(main)
    text = "\n".join(textext.read_lines(main))
    lines = textext.mask_source(text)
    cls, cls_line, cls_opts = textext.find_documentclass(lines)
    packages = parse_packages(lines)
    gpaths = parse_graphics_paths(lines)
    graphics = parse_graphics_refs(root, lines, main_dir, gpaths)
    bibs, styles, backend = bib_info(lines)
    engine, reason, shell_escape = detect_engine(lines)
    joined_all = "\n".join("\n".join(textext.read_lines(os.path.join(root, t))) for t in tex_files)
    cjk = has_cjk(joined_all)
    if cjk and engine == "pdflatex":
        engine = "xelatex"
        reason = ("CJK text detected and pdfLaTeX cannot typeset it without ctex/xeCJK; "
                  "using XeLaTeX")

    all_lines = []
    for path in tex_files:
        all_lines.extend(textext.mask_source("\n".join(textext.read_lines(path))))
    if "hyperref" not in [p["name"] for p in packages]:
        pass

    warnings = []
    names = [p["name"] for p in packages]
    if "hyperref" in names and names.index("hyperref") < len(names) - 1:
        warnings.append({
            "code": "S011",
            "message": "hyperref is not the last package loaded; it commonly breaks other packages",
            "fix": "move \\usepackage{hyperref} after all other \\usepackage lines",
        })
    if "xcolor" in names and ("tikz" in names or "pgfplots" in names):
        if names.index("xcolor") > names.index("tikz" if "tikz" in names else "pgfplots"):
            warnings.append({"code": "S011", "message": "xcolor loaded after tikz/pgfplots"})

    template_files = []
    font_files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__"}]
        for fn in filenames:
            low = fn.lower()
            if low.endswith((".cls", ".sty", ".bst", ".bbx", ".cbx")):
                template_files.append(_rel(root, os.path.join(dirpath, fn)))
            elif low.endswith((".ttf", ".otf", ".pfb", ".afm")):
                font_files.append(_rel(root, os.path.join(dirpath, fn)))

    required = class_required_fields(root, find_class_file(root, cls))
    meta = metadata_scan(lines, required)

    return Project(
        root=root,
        main_tex=_rel(root, main),
        engine=engine,
        engine_reason=reason,
        metadata=meta,
        document_class=cls,
        class_file=find_class_file(root, cls),
        packages=packages,
        tex_files=[_rel(root, p) for p in tex_files],
        bib_files=bibs,
        bib_backend=backend,
        bib_styles=styles,
        graphics_paths=gpaths,
        graphics=graphics,
        template_files=sorted(template_files),
        font_files=sorted(font_files),
        shell_escape=shell_escape,
        cjk=cjk,
        warnings=warnings,
        engines_available=engines_available or {},
    )
