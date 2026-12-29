# OpenMHD-RS manuscript (v25, 27 December 2026)

[Read the paper](main.pdf) · [Changes](CHANGES.md) · [Open editorial items](REVIEW.md)

This 91-page methods and verification draft uses the plain LaTeX article class
(11pt, A4). The [3D wave matrix](../../benchmarks/m2/deforming-ladder/c4/README.md)
is in §3, the [comparison with GADGET-4](../../benchmarks/cosmology/nonlinear-clock/MATCHED.md) in §3.7, the [magnetic timings](../../benchmarks/m2/shared-solve/README.md) in §4.1
and the [dust profiles and Voronoi sections](../../benchmarks/discs/dust-layers/README.md) in §8.4.
The three large gas boxes in §5 have no star formation. The separate
[expanding-box controls](../../benchmarks/cosmology/k08/README.md) in §5.5 use manufactured gas,
new stars and a black hole. Section 7.7 analyses the
[orbits in the bars](../../benchmarks/galaxy/bar/README.md#orbits). Sections 7.8–7.9 measure [flow above a barred
disc](../../benchmarks/galaxy/stellar-winds/README.md) at the original and
[fivefold sampling](../../benchmarks/galaxy/stellar-winds/fivefold/README.md)
and follow the original pair's light through dust to a mock Hubble detector. The star-forming galaxies
in §7 and the discs in §8 have no magnetic field. The independent
[magnetic box](../../benchmarks/discs/magnetic-disc/RECOVERY.md) in §3.8
tests linear growth, heat accounting and nonlinear transport. The
[stratified gas](../../benchmarks/discs/stratified-magnetic/README.md) in
§3.9 adds vacuum self-gravity, reflecting vertical-field walls, a
linear MRI eigenmode and a short 3D cooling comparison on five grids.
Table 21 includes the completed fine gas disc, and Table 23 compares two
normalisations of the [vertical profile](../../benchmarks/discs/vertical-equilibrium/README.md).

The development record in §9 and Appendix E uses [8ed8270a](https://github.com/arm2arm/openmhd-rs-/tree/8ed8270a9ae947f515d785060a74e11124b1068a).
Table 28 counts 118 of 142 roadmap items at that cutoff and 132 on
27 December (`data/roadmap.json`). The usage counters end at 21:00 UTC on
27 December (`data/usage.json`). Computing time ends on the morning of 25 December.

## Build

```
latexmk -pdf -interaction=nonstopmode main.tex
# or: pdflatex main && bibtex main && pdflatex main && pdflatex main
```

Sources: `main.tex` + `sections/*.tex`; figures in `figures/`; bibliography in
`references.bib` and `references_kg.bib`. The build cites 134 keys. `kg_keys.json` maps knowledge-graph keys
to bibliography keys. `main.pdf` is the v25 build (91 pages) and `main.bbl` its bibliography.

Figures 40–42 use the checked-in linear-map reductions and previews in
[`stellar-winds`](../../benchmarks/galaxy/stellar-winds/README.md#from-stellar-spectra-to-camera-images).
Build from this checkout so LaTeX can read the original figures there.
Use `python3 -B data/update_starlight.py --check` to compare Tables 18 and
19 against all four wind histories and the two transfer records. Omit
`--check` to update the marked rows.

Figure 43 is a schematic drawn by `figures/make_domain.py`. Figures 47 and 48 use
the original D and W generators and cell data at Ωt = 100. See the [rendering
instructions and checks](../../benchmarks/discs/dust-layers/README.md#midplane-cells-and-the-dust-column).

Rebuild the MRI table and figures from this directory. The table
uses Python 3 and the plots also require NumPy and Matplotlib.

```sh
python3 -B ../../benchmarks/discs/magnetic-disc/tables.py paper > data/mri-transport.tex
python3 -B ../../benchmarks/discs/magnetic-disc/comparison.py figures/v22_compare.pdf
python3 -B ../../benchmarks/discs/stratified-magnetic/plot.py figures/v22_layer.pdf
python3 -B ../../benchmarks/discs/stratified-magnetic/plot_refinement.py figures/v22_response.pdf
```

## Checks

After a build, run `verify_checks.py` (needs `main.log`, `main.aux`, `main.bbl`):
0 LaTeX errors, 0 undefined references/citations, 0 overfull boxes, 91 pages,
abstract 249 words, 134 cited keys / 134 bibitems.

Check the six development tables and lists with the standard library.
Omit `--check` to regenerate the marked sections from the archived record.
The figure commands use NumPy and Matplotlib.

```sh
python3 -B data/update_record.py --check
python3 -B data/update_gravity.py --check
python3 -B data/update_orbits.py --check
python3 -B figures/make_orbits.py
python3 -B figures/make_usage.py
python3 -B -c "import sys; sys.path.insert(0, 'figures'); import make_disc; make_disc.curves('../../benchmarks/discs/gravitoturbulence/rows', 'figures/v21_disc_curves.pdf')"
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

The [28 December internal review draft](../overview.pdf) covers the evidence,
open problems and proposed priorities for manuscript v25. Its
[LaTeX source](../overview.tex) records the scope of the review. For later
MPI timings, see the [scaling measurements](../../benchmarks/m2/shared-solve/README.md#fewer-processes-with-more-threads).

`REVIEW.md` ranks the major issues and marks each fixed or open (including the two
`[TODO: ...]` items that need author input: author list/contributions and the BMFTR grant
number). `CHANGES.md` logs every change of substance, before -> after, with its section.
