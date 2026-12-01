# `examples/min-call` — EXAMPLE, not a case result

A deliberately broken one-page manuscript plus a one-page material file, small enough to
read in a minute.

```
input/
  case.json            case_id + output_contract (fields: status, artifacts, changes, sources, uncertainty, build)
  task.md              what the agent is asked to do
  material/notes.md    the only source of facts (yields, purity, times)
  paper/main.tex       a manuscript with three seeded defects
```

Seeded defects and what the skill does with them:

| Defect | Rule | Handling |
|---|---|---|
| bare `&` in running text ("samples A & B") | E011 → F102 | automatic, verified by rebuild |
| deprecated `\bf` | S016 → F002 | automatic, verified by rebuild |
| missing `\end{document}` | S012 → F003 | automatic, verified by rebuild |

Run it:

```bash
python scripts/cli.py run \
  --input examples/min-call/input \
  --out /tmp/mincall-out \
  --work /tmp/mincall-work
```

Illustrative output is in `expected-result.excerpt.md` — an excerpt of a real run on this
machine, marked as an example. It is **not** a result for any official case, and the numbers
in it come from `input/material/notes.md`, not from a case.
