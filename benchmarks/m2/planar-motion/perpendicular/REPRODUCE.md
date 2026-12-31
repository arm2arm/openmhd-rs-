# Perpendicular shock reproduction

The [protocol](PROTOCOL.md) was fixed at `8d28aa16c`. The [test
driver](../../../../crates/mhd-vector-pot/tests/perpendicular.rs)
is from `8b4db30efe8cf70c65930a882476c2cef3295189`. Compilation used
Rust 1.101.0, x86-64 musl, optimized binary64 arithmetic and the
locked dependencies. The release executable SHA-256 is
`40caa7de24d1fdb1a7d0a8f3a6191efda10bb5ff513ba081e3377a588a42c269`.
No production path or default was modified.

## Read the archived evidence

From the repository root stage the existing archives for one
REANA analysis job. The staging command copies the small files and
writes their checksums. Set `WORKFLOW` to a fresh name.

```sh
d=benchmarks/m2/planar-motion/perpendicular
python3 -B "$d/replay.py" results/perpendicular-replay
cd results/perpendicular-replay
reana-client run -w "$WORKFLOW" -o CACHE=off
```

[replay.py](replay.py) requests one CPU and 2 GiB with the same
digest-pinned image as the simulations. It checks all inputs, runs
the reduction, regional analysis and figure twice on REANA and
requires identical CSV, plot and log bytes. It exports the tables,
PNG, detailed log with digests, and the final packed profile.
The job retains the full per-step and cell tables in
`primary/history.csv` and `primary/cells.csv`. The original job
also used `--last-profile` with the final REANA download to
compress that profile before replay. No solver runs during
analysis. In the [analysis log](rows/analysis.txt), each profile's
L1 values are fractions in this order — density, gas pressure, Bz,
axial velocity, total energy, total pressure, and Bz/(0.8ρ).
Regional entries give percentages in the order downstream,
cut, next and farther, followed by the normalized field residual.

[campaign.py](campaign.py) checks historical REANA workflow names,
command script, executable and progress digests, test identity and
return status. A failed trial belongs in the archive. A successful
receipt validates execution only. The physical verdict comes from
[reduction.py](reduction.py). The archived commands reference
`om26-pms-c8b4db30e-` for the [five controls](rows/controls/) and
`om26-pms-8b4db30e-` for the [six profiles](rows/profiles/), followed
by the case tag and `.1`.

The controls check fluxes across the analytic discontinuity, uniform
magnetized gas at speed 0.25 on each mesh and the initial response to
the converging streams. The two shock probes save step one, require
a byte-identical checkpoint after reload and compare continuation
bytes with the uninterrupted run after steps two, three and four.
The four controls with gas use N = 16. Two uniform control uploads
were interrupted before execution. We verified all three uploaded
inputs after repair and started the same workflows. All five controls
passed before the six concurrent profiles were submitted.

## Solver

All jobs use [PeriodicMhd3](../../../../crates/mhd-vector-pot/src/moving3.rs)
on a Cartesian product of 3D periodic Voronoi generators with axial
resolution N and four generators along each transverse direction.
Initial axial spacing is h = 1/N. The transverse box widths are 4h.
Velocity, density, pressure and field use the dimensionless scales
in the [registration](PROTOCOL.md). The uniform upstream field
is represented by a harmonic mean and an initially zero periodic
potential. The solver advances the potential and reconstructs the
field by a shared-face cubic Stokes curl with support radius
4 V^(1/3). The two-stage [MHD update](../../../../crates/mhd-vector-pot/src/moving3/stage.rs)
uses limited linear traces and the pressure-weighted HLLD/HLL
flux. The default screened induction correction is active. The
force, magnetic energy and field are all present in the time update.

The fixed branch advances with `step`. The moving branch uses
[step_planar_midpoint](../../../../crates/mhd-vector-pot/src/moving3/midpoint.rs)
and centroid regularization coefficient 1/4. The discarded Euler
half-step predicts the frozen generator speeds for the full step.
The planar constraint checks each plane's velocities before taking
its first axial mesh speed. Both branches retain all 16 copies per
plane and all three vector components. The solver never averages
the measured gas or field across copies.

## Independent solution and measurements

The Rust control computes the shock in the shock frame. Separately,
the Python reduction uses decimal arithmetic and bisects compression
r between 1.1 and 3.9 in the laboratory energy jump

```text
s = 1/(r−1)
B₂ = r B₁
p₂ = p₁ + r/(r−1) + (B₁² − B₂²)/2
s (E₂ − E₁) = E₁ + p₁ + B₁²/2
```

