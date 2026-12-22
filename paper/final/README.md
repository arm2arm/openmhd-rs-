# OpenMHD-RS manuscript (v5)

Final LaTeX manuscript of the OpenMHD-RS methods / verification / AI-assisted-development paper,
in plain `article` format (11pt, a4paper).

## Build

```
latexmk -pdf -interaction=nonstopmode main.tex
# or: pdflatex main && bibtex main && pdflatex main && pdflatex main
```

Sources: `main.tex` + `sections/*.tex`; figures in `figures/`; bibliography in
`references.bib` and `references_kg.bib` (92 entries); `kg_keys.json` maps knowledge-graph keys
to bibliography keys. `main.pdf` is the v5 build (54 pages) and `main.bbl` its bibliography.

## Checks

After a build, run `verify_checks.py` (needs `main.log`, `main.aux`, `main.bbl`):
0 LaTeX errors, 0 undefined references/citations, 0 overfull boxes, 54 pages,
abstract 241 words, 128 labels / 71 refs / 0 missing, 92 cited keys / 92 bibitems.

`REVIEW.md` ranks the major issues and marks each fixed or open (including the two
`[TODO: ...]` items that need author input: author list/contributions and the BMFTR grant
number). `CHANGES.md` logs every change of substance, before -> after, with its section.

Note: the cosmological box runs are low-resolution demonstrations and are described as such
(see the scope caveat opening §5 and REVIEW.md issue R2); they support no clustering claim.
