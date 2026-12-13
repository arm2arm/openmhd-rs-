# Transport of a gravity correction between adaptive edits

13 December 2026 UTC · M4 and C2 · #13, #14, #15, #66

The [earlier experiment](../remap/README.md) preserved the mass on
the gravity grid at each split and merge. Leaving the resulting
positive factors b at their initial nodes changed a force component
by 0.0306 when both species moved by one 8³ spacing. Keep that
experiment and the uncorrected integral as controls. This new
method is an opt-in project choice.

## Moving reference

After an accepted edit, store the normalized factors and the centroid
and winding of every new gas owner, labelled by its stable ID. At
each force evaluation compute the unwrapped displacement dᵢ of each
cell centroid from that origin. Rebuild the current volume-integrated
CIC matrix V. Estimate the displacement at node j from all the gas
that contributes there, using its current mass mᵢ,

    Dⱼ = Σᵢ Vᵢⱼ mᵢ dᵢ / Σᵢ Vᵢⱼ mᵢ.

Sample the original periodic trilinear factor field at xⱼ − Dⱼ and
divide all sampled factors by their maximum. Use these factors in
the [same normalized transpose pair](../remap/PLAN.md). Constant b
is a no-op. The origin remains unchanged across kicks and time
subdivisions. This avoids applying an extra interpolation at every
timestep. At each edit, use the transported assignment just before
the transfer as its target, then re-anchor the new solution. Commit
the geometry, reference and allocator together on success.

A displacement follows the centroid of a regularized cell. It need
not equal the trajectory of its gas. The estimate includes a response
to mass exchange but does not advect a passive scalar through each
face. Trilinear sampling can smooth a correction. Measure these
effects separately before any adoption.

## Preflight

Use an independent smooth, positive periodic modulation. Check
translations by whole force-grid spacings with nonzero windings in
a non-unit domain. Require gas and particle forces, node masses up
to permutation and deposited energy to agree to 1e−10 in code units.
On a fractional spacing require agreement with independent trilinear
weights to 1e−10. Compare a smooth mode at 8, 16 and 32 nodes per
axis with exact translation through half a spacing. Require decreasing
RMS error and order at least 1.8 on both pairs. Check a periodic
shear with changed gas masses against an independently accumulated
node displacement and require sensitivity to the mass changes.
Require equal serial and threaded output, unchanged reference after
intermediate samples, positivity, reciprocal impulses and rejection
of stale IDs, bad masses, invalid origins and insufficient storage.
Test checkpoint corruption and incompatible laws before launching
the active cases.

## Active controls

Use the [same two splits, two removals, initial 64 gas cells and 64
live particles](../remap/PLAN.md). Keep the existing shared gravity
interval 2⁻²⁰, Lloyd motion, binary64 periodic ideal MHD, G = 1,
γ = 5/3 and scale factor 1. Use 4³, 8³ and 16³ mixed clocks. At 8³
repeat with restart at the midpoint, equal gas clocks, no edits and
kicks off. Also rerun the previous 8³ mixed, fixed and restart controls
on the new release. Each case uses four workers, one BLAS thread,
6 GiB and at most one million candidate entries. Run on nnewl2 and
independently on REANA. Compare complete restart traces within each
build. Require previous physical records on the stationary path
within 1e−10, integrated equal and mixed values within 1e−9 and
no change on the no-edit volume path to 1e−10.

Reconstruct the displacement, periodic interpolation and fit using
NumPy, then replay the previous conservation, kick-work, pressure,
magnetic, spatial sampling and grid-mass checks with their original
limits. Report the force, factor change and energy differences in
addition to the instantaneous change at each edit. Repeat the
one-spacing control in all three coordinate directions. Check
translated forces and energy to 1e−10, including the factor
transport itself. Check a rigidly translated shear independently of
the integration controls. These are short local comparisons. They
cannot qualify long nonlinear transport, energy closure in a
collapse, independent gravity clocks, tree forces or expansion.

## Additional moving-frame controls

Before any active run, add the [adaptive gas comparison's](../../README.md)
boost u = (1, −1/2, 1/4) and its negative at 8³. Add u to both
species and set the MHD reference velocity to u. Leave the PM grid
in the laboratory frame. Use both transported and stationary factors
on the mixed schedule, four extra cases per platform. Require starting
positions, masses, velocities, magnetic fields and gas energy to agree
with the rest case after undoing the boost to 1e−10. Apply every
single-run budget and motion check above. At all nine frames compare
the restored generator and particle coordinates modulo the box, both
velocities, gas density, pressure, magnetic field and the accelerations.
Record the maximum discrepancies. Compare the effect of reversing u.
The total translation is less than 0.00004 of a PM cell. These runs
probe a local response to a fractional phase. The PM discretization
need not commute with an arbitrary translation. Do not equate this
comparison to a full-period boost qualification.
