# Gravity mass during and after a moving cell edit

13 December 2026 UTC · M4 and C2 · #13, #14, #15

The [earlier controls](../README.md) isolated a change in potential
when several donor densities were replaced by one receiver density.
At 8³ the largest instantaneous jump was 2.75e−5 even with no kicks.
A single retained mass point per original cell preserves the grid
mass but can poorly resolve the force. Test a new project method.
The reference physical model, tolerances and solver defaults stay fixed.

## Constrained deposition

Use the binary64, periodic unit box and [original four intervals](../PLAN.md).
Let V be the sparse volume-integrated CIC weights, one row per gas
cell, with unit row sums. Store a positive multiplier b per PM node,
initially one. With sᵢ = Σⱼ Vᵢⱼ bⱼ set Wᵢⱼ = Vᵢⱼ bⱼ / sᵢ. Gas of mass
m deposits Wᵀm. Gather the common spectral PM acceleration by W.
Dark matter retains ordinary point CIC. Over a hydro interval hold b
fixed in the periodic grid frame. Recompute V and s on the moved
mesh, with the current gas masses for the closing kicks. A fixed
grid correction could bias advection. No boost or long-time accuracy
claim follows from this short control.

At synchronization before an edit save the gas node masses t = Wᵀm.
After the actual gas transfer use the new V and m, and iterate from
the previous b. Evaluate q = Wᵀm. Multiply each bⱼ by tⱼ/qⱼ and
normalize the common factor. Iterate until max |1 − qⱼ/tⱼ| ≤ 1e−12.
Allow at most 2,048 updates. Do not change any gas mass, position,
velocity or energy to satisfy these constraints. Reject missing
support, invalid normalizations, an inconsistent total mass or failure
to converge. Do not publish a partial update. The constraints do not
specify the actual distribution inside a receiver. They preserve
its mass and the previous gravitational source on this force grid.

## Checks before evolution

Replay all nine fixed states in each mixed 4³, 8³ and 16³ gravity
calculation plus the fixed-count and kicks-off 8³ controls in the
[existing archive](../../../../../tests/reference/m4_volume_cic/0971eb5da1/index.json).
Use the same states to evaluate the 64 retained sites by the
[original transfer and drift law](../../GRAVITY.md#retained-pm-sources)
and the new weights. With kicks disabled the retained energies
must reproduce the original retained-site diagnostic to 1e−10.
Require positivity of the target masses, normalized rows, continuity
of deposited node masses, potential energy and particle accelerations
through an edit, and reciprocal net impulses, within 1e−10 in unit
box scales. Require the no-edit volume and weighted fields to agree
within 1e−10. Report gas and particle RMS differences to the original
integral, the size of the grid correction, iteration counts and storage.
No error threshold for physical force accuracy is inferred from this.

Unit tests must cover actual nonuniform gas redistribution, a uniform
field, invalid targets, exhaustion of iteration and storage limits,
restart data and stale geometry. Use independent release checks before
launching the integrated controls.

## Coupled trials

Run both active retained sites and the constrained volume operator.
Use 64 initial gas cells, 64 live particles, the original ideal MHD
state with γ = 5/3, G = 1, fixed scale factor, Lloyd motion and
shared gravity step 2⁻²⁰. Run mixed gas clocks at 4³, 8³ and 16³.
At 8³ include equal clocks, no edits, kicks off and restart after two
intervals. Each job uses four Rayon workers, one BLAS thread and 6 GiB.
Predeclare a cap of 1,000,000 candidate node entries, including a
separate bound on the PM grid size. Repeat independent runs on both
platforms. Require exact whole-trace restart per build and agreement
to 1e−9 in integrated values for equal and mixed clocks.

On each path independently reconstruct the volume and force rows on
that path's geometry, check drift of all particles, both species'
impulses and kick work, pressure, flux exchanges, mean B, and the
three independent magnetic divergence operators. Verify the unmodified
[adaptive limits](../../GRAVITY.md) and the preflight constraints.
Refine tetrahedron sampling from 4 to 256 points as in the original
study. Keep the assigned force distinct from the volume reference.
On both paths report deposited energy minus only the particle diagonal
plus gas total and particle kinetic energy. Split evolution and edit
terms. A continuous potential at a remap is only one part of this test.
No physical acceptance of the full energy budget, expansion, short
forces, distributed storage or large-scale collapse is implied.
