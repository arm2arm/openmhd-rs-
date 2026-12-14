# Momentum force and gas transport on smooth periodic flows

14 December 2026 UTC · [Gravity #15](https://github.com/arm2arm/openmhd-rs-/issues/15) · [Earlier entropy failure](../force/live/transfer/README.md)

The energy-only trial at `59a94ca0` failed the resolved gas entropy
check in 52 of 56 intervals. Keep the kinetic energy change in both
half kicks. Test two alternative **reciprocal cross forces**. These
are project experiments. No change to solver defaults is authorized
by these comparisons.

## Operators

Keep both self forces on the spectral particle mesh. For a face
from i to j write S for the area times outward normal from i.
Let R interpolate a cell quantity to that face by averaging the
two owner values. Compare this with the mean of the two unlimited
linear reconstructions at its centroid, using the existing periodic
one-ring least-squares gradients. For any cell momenta p use the
adjoint of this central part of the laboratory-frame mass flux,

    Σ pᵢ · aᵢ = −Σ (R(p/V) · S) (φⱼ − φᵢ).

Here φ is the volume-integrated CIC gather of the particle potential.
The corresponding reaction on particles uses the same deposition
and symmetric Poisson kernel. Put −S R(m/V) on i and +S R(m/V) on j,
deposit the three signed fields through the gas weights, convolve
and gather at particle positions. Check the net impulse without any
uniform subtraction. Verify the adjoint with independent momenta,
irregular shapes, periodic images, nonzero grid offset and unequal
masses. Reject stale geometry. The actual Riemann flux can differ
from this central interpolation. Measure that discrepancy.

## Controls fixed before running

Use binary64 ideal MHD, γ = 5/3, G = a = magnetic permeability = 1,
a periodic unit cube, 4³ gas cells, a 4³ CIC mesh and 4³ live particles
starting at its nodes. Take particle masses (1 + 0.25 cos(2πx))/64,
zero particle velocity, constant pressure one and constant longitudinal
field 0.25. Initialize the gas density and longitudinal velocity with
cell averages of 1 + 0.12 sin(2πx) and 0.125 − 0.06 sin(2πx).
Compare stationary generators and a prescribed translation at 0.125
along x with the same initial physical state. Use synchronized gravity
steps h = H and H/2 through 2H, H = 1/256, with gas caps h and h/2
on alternate x layers. For each mesh and timestep evolve the spectral,
constant and linear variants independently. Compare all variants to
the analytic initial continuum mode as a resolution diagnostic.
Check the discrete force separately on regular grids with 4 and 8
cells per axis and equally resolved force meshes and particles.

Before refinement, require both equal and opposite total momentum
exchange and the force–flux identity at the force samples to 1e-10
absolute error for the relevant operator. Require finite states,
positive density and pressure, conservative gas integrals, volume
closure, reproducible joint restart, independent initial forces,
force and work replay and pressure reconstruction. Report the three
independent magnetic divergences at synchronization. Treat a decrease
in periodic mass-weighted log(P/ρ^γ) larger than 1e-10 as a failed
entropy check. Record and retain failures. Use separate jobs for each
case, one BLAS thread, four Rayon workers and no more than 8 GiB per
evolution. Stop dependent cases after a failed prerequisite.

Compare actual signed gas work plus the gas contribution to cross
potential change. Separate transport relative to the moving mesh,
weight changes and both species' self terms. Report force errors
and total energy as well. A reduction in one residual is insufficient
for adoption. Continue to fluid-selected motion, independent force
and spatial convergence and changing contacts only after evaluating
the smooth comparisons.
