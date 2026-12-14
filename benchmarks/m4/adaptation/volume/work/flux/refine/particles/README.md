# Particle sampling on a fixed 8³ gas lattice

14 December 2026 UTC · [Plan and units](PLAN.md) · [Restart comparison](COMPARISON.md) · [Earlier gas and force meshes](../README.md)

**Both timestep levels passed in all 24 cases.** With a translating mesh, linear cross forces and
16³ force nodes, increasing the particle count from 512 to 4096
restores the predicted sign of the initial mesh work. The initial
rate changes from +8.422e−6 to −6.718e−5. The relative RMS nodal
potential error falls from 0.177 to 2.61e−16. The absolute total
energy drift **increases** in this example. With 512 particles, the
gas transport residual largely cancels the particle self term.

## Translating mesh with linear cross forces

The force mesh has m nodes on each side. All eight runs use the
same initial gas and end at 2H, with H = 1/256. Gravity uses the
listed interval. Each interval contains eight gas ticks with two
different cell step sizes. The last four columns show signed sums
over the full trajectory in the dimensionless units of the plan.

| m | Particles | Interval | Mesh work | Gas cross residual | Particle self residual | Total energy change |
|---:|---:|---:|---:|---:|---:|---:|
| 8 | 512 | H | +5.6493e-07 | +3.0106e-06 | -1.3254e-06 | +2.1406e-06 |
| 8 | 512 | H/2 | +5.6489e-07 | +3.0183e-06 | -1.3276e-06 | +2.1439e-06 |
| 8 | 4096 | H | +5.4343e-07 | +2.8933e-06 | +1.1592e-07 | +3.4184e-06 |
| 8 | 4096 | H/2 | +5.4340e-07 | +2.9007e-06 | +1.1451e-07 | +3.4224e-06 |
| 16 | 512 | H | +4.0614e-08 | +2.5815e-06 | -3.3723e-06 | -3.4821e-07 |
| 16 | 512 | H/2 | +4.0604e-08 | +2.5896e-06 | -3.3758e-06 | -3.4576e-07 |
| 16 | 4096 | H | -5.4140e-07 | +2.0018e-06 | -7.4583e-07 | +1.6993e-06 |
| 16 | 4096 | H/2 | -5.4141e-07 | +2.0098e-06 | -7.4788e-07 | +1.7027e-06 |

Mesh work is part of the gas cross residual. The total includes
gas self work and the particle response to the gas. At fixed m = 16
and H/2 the absolute particle self residual falls by a factor of 4.5.
The smaller cancellation raises absolute total drift by a factor of
4.9. Halving the step barely changes either result. This comparison
cannot establish spatial convergence or select a production force rule.

## Coverage and checks

The grid and particle CSV exports use `mesh_motion` for the
`fixed` or `drift` label and `motion` for signed mesh work. The
[original export](https://github.com/arm2arm/openmhd-rs-/blob/3243bf9823cd980893298de1c3fbbaebfd490fab/tests/reference/m4_face_work/71de638e05/interim/progress.csv)
used `motion` twice, so a reader keyed by column name could discard
the label. The verifier restores the old header in memory and checks
the original SHA-256 to confirm that all measurements are unchanged.

## Completed comparison

The [48 measurements](../../../../../../../../tests/reference/m4_face_work/71de638e05/measurements.csv)
include 24 controls with 512 particles and 24 runs with 4,096.
The [full replay](../../../../../../../../tests/reference/m4_face_work/71de638e05/checks.json)
verified 144 gravity intervals, all restarts and the common particle
sample at each resolution. All 24 cross-build controls matched every
physical trace byte. Runs on the same build matched the entire output
including the final digest. Keep all 12 original full-digest rejections
in the record. See [the comparison rule](COMPARISON.md).

For translating generators with spectral forces on an 8³ force grid
at H/2, raising the particle count from 512 to 4,096 reduced the gas
work residual from +0.3791 to +0.3658 in 10⁻⁶ energy units. The particle
pair term crossed zero from −1.3204 to +0.1137 and the total change
went from −0.5144 to +0.8636. At fixed 16³ force resolution with constant
reconstruction the same increase in particle count moved the total
from −11.6005 to −9.6153. The direction of change depends on the force
grid and reconstruction.

## Earlier partial result

The [interim measurements](../../../../../../../../tests/reference/m4_face_work/71de638e05/interim/progress.csv)
and [four-group replay](../../../../../../../../tests/reference/m4_face_work/71de638e05/interim/summary.txt)
cover 44 of 48 trajectories. That interim directory contains the reports
and reduced data. The parent directory now holds the full archives. Run `python3 -B benchmarks/m4/adaptation/volume/work/flux/refine/particles/interim.py`
from the repository root to verify their integrity and reconstruct
the table of measurements. The separate REANA replay read the full
traces and recomputed the force and energy checks with four workers.

The REANA build used `71de638e0501b55238540faae04c80fa9410e867`.
Formatting, strict Clippy and 54 release tests passed. The workspace
passed 937 tests with 10 ignored. The first 44 trajectories used
one executable. They included all 24 runs with 4096 particles and 20
of the 24 controls with 512 particles. The four later Slurm runs
cover both levels of the translating 512-particle spectral case at m = 8 and constant
case at m = 16. The [first ten control rejections](COMPARISON.md)
remain recorded separately. The first 20 repeat comparisons
matched every physical trace byte between releases and every output
byte within the same build.

## Full replay diagnostics

All 144 intervals increased the mass-weighted
mean of log(P/ρ^γ). The minimum change is 2.38e−6. The maximum absolute
discrepancy among the replay checks is 2.46e−13, in conservation.
The independently reconstructed particle self budget closes within
8.07e−17. These discrepancies measure agreement between calculations.
The physical energy changes are reported separately above.

For the uniform longitudinal field the largest absolute divergence
at the sampled endpoints was 1.17e−17 using the independent linear
least-squares fit, 9.45e−18 using the arithmetic face mean and
1.24e−17 using the mean of neighbor-limited reconstructions. The
last two operators sum oriented face fluxes and divide by cell volume.

Run the [complete archive verifier](catalogue.py) on both releases.
The [reproduction guide](../REPRODUCE.md#recovery-on-slurm) gives
the commands and the retained failures. Fluid-driven deformation
and collapse remain open.
