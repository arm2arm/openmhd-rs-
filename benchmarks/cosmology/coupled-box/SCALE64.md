# Fixed 64³ gas and 64³ particle growth control

Registered 13 December 2026 UTC after the [spacing](SPACING.md) and
[softening](SOFTENING.md) reviews. Use the same REANA executable
`b6d8eb52f5` as the softening sweep. Keep every 32³ setting except
the joint sample count, which doubles along each axis for both species.

Use the [cold mode, units, EOS, boundary and diagnostics](README.md).
The unit cube has 262,144 fixed comoving gas sites and 262,144 moving
dark-matter particles. Use the compensated TSC 128³ mesh and a mutual
octree opened to individual pairs (θ = 0). Gravity is reciprocal.
No magnetic field. Run from a = 0.25 to 0.3125 with eight logarithmic
intervals at ε = 1/32 and 1/64. Also run 16 intervals at ε = 1/32.
One REANA workflow per case with eight cores, single-thread BLAS and
24 GiB. Keep the existing midpoint and final checkpoint digests, the
entire scalar history and failures. Allow 4,800 s per evolution.

Require the original finite-state, positivity, full clock, CFL,
component mass, impulse, momentum, potential, conservative face, kick
work and energy accounting checks. Both species must stay within 2%
of the unsmoothed two-fluid growth and 0.02 radians of the original
phase. Require less than 0.1% growth change on time refinement for
each component. Compare all three histories to their corresponding
32³ results and the cold continuum spline predictions. Report either
direction of change. Stop on failure. This does not qualify adaptive
geometry, multilevel gas clocks, shell crossing or matched nonlinear
cosmology.
