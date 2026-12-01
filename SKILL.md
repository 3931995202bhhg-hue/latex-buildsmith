---
name: latex-buildsmith
description: >
  Compile, diagnose, repair and audit a LaTeX manuscript so that it builds under its own
  template, converges across passes, and keeps every number, citation and cross-reference
  traceable to the supplied material. Use when a task involves LaTeX source, .tex/.bib/.cls
  files, a journal or thesis template, "compile the paper", "fix the LaTeX errors",
  "make it compile", "格式/编译/模板", "公式与表格排版", "参考文献不显示", "交叉引用 undefined",
  or when a manuscript must be produced from notes and delivered as editable source plus PDF.
  The skill supplies the part an agent cannot eyeball: a deterministic build loop, a
  root-cause error classifier, verified minimal patches, and a mechanical provenance gate.
version: 1.0.0
license: MIT
---

# latex-buildsmith

A build-and-repair instrument for LaTeX manuscripts. You (the agent) write and judge
content. The scripts do what judgement cannot be trusted with: that the tree actually
compiles, that the error you are about to "fix" is the root cause, that the patch you just
made did not break something else, and that every number in the manuscript exists in the
material you were given.

## When to use / when not to

Use for: a `.tex` project that must compile; a manuscript that has to be moved into a
template; broken formulas, tables, citations or cross-references; "undefined reference",
"missing $", "File `x.sty' not found"; building a PDF from source and reporting what changed.

Do not use for: writing a paper from nothing without source material (there is nothing to
trace numbers against — say so); OCR of a scanned PDF; converting a finished PDF back to
LaTeX; typography taste (the skill reports overfull boxes, it does not redesign pages).

## Quick start

All commands run from the skill root (on the evaluation platform: `/skills/weekly-skill`).

```bash
cd "${SKILL_DIR:-/skills/weekly-skill}"

# 1. the whole pipeline: probe -> static -> build -> repair -> verify -> audit -> result.json
python scripts/cli.py run --input /input --out /app/output --work /app/work

# 2. what was found (root file, engine, packages, figures, template files)
python scripts/cli.py probe --input /app/work/src --out /app/work/project.json

# 3. engine-free checks only, useful before spending a compile
python scripts/cli.py static --input /app/work/src

# 4. compile to convergence and classify the log
python scripts/cli.py build --input /app/work/src --out /app/work/build --json /app/work/build.json

# 5. number / citation / reference traceability
python scripts/cli.py audit --input /app/work/src --material /input --out /app/work/provenance.json
```

If the case supplies material and a template but **no `.tex` yet** (a writing case rather
than a repair case), `run` scaffolds a compilable skeleton automatically: one `\input` file
per heading found in the material, a preamble that only loads packages that exist in this
TeX installation, and a `% TODO: write this section from <material> -> <heading>` marker in
every section body. When the project ships its own `.cls`, the scaffold also reads which
metadata macros the class defines (`\affil`, `\keywords`, `abstract`, ...), uses the
class's own command names, and inserts clearly marked placeholders so the template's
required fields exist from the first compile (gate G9). `result.json.scaffold` lists the
files to fill and the fields it detected; nothing is invented.
Re-run `run` after writing the sections. `--no-scaffold` disables this; `new` does it as a
separate step when you want to inspect the structure first:

```bash
python scripts/cli.py new --input /app/work/src --work /app/work/src
python scripts/cli.py run --input /app/work/src --out /app/output --work /app/work
```

`run` is the only command you must call. It writes a valid `result.json` even when the
build fails, so a partial run is never an empty run.

Useful overrides: `--root path/to/main.tex` for a project with several compilable roots;
`--engine xelatex|lualatex|pdflatex` when the case dictates the engine; `--budget N` (seconds)
to cap the whole run.

## What `run` guarantees

1. **It compiles or it says why.** Up to 4 passes, `.aux`/`.bbl` hashes compared between
   passes, `Rerun`/`Label(s) may have changed` honoured. Convergence is a recorded fact,
   not an assumption.
2. **It fixes causes, not symptoms.** Errors are classified (25 classes), and errors that
   are consequences of an earlier failure are marked `cascade` and never "fixed".
3. **A unique near-miss is repaired, not just reported.** An undefined `\\ref` whose key has
   exactly one close label is rewritten and the rebuild must clear the undefined-reference
   warning; anything ambiguous stays a proposal.
4. **Every automatic patch is verified by a rebuild.** A batch that does not reduce the
   error count is reverted and recorded in `changes.rejected` — the manuscript is never left
   worse than it was found.
