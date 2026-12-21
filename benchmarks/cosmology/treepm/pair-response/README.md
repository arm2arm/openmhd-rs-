# Gravity in the 50 Mpc/h dark matter box

Measured on 21 December 2026 UTC at OpenMHD-RS
[5d7b96b38e](https://github.com/arm2arm/openmhd-rs-/tree/5d7b96b38eb58eb9abf500b09f8977837cca5fc8).
The illustrative movie and the MPI trajectory comparison use CIC particle mesh
gravity. The hybrid octree in this comparison was evaluated on fixed pairs.
No new full cosmological trajectory was produced here.

See also the [1/50-spacing control](spacing-50/README.md) at 7.8125
comoving kpc/h, including an independent check inside the spline.

## What was measured

The periodic 50 Mpc/h cube has 128³ particles in the original run.
Its mean particle spacing is 390.625 comoving kpc/h. The force grid has
256³ nodes at 195.3125 comoving kpc/h. The bare PM solver has no explicit
softening parameter. It deposits mass with CIC, applies the continuum
Poisson gradient in Fourier space, excludes the zero mode, zeros the
Nyquist derivative on its own axis and interpolates with CIC.
The finite Fourier sum can oscillate for exactly node-aligned pairs.

The comparison uses the [hybrid solver](https://github.com/arm2arm/openmhd-rs-/blob/5d7b96b38eb58eb9abf500b09f8977837cca5fc8/docs/C1_TREEPM.md).
It combines Gaussian-filtered, assignment-compensated TSC PM with a
reciprocal short-force octree. Here the comoving spline parameter is
ε = 20 kpc/h, following the earlier static MPI benchmark. The spline
reaches the Newtonian form at 2.8 ε = 56 kpc/h. The Gaussian split
length is 1.5 cells (292.96875 kpc/h) and the short cutoff is 12 cells
(2,343.75 kpc/h). These three different lengths have different roles.
The experiment changes the entire solver configuration and cannot
isolate the effect of the tree from the assignment and force split.

## Equal-mass pairs

The reference is the independent periodic point-force sum, checked
with two Ewald splittings. A ratio of +1 means the correct inward radial
force. A negative value means outward force. The source is on a grid node
at the box center and the other particle is offset along x. Each mass
is 0.5093952007948054 in 10¹⁰ solar masses/h, and G = 43.0187083681447
in the snapshot units. No tracer particles are present in this check.

| Separation, comoving kpc/h | Bare PM / reference | TreePM / reference |
| ---: | ---: | ---: |
| ±390.625 | −0.637805 | +1.000387 |
| ±781.250 | −2.256917 | +1.000177 |

The [four pair records](treepm/pairs.csv) also include the independent
sum over all retained raw Fourier modes. It agrees with the signed PM
force within 5e−11 of the point force. That reproduces the sign error
without an FFT or interpolation. The octree opening is 0.3. All four
pairs reach exact leaf interactions, so this test says nothing about
the error of accepted multipole groups.

## Direction and phase sample

Each run uses one source and 72 probes of mass 1e−32 times its mass.
The separate equal-mass, one-cell control for each source phase agrees
within 1e−11 in units of G m / Δ². We sampled four grid phases, four
directions, both signs and nine radii. Directions 0 to 3 are normalized
(1,0,0), (1,1,0), (1,1,1) and (1,2,3). Phase offsets in units of grid
spacing are listed in each Rust source. Each of the 288 rows reports
the inward component and the Euclidean vector error relative to the
periodic point field. See [PM](measurements.csv), [TreePM](treepm/measurements.csv)
and the [side-by-side summary](comparison.csv).

Four PM readings reverse direction. They are the node-aligned cases
above. The sample is deliberately structured and the fraction is not a
population frequency. The fully opened TreePM walk has no reversed
readings. For the 192 samples at the six radii from 97.65625 to 781.25
kpc/h, outside the spline support, the maximum relative vector error is
0.1271%. Below 56 kpc/h the unsoftened reference is shown only to
illustrate attenuation. No halo accuracy or optimal softening follows.

## Reproduction and failure history

Use a fresh checkout of the linked commit, Rust 1.85.1, the lockfile,
four Rayon workers and a single BLAS and OpenMP thread. Copy
[pm-response.rs](pm-response.rs) and [treepm-response.rs](treepm/treepm-response.rs)
to crates/cosmology/examples. Build with
`cargo build --release --locked -p cosmology --example pm-response --example treepm-response`.
Run each executable with `check` before independent single-case
invocations. The two programs accept case numbers 0 through 3 for
the phase series. The hybrid program additionally accepts 4 through
7 for the equal-mass controls. Preserve stdout CSV and stderr separately.

Slurm 7835/7836 ran PM. The initial dependency lookup in 7857 used
the wrong cache path, so no case started under that preflight. With
the corrected cache, 7859/7860 ran the hybrid phases and positive
equal-mass controls. The original signed comparison in
[original.rs](treepm/original.rs) incorrectly used the signed x force
as a positive tolerance scale for the negative displacements, so two
checks aborted. Jobs 7874/7875 used the inward radial component
for both signs, repeated all four pairs, and required the positive
controls to remain byte-identical. The phase calculations were
unchanged. [PM provenance](source.json) and [TreePM provenance](treepm/source.json)
record the two solver builds, probe identities and raw CSV hashes.
The CSV files here join the validated case outputs under one header.
