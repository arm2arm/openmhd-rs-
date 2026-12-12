# Why the recovered movie cannot demonstrate collapse

The historical 100-cell REANA pilot is useful for checking the geometry
of an early infall. Withdraw it as a demonstration of resolved collapse.
The initial cloud already extends far beyond its intended radius. Extending
the time limit or re-encoding the movie would carry that error forward.

![Initial density section and mass inside spheres centered on the cloud](../../../docs/images/m4_pilots_20261212/evrard-audit.png)

## What is measured

The archived calculation uses a periodic box of side 4, G = M = R = 1,
ideal gas with γ = 5/3 and specific internal energy 0.05, zero magnetic
field, a single global clock, and no dark matter. The 68 cloud generators
and 32 exterior generators move with post-kick gas velocity. Their number
stays fixed. No centroid velocity correction is applied. The force uses
periodic particle-mesh gravity with cloud-in-cell (CIC) assignment on 32³
points. The run has nine saved states ending at t = 0.2. The largest
sampled generator displacement is 0.01493 R, only 0.37% of the box width.
The 54 movie frames repeat each snapshot six times.

The initialization samples 1/max(r, 0.05) for r < 1 on a 64³ lattice
and normalizes that excess mass to 1. It adds a uniform gas density of
0.0001 throughout the box. In the table, every column excludes this
background of mass 0.0064. The target integrates the capped profile
analytically with its own normalization. The middle column integrates
piecewise constant cell averages over a sphere, using the nearest 3D
periodic generator. The final column sums the cloud component of whole
cell masses at the centroids used for force deposition, **before** CIC.

| r / R | Target mass | Cell averages | Centroid sources |
| ---: | ---: | ---: | ---: |
| 0.10 | 0.00917 | 0.00407 | 0 |
| 0.50 | 0.24937 | 0.22429 | 0.22606 |
| 0.75 | 0.56214 | 0.46037 | 0.43194 |
| 1.00 | 1.00000 | 0.62246 | 0.58820 |
| 1.25 | 1.00000 | 0.78158 | 0.91344 |

Large cells cross the sharp edge. The box contains the full unit cloud
mass to roundoff, while only 37 cell centroids lie within R. Independent
96³ and 192³ Cartesian midpoint integrals yield 0.62262 and 0.62249 at
R, close to the deterministic 2²⁰-point equal-volume Sobol integral
0.62246. This measures the spatial resolution of the cell averages
shown in the movie. It does not measure the reconstructed face states,
the interpolated force or an error in the kick algorithm.

As a separate check, a 128 × 128 midpoint grid on each central slice
gave one polygon per point with the same owner as a direct periodic
3D distance search at all 147,456 samples. The original renderer uses a
plane section. The 21 pilot checks establish early inward motion, heating,
geometry and source-adjusted budgets. They leave the initial radial
profile, gravitational potential energy, rebound and shock unqualified.

## Replacement experiment

Keep the periodic pilot separate from a reference collapse. The classic
[Evrard problem in Springel (2005), §6.2 and Fig. 10](https://arxiv.org/pdf/astro-ph/0505010)
starts with a cold 1/r sphere and compares density, radial velocity and
entropy at t = 0.8. The [GADGET-4 example](https://wwwmpa.mpa-garching.mpg.de/gadget4/10_examples/#adiabatic-collapse-of-a-gas-sphere)
tracks rebound and shock propagation. The project's
[G-COLLAPSE specification](../../../docs/galaxy/GRAVITY_PARTICLES_SPEC.md)
requires a separate matched, softened reference.

1. Freeze the smooth core, edge, ambient gas, isolated force law, boundary
   treatment, analysis bins and output times. Resolve both sides of the
   cloud edge. Measure mass inside spheres, angular variation and radial
   acceleration at t = 0 for each resolution before any long evolution.
2. Converge an independent 1D solution with the same softening and gas
   model. Vary cells per radius, force softening, domain and timestep
   independently. Account for work from mass crossing moving faces
   and track total gas plus potential energy.
3. Require the registered profile, shock-position and energy limits.
   A replacement movie should show measured infall, rebound and the
   outgoing front, with radial profiles at the same times as the slices.
   Keep tests for mixed gas and collisionless matter separate.

## Reproduction

The [archived stdout](../../../tests/reference/evrard_pilot/stdout.txt.gz)
is a gzip copy of
`b889ecf55f397db9adf692fcb365ed6e107ab0dc:benchmarks/gravity/gas-blob-evrard/evidence/20261211/six-hour/pilot/stdout.txt`.
The reducer verifies the decompressed bytes against the original
[slice receipt](../../../docs/images/m4_pilots_20261212/evrard-verification.json).
Run from the root with NumPy, SciPy and Matplotlib. The first command
prints the [archived measurements](../../../tests/reference/evrard_pilot/profile.json).
The second draws the density from the sites independently of the movie.

```sh
python3 benchmarks/gravity/evrard-audit/pilot_profile.py
python3 benchmarks/gravity/evrard-audit/plot.py evrard-audit.png
```
