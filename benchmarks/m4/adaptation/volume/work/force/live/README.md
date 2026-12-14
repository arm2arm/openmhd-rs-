# Live gas and dark matter through a Voronoi contact

14 December 2026 UTC · [Plan](PLAN.md) · [Measurements and hashes](../../../../../../../tests/reference/m4_face_work/9119760381/checks.json) · [Earlier frozen comparison](../README.md)

**The improvement in particle forces survives on live trajectories.**
On this short nonexpanding trajectory, TSC TreePM with 64³ force nodes
brings the final particle positions much closer to the direct periodic
trajectory than 8³ cloud-in-cell (CIC). The experiment advances **27
magnetized gas cells and 64 particles**. It uses a prescribed mesh
crossing and shared gravity kicks. It does not test 64³ particles,
an expanding box, collapse or local gravity clocks.

## Trajectory and energy measurements

Each position and momentum error is the RMS over particles of the
Euclidean difference from the direct trajectory at the **same**
timestep at 2H. Positions use the nearest periodic image. Momentum is
canonical momentum per unit mass, equal to velocity here. Zeros in
the direct rows are by definition. Energy columns give signed changes
in box units. The last column includes the pair contribution.

| Particle method | h | RMS position error | RMS momentum error | Pair residual | Full energy change |
| --- | --- | ---: | ---: | ---: | ---: |
| cic | H | 2.0342e-5 | 5.2161e-3 | 4.2645e-4 | 4.6669e-4 |
| direct | H | 0 | 0 | 3.9173e-11 | 3.9783e-5 |
| tsc32 | H | 1.0585e-8 | 2.7097e-6 | 7.9794e-7 | 4.0581e-5 |
| tsc64 | H | 4.0217e-9 | 1.0272e-6 | 3.4820e-7 | 4.0131e-5 |
| cic | H/2 | 2.0346e-5 | 5.2151e-3 | 4.2649e-4 | 4.6633e-4 |
| direct | H/2 | 0 | 0 | 1.0853e-11 | 3.9565e-5 |
| tsc32 | H/2 | 1.0585e-8 | 2.7097e-6 | 7.9796e-7 | 4.0363e-5 |
| tsc64 | H/2 | 4.0205e-9 | 1.0275e-6 | 3.4819e-7 | 3.9913e-5 |
| cic | H/4 | 2.0347e-5 | 5.2148e-3 | 4.2650e-4 | 4.6620e-4 |
| direct | H/4 | 0 | 0 | 2.7835e-12 | 3.9469e-5 |
| tsc32 | H/4 | 1.0585e-8 | 2.7097e-6 | 7.9797e-7 | 4.0267e-5 |
| tsc64 | H/4 | 4.0202e-9 | 1.0276e-6 | 3.4819e-7 | 3.9817e-5 |

The differences between **direct** trajectories at H and H/2 were
5.6340e-9 in position and 1.3867e-6 in momentum. Between H/2 and H/4
they fell to 1.4145e-9 and 3.4507e-7. The ratios of 3.98 and 4.02 are
consistent with second-order time convergence for this short particle
orbit. Both gravity and gas caps change together. This does not measure
the order of the gas integrator in isolation.

We also recomputed the point field at each method's own positions.
Peak relative RMS particle-pair force errors across all levels were
24.39% for CIC, 0.01267% for TSC 32³ and 0.00482% for TSC 64³.
These figures describe the force at common positions. Trajectory
errors in the table accumulate along different paths.

**The energy question remains open.** With direct particle forces,
quartering h reduced the signed pair residual by a factor of 14.1.
The full energy change fell just 0.79%, to 3.9469e-5. At H/4, using
TSC 64³ instead of direct forces increased the full change by about
3.48e-7, close to the TSC pair residual. The larger remainder
persists with direct particle forces. Test the consistency of gas
self-gravity and gas–particle work with the moving volume weights
next. This result alone cannot distinguish those two contributions.
No solver default or M4 acceptance decision changes.

## Contact, conservation and magnetic diagnostics

All 12 trajectories passed the replay and matched their native restarts.
Every history at every depth recorded 20 face births and 20 retirements.
Between 12 and 24 changes had deferred transfers. All pending balances
cleared at synchronization. The maximum independent contact ledger
error was 4.07e-18 and the maximum geometric conservation error
was 2.05e-15. Over the force samples the minimum density was 0.97228
and the minimum pressure was 0.98149. Maximum absolute joint mass,
momentum or applied-work error was 2.28e-15. The largest net force
component across removed CIC and replacement particle forces was
2.95e-15 or less.

At 0, H and 2H we measured three [independent divergences](../../../../../../../crates/mhd-vector-pot/src/operators3.rs).
The largest absolute values over all cells, samples and runs in field
per box length were 4.095e-5 for the trace of the linear least-squares
field gradient, 7.142e-5 for the finite-volume flux of the arithmetic
face mean and 1.489e-4 for the flux of the mean of the two reconstructed
face fields. The last reconstruction limits each component to its
neighbour extrema. Both finite-volume measurements divide the signed
face sum by the cell volume. These are measured diagnostics and carry
no new physical acceptance threshold.

## Which interactions change?

The [27-cell chain](../../../../../topology-clocks/GRAVITY.md) is a
short, prescribed moving Voronoi contact with 64 live particles in a
periodic unit cube. Calculations use binary64, G = 1, fixed scale
factor one, no expansion, unit magnetic permeability and an ideal
gas with γ = 5/3. Gas follows the same magnetized wave in every
initial condition. Particle mass is 1/16 apiece. Particle velocities
initially vanish. The force meshes count nodes per axis.

