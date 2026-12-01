# `examples/hard-case` — EXAMPLE, not a case result

The same shape as `min-call`, but with defects that the automatic rules deliberately refuse
to fix. It exists to show the honest failure path.

| Defect | Rule | Handling |
|---|---|---|
| `tabular{lc}` with a three-cell row (`Group & n & Mean`) | S007 / E011 | **proposal P002/P105** — restructure the row or the column spec |
| `alpha_0` in running text | S009 / E002 | **proposal P103** — wrap in `$…$` or escape; a blind wrap can change meaning |
| `\ref{sec:missing}` with no such label | S003 | **proposal P001** — add the label or correct the key |

Expected outcome: `status: "partial"`, `failed_gates` containing G3 (0 errors), G4
(convergence), G5 (undefined reference) and G6 (static errors), with the three proposals in
`changes.json` and the failing `\ref` in `provenance.json`.

That is the intended behaviour: the skill reports what it cannot decide, instead of inventing
a table column or a label.
