# Which energy can the native gas use?

[Protocol](PROTOCOL.md) · [Cross-check](evidence/balance.json) ·
[Replay](REPLAY.md) · [Native trajectories](../README.md)

**At z = 10, 98.98% of the fine grid’s negative deferred work
lies in cool, diffuse gas.** The source-free energy checks pass.
The fine-grid mean temperature in AREPO is still 24.72% below the
OpenMHD value. A later comparison can test dark membership with the
conditions in the final section. The thermal disagreement
precludes a claim of physical agreement.

## Read the two energy fields separately

For these binary64 snapshots put Kgas = |p|²/(2m), U = E − Kgas
and D = tracer 2. U sets the pressure P = (γ − 1) U / V. D is a
**signed deferred work** quantity. It contributes to the energy
account and is advected with the flow. It cannot be added to U to
estimate a new pressure. Doing so would remove thermal energy from
many cells whose saved pressure is positive.

The driver used the `8f1bc4620` Rust release at both resolutions.
Inspect the specific source at that revision, since the ID-bearing
release need not be an ancestor of this analysis. The earlier
[native protocol](../PROTOCOL.md) described the C2 thermal safeguard
as a floor. The distinction matters for this diagnosis.

* `crates/galaxy-sim/src/gas.rs`, `Gas::new`, `Gas::primitive` and
  `Gas::sort_heat`. The two explicit thermal floor values are zero.
  The dual-energy rule computes a candidate U + D and an independent
  entropy estimate Uₛ = S(m/V)^(γ−1)/(γ−1) with S the fourth tracer.
  A candidate must exceed the uncertainty estimate based on local
  velocity slopes. In cold gas it must also exceed Uₛ. Otherwise
  the step uses Uₛ. The difference stays in D so the sum of heat
  and deferred work is unchanged by that operation.
* `crates/galaxy-sim/src/cosmic.rs`, `Universe::advance_to` and
  `Universe::flow`. The cold threshold uses the opening scale factor
  and the driver sets a neutral-equivalent 10⁴ K in
  `crates/galaxy-sim/examples/cosmic-box.rs`. After each gas update,
  the driver **adds work on mass transported between cells** to D
  using the gravity field and the mass displacement. Gas kicks leave
  thermal energy unchanged to roundoff.
* `Universe::energy`, `Universe::released_now` and the driver's
  history writer. The conserved sum under test is U + D + Kgas +
  Kdark + released, with released the accumulated integral of a dW.
  The potential energy is already represented through that integral.
  The initial gas temperature varies adiabatically with density.
  Neither trajectory includes cooling, ionization feedback or a UV
  background. The gravitational and hydro steps are the original
  shared-clock C2 evolution.

This ordering explains why signed work can be present at a saved
epoch even when S and U agree exactly. Reconstructing U from S checks
the stored variables. The snapshots lack the substep slopes, incoming
D, advective fluxes and mass displacements needed to attribute a
particular cell's D to either operation. The [older work-term
experiment](../../../../../../gas-box/angle/heat/README.md) used a
different motion. Its comparison cannot determine that split here.

## Measurements

The [32³](evidence/initial-32.json) and [64³](evidence/initial-64.json)
original thermal energies agree with the driver's adiabatic starting
profile to maximum relative errors of 3.9 × 10⁻¹² and 5.4 × 10⁻¹².
The opening files have zero deferred work. All later states are
unrefined and periodic in 50 comoving Mpc/h, γ = 5/3, h = 0.678,
Ωm = 0.308 and Ωb = 0.0482. Supercomoving energies are in
10¹⁰ solar masses/h times (km/s)², using canonical velocities.
For physical heat divide by a². No density or pressure floors were
applied by the observer.

### How to read the diagnostic

The two energy baselines answer slightly different questions. One
starts at the exact z = 63 opening. The second follows the original
[C2 judge](../../../../../../gas-box/judge.py) and begins with the
first printed history row. For these restarts the rows start after
the opening. We recover gas kinetic energy from momentum, recompute
dark kinetic energy from all original particles and verify the
recorded energy components against the printed history, including
the integrated gravitational term. This checks the inventory and
its time difference. It does not independently reconstruct the
gravity field at every intervening step.