At each opening and closing kick, solve the full problem using the
original [8³ volume-integrated CIC](../../../CONTACT.md). This uses
the current gas polyhedra for deposition and the transpose for the
gas acceleration. The CIC control uses that result unchanged. For the
other three runs subtract only the 8³ particle-only acceleration and
add the new particle-only field at the **live** positions. Leave
gas–gas and both gas–particle directions on the same CIC scheme. The
gas responds to changes in the particle positions at subsequent kicks.

* `direct` uses the [periodic point kernel](../README.md) with one
  equal-and-opposite pair update and rejects separations at or below
  2.8 × 0.0015. All direct sums are over particles only.
* `tsc32` and `tsc64` use the Gaussian split with triangular-shaped
  cloud assignment, softening 0.0015 and a mutual octree at zero
  opening angle. The code checks that no group was accepted. This
  isolates force mesh and splitting errors. It gives no measurement
  of finite-angle multipole accuracy or large-tree scaling.

For potential energy start with deposited energy minus the particle
diagonal. Keep the gas self term. Subtract the particle-only CIC pair
energy and add the corresponding direct energy or the sum of long-range
TSC pair and short-range tree energies. The control skips both changes.
Compare signed changes in code units. The different estimators can
have different energy offsets.

## Timesteps and checks

Each run advances to 2H with H = 1/256. Gravity uses synchronized
kick–drift–kick intervals of length h. Gas has two local timestep
caps h and h/2. The single contact occurs at (3/8 + 1/2048)H.
The driver checks the three certified topology histories at levels
8, 9 and 10 on the interval containing that time. It checks the
independent mass, momentum and energy ledger, mixed-clock faces
and pending transfers through the changes. A failure at the closing
force must leave the entire accepted parent unchanged. At H, restore
the joint checkpoint, including the force law and clock check, and
repeat the second half. Require exact final native bytes and agreement
of the repeated trace.

The [replay](verify.py) reconstructs each particle half kick, periodic
drift, gas impulse and mechanical work, checks the clocks and follows
the particle and gas states across intervals. It checks positive mass,
volume and pressure, the box volume, both momentum sums, and closure
of the applied energy budget to 1e-10. It compares all three coarse CIC
particle frames to the prior archived trajectory and all four initial
force errors to the [frozen measurements](../README.md).
The [force replay](forces.py) separately passes just the live masses
and positions to the point-comparison executable. It checks the old
CIC and new pair momentum sums, the replacement pair energy and
accelerations, and compares each endpoint to the direct field at the
same positions. Both executables share the Rust kernels. This is a
check of coupling and bookkeeping, with no second implementation of
the point kernel.

For each particle sum its mass times the dot product of its nearest
image displacement with the average pair acceleration over the
interval. Add the change in pair potential and sum over intervals to
obtain the signed pair residual. For the full system use the change in
gas total energy plus particle kinetic energy plus the full potential.
Compare it with the potential change plus measured kick work. A small
error in **applying** the kicks does not guarantee a small full-system
energy change.

## Reproduce the comparison

Source `911976038100ae0524bcbf0d54419aac14532ea4` contains the
[driver](../../../../../../../crates/cosmology/examples/adaptive_gravity/contacts/live.rs).
Job 2207 on nnewl2 used Rust 1.97.1 and passed 44 release tests,
strict example Clippy, invalid-clock rejection and an injected late
force failure. Job 2208 used Rust 1.85.1 and passed 912 workspace
tests with 10 ignored. Both used 16 CPUs each. Each independent
trajectory used four Rayon workers, one thread per external library
and a 12 GiB request. Each replay used one core. Job 2237 passed the four archive tests, including rejection of altered
force clocks, particle states, contact records, work and restarts.
Refined runs depended
on the previous four trajectories and a successful independent replay.

| h | CIC | Direct | TSC 32³ | TSC 64³ | Joint replay | Force replays |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| H | 2209 | 2210 | 2211 | 2212 | 2213 | 2224–2227 |
| H/2 | 2214 | 2215 | 2216 | 2217 | 2218 | 2228–2231 |
| H/4 | 2219 | 2220 | 2221 | 2222 | 2223 | 2232–2235 |

From the repository root, build both examples. The first driver
invocation exercises rollback. For each of `cic`, `direct`, `tsc32` and
`tsc64` supply refinement 1, 2 or 4 and a thread count. The example
shows one trajectory. Use a fresh directory for each build.

```sh
cargo build --locked --release -p cosmology --example adaptive-gravity --example periodic-force-check
bin="${CARGO_TARGET_DIR:-target}/release/examples"
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
"$bin/adaptive-gravity" live late 1 4 > rollback.txt
"$bin/adaptive-gravity" live tsc64 1 4 > tsc64-1.txt
gzip -cn tsc64-1.txt > tsc64-1.txt.gz
dir=benchmarks/m4/adaptation/volume/work/force/live
python3 -B "$dir/forces.py" "$bin/periodic-force-check" tsc64-1.txt.gz tsc64 1
```

With all four files for a level in the same directory, run
`python3 -B "$dir/verify.py" . --level 1` before advancing to level
2, then repeat for levels 2 and 4. Replay the complete archived
comparison and corruption tests with Python 3.11 or later.

```sh
python3 -B benchmarks/m4/adaptation/volume/work/force/live/verify.py
python3 -B benchmarks/m4/adaptation/volume/work/force/live/test_live.py -v
```
