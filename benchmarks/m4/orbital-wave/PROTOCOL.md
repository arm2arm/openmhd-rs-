# Magnetic waves in a sheared orbit

DRAFT. Not registered: the limits are chosen after the 8³ and 16³ trials and
before any 32³ run. It addresses the MRI part of the open M4 item "MRI and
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
