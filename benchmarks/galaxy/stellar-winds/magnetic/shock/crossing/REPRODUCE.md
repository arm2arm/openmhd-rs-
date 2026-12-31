# Replay the first crossing study

The [protocol](PROTOCOL.md) was fixed at `6449353e5` before running
the [test driver](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/crossing.rs)
and [substep observer](../../../../../../crates/galaxy-sim/src/magnetic/carried/stages/crossing.rs)
at `6f63bc901`. That source changes only test code and test hooks.
The measured Linux release executable has SHA-256
`c1f9d14be8e3a06ffa98f6fc43f1647600f251337828d22d4a7e52154658337e`.

## Inspect the saved runs

From the repository root, use Python 3 and Matplotlib (3.9.4 for
the archived plots). These commands read archived measurements.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/crossing
python3 -B "$d/campaign.py" receipts
python3 -B "$d/study.py" --csv results/crossing-report
python3 -B "$d/plot.py" results/crossing-report
```

[campaign.py](campaign.py) checks 39 [packets](rows/) against the
workflow name, command, executable and output hashes and the exact
named test. Each packet starts with the workflow name and SHA-256
of `execute.sh`, followed by the unmodified progress output, a
`--- REANA receipt ---` line and the receipt. Use `xz -dc` for
the compressed profiles. A guard stop remains ineligible for a
complete comparison. An unknown failure stops the reader.

[evidence.py](evidence.py) recalculates the site coordinates,
draw hashes, label order, crossing brackets, energy and mass checks,
and three log identities. All six seed-11 runs with ordinary sharing
must reproduce their [earlier](../core/REPRODUCE.md) gas and field
restart hashes at input, the switching time and the endpoint.
As an extra check on the later endpoint partition, match each traced
cell against the older final core dump using its unique volume, then
compare x/h, density, pressure and Bz. The observer reads the last
post-heat state before the final gravity kick. The older dump follows
the kick. The largest difference across 1,536 matched cells was
4.44 × 10⁻¹⁶.

[study.py](study.py) applies the frozen screen and exports five CSVs.
All errors are fractional. Multiply by 100 for percent, differences
by 100 for percentage points. Keep signed logarithms distinct from
these relative errors. Use the three held-out seeds for the plots
and summaries. The full inventory includes the seed-11 replay.

* `endpoints.csv` gives the number of accepted gas substeps, local
  payment calls, time of restoration, re-exits and regional errors.
  `F_bias` is the signed volume-weighted error in Bz/(0.8ρ), `F_mae`
  the mean absolute value and `F_rms` the root mean square. K and
  density refer to the core. Plain `p` and `Bz` refer to the primary
  region. Use the endpoint pairs per seed for the registered screen.
* `regions.csv` gives the full [spatial moments](../precision/REPRODUCE.md#fields-and-checks)
  at their actual times and outer step counts.
* `histories.csv` summarizes each original label group with equal
  weights by ID at each event. `distance` is signed x/h and `travel`
  is s t/h. `K_up` references the incoming K = 0.6. `K_error` uses
  the downstream K throughout. Fields ending in `_mae` average cell
  magnitudes. Minima and maxima are over the 128 IDs in the group.
* `paired.csv` gives signed differences per label, averaged after
  pairing. The comparison is changed minus baseline. Gas transport,
  magnetic heat, other and initial entropy differences include 1/γ.
  Pressure includes −1/γ. With the log field term these sum to the
  change in ln F. `max_residual` is the worst absolute closure error
  among all labels in that row. The largest overall was 7.15 × 10⁻¹⁶
  or less. All three raw budgets and this paired budget must close
  to 10⁻¹⁰.
* `partition.csv` is a follow-up calculation. Each pair's volume,
  first moment, mean absolute and second moment numerators are
  divided by the entire core volume at t = 0.6. Every tracked
  centroid must be inside that core. Subtract the two pairs from
  the archived whole-core totals to recover the remaining cells.
  The reader checks the inequalities between bias, absolute error
  and second moment for each contribution.

## Profile records and physical checks

The reference jump, initial condition, precision, units, pressure
watch, mesh, motion and sample rules are defined in the
[protocol](PROTOCOL.md) and its [rotating return reference](../precision/PROTOCOL.md).
`START`, `STATE` and `REGION` follow the [existing format](../precision/REPRODUCE.md#fields-and-checks),
with the case name in `START`. `SEED` records the initial tile
seed and two hashes, first of the 8³ tile before reducing the offsets
and then of the complete initial sites. Each uses SHA-256 over
little-endian binary64 coordinates in site order.

`INPUT`, `SWITCH` and `FINAL` give time, outer steps, gas and field
restart SHA-256. `RESTORE` gives the preceding outer time, the target
2 h / s and the count of calls with neighbour sharing disabled.
The runs with shared and local heat must agree at input. After the
initial settlement, their observed density, p, Bz, K and F agreed
within 10⁻¹⁵. `HISTORY` gives accepted substep count and final local
payment count. The latter must match `RESTORE`.

Each `LABEL` contains the immutable original ID and number of
re-exits. Each of the six `AT` rows gives event, time, x, m, V,
p, Bz, normal speed, then the cumulative signed changes to ln K
from gas transport, magnetic heat and other stages. The last includes
kicks and changes between substeps. Its largest magnitude was
6.78 × 10⁻¹⁵ or less. `START` here denotes the first observed gas
state, `PRE` and `POST` the states bracketing the analytic crossing,
`TWO` and `FOUR` the first accepted gas endpoints after front travel
of two and four spacings, and `END` the last gas endpoint. The latest
first crossing occurred at s t/h = 1.04541 or earlier.

Across all 160 whole-box samples, maximum absolute fractional mass
change was 1.71 × 10⁻¹⁴. Momentum change in units of initial mass
times incident speed reached 2.78 × 10⁻¹⁵. Fractional energy change
reached 9.13 × 10⁻¹⁴ counting kinetic, thermal, deferred and fitted
magnetic energy. The endpoint limit is 10⁻¹⁰. Density and pressure
were at least 0.330 and 0.120 respectively. No fits failed, no
linear substitution or retry was recorded and the largest sampled
local magnetic to gas pressure ratio was 0.74021 or less.

Both divergence diagnostics use Σ V V^(1/3) |div B| / Σ V |B|.
With the trace of the fitted neighbour gradient the largest value
was 0.002152. With arithmetic face fields and the sum of outward
normal fluxes divided by cell volume it was 0.005123.

## Build and stage the same matrix

Use the [Linux musl build](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at `6f63bc901` through creation of `results/shock-solver`, keeping the
reporting scripts from this checkout. The measured build used
Rust 1.101.0, LTO disabled, 16 codegen units and the same Cargo.lock
digest as the linked recipe. A rebuild may have a different hash.
Keep its actual digest and use one executable across all jobs.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/crossing
python3 -B "$d/campaign.py" controls results/shock-solver results/crossing-controls
python3 -B "$d/campaign.py" profiles results/shock-solver results/crossing-profiles
```

