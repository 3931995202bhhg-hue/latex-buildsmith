"""Generate the LaTeX diagnosis benchmark as a single portable cases.json.

Keeping the fixtures inside one JSON file (instead of 16 log files and 6 project
directories) keeps the skill inside the 50-file resource budget while preserving the
full case set. `scripts/bench.py` reads cases.json directly; regenerating is deterministic.
"""
import io
import json
import os

BENCH = os.path.join(os.path.dirname(os.path.abspath(__file__)))

HEADER = """This is pdfTeX, Version 3.141592653-2.6-1.40.28 (TeX Live 2025) (preloaded format=pdflatex)
 restricted \\write18 enabled.
entering extended mode
 file:line:error style messages enabled.
**./main.tex
(./main.tex
LaTeX2e <2025-11-01>
"""

FOOTER = """ ) 
No pages of output.
Transcript written on main.log.
"""

LOGS = {}

LOGS["01_undefined_command"] = (
    HEADER + "(./sections/intro.tex\n"
    "./sections/intro.tex:17: Undefined control sequence.\n"
    "l.17 \\toprule\n"
    "             \n"
    "The control sequence at the end of the top line\n"
    "of your error message was never \\def'ed.\n" + FOOTER
)

LOGS["02_missing_package"] = (
    HEADER + "! LaTeX Error: File `booktabs.sty' not found.\n\n"
    "Type X to quit or <RETURN> to proceed,\n"
    "or enter new name. (Default extension: sty)\n\n"
    "Enter file name: \n"
    "! Emergency stop.\n"
    "<read *> \n         \n"
    "l.4 \\begin\n          {document}\n" + FOOTER
)

LOGS["03_missing_dollar"] = (
    HEADER + "! Missing $ inserted.\n"
    "<inserted text> \n                $\n"
    "l.33 The effect size alpha_0 was 0.42\n                                    \n"
    "I've inserted a begin-math/end-math symbol since I think\n"
    "you left one out.\n" + FOOTER
)

LOGS["04_extra_brace"] = (
    HEADER + "! Extra }, or forgotten \\endgroup.\n"
    "\\protected@edef ... \\endgroup \\endgroup \\let \\@currsize \n"
    "                                                  \\relax \n"
    "l.58 \\section{Results}}\n                        \n"
    "I've deleted a group-closing symbol because it seems to be\nspurious.\n" + FOOTER
)

LOGS["05_runaway_argument"] = (
    HEADER + "! Runaway argument?\n"
    "{important result \\caption {The measured \\\n"
    "! Paragraph ended before \\caption was complete.\n"
    "<to be read again> \n                   \\par \n"
    "l.72 \n       \n"
    "I suspect you've forgotten a `}', causing me to apply this\n"
    "control sequence to too much text.\n" + FOOTER
)

LOGS["06_alignment_tab"] = (
    HEADER + "! Misplaced alignment tab character &.\n"
    "l.24 Group & n & Mean \\\\\n                    \n"
    "I can't figure out why you would want to use a tab mark\nhere.\n" + FOOTER
)

LOGS["07_environment_undefined"] = (
    HEADER + "! LaTeX Error: Environment align undefined.\n\n"
    "See the LaTeX manual or LaTeX Companion for explanation.\n"
    "Type  H <return>  for immediate help.\n"
    " ...                                              \n"
    "l.41 \\begin{align}\n                  \n"
    "Your command was ignored.\n" + FOOTER
)

LOGS["08_cant_find_file"] = (
    HEADER + "! I can't find file `chapters/discussion'.\n"
    "<to be read again> \n                   \\relax \n"
    "l.88 \\include{chapters/discussion}\n                                  \n"
    "Please type another input file name:\n! Emergency stop.\n" + FOOTER
)

LOGS["09_illegal_unit"] = (
    HEADER + "! Illegal unit of measure (pt inserted).\n"
    "<to be read again> \n                   \\vskip \n"
    "l.19 \\vspace{10}\n                 \n"
    "Dimensions can be in units of em, ex, in, pt, pc,\n"
    "cm, mm, dd, cc, bp, or sp; but yours is a new one!\n" + FOOTER
)

LOGS["10_double_superscript"] = (
    HEADER + "! Double superscript.\n"
    "<recently read> ^\n                 \n"
    "l.27 $x^2^3$\n          \n"
    "I treat `x^1^2' essentially like `x^1{}^2'.\n" + FOOTER
)

LOGS["11_missing_item"] = (
    HEADER + "! LaTeX Error: Something's wrong--perhaps a missing \\item.\n\n"
    "See the LaTeX manual or LaTeX Companion for explanation.\n"
    "l.51 \\end{itemize}\n                    \n"
    "Try typing  <return>  to proceed.\n" + FOOTER
)