The last relation is for unit upstream density and inward speed.
E includes thermal, kinetic and magnetic energy. The reduction
checks entropy gain, both fast-speed inequalities and the four
shock-frame fluxes independently. It also checks the previous
[perpendicular solution](../../../galaxy/stellar-winds/magnetic/shock/rows/jump.txt).
The analytic jump never enters the time update.

For each saved axial interval the reduction intersects the interval
with the two upstream regions and the resting gas between the fronts.
It averages density, momentum, total energy and Bz before recovering
velocity and gas pressure with γ = 5/3. It weights each cell by
volume inside |x−1/2| ≤ 3/16. Partial cells still use whole-cell
reference averages. The seam rarefaction travels inward at
1 + √(γ p₁ + B₁²). Every included cell must lie wholly outside
its domain of influence. Relative L1 divides the weighted absolute
error by the weighted absolute reference. Velocity uses unit
incoming speed and Bz/(0.8ρ) uses unity. Front positions are the
faces of largest outward total-pressure drop in each half-window.
Errors are signed positive outwards in units of h.

Three [divergence operators](../../../../crates/mhd-vector-pot/src/operators3.rs)
run on the reconstructed field over the entire box. They measure
the trace of a separate linear least-squares field fit, the signed
sum of arithmetic face fluxes divided by cell volume, and the same
sum using an average of component-wise limited extrapolations to
the face. Each diagnostic takes the maximum of V^(1/3) |div B| / 0.8.
The planar transverse geometry suppresses divergence in the continuum.
Agreement here does not bound divergence on arbitrary 3D meshes.

* `runs.csv` lists each gas workflow and last audited step.
* `history.csv` holds every accepted audit, including the initial
  state, for successful runs. The minima, GCL and projection
  residual include all stages, including the moving predictor.
  Other entries describe the accepted cells. Mass and energy use
  fractional drift, and momentum uses initial mass times unit speed.
* `cells.csv` holds one copy per plane after checking the others.
  Entries include sites, cell centres, widths, gas, field and exact
  reference over each cell that intersects the window.
* `snapshots.csv` contains signed bias, L1 errors, window peak Bz
  and front locations at the initial state and eight equal times.
  The initial front location fields are empty.
* `changes.csv` keeps all paired changes in L1 and bias magnitude.
  `decisions.csv` applies the registered tests per branch. No
  incomplete branch can pass.

## Spatial breakdown

The [regional analysis](localize.py) was added after the fixed
results were visible. It cannot change a verdict. It reports each
region's additive contribution to the original final errors and
biases in `regions.csv`. The two sides are combined. `downstream`
uses cells wholly between the two exact fronts. `cut` holds
intervals straddling a front, `next` the closest whole upstream
cell on each side and `farther` the other upstream cells. The
integrals use the same window and whole-cell reference as above.

For this solution Bz = 0.8ρ, including in an exact cut-cell average.
The additional signed field residual integrates Bz − 0.8ρ divided
by the integral of the exact Bz. It adds to the signed density bias
to give the signed field bias. Absolute errors do not add this way.
The region sums must recover the original whole-profile errors.

## Prepare independent jobs

The original build predates the move of build and analysis work
onto REANA. For a fresh build, run these steps in a REANA build
workflow with Rust 1.101.0, the x86-64 musl target and matching
linker, and the locked dependencies already present. Keep the
test bodies in their own subsequent REANA jobs. Use a fresh
output directory for each phase.

```sh
d=benchmarks/m2/planar-motion/perpendicular
mkdir -p results
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo test --locked --offline --release --no-run -p mhd-vector-pot \
  --test perpendicular --target x86_64-unknown-linux-musl \
  --message-format json > results/perpendicular-build.jsonl
solver=$(python3 -c 'import json,sys
print(next(q["executable"] for q in map(json.loads,sys.stdin) if q.get("executable")))' \
  < results/perpendicular-build.jsonl)
python3 -B "$d/campaign.py" controls "$solver" results/perpendicular-controls
# After independently verifying the new control outputs on REANA
python3 -B "$d/campaign.py" profiles "$solver" results/perpendicular-profiles
```

Submit each directory as a separate REANA job with a fresh name
and caching disabled. Submit independent jobs concurrently. Each
requests four CPUs and 4 GiB, four explicit Rayon workers and
one thread each for BLAS, OpenMP and Rust tests. In all eleven
historical receipts, `nproc` reported 1 and cgroup `cpu.max`
reported `max 100000`. The requests do not establish effective
parallelism, and these runs make no speedup claim. Keep fresh
progress and receipt files separate from the archive. Staging
uses the historical control verdict to select the original matrix.
For a new executable also require its own jump and branch controls
before submitting any of its corresponding profile jobs.
