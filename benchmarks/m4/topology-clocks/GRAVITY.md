# Gravity across a changing 3D Voronoi contact

Registered on 13 December 2026 UTC before measuring the coupled cases.
This is a short test of how self-gravity interacts with the gas integrator.
The two gravity impulses remain synchronized. Gas cells may have different
timesteps between impulses. No owner is inserted or retired inside a window.

## Experiment

Use the [27-cell chain](README.md) with its off-grid prescribed crossing,
nonuniform gas and magnetic field, periodic unit box, binary64,
total-energy ideal MHD and gamma 5/3. Use the same three certified levels
8, 9 and 10. Run two windows of length H = 1/256 in code units. The first
crosses the contact. The second follows the changed connectivity.
Use the [64 live particle initial conditions](../adaptation/GRAVITY.md),
8³ periodic particle mesh, one centroid source per cell, unit gravitational
constant, scale factor one and no expansion. Recompute the field for both
species at the two ends of each window. Kick both species for H/2, drift
particles once for H and use the accepted cell integrals at the end of the
hydro step for the closing density assignment. The particle trial remains
private until the closing gas kick succeeds.

Run the following command separately for each of the five modes with
eight Rayon threads and one BLAS/OpenMP thread per run.

```sh
cargo build --release --locked -p cosmology --example adaptive-gravity
target/release/examples/adaptive-gravity contact mixed 8
```

| Mode | Required evidence |
| --- | --- |
| `off` | Disable both forces. Check the original two gas bins and unchanged particle trajectories. |
| `equal` | Active PM, equal gas ceilings. Every owner commits at every event knot. |
| `mixed` | Active PM, two gas ceilings. A gas balance is pending on a face that changes status on every refinement level. |
| `reject` | Reject the event after the three histories have passed the independent replay. Only the opening force runs. |
| `late` | Fail the closing force after the event review and private particle update. |

## Checks and boundaries

1. Preserve all [contact checks](README.md) on the three refinement
   histories, including positive gas, actual face birth and retirement,
   the native comparison and geometric conservation bounds. Independently
   recreate the opening momentum and energy increment. Then replay both
   physical face samples and the geometric contribution for each owner,
   including pending balances, within 1e−10 of each gas scale.
2. On accepted windows require a synchronized endpoint, two force samples
   at the correct times, a nonzero gas force in both active modes and
   absolute errors below 1e−10 in combined mass, momentum and the energy
   change after subtracting the applied gas and particle work. Both
   injected failures must preserve the initial joint checkpoint exactly.
3. Restart after H and compare the entire second window with uninterrupted
   evolution. Require identical final joint bytes at 2H. Compare the
   active mixed and equal gas runs at 2H, using 1e−4 absolute component
   error for the conserved cell integrals, vector potential, cleaning
   scalar and field, and 1e−6 for particle positions and momenta.
   Require a measurable difference from disabled gravity above 1e−10
   in both gas momentum and particle momentum.
4. Report cell least-squares divergence and both the arithmetic and
   limited face sums divided by cell volume separately. Record the change
   in gas energy plus particle kinetic energy plus PM pair energy. Applied
   kick work alone does not establish conservation of this total.
   The short experiment cannot qualify force convergence, gravitational
   collapse, independent gravity bins, MPI contacts or adaptive remapping.
