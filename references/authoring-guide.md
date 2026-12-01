# Authoring guide: from material to template-conforming LaTeX

The build half of this skill keeps the manuscript compiling; this page is the writing half.
It applies when the case asks you to produce or rewrite text, not only to repair it.

## Order of operations

1. `probe` the template first. The document class, its required options and its metadata
   fields decide the shape of everything you write (`\title`, `\author`, `\affil`,
   `\keywords`, `abstract` environment, `\bibliographystyle`).
2. If no `.tex` exists at all, `run` scaffolds the skeleton (or call `new` yourself):
   one file per heading in the material, a preamble limited to packages that exist in this
   installation, and a TODO marker per section naming the material it must be written from.
   `result.json.scaffold` lists exactly which files still need prose.
3. Read the material and write down the numbers **with their locators** before drafting:
   `82 % (material/notes.md:7)`, `97.5 % (material/notes.md:8)`.
4. Draft section by section in the template's own structure. Never introduce a command the
   preamble does not already provide; if the template lacks `\usepackage{booktabs}`, a
   `\toprule` table will not compile.
5. Run `scripts/cli.py run`. G7 tells you which numbers are not traceable, G9 which template
   fields are missing.
6. Fix the prose, not the checker: if a number is genuinely from the material in a different
   form (`0.82` vs `82 %`), keep the form the sentence needs and note the transformation in
   `changes`/`uncertainty`.

## Formulas

- One idea per display; aligned multi-line equations via `align`/`aligned`, each equality on
  its own line.
- Number only equations that are referenced. `\label{eq:x}` goes *after* the `\begin{equation}`
  and inside it; reference with `\eqref{eq:x}` (needs `amsmath`).
- Units: upright, with a thin space — `12.5\,\text{mm}`, not `12.5 mm` in math italic.
  Variables italic, operators and labels upright: `$E_{\text{kin}}$`.
- Do not hand-number. If the task text says "equation (3)", verify after compiling that
  `\ref` gives 3; never hard-code the digit.

## Tables

- Booktabs style: `\toprule`, `\midrule`, `\bottomrule`, no vertical rules.
- Declare the column spec to match the row you write. A 4-cell row in a 3-column `tabular`
  is the single most common "Extra alignment tab" error.
- Wide tables: `tabularx`/`\resizebox` change the layout; prefer restructuring (fewer
  columns, units in the caption, `\shortstack` headers). The skill flags overfull boxes; it
  will not silently scale a page.
- Caption above for tables, below for figures (journal-dependent — follow the template).

## Citations and references

- Every `\cite` key must exist in the `.bib`. A dangling key is a *finding*, not something to
  paper over: either the material provides the reference or the claim loses its citation.
- Prefer the template's own style (`\bibliographystyle{...}` or `biblatex` backend). Mixed
  `natbib` + `biblatex` is a guaranteed clash.
- Cross-references need two passes; `\pageref` needs three in a document with floats.
- `\label` after `\caption` inside floats, otherwise the reference points at the section.

## Provenance rules (what G7 enforces)

| Rule | Example | Verdict |
|---|---|---|
| the number appears in the material | `82 %` in notes → `82\%` in text | pass |
| re-expressed but equal | `0.82` in notes → `82\%` in text | unmatched: rewrite as `82\%` or note it |
| rounded | `97.53` in notes → `97.5` in text | unmatched: keep the source precision or note the rounding |
| unit changed | `45 min` in notes → `45 h` in text | unit conflict: fix the text |
| new number | no source | fail: remove it or find the source |

The gate is deliberately strict: a manuscript that quietly grows a plausible number is worse
than one that admits a gap.

## Paragraph provenance (gate G10)

Every prose paragraph in the delivered source is matched against the material lines and
reported as `grounded` / `weak` / `ungrounded` in `provenance.json` and `PROVENANCE.md`.

| Situation | What the checker sees | What to do |
|---|---|---|
| paragraph paraphrases one material line | high overlap, `grounded` | nothing |
| paragraph merges two material lines | moderate overlap, `weak` | acceptable; the two sources are listed |
| paragraph adds interpretation with no material words | `ungrounded` | either cite the material sentence it interprets, or drop it |
| more than a quarter of paragraphs ungrounded | G10 fails | the manuscript has more invention than evidence |

The honest way to pass G10 is not to pad paragraphs with material words: it is to write
paragraphs that have a source, and to delete the ones that do not.

## Moving a draft into a journal or thesis template

1. Put the template's `.cls`/`.sty` next to the main `.tex` — a project-local class wins over a
   system copy, and the reviewer needs to see which version was used.
2. `probe` reports `document_class`, `class_file` and `metadata.class_required`: the macros the
   class defines for affiliation, keywords, email and the abstract environment.
3. The scaffold emits a placeholder for each of those (`PUT AFFILIATION HERE`) using the class's
   own command name, so the first compile already has the fields the template expects and G9 can
   pass; replace the placeholders with material-backed text.
4. Required *options* (`\documentclass[twocolumn,times]{...}`) are not inferred. If the template
   documents them, pass them yourself — a wrong option is a layout error, and the skill will not
   guess.

## CJK manuscripts

- Compile with XeLaTeX (the probe promotes the engine automatically when the source contains
  CJK). `pdflatex` cannot typeset CJK at all.
- Load `ctex` (`\usepackage[UTF8]{ctex}`) or `xeCJK`; without one of them the compile is
  warning-free only if the text has no CJK, and a PDF with blank glyphs is worse than a
  failed build. The skill treats missing glyphs as gate G11, not as success.
- Chinese punctuation: use the full-width forms from the material; ctex handles line breaking.
  Do not insert manual `\\` to "fix" spacing — that is a layout decision, and the source stays
  editable.
- Keep numbers in half-width digits (`82\%`), and keep units consistent with the material.

## Language and style

- Follow the material's terminology. If the material says "compound 3", do not rename it
  "the target molecule" in one section and back again in another.
- Hedging in the material (`may`, `suggests`) must survive into the manuscript; do not
  upgrade it to a claim.
- The template's language (Chinese/English) is the manuscript's language; translate
  terminology consistently and keep the source term in parentheses on first use when the
  material is bilingual.