For phase counts use neutral-equivalent temperatures with μ = 1.22
and density relative to the instantaneous box gas mean. Each share
of negative work sums max(−D, 0) in that selection and divides by
the same quantity over the entire box. No positive cell can hide
a negative tail. The spatial concentration measures partition
periodic gas centroids into octants. For the upper tail, rank by
negative work per unit mass and split the boundary cell so the
selected gas is exactly 1% by mass.

The local reference cohort comes from the sole [007 match](../evidence/target-7.json)
at the higher mass cut, verified at both nominal and strict floors.
Select these 121 or 939 original IDs in each early **native** state.
Take the union of balls of one initial spacing around those dark
particles and count gas centroids within it once. Two independent
distance queries, periodic and explicitly tiled, must agree. The
radius differs by a factor of two in comoving length between grids.
The spheres identify an environment of a fixed set of dark IDs.
They cannot establish gas ancestry, the native descendant or the
future baryonic response.

### Energy closure and sensitivity to the normalization

In the table ΔL is the signed change from the true opening and
K is gas plus dark kinetic energy at that epoch. The judge column
uses the absolute error with its step-3 log baseline. The last
column removes D only in the accounting of the same state.

| Grid, z | D / U | ΔL / K | Judge error / K | ΔL / U | ΔL / K omitting D |
| --- | ---: | ---: | ---: | ---: | ---: |
| [32³, 20](evidence/box-0-32.json) | −1.681 | −0.07452% | 0.07461% | −64.37% | +0.1201% |
| [32³, 10](evidence/box-1-32.json) | −1.962 | −0.05652% | 0.05653% | −53.83% | +0.1495% |
| [64³, 20](evidence/box-0-64.json) | −1.676 | +0.02318% | 0.02279% | +30.61% | +0.1501% |
| [64³, 10](evidence/box-1-64.json) | −1.728 | +0.000313% | 0.000257% | +0.380% | +0.1426% |

All four errors are small relative to K. At 32³ and in the earlier
64³ state the same error is appreciable when measured against heat.
This ratio does not assign the error to the gas. Omitting D would
even change the sign of the apparent error at 32³. It would also
leave all four numbers below the original 2% scale. That check alone
has little sensitivity to the energy of cold gas in this interval.

Each saved pressure is positive. Reconstructing U from entropy gives
a maximum discrepancy of 3.54 × 10⁻¹⁶ relative to |E| + Kgas + Uₛ,
or 9.57 × 10⁻¹⁰ relative to the small thermal energy itself. The
independent mass and volume sums recover the opening values and
the periodic cube to the reported precision. The largest saved net
momentum component is below 4.1 × 10⁻¹² of the summed momentum
magnitudes. The maximum partition error is 2.04 × 10⁻¹⁴. These are
consistency checks on the recorded state. They leave the accuracy
of its temperature open.

### Where does negative work sit?

Cool, diffuse gas here means T below 10⁴ K **and** density below
ten times the mean. It contains at least 98.97% of the negative
work. The largest octant contains at most 14.71%. There is a tail,
but the 1% of gas mass with the most negative work per mass accounts
for only 8.82% to 10.92% of negative work. The concentration is
primarily by gas phase and spans the volume.

| Grid, z | Cool, diffuse mass | Its negative work share | Largest octant share | Largest 1% share | Gas mass with U + D ≤ 0 | Its heat share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32³, 20 | 86.82% | 99.998% | 14.21% | 9.10% | 53.35% | 1.35% |
| 32³, 10 | 78.39% | 99.889% | 14.71% | 8.82% | 55.85% | 2.11% |
| 64³, 20 | 93.39% | 99.999% | 13.27% | 9.26% | 52.96% | 1.89% |
| 64³, 10 | 82.85% | 98.976% | 14.25% | 10.92% | 54.79% | 3.01% |

