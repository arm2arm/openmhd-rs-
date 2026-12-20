# Resolved Gaussian short interaction between gas and points

[Direct product quadrature](TREEPM_SHORT.md) · [Long operator](TREEPM_LONG.md)

## Plan before measurements

On the eight unit cubes the finest [direct sum](TREEPM_SHORT.md)
missed the gas acceleration by 33.5% and the cross energy by 25.2%.
Evaluate only the gas–particle short interaction using the boundary of
each constant-density Voronoi volume. This is a fixed-geometry
experiment in binary64 comoving units at scale factor one, with no
gas evolution or EOS. Use the same length 2 periodic cube, 32³ CIC
split, G = 1.3, ε = 0.01 and cutoff c = 0.75. Keep the point and gas
self terms separate. In particular this experiment cannot resolve
the earlier 44.8% gas self error.

For each particle image write r = |x − p| and let K(r) denote the
same shifted spline minus Gaussian potential per unit G and pair
mass, zero outside c. Integrate over a cell of volume V. With outward
normal n write h = (x − p)·n and M(r) = ∫₀ʳ s²K(s) ds. The volume
averages per unit G and source mass are

* acceleration of the gas, −∮ K(r) n dA / V
* potential, ∮ h M(r)/r³ dA / V.

Both follow from the divergence theorem. The second uses the field
(x − p) M(r)/r³. The quotient has finite limit K(0)/3. M stays at
M(c) beyond the cutoff, so even faces outside the ball contribute
to the energy. Include every periodic image whose support can meet
the cell. Accumulate one pair force with opposite signs.

Project the particle onto each face plane and integrate signed
triangles between this projection and the oriented edges. Split at
the spline joins, Gaussian length scales and cutoff. Use eight-point
Gauss–Legendre panels, including local subdivision near the closest
point on each edge. Compare the base rule with one further bisection
of the panels. The two levels measure sensitivity to quadrature.

## Required controls

1. Reuse the independent normalized shell integration for the eight
   periodic unit cubes meeting a unit point at the origin. Require
   maximum absolute gas component error and absolute cross energy
   error below 2e−9 at both levels. Record all values and work.
2. Require the total reaction on uniform gas and the point to vanish
   and the point potential to match the uniform cube integral to 2e−9.
   Include a single periodic cell with a source at the center, on a
   face, an edge and a vertex. Include coincident particles with
   different IDs. Check uniform density on a jittered partition.
3. On eight irregular unequal-mass cells compare a common translation
   across seams and two quadrature levels within 2e−9 in acceleration,
   mass derivatives and energy. Require net force and each separate
   mass-weighted potential sum to close within 2e−11. Difference the
   energy in point position and in each species' mass with centered
   steps of 1e−6 and require errors below 2e−7.
4. Reject stale or incompatible maps, invalid inputs, duplicate point
   IDs, overflow and exhausted budgets. Check the exact budget, one
   fewer, and an unchanged retry. With no points all cross terms
   must vanish. Retain the original direct controls and failures.

Record failed attempts before changing any implementation. Keep the
clock, refinement, long force and integration defaults unchanged.
