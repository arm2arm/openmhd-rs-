# Local timesteps through changing 3D Voronoi contacts

[Measurements and rejected trials](RESULTS.md) · [Archived checks](../../../tests/reference/m4_topology_clocks/)

[Local gas clocks with live particles and periodic gravity](GRAVITY.md)

13 December 2026 UTC. Registration before the first measurement. This is
a project integration experiment with periodic total-energy ideal MHD,
binary64, gamma 5/3 and unit box, permeability and code units. It is
separate from the original C01, C02, C03 and M4 acceptance records.

Use the locked Rust 1.85.1 `topology-clocks` example. The arguments are
path, field, frame and number of worker threads. Keep each case separate.
The 27 generators use the tensor product of 1/8, 7/16 and 13/16 on each
axis. The middle x column requests half the nominal interval H = 1/256.
The magnetic background is (1/4, −1/8, 1/2). Uniform gas has unit pressure
and density. The wave adds a y-dependent perturbation to density, pressure,
velocity, vector potential and cleaning scalar. It compares resolutions of
the same initial data, without assuming an exact wave solution.

1. For the smooth control retain all generator positions. For birth and
   death, move the central generator along x at 1/8, with grid alignment at
   the beginning or end. For cross and shear, align at 3H/8. Shear moves
   the entire middle y layer. Require actual births and/or deaths in
   each of the three recorded branches, with mixed faces, deferred gas
   and fewer commits than on the shared clock.
2. Keep the existing level 8, 9 and 10 guards, physical face and endpoint
   comparisons (1e−4), finest relative sweep bound (1e−4), positive gas,
   volume closure (1e−12), mean field and solve limits (1e−9). For
   every stage endpoint independently scatter both physical samples and
   the geometric exchange. Require the predicted and pending gas integrals
   within 1e−10 of the corresponding box scales. Require the uniform
   primitive errors below 1e−10 and the final checkpoint to restart
   byte exactly. A failure leaves the previously synchronized state intact.
3. After the controls, compare wave and boosted wave. Add (1/4, −1/8, 1/16)
   to both gas and mesh, undo it on the final gas and measure the largest
   absolute component change of the primitive fields, target 1e−8.
   Report the maximum absolute cell linear least-squares divergence and
   the two oriented face-sum divergences (arithmetic and limited) divided
   by volume. Retain all failures and separate every source revision.

The event solver uses the complete certified positive-contact catalogue
to apply the 2:1 neighbour limiter. On each refinement branch the fastest
nominal bin follows that branch's dyadic mesh plus all guard knots.
Slower owners close at the corresponding powers of two. Face quadrature,
geometric corrections and the screened magnetic correction share the
guarded grid. Inactive owners use committed gas plus pending transfers
and their own start derivative for raw potential and cleaning. They
apply the trapezoidal derivative correction when due. This is a
correctness-first comparison with all faces evaluated at every guard.
Only a synchronized parent can open an event. No in-flight flux is
converted to a new face index. Cell insertion and retirement remain
separate operations between windows.

## Automatic dispatch and off-grid contacts

The second revision uses the ordinary moving integrator first on every
changing path. A negative fixed-support certificate at the start of a
window selects the local event solver for exactly that window. Other
errors propagate. Run the smooth negative control on the ordinary path
as a Rust test. The smooth example continues to force event quadrature
for comparison. A zero witness budget must reject a real change and
preserve the parent.

The offset path moves the central generator through alignment at
H × (3/8 + 1/2048), between the regular nodes of all three levels.
For this and the following two paths require a face appearance or
retirement with a nonzero pending balance on an inactive neighbour in
each refinement. The fluid case selects that same initial relative
velocity from the actual gas (pure advection). The Lloyd case adds one
prediction iteration with a maximum correction of 1% of the local
sound speed. The latter two use the wave density, pressure and potential,
with translation plus the central velocity in place of the sinusoidal
velocity. Recompute the actual trajectory for the whole candidate
window and require both births and retirements. Keep the error limits
above and publish only after the history checks pass.

## One-sided magnetic reconstruction

The original topological curl rejected a non-simple moving vertex at
Cartesian alignment in the birth and crossing cases. Retain the failed
controls. Use the existing periodic metric curl throughout each new run,
including initialization and restart. At an exact Cartesian split its
incoming and outgoing analytic derivatives differ. The arriving Heun
predictor uses the past side and the next step departs on the future
side. Keep the same generators, velocities, trajectories and gates.
Other magnetic profiles and the solver defaults remain unchanged.