5. **Nothing is invented.** Missing citations, missing figures, missing labels and content
   changes are *proposals* (`changes.proposed`), not edits. The skill will not fabricate a
   reference, a number or an image.
6. **Every number and every paragraph is traced.** Each numeric literal in the output source
   is matched against the supplied material (gate G7, `file:line` for misses), and each prose
   paragraph is matched to the material line it came from (gate G10). Paragraphs with no
   plausible source are listed as `ungrounded` — that is the honest signal that something was
   written without evidence.
7. **The build is reproducible.** Engine, engine version, available engines, passes, aux
   hashes and the final log are recorded in `build_record.json`.

## The four questions this task is graded on

| Question | Where the answer comes from |
|---|---|
| 编译得通 does it compile? | `build_record.json`: `status`, `converged`, per-pass `rc`, error counts |
| 改得对 is the change right? | `changes.json`: rule, `file:line`, before/after, `errors_before → errors_after`, diff |
| 交得可用 is it editable? | `artifacts/src/` is the real project tree; the PDF is evidence, not the deliverable |
| 复现得了 can someone rebuild it? | `references/reproducibility.md` + engine/version/passes/hashes in `build_record.json` |

## Workflow

### 1. Probe before you touch anything

`probe` finds the root file by `\documentclass` and by which `.tex` is never `\input`-ed,
infers the engine (`fontspec`/`ctex`/`xeCJK` → XeLaTeX, `luacode`/`\directlua` → LuaLaTeX,
otherwise pdfLaTeX), the bibliography backend (`biblatex`+`biber` vs `\bibliography`+`bibtex`),
the figure files that actually exist, and the template files that ship with the project.

If the project ships its own `.cls`, it wins over anything system-installed: the template
is part of the case.

### 2. Read the material before you write a line

The material (`/input/**`) is the only source of facts. When the case asks you to write or
rewrite prose, do it *after* `probe`, and keep every number verbatim: `82 percent` in the
notes becomes `82\%` in the text, not `about 80\%`. `audit` will fail G7 on anything else.

### 3. Let the loop repair, then fix what it refused

`run` applies only mechanical repairs (table above). Everything it lists in
`changes.proposed` needs you:

- **undefined reference** → add the missing `\label` or correct the key **and say which**;
- **missing citation** → add the real `.bib` entry from the material, never invent one;
- **missing figure** → use a supplied figure or report the gap; do not draw a placeholder;
- **table cell-count error** → restructure the row or the column spec (the skill will not
  shrink the font to hide an overflow);
- **brace imbalance / runaway argument** → read the two lines *above* the reported line.

Then run `run` again; it is idempotent and converges.

### 4. Report honestly

`result.json.status` is `success` only when the artefact is usable: clean build, converged,
references resolved, template metadata present and no missing glyphs (gates
G3/G4/G5/G9/G11). Provenance gates (G7/G10) stay advisory — they measure evidence, not
compilability. If a gate fails, leave it failing and explain it in `uncertainty` / `limits`.
A reviewer trusts a `partial` with three named gaps far more than a `success` that hides them.

## Outputs

| File | Contents | Consumer |
|---|---|---|
| `result.json` | case-shaped result: `case_id`, `status`, `artifacts`, `build`, `diagnostics`, `changes`, `sources`, `checks`, `uncertainty`, `contract_values` | the harness / reviewer |
| `artifacts/src/` | the repaired project tree — the actual deliverable | next editor |
| `artifacts/main.pdf` | PDF from the recorded final pass | inspection |
| `artifacts/main.log` | engine log of the final pass | audit |
| `build_record.json` | engine, version, passes, aux hashes, convergence, bib run | reproducibility |
| `provenance.json` | every number and every paragraph with its source line; citation and reference reconciliation | traceability |
| `PROVENANCE.md` | the same as a review table: paragraph → material line, number → material line | human review |
| `changes.json` | applied / rejected / proposed edits with unified diffs | review |
| `diagnostics.json` | static rule hits with `file:line` and hints | fixing |
| `REPORT.md` | human-readable summary of the above | quick review |

## Rule and gate reference

Static rules (`S0xx`), repair rules (`F1xx` automatic, `P1xx` proposal-only) and the error
taxonomy (`E0xx`, 25 classes) are catalogued in `references/rules.md` and
`references/errors.md`. Gates:

