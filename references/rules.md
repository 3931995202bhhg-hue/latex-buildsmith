# Rule catalogue

Every finding carries a stable code, so a reviewer can grep a log, a `changes.json` or a
`diagnostics.json` and know exactly what happened.

- `S0xx` — static rule, runs without TeX.
- `F1xx` — automatic repair, only applied together with a rebuild that verifies it.
- `P1xx` — proposal only; the skill never edits on its own.
- `Gx` — gate (see `SKILL.md`); `W0xx` — warning class from the engine log (see `errors.md`).

## Static rules (`checks.py`)

| Code | Severity | Detects | Why it matters | Fix policy |
|---|---|---|---|---|
| S001 | error | unbalanced `{`/`}` | produces "Runaway argument" far from the real line | proposal (P104) |
| S002 | error | `\begin`/`\end` mismatch or unclosed environment | TeX reports it hundreds of lines later | proposal |
| S003 | warning | `\ref` to a label that does not exist | PDF shows `??` | proposal (P001) |
| S004 | warning | duplicate `\label` | the last definition wins, refs silently point elsewhere | proposal |
| S005 | warning | `\cite` key absent from the `.bib` (or no `.bib` at all) | `[?]` in the PDF | proposal (P001) |
| S006 | error | odd number of `$` on a line | every following line is mis-parsed | proposal (P103) |
| S007 | error | table row has more cells than the column spec | "Extra alignment tab" | proposal (P002) — never shrink the font |
| S008 | warning | `\includegraphics` target not found | build fails or blank box | proposal (P003) — never a placeholder |
| S009 | error | unescaped `_` or `#` in text mode | "Missing $ inserted" | proposal (P103) |
| S011 | warning | `hyperref` not loaded last, `xcolor` after `tikz` | cross-references silently break | automatic (F004), verified |
| S012 | error | no `\begin{document}` / no `\end{document}` / two `\documentclass` | Emergency stop | automatic for the missing `\end{document}` (F003) |
| S014 | warning | declared `.bib` file does not exist | bibliography silently empty | proposal |
| S015 | error | `\left` without `\right` | "Missing \right" cascade | proposal |
| S016 | warning | deprecated `\bf`, `\it`, `\tt`, `\sl`, `\sc`, `\rm` | font switches leak into the rest of the group | automatic (F002), verified |
| S018 | info | non-ASCII character under pdfLaTeX | may typeset or fail depending on font/encoding | automatic (F001) with a known LaTeX equivalent |
| S020 | error | ≥8 CJK characters and no `ctex`/`xeCJK` loaded | compiles, but the PDF silently drops every CJK glyph | proposal (P106) |
| S019 | warning | `\label` before `\caption` inside a float | `\ref` returns the section number, not the figure | proposal |
| S023 | warning | an option in `\documentclass[...]` is not declared by the project's own `.cls` | the class silently ignores it and the layout is not what the author expects | proposal |
| S022 | error | more than one `\documentclass` | usually an `\input` file that should not be a root | proposal |

Rules are comment- and verbatim-aware: a brace inside `\verb|{|`, `\begin{verbatim}` or after
`%` is never counted. That is the main reason the static pass does not produce the flood of
false positives a regex grep would.

## Automatic repairs (`patch.py`)

Automatic means: mechanical, behaviour-preserving, and **verified by rebuilding**. If the
rebuild shows no improvement the batch is reverted and recorded under `changes.rejected`.

| Code | Repair | Verification |
|---|---|---|
| F001 | Unicode punctuation/symbols → LaTeX equivalents (`—`→`---`, `µ`→`\textmu{}`, `×`→`\texttimes{}`, …) | rebuild must not add errors |
| F002 | `\bf`→`\bfseries`, `\it`→`\itshape`, … | rebuild must not add errors |
| F003 | append a missing `\end{document}` | rebuild must reach 0 errors |
| F004 | move `\usepackage{hyperref}` to the end of the preamble | rebuild must not add errors |
| F005 | insert `\graphicspath{{figures/}{img/}}` when figures live in sub-directories | rebuild must not add errors |
| F101 | load the package that defines an undefined command (`\toprule`→booktabs, `\mathbb`→amssymb, `\SI`→siunitx, `\cref`→cleveref, …) | rebuild must reduce the error count |
| F102 | escape a bare `&` in running text (not inside a tabular) | rebuild must reduce the error count |
| F106 | rewrite a `\ref` key that has exactly one close label (`sec:result` → `sec:results`) | only offered when the document already compiles; rebuild must clear the undefined-reference warning |

## Proposals (`P1xx`)

| Code | Situation | What you do |
|---|---|---|
| P001 | undefined reference / citation / missing `.bib` | add the label, fix the key, or add the real `.bib` entry — from the material |
| P002 | table cell-count mismatch | restructure the row or the column specification |
| P003 | missing figure file | supply the figure or report the gap |
| P101 | undefined control sequence with no known package | typo, macro defined in another file, or a command that needs `\newcommand` |
| P102 | missing package/class file | install it (`tlmgr install …`, `mpm --install=…`) or vendor it next to the main `.tex` |
| P103 | "Missing $ inserted" | wrap the math token in `$…$` or escape it; a blind wrap can change meaning |
| P104 | brace imbalance / runaway argument | inspect the paragraph *above* the reported line |
| P109 | a citation key the bibliography tool could not resolve | add the real .bib entry from the material, or drop the citation; never invent a reference |
| P108 | `\includegraphics` target missing but a file with the same stem exists | rewrite the path relative to the file that contains the command, then rebuild |
| P107 | overfull/underfull box reported by the engine | restructure the paragraph or table at the reported line range; do not scale the page |
| P106 | CJK text without `ctex`/`xeCJK` | add the package (and a covering font); do not accept a blank-glyph PDF |
| P105 | `&` inside a tabular | fix the column count or the row, do not escape it |

## Why so few automatic rules

A repair that changes meaning is worse than a compile error, because the result still looks
right. Automatic rules are therefore limited to character-level substitutions, package
insertion for a command whose defining package is unambiguous, and structural insertions
that cannot alter prose. Everything else is proposed with a locator and a rationale.