## Shared-clock comparison

After the uniform controls, run `wave` with `rest`, `sync` and `boost` in
separate jobs. The `sync` control uses the existing synchronized event
solver and commits every owner at every guard. Compare on matching
branches and require identical interval, birth and retirement counts.
Require maximum absolute errors of at most 1e−8 between the local and
shared endpoints for each gas primitive, magnetic component, vector
potential component and cleaning scalar. The boost comparison uses
the physical primitives alone, since the gauge is frame dependent.
The last four numbers of the extended cell record are A and phi.

For the full set of 24 runs on Newton, submit
`sbatch benchmarks/m4/topology-clocks/newton.sbatch` from the repository
root. The [replay launcher](newton.sbatch) expects a clean checkout,
Rust 1.85.1, cached Cargo dependencies, Python 3 and a writable results
directory. It builds offline and runs four groups of six processes.
Each group must pass the native checks and the Python comparisons before
the next starts. The output under `results/topology-<job>` includes the
revision, toolchain, binary digest, logs, reductions and trace hashes.
The archived runs used isolated source bundles and node-local builds.

For a single comparison use the following commands.

```sh
cargo build --locked --release -p mhd-vector-pot --example topology-clocks
target/release/examples/topology-clocks offset wave rest 8 > rest.log
target/release/examples/topology-clocks offset wave sync 8 > sync.log
target/release/examples/topology-clocks offset wave boost 8 > boost.log
python3 -B benchmarks/m4/topology-clocks/review.py rest.log sync.log boost.log
```

## Irregular predictive Lloyd control

The `jitter wave` triplet uses the same gas velocity, predictive Lloyd
iteration, step ceilings and checks as `lloyd wave`. Perturb all 81
coordinates in owner and xyz order before applying the central offset.
Starting at 0x3271a6bd, take the upper 16 bits of each successive
32-bit linear congruential state (multiplier 1664525 and increment
1013904223), subtract 32768 and divide by 2²⁷. The displacement is at
most 2⁻¹² in each coordinate. This removes the prescribed Cartesian
coincidence. Require both a birth and a retirement in each trajectory
and at least one changing contact with an inactive owner carrying
deferred gas in each local branch. Run this as a separate test of
generic positions after the uniform controls.

## Adaptive continuation

The `chain wave` triplet follows the same first window as `offset wave`.
Split the moving central cell at the common boundary. The first
ordinary tick samples the fastest face midpoints. Require zero commits
then, and require a mixed-face commit and a nonempty pending register
at the first fast-cell close on the second tick. Restart and advance
both copies on the 28-cell mesh to 2H with the same individual timesteps.
Require identical ticks, retire exactly the inserted child, compare the
two edit reports and require byte-identical adaptive checkpoints at 2H.
Check both edits against the 1e−10 gas budget and report the change in
integrated magnetic energy for each. Compare the final 27 cell states
across the three frames using the same 1e−8 bounds. The shared-clock
control uses shared steps during the first window only.

## Polygonal one-sided derivatives

On a partially deformed epoch, the plane of a face with generator
separation d and relative speed u satisfies d · x = |d|²/2. Work in
the left generator's moving coordinates. The normal speed at a
point x is α = u · (d − x)/|d|. The centroid and covariance determine
the integrals of α and xα over the face. Combine these with the normal
rotation and the Reynolds boundary term for each edge.

The [implementation](../../../crates/moving-mesh/src/three_d/oracle/product/departure/polygon.rs)
intersects the exact active planes at both endpoints. In the tangent
plane the other constraints bound transverse edge speed by affine
functions of position. A surviving edge follows the smallest outward
bound. For a face opening along a line integrate the positive part of
the gap between the minimum upper and maximum lower bounds. Split the
edge exactly where the active bounds change. Two Gauss points on each
segment integrate the degree-two basis times this affine speed.
An isolated vertex has zero first-order area. Both incident owners
use a single oriented moment rate with opposite signs.

Before the new coupled runs, require the ten oriented moments to
agree with the existing Cartesian formula within 2e−13 on both sides.
On a partially displaced grid compare to the three-point forward and
backward differences of independent full rebuilds at h = 2⁻¹⁹ and
2h, with maximum absolute error below 2e−8. Require area-vector
closure within 1e−12 of the sum of absolute rates. Only the quadratic
periodic metric profile uses this additional path. Keep the original
three Lloyd cases and all error limits.
