# Which mass enters the gravitational work?

[Registered checks](PROTOCOL.md) · [Replay](REPLAY.md) ·
[REANA receipts](evidence/receipts.json)

## Moving cells

A moving Voronoi face sweeps a volume. Sampling the flux at the two
ends of a step leaves a small error in the swept volume. The gas
solver corrects that error by transferring a volume with its donor's
predicted density. Its work calculation has historically estimated
the corresponding mass from the **final** density. Compression and
mixing during the step can change that density.

The opt-in `Gas::step_with_transport_work` keeps the predicted
densities of the accepted trial for this calculation. A rejected
trial contributes nothing. It uses the same donor and signed
volume as the conservative update. Only the returned work vectors
change. The ordinary step, cosmology, magnetic and galaxy drivers
retain their existing behaviour.

## Independent check with walls

With no mass leaving the box, the change in first mass moment
minus the time-integrated momentum should equal the sum of the
work vectors. Dotting this identity with a constant acceleration
gives the corresponding work. The test uses only endpoint centres,
masses and momenta to compute its reference. The entries are the
norms of the vector residual in dimensionless mass × length units.

| Mesh | Final density | Accepted donor density |
|---|---:|---:|
| Fixed | 4.580 × 10⁻¹⁶ | 4.580 × 10⁻¹⁶ |
| Moving with collapse control | 1.296 × 10⁻⁸ | 9.348 × 10⁻¹⁶ |

The moving case passed the 10⁻¹² limit only with the accepted
density. Both versions gave identical conservative states, site
positions and volume corrections. In the periodic test 71 of 512
sites wrapped. The uniform boost changed a cell's work vector by
at most 7.43 × 10⁻¹⁹ and mass by at most 1.39 × 10⁻¹⁷. The three
in-process ranks reproduced serial states, positions and work
vectors exactly. Live MPI remains untested for this diagnostic.

Both new tests are in `crates/galaxy-sim/src/gas.rs`. At
`5f3448e26` REANA passed formatting, workspace Clippy with all
targets and features, and all 23 gas unit tests. It compiled
124 workspace test executables. The complete workspace run
predates this change.

## One shared cosmological step

At z = 1.5 the corrected transfer has a small immediate effect
on the measured work. This comparison uses the [two original
nonradiative boxes](../../README.md), 50 comoving Mpc/h on a side,
with a shared gravity clock. The instrumented build passed all
eight dark ID tests. Each REANA run verified the initial and
restart pairs, restored without altering any file and took one
accepted step with one gas substep. Both gas calculations used
the same input and acceleration and returned identical sites
and conserved states. Only the default work entered the continuing
state. Neither case retried a step. Relative gas mass changes
were at most 2.23 × 10⁻¹⁶.

| Gas cells | Step | Final scale factor | Absolute change / absolute default work | Absolute change / opening heat | Signed change / opening heat |
|---|---:|---:|---:|---:|---:|
| [32³](evidence/step-32.json) | 519 → 520 | 0.400802 | 6.168 × 10⁻⁶ | 1.897 × 10⁻⁷ | −6.484 × 10⁻⁸ |
| [64³](evidence/step-64.json) | 964 → 965 | 0.400448 | 3.768 × 10⁻⁶ | 2.813 × 10⁻⁸ | −1.586 × 10⁻⁸ |

For each cell take the difference between the two work values.
The absolute columns sum magnitudes before division, so opposite
signs cannot hide a local difference. The signed column sums
candidate minus default. All ratios use the same scaled energy
units. The steps span different intervals in scale factor.

The first-moment check establishes a consistency improvement.
These two steps provide little evidence that the volume correction
accounts for the [inner gas excess](../../PROFILES.md). The [MPI replay](mpi/README.md) measured the local differences
inside eight matched haloes with one, three and eight processes.
Cumulative effects remain unmeasured. The [omission experiment](../README.md) removed the
entire transport work and failed the energy checks. Keep the
existing cosmology driver and the C2 limits unchanged.
