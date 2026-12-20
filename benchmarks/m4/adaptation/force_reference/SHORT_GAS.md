# Fixed-volume Gaussian short binding between gas cells

## Protocol before measurements

The [direct product rule](TREEPM_SHORT.md) still missed the uniform
gas binding by 44.8% at depth 2. The [point–cell rule](SHORT_CROSS.md)
covers only the cross term. Evaluate the double integral over constant
density polyhedra separately. Retain all previous results and controls.
Use binary64 comoving units at scale factor one, a periodic cube of
length 2, the 32³ split, G = 1.3, ε = 0.01 and cutoff c = 0.75. There
is no EOS, motion, remap or clock in this fixed-geometry experiment.

Let K(r) be the existing shifted short potential per unit G and pair
mass, r = |x−y|, x in cell A and y in B. Let M(r) = ∫₀ʳ s²K(s) ds and
choose J with J′ = M/r², J(∞) = 0. Since ΔJ = K, integrate once on
each volume. The pair integral is −∮∮ (n_A·n_B) J dA dB. The force on
A has the opposite sign and replaces J by ∇ₓJ. Keep the harmonic tail
of J on every face of a retained image. Reduce face pairs to edge
pairs using a common tangent and integrate by Gauss quadrature. Measure
the base rule and a refinement bisecting every edge panel.

Use one pair per distinct pair of cells, with one force and its
opposite, full pair energy and both mass derivatives. For a cell with
itself include the entire periodic potential and half the mass times
this potential in the energy. Its rigid translation has zero force.
Budget the search and quadrature before expensive integration. Keep
the calculation serial and the memory linear in the input geometry.

## Independent checks

For unit cubes the relative volume overlap inside the support is
1−|x| on an axis with equal centers, |x| on an axis with opposite
centers after summing periodic images. For q different factors |x|,
|y| or |z| the angular integrals are 4π, 2π, 8/3, 1 for q = 0…3.
Write B_q for this factor times G ∫₀ᶜ r^(q+2) K(r) dr. The radial
integral equals −∫₀ᶜ r^(q+1) D(r) dr / (q+3) for the enclosed spline
minus Gaussian mass D. Reuse the independent normalized shell rule.
The four periodic pair potentials by number of differing axes are

* B₀−3B₁+3B₂−B₃ for the same cell
* B₁−2B₂+B₃ for a face neighbor
* B₂−B₃ for an edge neighbor
* B₃ for the opposite corner.

Each differing axis halves the potential for a **single** positive
image. For a single neighbor at +x, differentiation of the overlap
gives force −(B₀−2B₁+B₂)/2 toward +x. The periodic pair forces on the
eight cubes all vanish by reflection, even at unequal masses.

1. Require absolute errors below 2e−6 at base and 2e−8 refined for
   each of the four image potentials and the nonzero neighbor force.
   Check the rigid displacement derivative by centered differences
   at step 1e−5 to 2e−6.
2. On the full eight-cube periodic problem require all forces, mass
   derivatives and energy against the overlap rule to the same
   tolerances. Include unequal masses. For uniform density one require
   energy 4B₀, and also check a single periodic cell at that density.
3. Check constant density on a non-cubic partition, unequal-mass
   forces, common translation across seams, refinement and the mass
   derivative. Require component differences below 2e−6, net force
   and energy closure below 2e−11.
4. Check stale or incompatible maps, bad masses and G, arithmetic
   overflow, exact work limits, one less and unchanged retry. Record
   work and any failed attempts. Run large integration checks separately
   in release mode. Preserve the earlier sampling ladder.