At 64³, z = 10, cells at or above ten times the mean density carry
0.237% of the negative work. Gas below mean density carries 39.15%.
Cells with U + D ≤ 0 hold 99.63% of the negative work but just
3.01% of thermal energy. That separation explains why a mass-weighted
mean temperature and a test of the cold gas can give different
impressions. Pressure everywhere uses U. In particular these results
supply no reason to replace U by U + D when evaluating pressure
or to suppress the work on transported mass.

| Grid, z | Box gas mass near the 007 dark cohort | Share of box negative work | Share of box heat | Negative work per mass / box mean |
| --- | ---: | ---: | ---: | ---: |
| 32³, 20 | 0.760% | 0.827% | 0.930% | 1.088 |
| 32³, 10 | 0.688% | 1.000% | 1.061% | 1.453 |
| 64³, 20 | 0.576% | 0.727% | 0.877% | 1.262 |
| 64³, 10 | 0.546% | 0.871% | 1.203% | 1.596 |

This neighbourhood carries above-average negative work per unit
mass at both epochs. Its small share of the total rules out this
one region as the main contributor to the box sum. It does not rule
out a local effect on later infall.

### Comparing the stored heat to AREPO

For this comparison only, apply the existing mean-temperature
convention with μ = 0.588 to both states. This proxy measures
specific heat in physical units. The constant composition does
not measure the ionization state. The ratio is independent of the
shared μ. Each comparison uses its actual output clock within
|Δ ln a| ≤ 0.005, without temporal interpolation or gas ID matching.

| Grid, z | OpenMHD mean (K) | AREPO mean (K) | AREPO / OpenMHD − 1 |
| --- | ---: | ---: | ---: |
| [32³, 20](evidence/reference-0-32.json) | 1,666.90 | 458.38 | −72.50% |
| [32³, 10](evidence/reference-1-32.json) | 2,892.97 | 1,929.81 | −33.29% |
| [64³, 20](evidence/reference-0-64.json) | 1,170.47 | 344.61 | −70.56% |
| [64³, 10](evidence/reference-1-64.json) | 2,467.92 | 1,857.88 | −24.72% |

Both fine-grid differences exceed the 10% warning scale. The
[registered AREPO limit](../../../../../../gas-box/arepo/PROTOCOL.md)
applies only at z = 0 on the fine grid. Its existing
[5/7 result](../../../../../../gas-box/arepo/README.md) and the
[shock discrepancies](../../../../../../gas-box/shock/STACKS.md)
remain. These snapshots cannot determine how much of the temperature
difference comes from entropy recovery, the gravity terms or other
differences in the methods.

## Decision for a = 0.4

**All four states pass the preregistered checks for planning a
source-free dark matter membership comparison.** The checks require
positive states, independent entropy and partition closure, exact
opening, snapshot, permutation and phase digests, no retries and
paired restart equality. Both energy residuals must stay within 2%
of total kinetic energy, momentum within 10⁻⁶ of the summed norms,
gas mass within 10⁻¹⁰ and volume within 10⁻⁹. The reference already
contains eligible matches under both cuts at 007. The
[estimated remaining cost](../README.md#cost-to-reach-the-next-target)
is 262 and 3,118 seconds of source-free evolution. **No extension
or active C3 run was launched.**

For a subsequent registered diagnostic, repeat these integrity and
conservation checks at each archived endpoint, including a = 0.4.
Retain the original 0.005 log-time tolerance, both mass floors and
reciprocal majority rule. Require the exact dark companion for every
new output and restart. An eligible native roster must be established
independently. The reference alone cannot supply it. Report any empty
sample or mismatch. Dark membership and trajectory differences can
be measured under these conditions even while the thermal discrepancy
remains. Gas affects gravity, so this is a comparison of the two
calculations with their documented limitations.

The stronger claim of **physical agreement in gas or galaxy evolution**
remains unsupported. It needs the existing thermal and shock controls
and a justified history for cooling and ionization through the early
intervals. A C3 study also needs dark identity through its own later
sorts and restarts, and independent source, budget and timestep checks.
The zero-duration import at z = 10 supplies none of that evolution.

Fourteen independent REANA jobs completed. Three controls preceded
the ten data measurements and one final cross-check. All input hashes,
commands, workflow specifications and output digests were verified.
No solver changes, new builds or full Rust workspace tests were made.
