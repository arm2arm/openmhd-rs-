# Reproduce the C1 midpoint experiment

The [scope](PROTOCOL.md) was fixed at `36a916c98`. The point of
comparison is an identical input, identical PM evaluation times, and a
change in the assignment of short-force clocks at one midpoint. Every
case recomputes the forces on its own particle positions. A changed
bin affects the chosen particle's interactions with **all** neighbours.
This is a diagnostic on a frozen revision of the serial 3D integrator.

## Verify the retained data

Run from this directory with CPython 3.12.13. The archived results
need only the standard library. The [previous archive](../link-traces/REPLAY.md)
provides the coarse run, its staged command, and two independent
reference replays. The checks include all six control receipts,
the solver and job input hashes, both base reproductions, the full
particle schedules and the sparse step and kick checks.

```sh
set -eu
D=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
python3.12 -B check.py
python3.12 -B encounter.py | cmp - encounter.tsv
python3.12 -B chart.py | cmp - midpoint.svg
python3.12 -B compare.py --pairs | cmp - neighbours.tsv
python3.12 -B compare.py --table | cmp - changes.tsv
python3.12 -B compare.py > "$D/summary.json"
gzip -dc summary.json.gz | cmp - "$D/summary.json"
```

[changes.tsv](changes.tsv) lists norms on the target and vector RMS
over all 19 IDs. The first named case minus the second sets the vector
sign. Position differences use minimum images. The remaining columns
give the differences in q, short impulses and PM impulses in km/s.
The interaction is refresh + hold − only − except. The archive retains
all signed vectors, the applied bin counts, target widths in ln a,
and the residual ratios before any rounding for display.
[neighbours.tsv](neighbours.tsv) ranks direct neighbours of 246757
whose pair bin changes in the refresh case. The acceleration in the
last column is the magnitude of the instantaneous short contribution
to g = −∇(a Φ) in (km/s)² per comoving Mpc/h.

The [additional encounter measurement](PAIR.md) was fixed at
`6b9f52096` after the two baseline replays and before reading the
earlier pair displacements or conditional outcomes. The first three
distance columns in [encounter.tsv](encounter.tsv) are in comoving
Mpc/h. The last two give the mean relative displacement per assigned
first-half interval in units of ε and that displacement rescaled to
the new width. The latter is a linear extrapolation.

## Build the isolated diagnostic

[prepare.py](prepare.py) uses `git archive` to populate a new temporary
Cargo workspace from `522fb0e2a`. It installs [midpoint.rs](midpoint.rs)
and a private method on that exported copy. This method computes the
ordinary bin first and then, if requested, substitutes one entry from
the diagnostic schedule. The remaining integration, force calculations,
reciprocity and native output paths use the original implementation.
The additions are absent from normal OpenMHD-RS builds.

The overlay revision is `c107effc0`. Use a Linux x86-64 build or a
matching cross environment with rustc 1.101.0, LTO disabled and 16
release codegen units. Keep the executable and the two release test
harnesses from the same build.

```sh
python3.12 -B prepare.py "$D/source"
(
  cd "$D/source"
  export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
  cargo fmt -p cosmology --check
  cargo clippy --locked -p cosmology --all-features --all-targets
  cargo build --locked --release -p cosmology --example cosmology-box
  cargo test --locked --release -p cosmology --lib --example cosmology-box --no-run
)
python3.12 -B plans.py "$D/plans"
```

## Restore the inputs and replay on REANA

Use the [previous retrieval and stage commands](../link-traces/REPLAY.md)
to reconstruct `a2-coarse.bin`, SHA-256
`246065cc13a0696d5342db0a6b5b4525810eeff87f182c8a5a1f35cf6f90298b`.
All seven cases use this same binary64 packet of 262,144 particles.
The wrapper reconstructs and authenticates the complete CSV, including
the original q, before starting the solver. To recover the three
initial positions independently, set `PACKET` to this file and run
the following command from the current experiment directory.

```sh
python3.12 -B encounter.py --packet "$PACKET" | cmp - initial.json
```

Use the image pinned by digest in each receipt. Submit independent
ready cases as separate concurrent workflows. Keep the executable
or test harness as `solver`. Use the names and exact test methods
from [controls.json](controls.json) with one CPU, one thread and
2 GiB per control. Require all to pass before running trajectories.

For each trajectory K supply the following files from the case wrapper
revision `193c756b1`.

* Stage [trial.py](trial.py), [case.py](../link-traces/case.py),
  [packet.py](../link-traces/packet.py) and
  [adaptive_run.py](../../../adaptive_run.py) at their base names.
* Use `$D/plans/K.json` as `plan.json` and `a2-coarse.bin` as
  `packed.bin`. Give the executable permission to run.
* Request eight CPUs, eight Rayon workers and 20 GiB. Set the OpenMP,
  BLAS and test thread counts to one. Run
  `timeout 960 python3 -B trial.py` and retain `trace.json.gz`, the
  full job receipts and stdout. The solver timeout is 900 seconds.

The wrapper sets `C1_MIDPOINT` to the case name. It stores a separate
native snapshot at the first PM endpoint for an independent scan of
all particle positions. The `bins` field in the trace encodes three
consecutive arrays as hexadecimal bytes. Each array is in particle
ID order starting at one. They give the initial bin, the proposed
midpoint bin and the applied midpoint bin. The `neighbours` field
holds the corresponding changed pair inventory for 246757, including
separations and the three short acceleration components.

Run the [two baselines](baselines.json) first. Require every native
file hash and sparse CSV to agree with the archived controls before
running [the other cases](interventions.json). Receipts and executable
hashes for a new build belong to a separate archive. A new REANA
workflow name and timestamps are expected.

The trajectory receipts record `nproc` of one under the OpenMP limit
and `cpu.max` of `max 100000`. The requests do not establish parallel
speedup. All 13 jobs ran once. Some packets were staged while earlier
checks ran. Starts waited for the dependent controls to pass.
