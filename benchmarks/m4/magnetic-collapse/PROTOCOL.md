# Collapse of a magnetised slab

`openmhd-magnetic-collapse-v1`, registered 24 December 2026 before any 32³ run.
All results at 8³ and 16³ were seen before (see the last section). It addresses
the collapse part of the open M4 item "MRI and magnetic collapse cases with
necessary boundary physics".

## Problem

Gas of mean density one in a periodic unit box, G = 1, without particles. Its
contrast starts at 0.1 along x and grows under its own gravity. The squared
speed of the compressive wave without gravity is 0.075. Half of it comes from
the gas pressure and half from a uniform field across x, along (0, 1, 1), which
is frozen into the gas. The Jeans length
of the magnetised gas, 0.485 at the mean density, is about half the box. All gas also moves with (1, 0.5, −0.25).

At t = 0.735 the slab has 3.28 times the mean density, and the field in it has
grown by the same factor. The motion is one-dimensional, periodic and has no
shock, so a Lagrangian calculation with 144 labels gives the reference
([code](../../../crates/cosmology/examples/jeans_wave/plane.rs)). The
largest Fourier coefficient in the last quarter of its displacement series stays
below 1e-9.

## Method

The program and the rules for splitting and merging are those of
[jeans-refinement](../jeans-refinement/PROTOCOL.md). Differences:

- Gravity uses 10N intervals.
- In each interval all cells take 2, 4 or 8 equal steps: the fewest that stay
  within 0.7 of the stability limit.
- `flow`: the mesh follows the gas. `kept` has no splits and merges.

      jeans-refinement collapse N flow adaptive|kept 10N 3 THREADS

## Limits

`flow adaptive` at 8³, 16³ and 32³, and `flow kept` at 32³.

| Check | Limit |
| --- | --- |
| Gas density, velocity and pressure, and magnetic field: L1 difference from the reference over the L1 size of its wave, at the end | order ≥ 1.8 (least-squares slope) and ≤ 3% at 32³, each |
| The same errors over those of `kept` at 32³ | ≤ 1.10 |
| Change of the total energy over the change of the potential energy, at 32³ | ≤ 1% |
| Smallest P/ρ^γ of any cell over its uniform start, at 32³ | ≥ 0.7 |
| Edits are sustained, at each N | splits in every quarter of the run, merges in the second half |
| Total momentum and mass over the mass, and volume defect | ≤ 1e-12 |
| Solver residual | ≤ 1e-9 |
| Density and pressure, edits included | positive |

**Steps.** `flow adaptive` at 16³ with 20N intervals: each error changes by at
most 10%.

`summary.py` applies these limits. A failed limit stays failed.

## Known failures outside these limits

- **Higher contrast.** Trials to 5 times the mean density (t = 0.84) at
  `c7086f1f` stopped with a negative density or pressure: `flow adaptive` at 16³ after
  t = 0.814, and `through adaptive` at 8³ after t = 0.805. `flow kept` reached the end at 8³ and
  16³, with density errors of 31.3% and 10.6%. The infalling gas has about 13
  times more kinetic than thermal energy, so a small error of the total energy exhausts the
  pressure. P/ρ^γ falls on kept meshes too. The remedy in use elsewhere, an
  evolved entropy, exists here only for fixed and rigid meshes without gravity.
- **Gas streaming through a mesh almost at rest** (`through`), at about six
  times its sound speed: the density error with a kept mesh is 41.6% at 8³ and 17.4% at 16³,
  order 1.26, and the smallest P/ρ^γ falls from 0.62 to 0.52. This case is not
  qualified.

## What a pass would not show

- Collapse in three dimensions, rotation, field lines along the collapse,
  shocks, cooling or sink particles.
- Individual clocks together with the collapse.
- Distributed memory. Every process holds the whole mesh.

## Trials before registration

Revision `37641f06`. The limits were chosen after these runs. The 32³ runs use
the same program.

| Sites | Mesh | N | Intervals | Density | Velocity | Pressure | Field | Energy | Least entropy | Splits | Merges | Cells | Steps |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| flow | adaptive | 8 | 80 | 24.896% | 14.812% | 29.571% | 24.265% | 5.713% | 0.795 | 186 | 72 | 626 | 160 |
| flow | adaptive | 16 | 160 | 6.579% | 3.406% | 8.321% | 6.567% | 0.144% | 0.837 | 1517 | 148 | 5465 | 322 |
| flow | kept | 8 | 80 | 25.883% | 15.493% | 28.987% | 25.577% | 5.334% | 0.879 | 0 | 0 | 512 | 160 |
| flow | kept | 16 | 160 | 6.662% | 3.471% | 8.189% | 6.694% | 0.080% | 0.877 | 0 | 0 | 4096 | 320 |
| through | adaptive | 8 | 80 | 38.070% | 22.037% | 40.636% | 36.494% | 6.402% | 0.630 | 435 | 302 | 645 | 320 |
| through | kept | 8 | 80 | 41.587% | 24.890% | 44.520% | 41.096% | 9.590% | 0.621 | 0 | 0 | 512 | 320 |
| through | kept | 16 | 160 | 17.376% | 6.763% | 18.391% | 17.027% | 1.789% | 0.517 | 0 | 0 | 4096 | 640 |