Stage each case in a separate REANA workflow with a new name and
caching disabled. Submit the seven controls concurrently and check
their receipts before launching all 32 independent profiles in
parallel. Each workflow requests 4 CPUs and 4 GiB, four Rayon workers
and one test, BLAS and OpenMP thread. Receipts reported `nproc` of
1, CPU limit `max 100000` and 4294967296 bytes of memory. These
measurements do not establish a CPU reservation.

The archived controls use `om26-msj-c6f63bc90-{tag}.1`. They cover
the exact jump, pressure balance, energy, production guard, original
observer, tile and label pairing and local heat placement. The
[payment control](rows/controls/payment.txt) assigned a 10⁻⁵ debit
to one cell. The same total went to one cell or 83 cells depending on
the sharing flag, within 8.5 × 10⁻¹⁹.

The profiles use `om26-msj-6f63bc90-{mode}-{N}-{seed}.1`. `flow`
and `quiet` run at all three N. `local` and `quietlocal` change
early sharing only at N = 192. All 117 staged files matched their
recreated versions. Nine workflows stalled before starting. The
missing script for `quiet-192-104729` and truncated binary part for
`local-192-155921` were replaced. Both inputs for each of the nine
were downloaded and compared byte for byte before starting those
same workflows. All returned one successful test each.
