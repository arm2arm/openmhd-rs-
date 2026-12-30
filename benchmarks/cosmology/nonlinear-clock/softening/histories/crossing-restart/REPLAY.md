# Resume the direct crossing clock

This supplements the [original clock interface](../crossing-clock/REPLAY.md).
Use [solver revision 2cebb525e](../../../../../../crates/cosmology/src/block/crossing/checkpoint.rs)
or a compatible build. The new switches belong between
`--delay-crossings` and `--trace-ids`. Both are optional. Without
them the existing trajectory files and cold-start behaviour remain.

## Save a synchronized state

Prepare increasing output scale factors in a file named `epochs`.
For example, the following first run uses the early s1 initial
snapshot from the [prior comparison](../crossing-clock/RESULTS.md).
Start in an independent REANA workspace with the release example
installed as `solver`. The output directory must be new.

```sh
printf '%s\n' 0.3539956086602267 > epochs
./solver --threads 8 --gaussian-split-tsc 0.02 \
    --block-step 0.00125 12 --delay-crossings --save-clock \
    initial.csv 100 512 0.308 100 43.0187083681447 \
    0.3535533905932738 0.00125 epochs first
```

At each requested output after step zero, keep
`particles-NNNN.csv` and `clock-NNNN.bin` together. The sidecar is
written by atomic replacement after the ordinary particle CSV closes.
A partially saved pair is unusable. There is no separate companion
for the initial copy numbered zero.

## Restart

Supply the matching particle file, the sidecar and the **exact**
synchronized scale factor from `snapshots.csv`. The remaining output
scale factors must be strictly increasing and later than the restart.
Keep the same step parameters. Here the restored run saves further
checkpoints too.

```sh
printf '%s\n' 0.35443837984539023 0.3548817048405944 0.3553255843385345 > later
./solver --threads 8 --gaussian-split-tsc 0.02 \
    --block-step 0.00125 12 --delay-crossings \
    --resume-clock first/clock-0001.bin --save-clock \
    first/particles-0001.csv 100 512 0.308 100 43.0187083681447 \
    0.3539956086602267 0.00125 later continuation
```

The example restores before creating the new directory. A missing
file, invalid envelope or mismatched settings or endpoint fails the
request. The caller must explicitly omit `--resume-clock` to begin
again without opening history. Sparse trace IDs can be supplied
independently. The numerical criterion uses no selected IDs.

## What is bound?

In the library, call `ComovingSystem::crossing_clock_checkpoint(max_log_step)`
after a successful `block_step_to_crossing`. Save the returned bytes
alongside the synchronized particles. Reconstruct the system and call
`restore_crossing_clock(bytes, eta, maximum_bin, max_log_step)` before
the next step. Supply the configured cap even on a clipped output.
A failed restore leaves the previous clock untouched.

The [existing codec](../../../../../../crates/mhd-io/src/lib.rs) uses
an exact-length, versioned little-endian envelope with SHA-256. The
clock tag is `C1CLK001`. The payload includes a 32-byte binding, the
last width in ln a, one byte per ordinary proposed bin and the previous
opening x, y and z coordinates in sorted system order. Each coordinate
is binary64. The total is 120 + 25N bytes including framing. Only the
ordinary proposals are stored, so a held bin cannot extend itself by
being copied into the next proposal.

The binding includes the direct clock version, H₀, Ωₘ, G, box length,
mesh side and CIC or TSC assignment, softening, inverse Gaussian diameter,
cutoff, current scale factor, η, maximum bin, PM cap and particle count.
Every row contributes the full ID including namespace, mass, wrapped
position, specific canonical momentum and reconstructed total force.
The system sorts by ID before hashing. Exact state bits matter. The
hash detects accidental corruption or mismatching of trusted data.
It does not authenticate the producer.

The current PM force is evaluated again when restoring because the
synchronized input caches a rounded total. Subtraction of the short
force would lose bits. Reconstructing the opening index also costs
memory and time. The ordinary per-step PM counter excludes setup.
The process times below include setup. Changing mesh or arithmetic
can prevent exact continuation. Keep the same future PM boundaries,
including intervening clipped outputs, to reproduce the trajectory.

## Inspect the records

Use CPython 3.12.13 from this directory. The standard library suffices.
[check_restart.py](check_restart.py) verifies the control receipts,
job arguments, hashes, stored clock rows, sparse trace and impulse
closure, expected schedules and equality of every resumed snapshot
and companion digest. Only step and snapshot ordinals are rebased.
Preparation times are excluded when comparing the clock log.

```sh
set -eu
D=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
python3.12 -B check_restart.py --table | cmp - decisions.tsv
python3.12 -B check_restart.py > "$D/replay.json"
gzip -dc summary.json.gz | cmp - "$D/replay.json"
```

To inspect the actual transferred states, download `restart.bin`
from each [continuous workflow](continuous.json) using its recorded
`name` and an authenticated REANA client. Save these locally as
`$D/packets/s1-restart.bin` and `$D/packets/s2-restart.bin`. The
first 12,582,920 bytes encode the particle state via the
[existing lossless transport](../link-traces/packet.py). The remainder
is the unmodified sidecar. Recover `a1-coarse.bin` and `a2-coarse.bin`
in `$D/inputs` using the [original restoration](../link-traces/REPLAY.md).
The next command additionally compares all prior positions with those
input packets and all proposals with the
[earlier independent bin inventory](../approaches/RESULTS.md).

```sh
python3.12 -B check_restart.py --packets "$D/packets" --inputs "$D/inputs" > "$D/replay.json"
gzip -dc summary.json.gz | cmp - "$D/replay.json"
```

## Generate fresh workflows

The [scope](PROTOCOL.md) was fixed at `5bc5e7cdf`. The release
build used rustc 1.101.0 for x86-64 Linux, locked dependencies,
disabled release LTO and 16 release codegen units. From the project
root use the following build commands.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo fmt --all -- --check
cargo clippy --locked -p cosmology --all-targets --all-features
cargo build --locked --release -p cosmology --example cosmology-box
cargo test --locked --release -p cosmology --lib --example cosmology-box --no-run
```

Generate plans from [windows.py](windows.py) at `bbf73f25f` in this
archive directory. Fresh campaigns need their own receipts and files.
For a new campaign, make a scratch copy of the archive and replace
its continuous evidence with that campaign's verified records before
deriving the resumed plans.

```sh
python3.12 -B windows.py "$D/plans"
# After both four-step histories verify and their restart packets arrive
python3.12 -B windows.py "$D/plans" --resume
```

Use the recorded image digest, separate REANA workspaces and concurrent
workflows for independent ready cases. Require all nine [control
methods](controls.json) to pass first. Use the indicated exact
arguments, one CPU and thread, 2 GiB and the matching release harness.

For each trajectory, stage the release box example as `solver`,
[measure_restart.py](measure_restart.py), [packet.py](../link-traces/packet.py),
[adaptive_run.py](../../../adaptive_run.py), the corresponding plan
as `plan.json` and its indicated packet as `packed.bin`. Use eight
CPUs and Rayon workers, one BLAS and OpenMP thread, 20 GiB and
`timeout 960 python3 -B measure_restart.py`. The wrapper limits the
solver to 900 seconds. Save every receipt, stdout, stderr, native
directory and `trace.json.gz`. Continuous workflows additionally
produce `restart.bin`. Require both continuous controls and both
transfers to verify before starting the [resumed workflows](resumed.json).
