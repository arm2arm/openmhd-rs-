# Change only the cross-species force at the initial time

The [point calculation](README.md) found a negative contribution
from dark matter to the gas compression change on both grids.
Test whether integrating that term over the actual initial gas
volume restores the positive continuum sign. Hold both like-species
terms fixed. This is a static diagnostic on the same initial states.
Do not update the simulation, softenings, limits or default force.

The initial gas is uniform in each slab normal to x. All dark
particles at the same x have equal mass. For a plane of gas cells
the mean longitudinal force from one dark particle equals its
integral over the slab divided by the slab volume. The integration
in the transverse plane includes all periodic images. The change
in force has compact support below half a box length.

For a unit spherical shell with radius b, the longitudinal force
integrated over an infinite transverse plane at signed separation
s is 2π times s/b clipped to [−1, 1]. Its primitive from zero,
divided by 2π, is s²/(2b) inside and |s| − b/2 outside. Integrate
the difference of the two primitives against the normalized
spline shell mass. Split at 1/2 and both scaled separations. A
four-point Gaussian rule integrates every resulting polynomial
exactly in real arithmetic. Subtract the values on the right
boundary from those on the left. Keep the opposite impulse on
the dark plane. Evaluate periodic images at offsets −1, 0 and 1.

Apply the same [sine projection](PROTOCOL.md) and report both
cross terms and both totals with the point self terms. Require
peak net force below 10⁻¹⁴. Compare with the continuum signs
without adjusting either reference. Test the primitive at zero
and saturation, the integrated result against independent radial
quadrature, periodic translation and the force budget on two
interleaved uniform lattices first. Use one concurrent REANA
workflow per control with one CPU, one thread and 1 GiB. Keep
the full time history and gas self-gravity comparison open.
