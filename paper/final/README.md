# OpenMHD-RS manuscript (v14, 25 December 2026)

Final LaTeX manuscript of the OpenMHD-RS methods / verification / AI-assisted-development paper,
in plain `article` format (11pt, a4paper).

## Build

```
latexmk -pdf -interaction=nonstopmode main.tex
# or: pdflatex main && bibtex main && pdflatex main && pdflatex main
```

Sources: `main.tex` + `sections/*.tex`; figures in `figures/`; bibliography in
`references.bib` and `references_kg.bib` (107 entries); `kg_keys.json` maps knowledge-graph keys
to bibliography keys. `main.pdf` is the v14 build (67 pages) and `main.bbl` its bibliography.

## Checks

After a build, run `verify_checks.py` (needs `main.log`, `main.aux`, `main.bbl`):
0 LaTeX errors, 0 undefined references/citations, 0 overfull boxes, 67 pages,
abstract 250 words, 105 cited keys / 105 bibitems.

The charts of version 6 come from `figures/make_v6.py`, which reads the committed result pages and
the galaxy histories in `data/`. `figures/make_galaxies.py` needs the galaxy snapshots, which are not in
the repository. `figures/make_box.py` draws the box with gas and dark matter; its maps need the states of
the run, which are not in the repository either. `figures/make_balance.py` draws the load balance
from `data/load-balance-8.npz`. `figures/make_usage.py` draws computing time and tokens per day from `data/`. `figures/make_disc.py` draws the disc of gas and dust; its maps need a snapshot of run D, which is not in the repository. A two-page summary for collaborators is in [`../overview`](../overview/overview.pdf).

`REVIEW.md` ranks the major issues and marks each fixed or open (including the two
`[TODO: ...]` items that need author input: author list/contributions and the BMFTR grant
number). `CHANGES.md` logs every change of substance, before -> after, with its section.

Note: the dark matter box, the 64³ box with gas and the galaxy runs were still in progress on 24 December 2026. Their numbers are interim.
