# Register a held-force comparison on individual gravity clocks

Use [solver 84f1df0108](https://github.com/arm2arm/openmhd-rs-/tree/84f1df0108f9cf27fa081cd130edf9ec315a7023) and the [original experiment](../PLAN.md).
Retain its periodic physical units, scale factor one, binary64,
G = 1, γ = 5/3, magnetic permeability one, 8³ spectral PM field,
volume-integrated CIC gas weights and 64 live point-CIC particles.
Track the same independent divergence operators and the same
potential energy with the particle diagonal removed.

## What changes

In each mixed run assign both species to levels 0, 1 and 2 by
persistent counter modulo three. Keep the existing faster-of-two
interaction clock. The original applies impulses at the interval
boundaries. The new `-held` run applies the last sampled **force**
between boundaries and corrects the impulse when the next sample
arrives. A gas cell's mass can change during the interval. Always
divide by its current mass to get an acceleration. The `-fine`
control places every object at level two.

For step size h and stride s, each interaction should deliver a
total impulse of s h (F₀ + F₁) / 2 between its samples, with
opposite signs at the two ends of the interaction. The old and
held methods can visit different states. Compare the quadrature
on an independent sequence of moving cells and changing masses,
then measure the actual trajectories separately. Preserve the 13
PM solves per mixed block and five for the fine control.

## Cases and comparisons

Run one, two and four blocks per interval for each of the four
paths and three force schedules. Run each combination on both
nodes with four Rayon threads, one BLAS thread and 10 GiB per
job. Use separate jobs. Verify the build first. Require a completed
coarser trajectory before launching its finer version. Retain
failures and investigate a failed integrity check before continuing.

* **Prefix** uses the initial 27-cell contact chain with H = 1/256
  and ends at H/4, before the contact at (3/8 + 1/2048) H. The
  two comparison intervals are H/8 each. The shortest gravity
  intervals are H/32, H/64 and H/128. Set the global gas cap to
  H/128 and the local caps to H/128 and H/256. Require the same
  32 gas windows, each with four stages at spacing H/512, with
  0, 9, 0 and 27 cell commits. Compare the actual stage times,
  committed cells, faces and mixed faces. Reject changes of
  neighbours, missing commits or rejected trials on this path.
* **Contact** continues the original chain to 2H, using H as the
  interval. Refine both gas and gravity and verify all three
  event ledgers with the original protocol.
* **Adaptive** and **boost** retain the four intervals of 2⁻²⁰
  and the split, merge, split, merge sequence on 64–65 moving
  Lloyd cells. Retain the uniform boost (1/4, −1/8, 1/16).
  Record the potential jump at each edit separately.

## Integrity and interpretation

Reproduce the original 18 controls from the [prior archive](../../../../tests/reference/m4_gravity_clocks/99af73827b)
through every printed physical row. Check build-specific native
hashes within each build. Require exact replay after the midpoint
restart and identical outputs across both nodes. Use the original
10⁻¹⁰ limits on weighted net force, mass, momentum, mechanical
kick work and geometric closure. Require positive mass and pressure,
finite fields and no pending flux after the contact. Reject skipped
and duplicate gravity ticks, wrong IDs, changed force law and
failure of the last force without publishing either species.

Compare by persistent identity at equal physical time. Report the
RMS Euclidean difference per object in cell-integrated momentum
and particle velocity. For the prefix and contact compute the
ratio of successive differences (1 vs 2 divided by 2 vs 4)
and its base-two logarithm. Also measure each mixed method's
distance from the fine run at the same resolution.

The candidate warrants further testing if both paths have smaller
final gas momentum differences from uniform fine than the original
at all three refinements and the held momentum and particle velocity
ratios both exceed three on each path. This screening rule tests a
change in the gravity integration only. Report energy drift, remap
jumps, boost residuals and divergence even if the screen passes.
Retain existing defaults. Collapse, force resolution, general frame
invariance, owner migration and a speedup at matched accuracy remain
independent requirements.
