# Where is the signed work at the early native checkpoints?

Frozen on 30 December 2026 after the [identity runs](../README.md)
at `6f10d7055`. The negative global sums already exceed the recovered
heat on both resolutions at z = 20 and 10. The early AREPO dark
coordinates and complete 007 host roster are known. No new regional
or energy comparisons have been made. This is a read-only diagnostic
of the actual unrefined, source-free trajectories. Do not start an
extension or any C3 physics under this protocol.

## Definitions

Use binary64 and the exact opening files at z = 63, all four early
native files with their companions and all four corresponding AREPO
reference files. Require the previous digests, build, clocks and ID
checks. Box width is 50 comoving Mpc/h, periodic, γ = 5/3, h = 0.678,
Ωm = 0.308 and Ωb = 0.0482. Use 10¹⁰ solar masses/h, canonical km/s
and supercomoving energies. For a gas cell compute

* U = E − |p|²/(2m), the thermal energy used by pressure.
* D = tracer 2, the signed work carried separately. Sum positive work
  and the magnitude of negative work separately. The absolute inventory
  is their sum. Report the fractions of cells, mass, volume and heat
  for which U + D ≤ 0. This last quantity is a diagnostic only.
* S = tracer 3 and Uₛ = S(m/V)^(γ−1)/(γ−1) reconstruct the heat from
  advected entropy. Compare cell by cell. Thermal energy at the opening
  should agree with the driver’s uniform specific entropy and the
  adiabatic density dependence. For subsequent states compare to this
  adiabatic scale descriptively. A cosmological box may have shocks.
* For the 10⁴ K switch use neutral-equivalent T = U/(m a²) ×
  1.22/(1.5 × 0.0082544). Snapshot T cannot identify the branch taken
  inside a substep. Separately reproduce the mass-weighted temperature
  diagnostic with the [existing ionized convention](../../../../../../gas-box/judge.py)
  μ = 0.588. Use each reference's native scale factor, comoving density,
  and physical specific internal energy with no ID assignment for gas.
  Keep |Δ ln a| ≤ 0.005. Report AREPO/native − 1. The z = 0 mean
  temperature criterion is 10% only at 64³. Apply that scale as a
  warning at earlier epochs, never as a replacement qualification.

## Location and independent closure

Use the following fixed, complete partitions at z = 20 and 10.

1. Cross the gas density in units of the box gas mean (edges 1, 10,
   100) with neutral-equivalent temperature (edges 100 K and 10⁴ K).
   An exact edge belongs to the upper bin. Also aggregate the region
   below both overdensity 10 and 10⁴ K. Report whether it carries a
   strict majority of all negative work and compare its share of gas.
2. Split the box by the three midplanes at 25 comoving Mpc/h, using
   periodic gas centroids. Report the largest octant share of negative
   work and any majority. Also measure the share carried by the top
   1% of gas mass ranked by negative work per mass, including a partial
   boundary cell. Do not count positive work against the negative tail.
3. At 007 the higher mass floor has one matched reference pair, led
   by IDs 33207 and 265623 with 121 and 939 members. Recover the native
   dark positions of exactly these original reference IDs at each
   early time from the bound native permutation. Measure gas within
   one initial mean spacing of any of them, including the boundary.
   Use the union, with a second periodic distance implementation as a
   check, and partition the gas into inside and outside. Compare shares
   of negative work, mass, heat and volume, and negative work per unit
   gas mass relative to the box. This is spatial sampling around a
   predetermined dark cohort. It gives no gas or evolved halo identity.

Require finite positive mass, volume, heat and entropy, nonnegative
phase inventories and closure of each partition against an independent
compensated sum to 10⁻¹⁰ of the total absolute inventory for that
quantity. Require agreement of Uₛ with U to 10⁻¹⁰ of |E| + Kgas + Uₛ
per cell, also recording the relative error in heat itself. Require
the same input and dark phase digests, sample counts and output clocks
as before. Verify that both partial work sums recover signed D.

## Decision for a later comparison

Recompute K for both species, the maximum absolute total momentum
component over summed norms and the energy account L = U + D + K +
released, using the native integral of a dW. Cross-check saved binary
totals and history rows to 10⁻⁸ relative to each nonzero energy, allowing
the printed precision. Report |L − L₀|/K with the exact native opening
and separately the [judge](../../../../../../gas-box/judge.py) convention
using the first printed history row. Show what dropping D from the
same accounting would do, without modifying a particle or its pressure.
Do not infer what a trajectory with a different gravity update would do.

For a proposed **source-free identity diagnostic only**, require both
early endpoints on both grids to pass the above integrity checks and
the original energy, momentum and gas mass scales (2% of kinetic,
10⁻⁶ and 10⁻¹⁰ respectively), along with volume error ≤ 10⁻⁹. Require
both energy baselines, no retries, the previous exact restart and
007's registered common sample. A failure keeps that prerequisite
open. Report if the first printed history row differs from the true
opening. Preserve all earlier failures. This early screen is separate
from the actual C2 z = 0 gates. A source-free study measures membership
and cannot release any thermal, cooling, star formation, magnetic or
black-hole claims. An active C3 study also needs persistent IDs after
each new sort, a separately justified radiation and thermal history
and its own source controls.

Use separate REANA jobs for three manufactured controls (signed
accounting and entropy, phase boundaries and tail, periodic union),
then two openings and four independent reference snapshots. Analyse
each of the four native snapshots as its inputs become ready. Finish
with one cross-check of the ten measured reports. Request one CPU,
one thread, 4 GiB, and 900 s per job. Submit independent ready cases
concurrently. Retain all rejections and all measured limits.
