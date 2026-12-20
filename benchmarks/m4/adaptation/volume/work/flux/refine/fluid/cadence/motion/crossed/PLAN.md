# Crossed density waves on three moving families of Voronoi planes

20 December 2026 UTC · [Gravity #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

The [longitudinal control](../PLAN.md) had zero transverse sweeps. Test whether its sensitivity to the frequency of Lloyd corrections persists with unequal motion in all three coordinates. Keep the physics and numerical defaults of every existing case unchanged.

## Registered initial conditions

Use the periodic unit cube, fixed scale factor one, binary64 code units, G = 1, ideal gas with γ = 5/3 and pressure one. Use 8³ gas cells centered half a spacing off the origin, the 16³ spectral PM mesh and 8³ live collisionless particles at lattice nodes. Keep 16³ particles as a separate sampling control. The gas and particles each have total mass one. Deposit the gas by integrating the CIC basis over each cell. Deposit the particles with point CIC and subtract their diagonal self-energy.

Write S(t) = sin(2πt), C(t) = cos(2πt), and s = sin(π/8)/(π/8). Initialize the gas from the primitive averages on each cube. Apply the ideal-gas conversion once to those averages before multiplying by the cell volume.

- Gas density is 1 + 0.08 s S(x) + 0.04 s³ S(x − y + z).
- Gas velocity is (1/8 − 0.06 s S(x), 0.04 s C(y), −0.02 s S(z)).
- Particle mass times the particle count is 1 + 0.12 C(x + y) + 0.08 S(y − z) + 0.05 C(z). Initial canonical momentum is zero.
- Use `cross-` for zero magnetic field and `crossb-` for mean field (0.25, 0, 0). Both start with zero periodic vector potential and cleaning scalar. Neither run changes the solver's magnetic update.

## Comparisons

Use the release example `adaptive-gravity smooth cross-fluid-spectral-g8p16-sub1 2 4` for the first corrected baseline. Use `advect` for zero Lloyd iterations and `fluid` for one iteration with the original 0.1 sound-speed cap. Each velocity component is the volume-weighted mean over the corresponding generator plane before correction. Use the same H = 1/256 and stop at 2H with a joint restart at H.

| Arm | Suffix | Force interval | Slow and fast caps | Plane selections per force interval |
|---|---|---|---|---:|
| B | sub1 | H/2 | H/2, H/4 | 1 |
| D | hold2 | H/2 | H/4, H/8 | 1 |
| C | sub2 | H/2 | H/4, H/8 | 2 |
| A (corrected only) | sub2 | H | H/2, H/4 | 2 |

Compare D − B for gas refinement, C − D for motion restaging and B − A for gravity timing. Report absolute changes in total energy and the separate gas and particle work. None of these differences gives an order of convergence.

## Gates

Require locked format, tests, release build and strict lint first. Give each case four workers and 8 GiB with BLAS limited to one thread. Repeat the evolution with the same executable. Require exact trace agreement and a matched uninterrupted and restarted suffix. Check B for each field and motion independently before releasing related arms. Preserve failed controls.

Verify initial data, all three plane velocities after the first kick, periodic Voronoi volumes, affine face sweeps, the actual two-level face counts, five gas integrals, particle drifts, positive pressure, entropy and joint force reciprocity. Reconstruct PM forces and energy from the trace, including the changing gas assignment weights. Require absolute residuals at most 1e−10 and face sweep errors at most 1e−12. Report all endpoint maxima of the cell least-squares, face-mean and limited-face magnetic divergences. Keep the 1e−10 diagnostic threshold of the longitudinal control for both fields. A zero-field result cannot qualify the magnetized case.

This experiment retains a periodic product grid with fixed connectivity. It does not cover local remeshing, arbitrary cell topology, expansion, a short-range tree or nonlinear collapse.
