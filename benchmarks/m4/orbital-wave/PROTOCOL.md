# Magnetic waves in a sheared orbit

`openmhd-orbital-wave-v1`, registered 24 December 2026 before any 32³ run. The
8³ and 16³ results in the last section were seen before. It addresses the MRI part of the open M4 item "MRI and
magnetic collapse cases with necessary boundary physics".

## Problem

Gas at unit density orbits with angular frequency Ω = 1 about z. In the frame
that turns with it, the background moves with −qΩx along y, q = 3/2 (Keplerian
shear). A uniform field B₀ points along z. Velocity u is measured from the
background. For a state that does not vary along y,

    ∂t u  = (gas and Lorentz forces) + (2Ω u_y, (q − 2)Ω u_x, 0)
    ∂t B  = curl(u × B) + (0, −qΩ B_x, 0)
    ∂t A  = u × B + (qΩ A_y, 0, 0)          (up to a gradient)

The coordinate x no longer appears, so ordinary periodic boundaries are exact.
This is the shearing box restricted to such states. Shear-periodic boundaries
are needed once the flow varies along y.

A wave with wavenumber k along z has the velocity u(t) sin kz and the field
b(t) cos kz, both horizontal. With ω = kB₀ for unit density, its growth rate γ solves

    γ⁴ + (κ² + 2ω²) γ² + ω² (ω² − 2qΩ²) = 0,   κ² = 2(2 − q)Ω².

ω² = 15/16 for one wavelength in the box gives the fastest growth, γ = 3/4.
Two wavelengths have ω² = 15/4 > 2qΩ² and are stable. The sound speed is 1/4
and γ_gas = 5/3. The initial speed amplitude is 10⁻³ along x, so nonlinear terms are
far below the errors of the mesh. The reference integrates the four linear
amplitude equations.

- `1`: the growing wave starts on its eigenvector and grows by e^1.5 = 4.48.
- `2`: the stable wave starts with u_x only and oscillates.

Both end at t = 2.

## Method

`PeriodicMhd3::orbit_synchronized_mhd` applies the exact solution of the source
terms for half an interval before and after each interval of the solver. Mass
and thermal energy stay fixed. The program is
`crates/mhd-vector-pot/examples/orbital-wave.rs`:

    orbital-wave 1|2 through|flow|fixed N 12N 1 2 THREADS

Each interval has two equal gas steps. Cells start on a lattice displaced by up
to 0.15 widths per axis. In `flow` the gas moves along z at 1/4 and the mesh
follows it with centroid regularization. In `through` the mesh moves at up to
0.05 along each axis, independently of the gas. `fixed` uses the undisplaced
lattice at rest.

Errors are L1 differences of the cell averages of u_x, u_y, B_x and B_y over the
L1 size of the exact velocity or field wave.

## Limits

`1 through`, `1 flow` and `2 through` at 8³, 16³ and 32³.

| Check | `1` (growing) | `2` (stable) |
| --- | --- | --- |
| Each of the four errors at 32³ | ≤ 0.5% | ≤ 3% |
| Least-squares order of each error over the three sizes | ≥ 1.8 | ≥ 1.8 |
| Mean growth rate at 32³ | within 0.5% of the exact rate | – |
| Projected velocity and field amplitude in every printed row at 32³ | – | ≤ 1.01 of the largest exact amplitude in the run |
| Faces that appear at 16³ and 32³, each | ≥ 1000 | ≥ 1000 |
| Mass, vertical momentum over the mass, and volume defect at 32³ | ≤ 1e-12 | ≤ 1e-12 |
| Solver residual | ≤ 1e-9 | ≤ 1e-9 |
| Pressure | positive | positive |

**Steps.** `1 through` at 16³ with 24N intervals instead of 12N: each error
changes by at most 10% of its value.

`summary.py` applies these limits. A failed limit stays failed.

## What a pass would not show

- Flow that varies along the orbit, shear-periodic boundaries, or turbulence.
- The nonlinear stage, a mean field along the orbit, or stratification.
- Individual clocks, refinement or gravity together with the orbital terms.

## Trials before registration

Revision `1d6e8e13`. The limits were chosen after these runs.

| Waves | Cells | N | Intervals | Radial velocity | Azimuthal velocity | Radial field | Azimuthal field | Growth rate | Exact | New faces | Seconds |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | fixed | 8 | 96 | 5.000% | 5.436% | 5.330% | 4.875% | 0.7122 | 0.7500 | 0 | 21 |
| 1 | fixed | 16 | 192 | 0.677% | 0.711% | 0.697% | 0.668% | 0.7451 | 0.7500 | 0 | 303 |
| 1 | flow | 8 | 96 | 4.972% | 5.110% | 5.102% | 4.523% | 0.7142 | 0.7500 | 199 | 68 |
| 1 | flow | 16 | 192 | 0.674% | 0.667% | 0.665% | 0.617% | 0.7454 | 0.7500 | 2210 | 1063 |
| 1 | through | 8 | 96 | 4.915% | 4.686% | 4.687% | 4.175% | 0.7169 | 0.7500 | 857 | 78 |
| 1 | through | 16 | 192 | 0.666% | 0.628% | 0.615% | 0.577% | 0.7457 | 0.7500 | 7185 | 1421 |
| 2 | through | 16 | 192 | 5.376% | 10.702% | 11.775% | 4.743% | – | – | 7185 | 1392 |
