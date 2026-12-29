# Periodic collisionless gravity

The `cosmology` crate advances equal- or variable-mass collisionless particles
in a periodic cube. The flat matter-plus-Lambda background uses
$H(a)=H_0\sqrt{\Omega_m/a^3+1-\Omega_m}$ and $a=1/(1+z)$.
The particle position $\boldsymbol{x}$ is comoving. The specific canonical
momentum is $\boldsymbol{q}=a\boldsymbol{v}_{\rm pec}$.

The code solves the periodic Poisson equation for the density contrast.
Writing $\boldsymbol{g}=-\nabla_x(a\Phi)$, the drift and kick integrate
$d\boldsymbol{x}/da=\boldsymbol{q}/(a^3 H)$ and
$d\boldsymbol{q}/da=\boldsymbol{g}/(a^2 H)$. Particle masses sum to
$3H_0^2\Omega_m L^3/(8\pi G)$ for box side $L$. Inputs use consistent length,
mass and velocity units. The example accepts peculiar velocities when
starting from initial conditions and restores the stored canonical momentum
when restarting from a synchronized snapshot.

Run the synchronized reference with

```sh
cargo run --release -p cosmology --example cosmology-box -- \
  INPUT BOX_LENGTH MESH_SIDE OMEGA_M H0 G INITIAL_A MAX_LOG_STEP EPOCHS OUTPUT
```

`EPOCHS` contains increasing output scale factors. The default uses
cloud-in-cell assignment and one shared logarithmic step cap. Each output
is a synchronized endpoint. `--threads N` selects a Rayon team.
`--gaussian-split-tsc EPS` selects the opt-in Gaussian force split with
triangular-shaped-cloud assignment and comoving spline softening. Its
smoothing length is 1.5 force cells and the direct correction extends to
the larger of eight smoothing lengths and the spline radius.

The [distributed CIC example](../benchmarks/cosmology/pm-evolution/README.md)
advances one synchronized dark matter box with rank-owned particles,
distributed FFT planes and collective CSV snapshots. Its input must be
sorted by ID. The 128³ restart comparison covers five early steps across
two intervals. Full-history and short-range validation remain separate.

The experimental [mutual TreePM solver](C1_TREEPM.md) uses
`--treepm-quadrupole EPS THETA` with the same TSC mesh and an octree
for the short-range term. [Force and block-clock comparisons](../benchmarks/cosmology/treepm/README.md)
measure opening and timestep errors separately.

The controls cover periodic Poisson modes, analytic expansion and drift,
linear growth and refinement, softened pairs, coincident particles,
synchronized restart and the parallel force gather. The periodic
collisionless reference and the existing isolated-gravity and MHD drivers
have separate entry points and validation gates.