| Gate | Passes when |
|---|---|
| G1 | a root `.tex` and an engine were identified |
| G2 | the engine exists in this environment |
| G3 | the final build has 0 errors |
| G4 | the final build converged (aux stable, no rerun request) |
| G5 | no undefined references or citations |
| G6 | no error-level static diagnostic remains |
| G7 | every number matches the supplied material |
| G8 | editable `.tex` was delivered |
| G9 | document metadata and the template's own required fields are present |
| G10 | every prose paragraph is grounded in the material (≤25% ungrounded) |
| G11 | the produced PDF has no missing-glyph warnings (blank characters) |

## Regression benchmark

`scripts/bench.py` replays 16 recorded engine logs and 6 defect projects and asserts the
right diagnosis, including that cascades are suppressed. It is the only way to know a rule
change did not make the classifier worse:

```bash
python scripts/bench.py     # 16/16 log cases, 6/6 static cases; exit 0 only if green
```

Results of the last run are in `bench/results.json`; the fixture contract is in
`references/benchmark.md`.

## `output_contract` handling

`result.json` always carries `case_id` and every field named by the case's
`output_contract` (`fields`, `required_fields`, `outputs` or `schema`). Names are mapped,
not guessed: `artifacts/files/outputs` → `artifacts`, `changes/diff/edits` → `changes`,
`sources/provenance/evidence` → `sources`, `build/compile/reproducibility` → `build`,
`checks/verification/gates` → `checks`, `uncertainty/limits/notes` → `uncertainty`.
Unknown names are `null` and named in `limits` — never filled with plausible text.

## Failure handling (full matrix in `references/limits.md`)

| Situation | What the skill does |
|---|---|
| No TeX engine in the image | `build.status = "no_engine"`, static checks + proposals + provenance still run; `result.json` says so |
| Missing package/class | classified `E005`/`E019`, proposal with the install/vendor command; the build is not faked |
| Missing figure | `S008` warning + proposal; never a placeholder image |
| Engine unavailable but XeLaTeX present | `build.notes` suggests `--engine xelatex`; you decide, the skill does not silently switch and change the output |
| Build exceeds the time budget | stops after the current pass, writes a `partial` result with what converged |
| Two plausible root files | the file that is never `\input`-ed wins; both are listed in `project.json` |
| CJK text (Chinese/Japanese/Korean) | the engine is promoted to XeLaTeX automatically; without ctex/xeCJK the PDF silently loses glyphs, so G11 fails and P106 names the missing package |
| Figure/diagram output | PDF is the compiled artefact; no PNG rendering is claimed |

## Constraints

Python 3.9+ standard library only, no network calls, no shell beyond the TeX engine and
`bibtex`/`biber`. Deterministic: the same tree and the same flags produce the same
`project.json`, `diagnostics.json` and gate outcomes. Resources: ≤50 text files, ≤500 KB
each, ≤2 MB total.

## Files

```
SKILL.md                            this file
README.md                           human-facing install/usage/design/evidence
environment/resources.yaml          pinned runtime + bundled resources
scripts/cli.py                      probe | static | build | new | fix | audit | run
scripts/selftest.py                 end-to-end self test (real compile when an engine exists)
scripts/bench.py                    regression benchmark: 16 logs + 6 defect projects
bench/                              fixtures + cases.json + last results.json
scripts/texforge/project.py         discovery: root file, engine, bib backend, figures
scripts/texforge/checks.py          static rules S0xx
scripts/texforge/build.py           compile driver: passes, convergence, hashes, bib
scripts/texforge/logparse.py        error taxonomy E0xx + cascade suppression
scripts/texforge/patch.py           minimal verified repairs F1xx / proposals P1xx
scripts/texforge/provenance.py      number/citation/reference traceability
scripts/texforge/report.py          result.json, gates, contract mapping
scripts/texforge/textext.py         comment/verbatim-aware LaTeX text utilities
references/rules.md                 rule catalogue with severity and fix policy
references/errors.md                error taxonomy and root-cause playbook
references/reproducibility.md       how to rebuild the same PDF elsewhere
references/limits.md                scope, blind spots, honesty policy
references/authoring-guide.md       turning material into template-conforming text
references/benchmark.md             what the benchmark asserts and how to extend it
templates/result.schema.json        JSON Schema for result.json
examples/min-call/                  minimal input + illustrative output (marked EXAMPLE)
examples/hard-case/                 case the automatic rules refuse to guess
examples/write-case/                writing path: material + structure, no .tex yet
examples/bib-case/                  bibliography path: \cite + .bib + bibtex
```
