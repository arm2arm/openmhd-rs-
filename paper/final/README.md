# OpenMHD-RS manuscript (v20, 26 December 2026)

[Read the paper](main.pdf) · [Changes](CHANGES.md) · [Open editorial items](REVIEW.md)

This 74-page methods and verification draft uses the plain LaTeX article class
(11pt, A4). The [3D wave matrix](../../benchmarks/m2/deforming-ladder/c4/README.md)
is in §3, the [magnetic timings](../../benchmarks/m2/shared-solve/README.md) in §4.1
and the [dust profiles and Voronoi sections](../../benchmarks/discs/dust-layers/README.md) in §8.4.
The cosmological boxes in §5 have no star formation. The star-forming
galaxies in §7 and the discs in §8 have no magnetic field.

## Build

```
latexmk -pdf -interaction=nonstopmode main.tex
# or: pdflatex main && bibtex main && pdflatex main && pdflatex main
```

Sources: `main.tex` + `sections/*.tex`; figures in `figures/`; bibliography in
`references.bib` and `references_kg.bib`. The build cites 110 keys. `kg_keys.json` maps knowledge-graph keys
to bibliography keys. `main.pdf` is the v20 build (74 pages) and `main.bbl` its bibliography.

Figure 34 is a schematic drawn by `figures/make_domain.py`. Figures 38 and 39 use
the original D and W generators and cell data at Ωt = 100. See the [rendering
instructions and checks](../../benchmarks/discs/dust-layers/README.md#midplane-cells-and-the-dust-column).

## Checks

After a build, run `verify_checks.py` (needs `main.log`, `main.aux`, `main.bbl`):
0 LaTeX errors, 0 undefined references/citations, 0 overfull boxes, 71 pages,
abstract 234 words, 110 cited keys / 110 bibitems.

To redraw the two updated figures from committed rows and maps, run these
commands here with NumPy and Matplotlib installed.

```sh
python3 -B -c "import sys; sys.path.insert(0, 'figures'); import make_v6; make_v6.wave_matrix()"
python3 -B figures/make_layers.py
```

The wave figure uses all 48 final field errors. The dust figure uses
`data/dust-sides.npz` and the archived gas and dust profiles. Rebuilding the maps
themselves requires the original simulation snapshots. See the [dust report](../../benchmarks/discs/dust-layers/README.md)
for the reduction and the failed width and energy checks.

The charts of version 6 come from `figures/make_v6.py`, which reads the committed result pages and
the galaxy histories in `data/`. `figures/make_galaxies.py` needs the galaxy snapshots, which are not in
the repository. `figures/make_box.py` draws the box with gas and dark matter; its maps need the states of
the run, which are not in the repository either. `figures/make_balance.py` draws the load balance
from `data/load-balance-8.npz`. `figures/make_usage.py` draws computing time and tokens per day from `data/`. `figures/make_disc.py` draws the disc of gas and dust; its maps need a snapshot of run D, which is not in the repository. `figures/make_finer_merger.py` and `figures/make_bar.py` draw the finer merger and the bars. The film stills come from `scripts/films/merger.py` and
`benchmarks/galaxy/bar/wide.py`. A two-page summary for collaborators is in [`../overview`](../overview/overview.pdf).

`REVIEW.md` ranks the major issues and marks each fixed or open (including the two
`[TODO: ...]` items that need author input: author list/contributions and the BMFTR grant
number). `CHANGES.md` logs every change of substance, before -> after, with its section.

The higher-resolution gas-only disc (B) is still running as of 26 December 2026. A resolution verdict is pending.