[Frozen C1 foundation source](https://github.com/arm2arm/openmhd-rs-/tree/5dafe52c39136caa2e362016ea2b46c51964e300/crates/cosmology)

## Planar collapse at 50 Mpc/h

Use `--planar-pm` after the optional thread count to integrate a
z-invariant density in the same expanding background. Supply one row per
column with its integrated mass and zero z and z momentum. The total
mass normalization stays unchanged. The solver uses only x and y FFTs
and retains the original spectral gradient, CIC and shared step.
The [six-case experiment](../benchmarks/cosmology/planar/README.md)
checks 64² particle collapse, uniform expansion, linear growth and
sensitivity to timesteps and resolution. It does not enter the matched
3D verdicts below.

[![Simulated particles and measured density](images/c1_planar_20261212/collapse.png)](images/c1_planar_20261212/collapse.mp4)

The [planar gas extension](../benchmarks/cosmology/planar-gas/README.md)
couples a moving Voronoi gas to the same 64² realization, with 84% of
the mass left in collisionless matter. This pilot uses synchronized time
and PM alone. Its cell insertions change gas resolution while the
gravitational spacing stays fixed.

## Replay the matched GADGET-4 verdicts

Run the command from the repository root.

```sh
python3 benchmarks/cosmology/replay_matched_boxes.py
```

The command uses Python's standard library. It reads the original reports
from Git at `3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af` when available.
A shallow clone or a source distribution can use the [portable bundle](../tests/reference/c1_nonlinear_clock/matched-3dc41ea718.tar.gz)
automatically. A digest mismatch stops replay. The reader recalculates
power and halo decisions and prints the failing bins with the checks each
one missed. Exit status zero means the archival verdicts were reproduced.
Scientific failures are shown in the report.

The bundle holds the five original 64³ JSON files and the 32³ verification
receipt. Its `selected/` directory contains the original 32³ `validation.json`
and three `outputs/review.json` files from `independent-epoch-results.tar.gz`.
The reader checks the bundle SHA-256, exact inventory, original blob digests
and each selected member's size and digest against the frozen receipt.
The full 32³ workflow archive includes private workspace paths and is
excluded. No native particle snapshots are needed for these reduced verdicts.

To compare both sources in a checkout with the historical Git objects,
run in a fresh output directory with `REPO` set to the repository root.

```sh
set -e
reader="$REPO/benchmarks/cosmology/replay_matched_boxes.py"
python3 -B "$reader" --source git --json > original.json
python3 -B "$reader" --source bundle --json > bundled.json
cmp original.json bundled.json
```

Each explicit source disables fallback. Git replay also verifies the
complete original 32³ archive before reading its four members.

The input spectra use direct, mass-weighted particle Fourier coefficients,
with one wavevector per conjugate pair. The power bins are in units of the
fundamental mode `k_f = 2π/L`. The gate requires at least 12 independent modes
and reference power greater than four times the Poisson level. The matched
comparison requires at most 5% relative power error and coherence of at least
0.98. The final halo comparison uses periodic friends-of-friends with a
linking length of 0.2 mean particle spacings. Its two required bins use halo
particle counts as mass proxies in these equal-mass boxes.

| Campaign | Matched power bands passed | Largest matched power error | Final matched halo bins |
| --- | ---: | ---: | --- |
| 32³ particles | 0/12 | 16.96% | Both bins had fewer than 20 reference haloes (17 and 7). |
| 64³ particles | 6/12 | 14.23% | The two resolved bins exceeded their count tolerances (49 vs 72 and 32 vs 43). |

Both campaigns retain their failed verdicts. The 64³ GADGET-4 force and
timestep comparisons passed all registered power bands, while the OpenMHD-RS
timestep comparison passed one of twelve. Those campaigns used shared steps. On 27 December
2026 the [adaptive histories](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) passed the same matched limits.
The [full histories with three softenings](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md) are of 29 December.
They missed one of 24 halo counts, so issue #66 stays open.
[32³ verification](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/3ebd072099/matched-box32/verification.json) ·
[64³ verification](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/6542b4e3b/matched-box64-slurm/verification.json)

### What to investigate first

The 13 December replay of the archived 64³ campaign isolates the largest
sensitivity in the time integration. At $a=1$ the 12–16 mode band gives
the following signed differences, computed as $100(P_1/P_2-1)$.
[Resolved protocol](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/6542b4e3b/matched-box64-slurm/resolved-protocol.json)
· [Epoch measurements](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/6542b4e3b/matched-box64-slurm/epoch-3.json)

| First run | Reference | Final high band | Passing bands across epochs |
| --- | --- | ---: | ---: |
| PM 256³, max Δ ln a = 0.01 | PM 512³, 0.01 | −0.46% | 12/12 |
| PM 512³, 0.01 | PM 512³, 0.005 | −15.70% | 1/12 |
| PM 512³, 0.005 | GADGET-4 force reference | −14.22% | 6/12 |

Keep initial phases, assignment, PM grid and softening fixed. Compare
short nonlinear restart windows with another halving of the common
interval, then test short-range subcycling with identical PM endpoints.
Measure phase coherence, velocities, power and halo membership. These
ratios demonstrate sensitivity. They cannot assign all of the matched
error to the clock or establish that a smaller step alone will pass.
The [new two-component tests](../benchmarks/cosmology/coupled-box/RESULTS.md)
use small perturbations and different softening. They leave this verdict
unchanged.

To remeasure a prepared epoch from its particle snapshots, use
`python3 benchmarks/cosmology/review_matched_box.py INPUT_DIRECTORY OUTPUT.json`
with NumPy, SciPy and h5py. The input directory contains the resolved
`validation.json`, `review-input.json`, the shared `particles.csv.gz` and
the checksum-pinned snapshot and run-receipt files listed in the manifest.
The [GADGET-4 snapshot importer](../benchmarks/cosmology/gadget_snapshot.py)
also converts a complete set of native HDF5 shards to a sorted common
particle CSV and writes the source, epoch and units receipt.

## Adaptive gravity time bins

Select `--gaussian-split-tsc EPS --block-step ETA MAXIMUM_BIN` after the
optional `--threads N`. At each synchronized PM endpoint the solver chooses
the smallest dyadic bin $b_i$ with

$$
2^{-b_i}\Delta\ln a \le H(a_c)\sqrt{2\eta\epsilon a^3/|\boldsymbol{g}_i|},
$$

where $a_c$ is the proposed PM endpoint and $\boldsymbol{g}_i$ is the full
starting comoving force per unit mass. A zero force uses bin zero. Short-range
pairs kick on the faster endpoint's clock and exchange equal-and-opposite
canonical momenta. The long-range PM force uses the shared endpoints. The
driver saves the bin populations and pair kick counts in `block_timesteps.csv`.

The [frozen replay protocol](../benchmarks/cosmology/gravity_time_bins_validation.json)
uses the original short $64^3$ and late $128^3$ restart windows. The position
RMS limit is 0.00207873 comoving softening lengths. The peculiar-velocity
RMS limit is 0.05504% of the shared reference's RMS speed. These are the
rounded differences between the earlier 31- and 61-step shared-clock
endpoints on the nonlinear $64^3$ window. The late $128^3$ measurements are
an application of those limits. [Calibration record](https://github.com/arm2arm/openmhd-rs-/blob/80a1ac1931f0b3fc5b6a9105ba5f878dc875a50a/tests/reference/c1_periodic_dark_matter/96536cb/timestep-fine-slurm.json)

At late time in the original Newton $128^3$ restart, the one- and two-interval
adaptive runs took 916 and 1,118 seconds. The four shared steps over the same
window took 277 seconds. The adaptive runs scheduled 16.14 and 16.77 billion
direct short-range pair kicks and rebuilt the spatial index at every active-bin
kick.

The adaptive integrator now reuses the neighbour index while positions are
unchanged. A drift that moves any particle invalidates it. The synchronized
endpoint force gather and the next adaptive interval reuse the endpoint
index. The clock sums each bin's short-range kick factors between drifts
before evaluating the reciprocal pair impulses. Pair ownership, the
kick and drift integrals, and the long-range PM endpoints follow the original
schedule. The bin log counts scheduled pair kicks, including both factors
when a pair receives one fused impulse.

The [optimization freeze](../benchmarks/cosmology/gravity_kick_fusion_freeze.json)
keeps the original physical limits. It requires the index-only stage to
replay byte for byte. Fusion changes the floating-point addition order and
has a same-schedule tolerance of $10^{-10}$ softening lengths in position RMS
and $10^{-11}$ in relative peculiar-velocity RMS. The full evolution and
matched power and halo checks remain open.

Run the registered replay on the index-only and fused builds, then pass the
PR #92, index-only and fused replay directories to the
[equivalence checker](../benchmarks/cosmology/check_gravity_kick_fusion.py).
[Mac timings, endpoint errors and cluster sizing](https://github.com/arm2arm/openmhd-rs-/pull/93).

## 13 December 2026 UTC · nonlinear restart with individual timesteps

[Measured comparisons and receipts](../benchmarks/cosmology/nonlinear-clock/RESULTS.md)
cover the 64³ nonlinear snapshot from a = 0.59460 to 0.60601.
Eight PM intervals and individual short kicks reproduced the early
trajectory with either direct buckets or a reciprocal octree.
Opening angles 0, 0.15 and 0.30 passed the original position and
velocity limits even in the sensitivity check against 122 shared steps.
Two PM intervals still failed the position limit with both tested
short-range clocks. The full matched power, halo and temporal checks
remain outstanding.

![Measured costs and particle errors with shared and individual clocks](images/c1_clock_20261213/clocks.png)
