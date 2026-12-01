# Reproducibility

A PDF that nobody else can rebuild is not a result. The skill records everything needed to
rebuild the same artefact and states what it could not pin.

## What `build_record.json` contains

```jsonc
{
  "engine": "pdflatex",
  "engine_path": "/usr/bin/pdflatex",
  "engine_version": "pdfTeX 3.141592653-2.6-1.40.28 (TeX Live 2025)",
  "engine_available": true,
  "engines_found": ["lualatex", "pdflatex", "xelatex"],
  "bib_tools": {"bibtex": "...", "biber": "...", "latexmk": "...", "tlmgr": "..."},
  "passes": [
    {"n": 1, "rc": 0, "duration_s": 1.8, "errors": 0, "warnings": 4,
     "aux_hash": "…", "rerun": true}
  ],
  "converged": true,
  "pdf": "…/build/main.pdf",
  "log": "…/build/main.log"
}
```

`aux_hash` is the SHA-256 over `.aux`, `.bbl`, `.toc`, `.lof`, `.lot`, `.out`, `.idx`, `.bcf`
after each pass. **Convergence** means the hash stopped changing and the log no longer asks
for a rerun. Two runs that converge on the same hash will have identical numbering,
references and bibliography ordering.

## The rebuild recipe

```bash
# same engine, same number of passes, same working directory layout
mkdir -p /tmp/rebuild && cd /tmp/rebuild
cp -r <project tree>/* .
pdflatex -interaction=nonstopmode -file-line-error -no-shell-escape main.tex
bibtex main            # only when the project has a .bib and no biblatex/biber
pdflatex -interaction=nonstopmode -file-line-error -no-shell-escape main.tex
pdflatex -interaction=nonstopmode -file-line-error -no-shell-escape main.tex
```

`latexmk -pdf -interaction=nonstopmode main.tex` produces the same result in one step when
it is installed; the driver uses it only as a fallback, because explicit passes are easier
to attribute.

## Pinning the environment

| Component | How to pin | Notes |
|---|---|---|
| TeX distribution | recorded verbatim in `engine_version` | TeX Live year or MiKTeX version |
| Packages | list from the log (`Package: amsmath 2025/07/09 v2.17z`) | `grep '^Package:' main.log` |
| Class/template | ship `.cls`/`.sty` with the project | a system copy may differ |
| Fonts | `fontspec`/`mathpazo` names, `pdffonts main.pdf` for embedded fonts | XeLaTeX embeds by name |
| Bibliography | `.bib` + `biblatex`/`bibtex` version from `main.blg` | biber and bibtex sort differently |
| Dates | `SOURCE_DATE_EPOCH=1700000000`, `FORCE_SOURCE_DATE=1` | makes `\today` and PDF metadata stable |
| Caches | `TEXMFVAR`, `TEXMFCACHE`, `TEXMFHOME` point inside the build tree | writable even on a read-only image |

## Engine matrix

| Source feature | Engine | Why |
|---|---|---|
| plain `article` + `amsmath` | pdflatex | fastest, default |
| `fontspec`, `unicode-math`, `\setmainfont` | xelatex (or lualatex) | pdfTeX cannot load system fonts |
| `ctex`, `xeCJK`, Chinese text | xelatex | CJK line breaking and fonts |
| `\directlua`, `luacode` | lualatex | needs the Lua interpreter |
| `minted` | any + `-shell-escape` | the driver only enables shell escape when the source asks for it |

The driver never silently switches engine: a wrong engine produces a different PDF, so the
run records `no_engine` plus a suggested alternative and lets the agent decide.

## Time and determinism

- 4 passes maximum, per-pass timeout 180 s, total build budget 420 s by default
  (`--budget` raises the whole-run budget). A manuscript that needs more than 4 passes is
  usually oscillating; the record shows it instead of hiding it.
- `project.json`, `diagnostics.json` and the gate outcomes are deterministic for a given
  tree and engine: same input, same output.
- The PDF itself may embed a timestamp unless `SOURCE_DATE_EPOCH` is honoured by the
  distribution; the record says which engine was used so a mismatch can be attributed.
