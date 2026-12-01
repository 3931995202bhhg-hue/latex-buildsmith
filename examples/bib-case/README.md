# `examples/bib-case` — EXAMPLE, not a case result

The bibliography path: a manuscript with `\cite`, a `.bib` database and a `\bibliographystyle`.

```bash
python scripts/cli.py run --input examples/bib-case/input --out /tmp/bib-out --work /tmp/bib-work
```

What the driver does, in order:

1. pass 1 of the engine writes `main.aux` with the citation keys;
2. `bibtex main` runs between passes (recorded in `build.bib`: tool, exit code, output);
3. the engine runs again until `.aux`/`.bbl` hashes stop changing (gate G4);
4. `S005`/`W002` check that every `\cite` key exists in the `.bib` and that no citation stays
   undefined — an unresolved citation is a *finding*, and the skill will not invent an entry.

A minimal example run on this project: `status: success`, `build.bib.status: ok`,
`citations_missing: 0`, two passes. Numbers in the text are traced to `material/notes.md`
(82 %), the rest of the prose is matched paragraph by paragraph (`sources.paragraphs`).

The `.bib` file itself is **not** treated as prose material for paragraph grounding — a
reference database can ground a citation, not an argument.
