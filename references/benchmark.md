# Benchmark: does the diagnosis layer actually diagnose?

The skill's value is not "it compiles once" but "it names the right cause, and keeps doing so
after every change to the rules". `scripts/bench.py` is a small, versioned regression suite
for exactly that.

```bash
python scripts/bench.py            # exit 0 only when every case passes
cat bench/results.json             # machine-readable result of the last run
```

Everything is driven by one file, `bench/cases.json`: the log text and the small `.tex`
fixtures live inside it. Keeping 22 cases in one JSON file instead of 22 on-disk fixtures is
deliberate — the skill has a hard 50-text-file resource budget, and the cases are data, not
programs. `bench/make_fixtures.py` regenerates the file deterministically; the expectations
live next to the text, which is what makes review easy.

## Log suite (`log_cases`, 16 cases)

Each case carries a real engine log, the diagnosis a competent LaTeX user would give, and the
number of root causes that may be reported (the cascade-suppression assertion).

| Case | Scenario | Must report | Trap it checks |
|---|---|---|---|
| 01 | `\toprule` without booktabs | `E001` | undefined command, not "missing package" |
| 02 | `booktabs.sty` absent | `E005` | the following `Emergency stop` must be suppressed |
| 03 | `alpha_0` in text | `E002` | missing `$` |
| 04 | `}` after `\section` | `E003` | extra brace |
| 05 | unclosed `\caption{` | `E004` | the later "Paragraph ended" line is its consequence |
| 06 | `&` in running text | `E011` | alignment tab outside a table |
| 07 | `align` without amsmath | `E013` | undefined environment |
| 08 | missing `\include` target | `E016` | owns the emergency stop that follows |
| 09 | `\vspace{10}` | `E010` | illegal unit |
| 10 | `x^2^3` | `E012` | double superscript |
| 11 | `itemize` without `\item` | `E018` | missing item |
| 12 | TFM missing for `ptm` | `E015` | font not loadable |
| 13 | self-referencing `\ensuremath` | `E008` | capacity exceeded |
| 14 | compiles with warnings | *(none)* | must not invent an error |
| 15 | `\addbibresource{refs.bib}` absent | `E022` | package error |
| 16 | extra `}` in `\caption` | `E003` | an `Emergency stop` after any earlier root error is a cascade |

Two assertions per case: the expected code appears, and the root-cause count does not exceed
the expected value. The second is what protects the "fix causes, not symptoms" claim.

## Static suite (`static_cases`, 6 cases)

Small projects with known defects; the static pass must report the expected rule codes. Extra
warnings are allowed — a checker that hides warnings is worse than one that over-reports.

| Case | Expected | |
|---|---|---|
| `s_table_overflow` | `S007` | 3 cells in a 2-column tabular |
| `s_package_order` | `S011` | hyperref before booktabs/amsmath |
| `s_label_caption` | `S019`, `S003` | label before caption, plus an undefined reference |
| `s_braces_and_math` | `S001`, `S006`, `S009` | unclosed brace, odd `$`, bare underscore |
| `s_graphics_missing` | `S008` | figure file absent |
| `s_clean` | *(none)* | a clean project must produce no error-level finding |

## Current result

```
log suite     16/16    accuracy 1.000
static suite   6/6     accuracy 1.000
```

`bench/results.json` is rewritten by every run, so those numbers are always the last measured
ones. The same numbers are asserted by `scripts/selftest.py`, so a regression fails the
self test as well as the benchmark.

## Adding a case

1. Paste a log you have actually seen into a new `log_cases` entry (or a project into
   `static_cases`), with `id`, `codes`, `max_root` and a one-line `why`.
2. Run `python scripts/bench.py` and `python scripts/selftest.py`.
3. If it fails, decide which is wrong — the fixture or the classifier — and write down which,
   in `why`.

Two rules keep the suite honest: a fixture is a log you have actually seen, and an expectation
is a diagnosis you would defend to a co-author.
