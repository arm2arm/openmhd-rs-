# Direct Gaussian short interactions with extended gas

[Long operator](TREEPM_LONG.md) · [Periodic particle kernel](../../../../docs/C1_TREEPM.md)

## Scope and controls before measurement

Use the same CIC Gaussian split, minimum image, spline radius 2.8ε
and potential shifted to zero at the cutoff as the point reference.
Use binary64 comoving units at scale factor one, side L = 2,
32³ long mesh, G = 1.3 and ε = 0.01. No evolution or EOS enters.
Use a constant density in each validated periodic Voronoi cell.
This is a fixed-geometry quadrature experiment for #15.

Join the generator to every oriented face edge and face centroid.
Use one centroid per resulting tetrahedron. Each refinement bisects
every edge and makes eight equal-volume tetrahedra. Check the volume
and local centroid before normalizing the weights. Work on one
unordered site pair at a time. Use both signs of one force.
For gas retain the entire quadratic form, including half the
finite coincident-site term. Omit only the point self term.
Two distinct points at the same location still interact.
Include point pairs once, so add only the matched long component.

Before any application to moving cells require the following controls.

* Reject a mismatched map, stale geometry, invalid masses or G,
  duplicate particles and exhausted sample budgets. Check gas-only,
  periodic self images, asymmetric gas and coincident particles.
* Compare the point term with the fully opened particle tree.
  Require the mass-weighted potential sum divided by two to recover
  the energy, net force to vanish and a common periodic translation
  to preserve the result. Use 2e−11 absolute error on these small
  fixtures. Check mass derivatives and a point displacement by
  centered differences at step 1e−6 and absolute tolerance 2e−7.
* Independently integrate the radial moment of the short kernel on
  eight periodic unit cubes meeting at a unit point mass at the
  origin. Give each cube mass one. At depths 0, 1 and 2 compare
  the gas force from the point, the full cross energy and gas self
  binding against the continuum integrals below. Report every error
  and require all three errors at depth 2 to improve over depth 0.
  This comparison cannot establish an asymptotic rate or accuracy
  on irregular moving cells.

## Independent integrals

The cutoff c = 12L/32 lies within each unit cube along every axis.
Let D(r) be the mass enclosed by the normalized cubic spline minus
that enclosed by the Gaussian. Then K′(r) = D(r)/r², K(c) = 0.
With Iⱼ = ∫₀ᶜ rʲ D(r) dr, each gas acceleration component toward
the corner has magnitude GπI₀/4, using the octant integral of a
direction cosine. Integration by parts gives the potential in one
octant −GπI₁/6. Sum eight octants for the cross energy. For uniform
gas every location has this same potential from gas, so the gas
self energy is four times the cross energy. Compute the moments
independently by integrating the spline and Gaussian mass shells.