LOGS["12_font_not_loadable"] = (
    HEADER + "! Font \\T1/ptm/m/n/10=ptmr8t at 10.0pt not loadable: Metric (TFM) file not fou\n"
    "nd.\n"
    "<to be read again> \n                   \\relax \n"
    "l.12 \\fontfamily{ptm}\\selectfont\n                                  \n"
    "I wasn't able to read the size data for this font,\n" + FOOTER
)

LOGS["13_capacity_exceeded"] = (
    HEADER + "! TeX capacity exceeded, sorry [input stack size=5000].\n"
    "\\@nomath ...mathchardef \\mathchar@type \\numexpr -4096\n"
    "                                                  \\fi \n"
    "l.64 \\ensuremath{\\ensuremath{x}}\n                                    \n"
    "If you really absolutely need more capacity,\n" + FOOTER
)

LOGS["14_warnings_only"] = (
    HEADER + "Package hyperref Warning: Token not allowed in a PDF string (Unicode):\n"
    "(hyperref)                removing `math shift' on input line 31.\n\n"
    "LaTeX Warning: Reference `fig:workflow' on page 1 undefined on input line 44.\n\n"
    "LaTeX Warning: Citation `knuth84' on page 1 undefined on input line 45.\n\n"
    "LaTeX Warning: There were undefined references.\n\n"
    "Overfull \\hbox (12.3pt too wide) in paragraph at lines 60--62\n"
    "[]\\T1/cmr/m/n/10 some text that does not fit\n\n"
    "(./main.aux)\nOutput written on main.pdf (3 pages, 41234 bytes).\n" + FOOTER
)

LOGS["15_biblatex_error"] = (
    HEADER + "! Package biblatex Error: File 'refs.bib' not found.\n\n"
    "See the biblatex package documentation for explanation.\n"
    "Type  H <return>  for immediate help.\n"
    " ...                                              \n"
    "l.9 \\addbibresource{refs.bib}\n                              \n"
    "The file 'refs.bib' cannot be found.\n" + FOOTER
)

LOGS["16_emergency_after_brace"] = (
    HEADER + "! Argument of \\@caption has an extra }.\n"
    "<inserted text> \n                \\par \n"
    "<to be read again> \n                   }\n"
    "l.101 \\caption{Results}\n                      }\n"
    "! Emergency stop.\n" + FOOTER
)

LOGS["17_environment_ended_by_end"] = (
    HEADER + "! LaTeX Error: \\begin{itemize} on input line 12 ended by \\end{document}.\n"
    "\n"
    "See the LaTeX manual or LaTeX Companion for explanation.\n"
    "l.20 \\end{document}\n"
    "                   \n"
    "Your command was ignored.\n" + FOOTER
)

LOGS["18_paragraph_ended"] = (
    HEADER + "! Paragraph ended before \\caption was complete.\n"
    "<to be read again> \n                   \\par \n"
    "l.44 \\caption{Results of the experiment\n"
    "                                      \n"
    "I suspect you've forgotten a `}', causing me to apply this\n"
    "control sequence to too much text.\n" + FOOTER
)

LOGS["19_refs_and_overfull"] = (
    HEADER + "(./main.aux)\n"
    "LaTeX Warning: Reference `tab:results' on page 2 undefined on input line 31.\n"
    "\n"
    "Overfull \\hbox (18.7pt too wide) in paragraph at lines 40--42\n"
    "[]\\T1/cmr/m/n/10 a table that is wider than the text block\n"
    "\n"
    "LaTeX Warning: There were undefined references.\n"
    "\n"
    "Output written on main.pdf (4 pages, 51234 bytes).\n" + FOOTER
)

LOG_EXPECT = {
    "01_undefined_command": (["E001"], 1, "\\toprule needs booktabs; a single root cause"),
    "02_missing_package": (["E005"], 2, "the missing .sty owns the later Emergency stop"),
    "03_missing_dollar": (["E002"], 1, "math-only material in text mode"),
    "04_extra_brace": (["E003"], 1, "spurious } after \\section"),
    "05_runaway_argument": (["E004"], 1,
                            "the 'Paragraph ended' line is the consequence of the runaway argument"),
    "06_alignment_tab": (["E011"], 1, "& in running text"),
    "07_environment_undefined": (["E013"], 1, "align without amsmath"),
    "08_cant_find_file": (["E016"], 1, "missing \\include target owns the emergency stop"),
    "09_illegal_unit": (["E010"], 1, "\\vspace{10} has no unit"),
    "10_double_superscript": (["E012"], 1, "x^2^3"),
    "11_missing_item": (["E018"], 1, "itemize without \\item"),
    "12_font_not_loadable": (["E015"], 1, "TFM missing for ptm"),
    "13_capacity_exceeded": (["E008"], 1, "self-referencing \\ensuremath"),
    "14_warnings_only": ([], 0, "compiles with undefined ref, citation and an overfull box"),
    "15_biblatex_error": (["E022"], 1, "biblatex reports a missing database"),
    "16_emergency_after_brace": (["E003"], 1, "extra } in \\caption owns the emergency stop"),
    "17_environment_ended_by_end": (["E027"], 1,
                                    "unclosed itemize, reported at \\end{document}"),
    "18_paragraph_ended": (["E026"], 1, "unclosed \\caption argument swallows the paragraph"),
    "19_refs_and_overfull": ([], 0, "compiles; undefined reference plus an overfull box"),
}

