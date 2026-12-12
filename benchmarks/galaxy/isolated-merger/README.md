# Isolated encounter pilot

A separate non-expanding 2D gas experiment with live 3D halos.
Each galaxy has exactly 10,000 equal-mass isothermal gas cells and
10,000 equal-mass collisionless particles. Positions, time and mass
are in kpc, Myr and solar masses. The gas represents an idealized
massive disk. There are no stars, bulge, cooling network, magnetic
field, cosmological boundaries or cell creation.

Use an [NFW halo](https://doi.org/10.1086/304888) truncated at
216 kpc with concentration 11 and mass 1.12 × 10¹². Draw stratified
enclosed-mass quantiles, random orbital planes and paired reflections.
Use circular velocities in the approximate enclosed spherical mass.
The coplanar exponential disk has mass 5 × 10¹⁰, scale 3.5 kpc, outer
radius 24 kpc and sound speed 22 km/s. Set rotation from the smoothed
initial radial acceleration and pressure support. Adopt an initial
separation of 780 kpc with radial and transverse speeds −110 and
25 km/s. These are choices for a bound experiment at the scale of
[the Local Group](https://arxiv.org/abs/1205.6864). The real encounter
[remains uncertain](https://arxiv.org/abs/2408.00064).

Use isolated reciprocal quadrupoles with compact spline softening
(1.1 kpc Plummer-equivalent), two half gravity impulses and two
drift–pressure–drift gas substeps. Constrain gas to the midplane.
Pressure is based on the [Voronoi particle equations of Heß & Springel](https://arxiv.org/abs/0912.0629),
equation 8. Limit the transverse face factor to 0.5, intersect cells
with a 1.5 kpc disk around each site at the free surface and use
area plus (0.03 kpc)² in pressure. Add a bounded compressive impulse.
Thermalized energy leaves the isothermal model. Each shared face
updates both neighbors with opposite signs. The pressure and gravity
approximations make this an exploratory calculation, separate from
the finite-volume MHD and cosmology qualification campaigns.

## Checks specified before running

Run the Rust geometry, mass-profile and force tests. Measure the
isolated disk through at least 500 Myr and require its gas half-mass
radius to stay within 25% of its initial value, the halo within 15%.
Check 256 exact softened sums at the beginning and end of each run.
Require relative force L2 below 3%, exact pair coverage, force
imbalance below 10⁻¹⁰, in-plane center-of-mass drift below 10⁻⁵ km/s,
positive finite areas, finite states, and matching per-frame digests
on all ranks. Stop on failure. Compare a shorter timestep separately.

Follow each progenitor's gas and halo independently by repeatedly
retaining the nearest half of the labeled population to its mean,
stopping below 257 tracers. Require both gas centers within 5 kpc
and halo centers within 10 kpc continuously at sampled times over
750 Myr. This is a sustained coalescence diagnostic. Inspect the
images and late-time separation history for surviving double cores.
A relaxed equilibrium remnant would require further measurements.

## Follow-up after the 7.70 Gyr stop

The original core criterion passed, but the last gas map contains a
second compact knot about 10 kpc from the common centre. Extend the
same orbit to 10 Gyr to follow its fate. This is a separate, post hoc
diagnostic. Preserve the original outcome. Use the verified 7.68 Gyr
state to reproduce the next ten steps in full before continuing the
7.70 Gyr state. Require both files to match byte for byte. Run the same
two ranks on one 48-core node, with 24 threads and 48 deterministic
partial sums per rank. The restart reads the fixed masses in original
label order and checks both the hash and the step metadata.

Measure the strongest secondary gas concentration outside 5 kpc using
a 50 kpc square centred between the two tagged gas cores. Use a 0.25 kpc
histogram with Gaussian smoothing of 0.75 kpc. Count each progenitor's
gas and halo members within 2 kpc of this peak and the midpoint.
Distinguish a gas clump from a surviving second massive halo. Check
whether the secondary aperture contains less than 5% of the gas over
the final 750 Myr of samples. This does not establish relaxation.
