# Resolved gas and dark matter forces with the same PM modes

20 December 2026 UTC · [M4 and issue #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

## Protocol

The [independent force comparison](PLAN.md) separated the error due to
remapping from the error shared by both gas assignments. Test whether
the smoothing from depositing and gathering onto the grid explains
the latter. Preserve the existing force law, restart identity and
acceptance decisions. This is an opt-in numerical experiment.

Keep the adaptive quarter-box test, binary64 code units, periodic unit
cube, G = 1, no expansion, γ = 5/3, capped Lloyd motion, two gas
levels and three gravity levels. Replay all 19 previously measured
closing states with one and four workers. The first 8³ close is
duplicated across two trajectories. Use each original gas law
(volume CIC and transported fit) with ordinary CIC on the particles.

For each state solve the periodic Poisson equation over all integer
triples with 0 < max |kᵢ| ≤ K. Take K = 1 on all three grids and
also K = 3 on 8³ and K = 7 on 16³. Exclude every Nyquist plane.
Use both the ordinary kernel restricted to this band and the same
kernel multiplied by ∏ᵢ sinc(kᵢ/N)⁻⁴, where sinc(x) = sin(πx)/(πx)
with sinc(0) = 1. One CIC hat contributes two powers at deposit and
two more at gather. The correction describes the unaliased window.
Finite sampling, subcell phase and transported nonuniform weights can
violate that model, especially near Nyquist.

Apply the same real even multiplier to accelerations, potential,
particle diagonal subtraction and reciprocal face interactions.
Keep the gas self energy. Compare forces with the independent
continuum band sum over Voronoi volumes and point particles. Check
the compensated and raw Rust fields, potentials, deposited energy
and particle diagonal using a direct mode sum on the actual rows.
Require agreement and net force within 1e−10 in code units. Require
all native trajectory records and numerical checkpoint states to
match the earlier measurements, and require identical output on both
worker counts. Reject switching kernels during held kicks.

Report unweighted RMS acceleration error separately for gas and dark
matter and count increases as well as decreases. Count all 16 blocks
on 8³ once. Only compare errors within a fixed band. The numerical
hypothesis is that the correction reduces both species' combined-source
errors on the common band. Report each failure and check the interior
bands separately. These measurements cannot establish accuracy for
omitted modes, real-space short forces or the subsequent trajectory.
Do not use the correction for a collapse run on this evidence.

## Measurements on 20 December 2026

At solver `925537bb0d`, restricting the comparison to the same 26
nonzero modes (K = 1) gives these combined-source RMS acceleration errors
at the first close. Values use the transported gas fit and point CIC
for dark matter. The continuum reference uses the resolved Voronoi
volumes and point masses at the same instant.

| PM side | Gas, raw | Gas, compensated | Dark matter, raw | Dark matter, compensated |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 0.9314372 | 0.9113232 | 1.1594872 | 1.2796751 |
| 8 | 0.1801674 | 0.0786139 | 0.2072287 | 0.0927346 |
| 16 | 0.0750151 | 0.0267165 | 0.0983653 | 0.0301838 |

The hypothesis fails on 4³. Compensation increased the dark matter
error by 10.37% with fitted gas and by 10.22% with volume assignment.
It improved both species on 8³ and 16³ in this comparison. The first
16³ interior comparison (K = 7) still had dark matter error 7.41662
after compensation, down from 7.75114. Increasing K changes the target.

### Repeated mesh edits

On the 8³ grid each of the eight comparisons below improved at all
16 closes. The ranges give the minimum and maximum percentage reduction
in RMS acceleration error from compensation, relative to the raw
kernel with the same modes, assignment and closing state.

| K | Gas assignment | Gas reduction | Dark matter reduction |
| ---: | --- | ---: | ---: |
| 1 | Volume | 57.3–58.6% | 56.3–56.6% |
| 1 | Transported | 38.8–56.4% | 45.8–55.3% |
| 3 | Volume | 19.7–35.0% | 14.9–15.4% |
| 3 | Transported | 14.4–32.7% | 14.7–15.6% |

Each pair reproduced the same trace and checkpoint with one and four
CPUs allocated. Both launches used the serial entry point. The
environment variable alone did not enable the project’s Rayon team.
The [explicit worker test](INTERLACE.md) addresses that gap.
Stripping the additional measurements reproduced the earlier
trajectories exactly. The 8³ series started with 64 gas cells and 64
particles. It reached 61 gas cells and finished with 72. The new checkpoint payloads match the previous
ones after separately verifying the two executable digests and each
envelope. All 148 joint solves per allocation passed the direct checks.
The largest absolute discrepancy from the direct mode calculation
was below 1.43 × 10⁻¹⁴ in code units.
The much larger errors above are measured relative to a different
mass representation.

These two force laws were measured on the existing trajectory. The
original full-grid kernel continued to supply the kicks. Before using
compensation to evolve a system, test subcell translation sensitivity,
force and energy convergence under clock refinement, and agreement
with independent short-range forces. Keep the coarse failure.

### Follow-up on particle sampling

To investigate the 4³ regression, the independent
[point sampling calculation](point_sampling.py) keeps the compensated
gas assignment and the same 26 modes. Vary only the particle rows used
for both deposit and gather. Average their compensated coefficients
over the eight grids with offsets of zero or half a cell in each
direction. Check the averaged coefficients against a grid with twice
as many nodes per side, restricted to those modes. As a second control
use the exact particle phases while leaving the gas rows fixed.

| Transported gas, first close | Gas error, shifted grids | Gas error, exact particle phases | Dark matter error, shifted grids | Dark matter error, exact particle phases |
| ---: | ---: | ---: | ---: | ---: |
| 4³ | 0.0617489 | 0.0923655 | 0.0925326 | 0.0239302 |
| 8³ | 0.0263482 | 0.0211240 | 0.0301015 | 0.0116744 |
| 16³ | 0.0232405 | 0.0230468 | 0.0127476 | 0.0120736 |

With fitted gas on 4³, averaging reduced the compensated dark matter
error from 1.2796751 to 0.0925326 (92.77%). The remaining gas error
increased when switching from averaged to exact particle phases,
consistent with partial cancellation. Across the 16 closes at 8³,
averaging reduced both errors at every close for both gas assignments.
The shifted grids and exact phases are exploratory NumPy controls.
Neither supplies forces to the Rust integrator.
The [64-offset sweep](SAMPLING.md#measurements-on-20-december-2026)
found a counterexample to improvement at every grid placement and
compared the two-grid and eight-grid rules.

## Reproduction

The [solver](../../../../crates/cosmology/src/mesh/volume.rs) accepts
`map.with_band(limit, CicWindow::Raw)` or
`map.with_band(limit, CicWindow::Compensated)`. Apply it to a fresh
volume map or transported map after each geometry change. A held block
requires the same choice at every tick.

Run the locked release `adaptive-mpi` example with
`serial new owner-density-bands-live8-mixed-one FILE` and eight
PM nodes per side. Repeat with `live4` and `live16`, then use
`live8-mixed-end` for the sixteen closes. Use a fresh FILE per run.
Split stdout lines starting with `BAND ` or `MODE ` into `bands` and
the remaining lines into `ordinary`. The earlier
[paired directory layout](PLAN.md#reproduction) applies. For example
run `python3 -B replay_band.py ROOT 8 end 15` from this directory.
Use one BLAS thread for the independent NumPy calculations.

The [new archive](../../../../tests/reference/m4_adaptation/925537bb0d/bands.zip)
contains the additional measurements, native checkpoints, paired job
numbers and comparisons. The [unfiltered archive](../../../../tests/reference/m4_adaptation/76b497b565/forces.zip)
supplies the matching original frames. Run
`python3 -B test_band_archive.py -v` for standard-library checks or
`python3 -B test_band_math.py -v` for the independent analytical tests
with NumPy. To recompute a comparison from the two archives, use

```python
from pathlib import Path
from zipfile import ZipFile
from replay_band import evaluate
from point_sampling import compare_points

base = Path.cwd().parents[3] / "tests/reference/m4_adaptation"
with ZipFile(base / "76b497b565/forces.zip") as old, ZipFile(base / "925537bb0d/bands.zip") as new:
    result = evaluate(old.read("8-end.txt"), new.read("8-end.txt"), 8, "end", 15)
    print(result["bands"]["1"])
    print(compare_points(old.read("8-end.txt"), 8, "end", 15)["results"])
```