TEX = {}
TEX["s_table_overflow"] = r"""\documentclass{article}
\begin{document}
\begin{table}\centering
\begin{tabular}{lc}
\toprule
Group & n & Mean \\
\midrule
A & 64 & 53.1 \\
\bottomrule
\end{tabular}
\caption{Summary}
\end{table}
\end{document}
"""
TEX["s_package_order"] = r"""\documentclass{article}
\usepackage{hyperref}
\usepackage{booktabs}
\usepackage{amsmath}
\begin{document}
Text.
\end{document}
"""
TEX["s_label_caption"] = r"""\documentclass{article}
\begin{document}
\begin{figure}
\centering
\rule{1cm}{1cm}
\label{fig:one}
\caption{One}
\end{figure}
See Figure~\ref{fig:one} and Section~\ref{sec:missing}.
\end{document}
"""
TEX["s_braces_and_math"] = r"""\documentclass{article}
\begin{document}
The value $\alpha$ and a lone $ sign.
\section{Results
Text with unescaped underscore_name and 50\% done.
\end{document}
"""
TEX["s_graphics_missing"] = r"""\documentclass{article}
\usepackage{graphicx}
\begin{document}
\includegraphics{figures/does_not_exist.pdf}
\end{document}
"""
TEX["s_clean"] = r"""\documentclass{article}
\usepackage{amsmath}
\usepackage[hidelinks]{hyperref}
\usepackage{booktabs}
\title{A clean manuscript}
\author{A. Author}
\begin{document}
\maketitle
\begin{abstract}
Short abstract.
\end{abstract}
\section{Introduction}\label{sec:intro}
See Section~\ref{sec:intro}. The value is $E=mc^2$.
\begin{table}[h]\centering
\begin{tabular}{lc}
\toprule
Item & Value \\
\midrule
A & 1 \\
\bottomrule
\end{tabular}
\caption{One item.}\label{tab:one}
\end{table}
\end{document}
"""

TEX["s_class_option"] = r"""\\documentclass[twocolumn,landscape]{journalx}
\\begin{document}
Text.
\\end{document}
"""
TEX["j_class"] = r"""\\NeedsTeXFormat{LaTeX2e}
\\ProvidesClass{journalx}[2026/01/01 v1.0]
\\LoadClass{article}
\\DeclareOption{twocolumn}{\\PassOptionsToClass{\\CurrentOption}{article}}
\\ProcessOptions\\relax
"""

STATIC_EXPECT = {
    "s_table_overflow": (["S007"], "3 cells in a 2-column tabular"),
    "s_package_order": (["S011"], "hyperref before booktabs/amsmath"),
    "s_label_caption": (["S019", "S003"], "label before caption, plus a missing label"),
    "s_braces_and_math": (["S001", "S006", "S009"], "unclosed brace, odd $, bare underscore"),
    "s_graphics_missing": (["S008"], "figure file absent"),
    "s_clean": ([], "a clean project must produce no error-level finding"),
    "s_class_option": (["S023"], "landscape is not declared by journalx.cls"),
}

cases = {
    "version": 1,
    "note": "Diagnosis regression fixtures. Logs are real TeX message formats; expectations "
            "are the diagnosis a competent LaTeX user would give.",
    "log_cases": [
        {"id": k, "text": LOGS[k], "codes": v[0], "max_root": v[1], "why": v[2]}
        for k, v in LOG_EXPECT.items()
    ],
    "static_cases": [
        {"id": k, "tex": TEX[k], "expect_codes": v[0], "note": v[1],
         "extra_files": ({"journalx.cls": TEX["j_class"]} if k == "s_class_option" else {})}
        for k, v in STATIC_EXPECT.items()
    ],
}

out = os.path.join(BENCH, "cases.json")
with io.open(out, "w", encoding="utf-8", newline="\n") as f:
    json.dump(cases, f, ensure_ascii=False, indent=1)
print("wrote", out, "| log cases:", len(LOGS), "| static cases:", len(TEX))
