# Scope and limits

## What this skill does not do

- **It does not write the science.** It compiles, repairs and audits. Prose must come from
  the supplied material; numbers that are not in the material fail gate G7 and stay in the
  report as failures.
- **It does not invent references, figures or measurements.** A missing `.bib` entry, a
  missing figure file and an undefined label are proposals, never edits.
- **It does not redesign layout.** Overfull boxes, widow lines, cramped tables and poor
  spacing are reported with their measured size (`Overfull \hbox (12.3pt too wide)`); the
  fix is a text/table decision, not a mechanical one.
- **It does not OCR.** A scanned PDF with no text layer cannot be a provenance source; the
  skill reports an empty corpus instead of pretending to have read it.
- **It does not install TeX packages.** When a `.sty` is missing the run stops with `E005`
  and the exact install command; it never downloads anything.
- **It does not guarantee byte-identical PDFs across distributions.** It records enough to
  attribute a difference (engine version, package versions, fonts, passes).

## Honest status policy

| status | Meaning |
|---|---|
| `success` | 0 errors, converged, references resolved, template metadata present, no missing glyphs, no error-level static diagnostic (G3/G4/G5/G9/G11) |
| `partial` | something is delivered and compiles, but a gate fails (undefined ref, unmatched number, no engine …) |
| `unable` | no LaTeX project could be identified, or the material cannot be read |

`success` deliberately ignores warnings: an overfull box does not make a manuscript wrong.
Every failed gate is listed in `failed_gates` and explained in `limits`/`uncertainty`; none
of them is silently dropped.

## Known blind spots

1. **Numeric matching is literal.** `82%` matches `82 percent` only after normalisation;
   `0.82` does not match `82%`. A "matched" number means "this value appears in the
   material", not "this sentence uses it correctly".
2. **Units are compared only when both sides carry one.** A unit conflict is reported, a
   missing unit is not.
3. **Static rules are syntactic.** A brace balance can be right and the document still
   wrong (e.g. a `\caption` in the wrong float). The rules target failures that the engine
   will report, not semantic errors.
4. **A single root file is assumed.** Multi-root projects (one `.tex` per chapter, each
   compilable) are handled by compiling the file that is never `\input`-ed; the others are
   listed in `project.json` but not built.
5. **CJK support depends on the image's fonts.** With `ctex`/`xeCJK` the driver picks
   XeLaTeX, but a font that is not installed is `E015`, not something the skill can fix.

## When to stop and report

- Two consecutive repair rounds are rejected and the build still fails.
- The failing error is `E005`/`E019` (missing installation file) with no local copy.
- The time budget is exhausted and the last build did not converge.
- The material contains numbers that the manuscript does not use, or vice versa, and the
  task did not say which is authoritative.

In all four cases: write the `partial` result, name the blocker with its `file:line`, and
stop. A named blocker is a deliverable; a silent guess is not.
