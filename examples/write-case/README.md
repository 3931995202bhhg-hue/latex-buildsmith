# `examples/write-case` — EXAMPLE, not a case result

The writing path: the case supplies material and a required structure but **no `.tex`**.

```bash
# 1. scaffold a compilable skeleton (structure only, no invented text)
python scripts/cli.py new --input examples/write-case/input \
                          --work /tmp/wc/src

# 2. read the generated TODOs and write the sections from material/notes.md
#    every generated section starts with:
#      % TODO: write this section from material/notes.md -> "Results"

# 3. compile, repair, audit
python scripts/cli.py run --input /tmp/wc/src --out /tmp/wc/out --work /tmp/wc/work
```

What the scaffold guarantees: a `\documentclass` taken from the project's own `.cls` when one
is supplied, a preamble that only loads packages that actually exist in the running TeX
installation (`scaffold.json` lists any it skipped), one `\input` file per section heading
found in the material, a `\label` per section, and a TODO comment naming the exact material
file and heading each section must be written from.

What it does **not** do: write prose, choose numbers, or add citations. Those are content
decisions; the skill only enforces that whatever you write compiles and is traceable (gate
G7).
