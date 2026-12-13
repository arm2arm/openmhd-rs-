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

## Results on source `6f7901a721`

The [measured cases and receipts](../../../tests/reference/m4_contact_gravity/6f7901a721/checks.json)
cover one shared-memory process with Rayon in each physical case. Newton
job 1748 ran six cases concurrently on a 48-core node and started the
original adaptive comparison as a slot became available. REANA ran the
five contact cases as separate workflows after an independent release
build. A first REANA launcher used a misspelled test filter. The preflight
stopped at zero selected tests. Only the corrected build supplied the
REANA results. The solver source was identical.

Both platforms passed all five cases. The first window contained a
change in connectivity with work pending on inactive cells. Each level
had 20 face births and 20 retirements. The second window took the
ordinary path. Resuming at H reproduced the final 27-cell, 64-particle
checkpoint byte for byte within each build. The two platforms produced
different checkpoint hashes. Over the three accepted modes, the largest
difference in any recorded final component, including the divergence
diagnostics, was 2.04e−17 or smaller.

| Level | Guarded intervals | Mixed face intervals | Changing faces with deferred gas | Individual commits | Equal-clock commits |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 259 | 7,770 | 24 | 4,635 | 6,993 |
| 9 | 515 | 15,450 | 24 | 9,243 | 13,905 |
| 10 | 1,027 | 30,810 | 24 | 18,459 | 27,729 |

The maximum absolute difference between mixed and equal clocks at 2H
was 7.460e−8 or smaller in the recorded gas and field components and
5.581e−10 or smaller in particle positions and momenta. Turning gravity
off changed at least one gas momentum by 6.672e−4 and one particle
momentum by 2.354e−2. Rejection by the history reviewer stopped before
the closing force. A separate failure after computing the closing
particle impulse also preserved the initial joint bytes.

For the mixed run, the maximum gas replay residual was 9.385e−19 of its
gas scale. Combined mass and momentum residuals were below 1.666e−16 and
the work residual below 1.787e−16 in absolute code units. The final
maximum absolute divergence was 4.014e−5 by linear cell least squares,
6.970e−5 by the arithmetic face sum divided by volume, and 1.190e−4 by
the limited face sum divided by volume.

## Why the energy test stays open

The gas gained 1.4045323e−3 of energy. Particle kinetic energy rose by
1.2296802e−3. The PM pair estimate fell by only 8.3804790e−4. The sum
increased by **1.7961646e−3**, or 0.07583% of its initial value, over
2H. Equal clocks changed this residual by 3.953e−9 or less. Preserving
the kick work and replaying the fluxes do not ensure that the change
in potential accounts for that work.

[An independent calculation](pm_work.py) reconstructed the endpoint
Voronoi cells from the prescribed trajectories using SciPy/Qhull. It
assigned each source separately by cloud in cell and used NumPy Fourier
transforms with the zero mode removed. Both potential estimates agreed
with Rust to 7.217e−16 or better. The pair estimate subtracts the
diagonal of the deposited quadratic form. To divide cross terms, the
calculation replaced the gas positions, gas masses and particle positions
in all six orders and averaged each increment. This is one accounting
convention. It does not uniquely assign the cause of the drift.

| Change or residual in the mixed run | Deposited energy | Pair estimate |
| --- | ---: | ---: |
| Moving gas centroids | −5.982e−6 | −1.306e−5 |
| Transferring gas mass | −8.348e−5 | −8.074e−5 |
| Moving particles | −1.556e−3 | −7.442e−4 |
| Gas energy gain plus both gas terms | +1.315e−3 | +1.311e−3 |
| Particle kinetic gain plus particle term | −3.265e−4 | +4.854e−4 |
| Combined residual | +9.886e−4 | +1.796e−3 |

![Gas and particle energy residuals for both potential estimates](../../../docs/images/gravity-contact-budget.png)

The gas residual is large with either convention. The particle residual
changes sign. No compensating energy was added.

The [centroid grid and clock study](../../../tests/reference/m4_contact_gravity/6f7901a721/force-clock/README.md)
then held the gas schedule fixed and shortened the gravity interval
eightfold. This changed the pair residual by just 0.027%. The particle
spectral work remained different from the line integral of the pair
energy gradient. Using the latter force directly would lose momentum
balance in these states. Increasing the PM resolution gave no monotone
drift trend at this fixed number of carriers.

The [volume comparison](../adaptation/volume/CONTACT.md) changed the gas
assignment on the original mixed schedule. With the original definition
of energy applied to both runs, drift fell from +0.07583% to +0.02581%.
All five diagnostics still showed a drift. The two gravity assignments
need separate resolution tests.

## Replay

The first command checks the archived traces and receipts with Python 3.
The second recomputes the [potential partition](../../../tests/reference/m4_contact_gravity/6f7901a721/partition.json)
with NumPy and SciPy. Compare floating-point values within 1e−11 across
independent libraries.

```sh
p=benchmarks/m4/topology-clocks
r=tests/reference/m4_contact_gravity/6f7901a721
python3 -B "$p/verify_gravity.py" "$r"
python3 -B "$p/pm_work.py" "$r/traces.json.gz"
```

Newton job 1749 passed 878 enabled tests in the locked workspace with
level 1 test optimization, debug assertions and overflow checks. All
ten ignored geometry cases ran separately and passed on REANA, along
with the debug restart and 25 standalone MPI tests. The release build
on Newton passed seven focused checks. REANA ran five of them.
The contact cases have no MPI calls. The separate MPI tests exercise the
existing fixed-support API. The earlier unforced chain reproduced the
entire Newton trace at `e8193869e1`. The original retained-source
comparison reproduced all physical output lines at `779654b2bd`.
