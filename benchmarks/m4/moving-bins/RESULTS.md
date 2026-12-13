# Moving Voronoi cells and individual timesteps

13 December 2026 UTC · [Method](METHOD.md) · [Registered tests](README.md) · [Roadmap](../../../docs/ROADMAP.md)

The Rust library at `330acffa06` advances periodic 3D total-energy
MHD with changing cell volumes and up to four gas clocks. The
[16-case REANA comparison](../../../tests/reference/m4_moving_bins/330acffa06/refine.json)
passed **25/25** checks. The [irregular generator comparison](../../../tests/reference/m4_moving_bins/d3ab12e5b1/irregular.json)
and [gravity window](../../../tests/reference/m4_moving_bins/330acffa06/gravity.json)
each passed **7/7**. The irregular example added by `d3ab12e5b1`
uses the same solver source. All tests use binary64 and periodic
boundaries. See the registration for the initial conditions, EOS and
units of each problem.

## Where the mesh moves

![Eight measured Voronoi planes, generator positions, density changes and changes in cell volume](../../../docs/images/moving-bins.png)

At t = 1/16, the two densest planes of the 8³ automatic-CFL gas case
had density 1.120 and cell volumes 7.61% below their initial values.
The [profile](../../../tests/reference/m4_moving_bins/330acffa06/profile.json)
uses the actual moving generators. The reducer reconstructs their
periodic bisectors and checks the reported centroids and volumes of
all 512 cells. The plane constraint preserves the symmetry of the
experiment. The number of cells stays constant. During each of 19
mixed intervals 384 cells closed twice while 128 closed once. All
512 closed together in the last, shorter interval.

A separate 4³ irregular test gave each generator its own velocity in
three dimensions. Four mixed intervals used 32 slow and 32 fast
owners. The resulting 1,200 cross-bin exchanges left no outstanding
flux at the endpoint. Across the four displacements the largest
coordinate residual against the measured velocity was 5.55e−17 box
widths. The Lloyd correction reached its 0.1 sound-speed limit.
Maximum changes in volume, density and magnetic component were
4.47e−8, 2.12e−6 and 4.21e−7. Relative mean-field error stayed
below 2.43e−16. The short endpoint t = 2⁻¹⁸ exercises smooth
nonseparable motion within one certified topology. It gives little
information about accumulated error through neighbour changes.

## Which clocks were tested

The four-level uniform-flow test used 128 cells on each of the
1, 2, 4 and 8 step schedules in every macro interval. Over eight
intervals it recorded 15,360 cell updates and 14,336 cross-bin
face exchanges. Maximum primitive and field error was 3.11e−15.
Over all 16 cases the largest normalized conservation error was
1.24e−14, maximum corrected relative volume residual 6.95e−14
and maximum projection residual 1.00e−11, rounded up. No stage lost
positive density or pressure.

For the oblique wave at 8³ the reference used 128 synchronous
intervals. Each trial kept the same prescribed trajectories, spatial
operators, owner split and end time 1/128. The table gives
volume-weighted mean absolute errors, using vector norms for v and B.

| Mixed intervals | Density | Pressure | Velocity | Magnetic field |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 9.560e−8 | 1.191e−7 | 3.402e−7 | 4.723e−7 |
| 16 | 2.368e−8 | 2.949e−8 | 8.361e−8 | 1.164e−7 |
| 32 | 5.836e−9 | 7.302e−9 | 1.983e−8 | 2.794e−8 |
| Order, first halving | 2.013 | 2.013 | 2.025 | 2.021 |
| Order, second halving | 2.021 | 2.014 | 2.076 | 2.058 |

The smallest order exceeds the registered 1.8. This measures temporal
convergence for a prescribed deforming wave. The velocity law selected
by the fluid needs its own time refinement. At eight intervals the
largest mixed versus equal-clock differences were 8.03e−8 for the
compressive gas and 6.17e−7 for the wave. The maximum component change
after undoing the uniform boost was 7.44e−15 across the three 8³
pairs. The irregular pair agreed within 8.89e−16 across five frames.
The three regular cases and the irregular case each reproduced their
complete numerical streams after a restart with pending flux.

### Magnetic divergence

These are volume-weighted RMS values in code units at the last
synchronized state. The three diagnostics use the trace of the linear
least-squares gradient, the oriented sum of the arithmetic face means
divided by cell volume, and the same sum with limited reconstructed
face values. They measure different discrete operators.

| Mixed case | Least squares | Face mean | Limited face |
| --- | ---: | ---: | ---: |
| Uniform, four levels | 0 | 1.25e−16 | 1.25e−16 |
| Moving gas | 2.40e−18 | 1.95e−18 | 2.81e−18 |
| Oblique wave, eight intervals | 0.04556 | 0.04556 | 0.09741 |
| Irregular 3D | 1.16e−7 | 2.01e−7 | 1.96e−7 |
| Gas with gravity | 6.83e−7 | 6.83e−7 | 3.07e−6 |

