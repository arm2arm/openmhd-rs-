# Dust in the turbulence of a self-gravitating disc with layers

**Result: [38 of 41 checks hold, three fail](#result-38-of-41-checks-hold-three-fail). The comparison stays open.**

Registered on 30 December 2026, before any height of the grains was known. The gas had been seen, see the last section.
It belongs to the open item "Stratified gravitoturbulence against Riols et al. (2017)" of the [roadmap](../../../docs/ROADMAP.md), whose second part is the dust of Riols et al. (2020).

## Question

Do grains of five sizes float as high above the midplane as in Riols, Roux, Latter & Lesur (2020), sections 3.2 and 3.3 ([arXiv:2003.01167](https://arxiv.org/abs/2003.01167))?

## Case

| | Paper | Here |
|---|---|---|
| Gas | box, cooling time 20/Ω, γ = 5/3 | as in the [test of the gas](../layer-turbulence/PROTOCOL.md): walls that reflect and no loss of mass |
| Grains | fluids without pressure, drag after Epstein with the stopping time ρₛ a / (ρ cₛ), no gravity of their own | the same |
| Force of the grains on the gas | included, "almost indiscernible" by its appendix B | left out |
| Sizes | Stokes numbers 0.16, 0.06, 0.016, 0.006 and 0.0016 in the midplane | 1/6, 1/15, 1/60, 1/150 and 1/600, as read from its Fig. 3 |
| Start of the grains | Gaussian of height 0.5 H, on Keplerian orbits, in the turbulent gas | the same |
| Lost grains | come back near the midplane, or not at all in one run | none get lost |
| Time with grains | about 150/Ω on coarse grids | 150/Ω |
| Solver of the grains | HLL | upwind, without pressure this is the same flux |

The paper does not say with which density and speed of sound a Stokes number becomes a size.
Here it is the mean of ρ cₛ in the midplane of the turbulent gas, 1.1. It comes from the pilot below and is the same for all runs.
If the paper used another value, its sizes are others. A value larger by 10% would lower the heights of the larger grains by about 5%.

The program is `crates/mhd-vector-pot/examples/layer-turbulence.rs` with the words `dust 100 1.1` and the five Stokes numbers.
The grains are in `crates/mhd-vector-pot/src/shearing/dust.rs`.

## Runs

The gas runs alone up to Ωt = 100. Then the grains join it up to Ωt = 250.
In the [runs with gas alone](../layer-turbulence/PROTOCOL.md) that have come so far, Q, the stress and the motions no longer drift after Ωt = 100.
The run with 128 x 128 x 96 cells needs more than a day on one node.

| Cells | Seeds |
|---|---|
| 64 x 64 x 64 | 2, 3 |
| 128 x 128 x 96 | 1 |

Both grids are the paper's.

## Measures

[dust.py](dust.py) computes them from the means over each plane that the run writes four times per 1/Ω. All use Ωt = 120 to 250, 130/Ω like the paper.

- The height is where the density has fallen to exp(-1/2) of that in the midplane, Eq. 23. It is measured in each record for the gas and for the grains. The mean of their ratio is Hd/Hg.
- The vertical diffusion Dz is Eq. 25, as one number for all planes within one gas height.
- The settling model is Eq. 24, Hd/Hg = (1 + St Ω fc (s + 1) Hg² / Dz)^(-1/2) with the paper's fc = 1.3 and s = 2.77.

The heights of the paper, taken from the drawing commands of its Fig. 3:

| Stokes number | 1/6 | 1/15 | 1/60 | 1/150 | 1/600 |
|---|---:|---:|---:|---:|---:|
| 64 x 64 x 64 | 0.114 | 0.159 | 0.216 | 0.261 | - |
| 128 x 128 x 96 | 0.173 | 0.273 | 0.455 | 0.577 | 0.705 |
| 256 x 256 x 96 | 0.266 | 0.366 | 0.602 | 0.727 | 0.886 |
| 512 x 512 x 128 | 0.254 | 0.386 | 0.613 | 0.761 | - |

## Limits

The paper finds that its heights grow with the grid up to 256², because coarse grids damp small motions. How much they do depends on the solver.
So a height may lie anywhere between the paper's on the same grid and its best one, with 15% to either side.

| Measure | Limit |
|---|---|
| Hd/Hg with 128 x 128 x 96 cells, five sizes | 0.147 to 0.306, 0.232 to 0.444, 0.386 to 0.705, 0.491 to 0.875, 0.599 to 1.019 |
| Hd/Hg with 64 x 64 x 64 cells, the four larger sizes, both seeds | 0.097 to 0.306, 0.135 to 0.444, 0.184 to 0.705, 0.222 to 0.875 |
| Larger grains lie lower | at every step in size, in every run |
| The finer grid lifts the grains | all of the four larger sizes, against the mean of both seeds |
| Slope of Hd/Hg from St = 1/15 to 1/6 with 128² columns. The paper has -0.35 to -0.50, theory -0.5 | -0.65 to -0.20 |
| Hd/Hg against Eq. 24 with the measured Dz of the same grains, St = 1/60 and 1/150, 128² columns | 20% |
| Change of the mass of each kind of grains | 1e-6 |
| The gas run itself | budgets of mass, momentum and energy per area 1e-10, repeated steps 5% |

Reported without a limit: Dz itself (0.013 in the paper with 512² columns), the highest concentration, and the height of the gas. The paper has 0.44 in units of a disc without gravity of its own,
and the unit here is that of the first state.

## What follows

If every limit holds, the comparison with Riols et al. (2020) can be ticked for these two grids. It says nothing about the grids with 256² and 512² columns, on which the paper bases its numbers, nor about the force of the grains on the gas.
If one fails, it stays open and no limit changes.
Paper II of Rendon Restrepo & Gressel, the third part of the roadmap item, has not been published.

## Pilots

One run with 64 x 64 x 64 cells, seed 1, with grains from Ωt = 100 and commit fc527b52f. Of its results only the gas was looked at, up to Ωt = 146:
the mean of ρ cₛ in the midplane was 1.10, with quarters of the time between 0.99 and 1.35, and the height of the gas 0.38.
The program of the runs is that of commit 167612bf5, in which the grains take half the time.

The first version of the grains stopped with an error in a small test with turbulent gas. Cells that were nearly empty next to dense ones got grains with runaway speeds.
A second one was accurate only to first order in time. Both were replaced before any run counted. The tests are in the module.

## State on 30 December 2026

Written at 18:20 UTC. None of the three runs had started, and no height of the grains has been looked at.

## Result: 38 of 41 checks hold, three fail

Written on 1 January 2027. All three runs reached Ωt = 250. No limit and no line of [dust.py](dust.py) has changed since the registration.
[check.py](check.py) compares its numbers with the limits. It was written before any height of the run with 128² columns was known.

Hd/Hg, the height of the grains over that of the gas, for Ωt = 120 to 250:

| Stokes number | 1/6 | 1/15 | 1/60 | 1/150 | 1/600 |
|---|---:|---:|---:|---:|---:|
| 128 x 128 x 96, here | 0.204 | 0.291 | 0.476 | 0.628 | 0.811 |
| 128 x 128 x 96, paper | 0.173 | 0.273 | 0.455 | 0.577 | 0.705 |
| 64 x 64 x 64, seed 2 | 0.210 | 0.245 | 0.316 | 0.369 | 0.417 |
| 64 x 64 x 64, seed 3 | 0.218 | 0.256 | 0.325 | 0.371 | 0.415 |
| 64 x 64 x 64, paper | 0.114 | 0.159 | 0.216 | 0.261 | - |

What holds:

- Every height lies inside its limits on both grids. With 128² columns they are 5 to 18% above those of the paper on the same grid.
- Larger grains lie lower at every step in size, in all three runs.
- The slope from St = 1/15 to 1/6 is -0.39. The limits are -0.65 and -0.20.
- The finer grid lifts the grains with St = 1/15, 1/60 and 1/150, by factors of 1.16, 1.49 and 1.70.
- The mass of the grains changes by less than 6e-8, the budgets of the gas by less than 1e-12. One step of 113,141 was repeated.

What fails:

| Check | Value | Limit |
|---|---:|---|
| The finer grid lifts the grains with St = 1/6 | 0.95 | above 1 |
| Hd/Hg over Eq. 24 at St = 1/60 | 0.66 | 0.80 to 1.20 |
| Hd/Hg over Eq. 24 at St = 1/150 | 0.71 | 0.80 to 1.20 |

Seen afterwards, and no reason to change a verdict:

- With 64² columns the layer of the largest grains is 0.7 cells high. The measure cannot give less than half a cell there, or Hd/Hg = 0.15, which is more than the 0.114 of the paper.
  So the coarse value is an upper bound more than a height, and the check of the two grids says little at this size. With 128² columns the layer is 1.2 cells high and the least value 0.09.
- The vertical diffusion measured from the flux of the same grains is 0.011 at St = 1/60 and 0.016 at St = 1/150. Eq. 24 would need 0.003 for the heights found. The paper has 0.013 with 512² columns.
  Either the measured diffusion does not describe how these grains settle, or the model does not hold on this grid. These runs cannot tell which.
- The heights with 128² columns still rise a little: by 13% at St = 1/6 and 6% at St = 1/150 from the first half of the time to the second.
- There is one seed with 128² columns.

Numbers: [heights.json](rows/heights.json), [checks.json](rows/checks.json). `check.py` gives the second from the first and the tables in [rows](rows/128-96-1/history.tsv).
The records `dust.bin`, from which `dust.py` gives the heights, stay with the runs, with [these checksums](rows/SHA256).
The run with 128² columns was started again before its first checkpoint and later went on from others. The 20 rows written twice agree in every digit apart from the clock.

The roadmap item on the dust stays open.
