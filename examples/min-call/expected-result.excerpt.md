# Example output (illustrative — not a case result)

Excerpt of `result.json` from running `scripts/cli.py run` on `examples/min-call/input`
with MiKTeX 25.12 (pdfLaTeX). Paths are trimmed and long lists are cut.

```json
{
 "skill": {
  "name": "latex-buildsmith",
  "version": "1.0.0"
 },
 "case_id": "demo-case-001",
 "status": "success",
 "pdf": "main.pdf",
 "tex": "main.tex",
 "build": {
  "engine": "pdflatex",
  "engine_version": "MiKTeX-pdfTeX 4.23 (MiKTeX 25.12 Portable)",
  "engine_available": true,
  "converged": true,
  "status": "ok",
  "passes": [
   {
    "n": 1,
    "rc": 0,
    "duration_s": 0.33,
    "timed_out": false,
    "errors": 0,
    "warnings": 3,
    "aux_hash": "501acce68d3e425881f291f6aa39d297603cbeabcd1ad37936556ac856e5d389",
    "rerun": true,
    "log_lines": 152
   },
   {
    "n": 2,
    "rc": 0,
    "duration_s": 0.35,
    "timed_out": false,
    "errors": 0,
    "warnings": 0,
    "aux_hash": "501acce68d3e425881f291f6aa39d297603cbeabcd1ad37936556ac856e5d389",
    "rerun": false,
    "log_lines": 141
   }
  ]
 },
 "checks": [
  {
   "id": "G1",
   "gate": "project discovered (root .tex + engine)",
   "passed": true,
   "detail": "main.tex"
  },
  {
   "id": "G2",
   "gate": "engine available",
   "passed": true,
   "detail": "MiKTeX-pdfTeX 4.23 (MiKTeX 25.12 Portable)"
  },
  {
   "id": "G3",
   "gate": "compiles with 0 errors",
   "passed": true,
   "detail": "0 errors"
  },
  {
   "id": "G4",
   "gate": "reached convergence (aux stable, no rerun request)",
   "passed": true,
   "detail": "2 pass(es)"
  },
  {
   "id": "G5",
   "gate": "no undefined references/citations",
   "passed": true,
   "detail": "{\"numbers_total\": 10, \"numbers_matched\": 10, \"numbers_unmatched\": 0, \"unit_conflicts\": 0, \"citations_missing\": 0, \"references_missing\": 0}"
  },
  {
   "id": "G6",
   "gate": "no static error-level diagnostics",
   "passed": true,
   "detail": "0 error diagnostics"
  },
  {
   "id": "G7",
   "gate": "every number traceable to source material",
   "passed": true,
   "detail": "10/10 matched"
  },
  {
   "id": "G8",
   "gate": "editable .tex delivered (not only a PDF)",
   "passed": true,
   "detail": ""
  }
 ],
 "changes": {
  "applied": [
   {
    "round": 1,
    "rule": "F102",
    "n_patches": 1,
    "errors_before": 2,
    "errors_after": 1,
    "verified": true
   },
   {
    "round": 2,
    "rule": "F002",
    "n_patches": 1,
    "errors_before": 1,
    "errors_after": 1,
    "verified": true
   },
   {
    "round": 3,
    "rule": "F003",
    "n_patches": 1,
    "errors_before": 1,
    "errors_after": 0,
    "verified": true
   }
  ],
  "rejected": [],
  "proposed": []
 },
 "sources": {
  "summary": {
   "numbers_total": 10,
   "numbers_matched": 10,
   "numbers_unmatched": 0,
   "unit_conflicts": 0,
   "citations_missing": 0,
   "references_missing": 0
  },
  "numbers_example": [
   {
    "value": 11.0,
    "raw": "11",
    "unit": "",
    "file": "main.tex",
    "line": 1,
    "status": "matched",
    "sources": [
     {
      "source": "material/notes.md",
      "line": 3,
      "raw": "11",
      "unit": ""
     },
     {
      "source": "paper/main.tex",
      "line": 1,
      "raw": "11",
      "unit": ""
     },
     {
      "source": "paper/main.tex",
      "line": 1,
      "raw": "11",
      "unit": ""
     }
    ],
    "unit_conflict": null
   },
   {
    "value": 2026.0,
    "raw": "2026",
    "unit": "",
    "file": "main.tex",
    "line": 5,
    "status": "matched",
    "sources": [
     {
      "source": "material/notes.md",
      "line": 1,
      "raw": "2026",
      "unit": ""
     },
     {
      "source": "material/notes.md",
      "line": 3,
      "raw": "2026",
      "unit": ""
     },
     {
      "source": "paper/main.tex",
      "line": 1,
      "raw": "2026",
      "unit": ""
     }
    ],
    "unit_conflict": null
   },
   {
    "value": 3.0,
    "raw": "3",
    "unit": "",
    "file": "main.tex",
    "line": 11,
    "status": "matched",
    "sources": [
     {
      "source": "material/notes.md",
      "line": 1,
      "raw": "3",
      "unit": ""
     },
     {
      "source": "material/notes.md",
      "line": 1,
      "raw": "3",
      "unit": ""
     },
     {
      "source": "material/notes.md",
      "line": 3,
      "raw": "03",
      "unit": ""
     }
    ],
    "unit_conflict": null
   },
   {
    "value": 82.0,
    "raw": "82",
    "unit": "",
    "file": "main.tex",
    "line": 11,
    "status": "matched",
    "sources": [
     {
      "source": "material/notes.md",
      "line": 1,
      "raw": "82",
      "unit": ""
     },
     {
      "source": "material/notes.md",
      "line": 5,
      "raw": "82",
      "unit": ""
     },
     {
      "source": "paper/main.tex",
      "line": 1,
      "raw": "82",
      "unit": ""
     }
    ],
    "unit_conflict": null
   }
  ]
 },
 "artifacts": [
  "artifacts/src",
  "artifacts/main.pdf",
  "artifacts/main.log",
  "build_record.json",
  "provenance.json",
  "changes.json",
  "diagnostics.json"
 ]
}
```

Notes

- `status: success` requires a clean **and** converged build; each of the three repairs above was verified by a rebuild.
- Every number in the manuscript was matched to `material/notes.md`; the excerpt shows the first four.
- The PDF is evidence, not the deliverable: `artifacts/src/` is the editable project tree.
- This is an example on synthetic input, not a result for any official case.
