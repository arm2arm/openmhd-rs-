# Can a periodic quintic spline preserve a wave on irregular cells?

Registered 20 December 2026 UTC on the solver at `383545f5`.
The [regular high-order control](../alfven/CARTESIAN_OPENING.md)
uses Cartesian faces. The [characteristic cubic](../advection/COMPACT_FIELDS.md)
interpolates initial centroid values for transport. Here use one
continuous quintic potential for both interpolation and polygon
integration. It uses no analytic magnetic field or wave direction.
This is a new, optional static reference for structured starts,
including jittered Voronoi cells, in binary64 on a periodic unit cube.
There is no evolution, gas or EOS. No existing decision changes.

## Map

Use tensor products of the centred cardinal degree-five B-spline
with knots one nominal spacing apart and coefficients centred at
the original lattice $(j+1/2)/N$. Require exactly one actual centroid
per half-open lattice bin. Keep the actual centroid and polygon
coordinates throughout. No replacement by the bin centres. Subtract
one common gauge value before fitting. At the regular sample positions
the five nonzero weights along each line are $(1,26,66,26,1)/120$.
Use the separable inverse of this matrix to precondition residual
corrections on the displaced samples. Require the true maximum
sample residual below $5\times10^{-13}$ times the largest gauge-shifted
sample component, with exact zero allowed for a constant. Stop after
80 corrections. A failed inverse or occupancy check rejects the case.

Clip each oriented convex face at every intersected spline knot plane.
On a resulting patch the restriction of the tensor polynomial has
total degree at most 15. Triangulate each patch. For Duffy variables
$u,v$ the Jacobian adds one degree in $u$, so nine Gauss points in
$u$ and eight in $v$ suffice. Use the same signed polygon mean and
the usual paired Stokes exchange for the two cells. Return the
prescribed harmonic field separately. Check the original oriented
area, centroid and the sum after clipping. No fitted parameter or
correction of a magnetic cell value.

## Preflight and registered cases

Check the knot weights and partition of unity, regular inversion,
periodic images, displacement, sample order, gauge shift, constants,
a cut face against an independent integral, rejection of duplicate
bins and reversed rings, and polynomial triangle moments through
degree 15. Compare the regular wave with an independent Fourier
calculation from the truncated-power spline definition. Require a
pointwise difference at most $2\times10^{-11}$ in field units.
Check signed Stokes replay and independent arithmetic divergence at
$10^{-12}$ scaled. Retain the $10^{-9}$ mean limit, $10^{-12}$
signed face budget and $10^{-5}$ scaled reference uncertainty.

Use separate 8³ and 16³ jobs for each of the following fixed inputs.

* The two localized seed-1 xy and xyz fields on the original metric
  packets, cubic controls, independent cell averages, scale $1/0.35$
  and harmonic field $(0.3,-0.2,0.4)$.
* The oblique circular wave at time zero with $k=(1,2,3)$, transverse
  amplitude 0.1 and guide $k/|k|$, on the regular grid and the original
  jittered seed-1 grid. Use the [analytic convention](../alfven/README.md)
  and compare to cell averages. The standing and travelling waves share
  the same initial magnetic data. This does not check the gas or frames.
* The original O02 trigonometric potential on jittered seed 1 with
  the same nonzero harmonic field as the localized cases. Use the
  existing independent tetrahedral reference and field scale.

Record the signed native diagnostic arrays, physical volume L1,
relative L1, all three raw volume RMS values and maximum mean drift.
For the oblique wave also report L1 divided by the imposed amplitude.
Re-evaluate the component limiter on every delivered field. Compare
with the same-mesh 2.5-width shared cubic operator. Only release the
32³ case of an individual family if both levels satisfy every numerical
control, all three raw RMS values decrease, and neither L1 exceeds
its cubic comparator beyond twice the reference allowance. On each
completed ladder retain the original requirements for both refinements,
physical order at least 1.8 and finest relative L1 at most 0.10.
Stop a failing family. Archive negative results too. A successful
ladder cannot qualify other seeds, arbitrary adaptive meshes, moving
derivatives, a full period or a replacement for the production solver.
