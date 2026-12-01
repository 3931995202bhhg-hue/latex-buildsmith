# Error taxonomy and root-cause playbook

`logparse.py` classifies every engine error into one of the codes below. Two mechanisms keep
the list short enough to act on:

1. **Cascade suppression.** An error within three log lines of an earlier error in the same
   file is marked `cascade`; so is everything after a fatal `File not found` /
   `Emergency stop`. Only `root_causes` are shown to the agent.
2. **Fatal ownership.** `E005` (missing file), `E006` (text before `\begin{document}`),
   `E007` (emergency stop), `E016`, `E019` own all later errors.

| Code | Message | Cause | Minimal repair |
|---|---|---|---|
| E001 | Undefined control sequence | typo, missing package, macro out of scope | check spelling first; then load the defining package (F101) or define it |
| E002 | Missing $ inserted | `_`, `^`, `\alpha`, `\sum` in text mode | wrap in `$…$` or escape (P103) |
| E003 | Extra }, Too many }'s, Missing { inserted | brace imbalance, usually the paragraph above | recount braces in the reported line and the two before it |
| E004 | Runaway argument | an argument never closed before a blank line | find the unclosed `\command{` above |
| E005 | File `x.sty' not found | package absent from the installation | install or vendor; never stub it out silently |
| E006 | Missing \begin{document} | text before the body | move content inside |
| E007 | Emergency stop | earlier fatal problem | fix the first non-cascade error |
| E008 | TeX capacity exceeded | recursive macro or a missing `\end` | look for self-referencing `\def` |
| E009 | Missing number, treated as zero | empty length/counter argument | check optional arguments on that line |
| E010 | Illegal unit of measure | length without unit | add `cm`/`pt`/`\textwidth` |
| E011 | Misplaced alignment tab character & | `&` in running text | `\&` (F102) |
| E012 | Double superscript / subscript | `x^a^b` | `x^{a+b}` |
| E013 | Environment … undefined | package defining it not loaded | load e.g. `amsmath` for `align` |
| E014 | Command already defined | double definition or package clash | `\providecommand`/`\renewcommand` |
| E015 | Font … not loadable / Font shape undefined | missing font or shape | use a shipped font, or install the font package |
| E016 | I can't find file `x' | `\input`/`\include` target missing | fix the path |
| E017 | \caption outside float | caption in running text | move into `figure`/`table` |
| E018 | Perhaps a missing \item | list content without `\item` | add `\item` |
| E019 | LaTeX Error: File `x.cls' not found | class/style missing | vendor the template file next to the main `.tex` |
| E020 | Bad math environment delimiter | mismatched `\(` `\)` `\[` `\]`, `$` inside display math | match delimiters |
| E021 | Limit controls must follow a math operator | `\limits` after a non-operator | move it |
| E022 | Package … Error | package-specific | read the package message |
| E023 | Class … Error | template rejected an option / required field | check the class documentation |
| E024 | inputenc/Unicode error | character not in the encoding/font | LaTeX equivalent or switch engine |
| E025 | Missing \end / \} / \endgroup | unclosed group or environment | close it before the reported line |
| E027 | `\begin{x} on input line N ended by \end{document}` | an environment is never closed | add the missing `\end{...}`; TeX reports it far from the real line |
| E999 | unclassified | new failure mode | read the surrounding log lines and record it in `uncertainty` |

## Warning classes

| Code | Warning | Meaning | Action |
|---|---|---|---|
| W001 | Reference `x` undefined | label missing or stale `.aux` | rebuild; if it persists the label is missing |
| W002 | Citation `x` undefined | bib entry missing | add the real entry from the material |
| W003 | There were undefined references | any W001/W002 | see above |
| W004 | Label(s) may have changed | another pass required | the driver runs it |
| W005 | Overfull \hbox | content sticks into the margin | rephrase / adjust table, do not scale the page |
| W006 | Underfull \hbox | loose line | cosmetic |
| W007 | Package warning | package-specific | read it |
| W008 | Font shape undefined | substitution | choose another shape |
| W010 | bibtex: I didn't find a database entry for "key" | the cited key is not in any .bib | add the real entry or fix the key; an unresolved citation is a finding, not something to stub out |
| E028 | bibtex/biber: I couldn't open database file | the .bib path in the manuscript is wrong | fix the path or add the file |
| E029 | bibtex/biber error line | malformed entry or wrong backend | read the .blg; biber and bibtex reject different things |
| W009 | Missing character: There is no X in font | the font has no glyph; the PDF shows blanks | load ctex/xeCJK or a covering font; a warning-free compile is not a correct PDF |

## Playbook for a first look at a failing build

1. `build_record.json` → `diagnostics.root_causes[0]`. Ignore everything marked `cascade`.
2. If it is `E005`/`E019`, the case is an environment problem, not a source problem: report
   the missing file, do not rewrite the manuscript around it.
3. If it is `E002`/`E011`/`E003`, the fault is local: the reported line and the two above it.
4. Rebuild after each single change; the skill does this for you, but the rule holds when
   you edit by hand — a batch of five edits teaches you nothing about which one worked.