The coarse wave has appreciable discrete divergence. Time refinement
against the same spatial stencil cannot establish spatial convergence
or an exactly divergence-free magnetic field.

## Self-gravity

The 8³ magnetized gas blob used four kick-drift-kick intervals with
eight PM force calls on the endpoint masses and centroids. Gas cells
subcycled between the kicks. Mean inward speed reached 0.00324960
versus less than 4e−23 in magnitude with force disabled. Relative
volume spread grew to 1.24427e−4. Equal and mixed hydro clocks
differed by at most 2.30e−11 across inward speed, central mass and
volume spread. The mixed work residual was 4.69e−17 and the budget
error including work was 5.63e−15. Restart after the second interval
reproduced the output and final checkpoint digest. This checks the
source update on moving gas with a shared force cadence. The test
contains no dark matter, expansion or collapse to a resolved core.

## MPI and work

[Newton job 1728](../../../tests/reference/m4_moving_bins/330acffa06/newton-1728.json)
used 48 cores on each of two nodes. All four 96-rank trajectories
matched the same executable's serial checkpoints byte for byte.
Four ranks with 24 threads wrote the two mixed checkpoints with
128 wave and 256 gas owners holding flux. Both resumed with 96
single-threaded ranks. Slurm warned about the 24-thread step request
inside a single-threaded task allocation. The recorded CPU masks
passed the nonoverlap and coverage checks. Maximum normalized
budget error was 8.78e−15.

Each equal-clock run evaluated 6,144 rank-owned faces. Each mixed
run evaluated 12,288, with 112–152 per rank. Peano–Hilbert ownership
covers the distributed face evaluations. All ranks still hold the
state and perform geometry, velocity selection, reconstruction and
projection. The small test measures reproducibility and actual work.
It does not measure large-box scalability.

The zero-field unit comparison at 4³ reduced serial Riemann solves
from 768 to 496 on a prescribed path. On the plane-constrained path
it used 576 instead of 768 plus the same 192 restaging solves in
both runs. It retained every checkpoint byte. Magnetic states still
require full induction work. Keep the [earlier matched-cost result](../drift-steps/README.md#measured-cost-at-comparable-accuracy)
open until the magnetized solver wins at equal accuracy.

## Build history and replay

* The [initial test failure](../../../tests/reference/m4_moving_bins/a0a4da8027/failed-preflight.json)
  exposed transverse pressure imbalance on a plane-constrained mesh.
  The implementation now posts the plane fluxes at the finest common
  rate. Cells still consume those contributions on their own clocks.
* The [first comparison](../../../tests/reference/m4_moving_bins/de9d7a3a59/short.json)
  passed 20/21. Its periodic seam violated the requested bin pattern.
  Mirroring the assignment exercised all four levels with the existing
  2:1 limiter and the original tolerance.
* The first release launchers at [dd981fad88](../../../tests/reference/m4_moving_bins/dd981fad88/failed-preflight.json)
  and [330acffa06](../../../tests/reference/m4_moving_bins/330acffa06/failed-preflight.json)
  requested two gas checks but omitted the flag to run the ignored
  one. Both workflows stopped. The new launchers included that test
  before starting the physical cases on each unchanged source.
* Before and after the zero-field optimization, all 16 [earlier traces](../../../tests/reference/m4_moving_bins/dd981fad88/refine.json)
  matched the final hashes and all [gravity measurements](../../../tests/reference/m4_moving_bins/dd981fad88/gravity.json)
  agreed exactly. Checkpoints include the binary fingerprint.
* The [final library receipts](../../../tests/reference/m4_moving_bins/330acffa06/checks.json)
  cover 862 workspace tests, all ten ignored geometry tests in their
  own workflows, 23 standalone MPI tests, 17 release scheduler tests,
  two gas-kick tests, a debug restart, formatting and strict Clippy.
  The suites overlap. The [irregular example](../../../tests/reference/m4_moving_bins/d3ab12e5b1/checks.json)
  also passed both targeted tests.

The full export checks source revisions, executable and math-library
hashes, arguments and workflow outputs. The following commands replay
the numerical streams from the repository root with Python and NumPy.
The first command should recover the original failed check.

```sh
p=benchmarks/m4/moving-bins
r=tests/reference/m4_moving_bins
python3 -B "$p/archive.py" "$r/de9d7a3a59" short
python3 -B "$p/archive.py" "$r/330acffa06" refine
python3 -B "$p/review_irregular.py" "$r/d3ab12e5b1"
python3 -B "$p/review_blob.py" "$r/330acffa06/gravity.json"
```

The next physical gates are deformation through repeated topology
events, full-period spatial and temporal refinement on irregular
meshes, and matched-cost magnetic runs. Conservative insertion and
removal, independent gravity clocks, distributed cell storage and the
adaptive 64³ gas plus 64³ particle box remain separate work.
