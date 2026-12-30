# Reproduce the reciprocal TreePM clock comparison

## Save and resume

The delayed clock is optional. For an example using the same s2
start, put the archived native sample at `initial.csv` in a fresh
REANA workspace and use the Linux release example as `solver`.
The [plans](tree_windows.py) include the additional 19 sparse traces.
The two commands below omit those diagnostic rows. The second command
depends on both files from the first.

```sh
printf '%s\n' 0.5953472766758828 > epochs
./solver --threads 8 --treepm-quadrupole 0.02 0.30 --tree-lanes 4 \
    --block-step 0.00125 12 --delay-crossings --save-clock \
    initial.csv 100 512 0.308 100 43.0187083681447 \
    0.5946035575013605 0.00125 epochs first

printf '%s\n' 0.5960919260806461 > later
./solver --threads 8 --treepm-quadrupole 0.02 0.30 --tree-lanes 4 \
    --block-step 0.00125 12 --delay-crossings --save-clock \
    --resume-clock first/clock-0001.bin \
    first/particles-0001.csv 100 512 0.308 100 43.0187083681447 \
    0.5953472766758828 0.00125 later continuation
```

Preserve the exact scale factor in `snapshots.csv` and every later PM
boundary. A particle CSV by itself starts with no opening history.
Requesting a mismatched restore fails before creating the output
directory. Each saved pair comprises the ordinary synchronized CSV
and the atomically written companion. Keep them together.
[The direct restart guide](../crossing-restart/REPLAY.md) describes the
library interface, proposal bins, packed positions, width, sorted state
binding and settings. The tree companion uses the distinct `C1TRC001`
envelope, and binds opening angle, multipole order and configured
virtual lane count. The direct companion still uses `C1CLK001`.
Trusted data are required. The envelope checksum detects corruption.

The tree constructor caches the PM field and the reciprocal endpoint
impulse. A restore keeps those components. When a global step has
cleared the cache, restore rebuilds both and checks the total force
bit for bit. Callers must preserve the arithmetic environment and
settings. Failure leaves the existing synchronized clock untouched.

Only a delayed tree run writes `tree_kicks.csv`. It counts exact pairs
and accepted groups separately. Both counts include half kicks served
by cached or fused operations. The per-bin `pair_kicks` count in
`block_timesteps.csv` includes the individual pairs covered by groups.
The actual number of pair evaluations and processor instructions cannot
be obtained by summing those columns.

## Check archived evidence

Use CPython 3.12 from this directory. The standard library can replay
the receipts, expected parameters, direct native hashes, sparse
traces, impulses, masks, work and checkpoint identities.

```sh
set -eu
D=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
python3.12 -B check_tree.py --table | cmp - decisions.tsv
python3.12 -B check_tree.py > "$D/check.json"
gzip -dc summary.json.gz | cmp - "$D/check.json"
python3.12 -B overview.py | cmp - overview.tsv
```

For a complete numerical reduction use the recorded REANA names in
[continuous.json](continuous.json). Download each `restart.bin` and
`end.bin` to `$D/split/KEY/` with KEY equal to the case key. The
first packet contains the [lossless particle state](../link-traces/packet.py)
and the optional clock companion. The second contains only particles.
The workflow verified both reconstructions against the native CSV
hashes. The original s2 input packet is `a2-coarse.bin` in the
[earlier restoration](../link-traces/REPLAY.md). Download the
`native/particles-0001.csv` of the
[η/64 job](../midpoint/interventions.json) named
`om26-mid193c756b1finest-trace.1` to `$D/finest.csv`.
Use NumPy 2.6.0 and one BLAS thread.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python3.12 -B residuals.py "$D/split" "$D/a2-coarse.bin" \
    "$D/finest.csv" --table | cmp - scores.tsv
```

The [reduction](residuals.py) checks transport digests, the original
positions stored in every first companion, opening bin populations,
the θ = 0 trajectory bounds at both times and exact agreement of the
ordinary and delayed first states for each matched model. Positions use
minimum images in a 100 Mpc/h cube. At a fixed epoch
`RMS(Δv)/RMS(v)` equals `RMS(Δq)/RMS(q)`. Each pair score includes
both particles. Intervals 1 and 2 denote the midpoint and end.

## Generate a new comparison

The [scope](PROTOCOL.md) was fixed at `ff62f9e1f`. The solver source
is `e2a7aead5` and workflow sources are at `648febc92`. Build from the
root for x86-64 Linux, using the locked dependencies and rustc 1.101.0.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo fmt -p cosmology --check
cargo clippy --locked -p cosmology --all-features --all-targets -- -D warnings
cargo build --locked --release -p cosmology --example cosmology-box
cargo test --locked --release -p cosmology --example cosmology-box --lib --no-run
```

Run the 13 [controls](controls.json) first, one per REANA workflow
with the recorded image, test harness and exact arguments. Use one
thread and CPU, 2 GiB and 240 seconds each. Launch independent ready
jobs concurrently. Stop if a prerequisite fails. For fresh evidence,
use a new scratch copy of this archive. Keep the previous direct probes
and their [inputs](../crossing-restart/continuous.json) intact.

Generate the six initial plans from this archive directory with
`python3.12 -B tree_windows.py "$D/plans"`. Stage each plan as
`plan.json`, with its declared packet as `packed.bin`, the release
example as `solver`, [tree_case.py](tree_case.py),
[packet.py](../link-traces/packet.py) and
[adaptive_run.py](../../../adaptive_run.py). Use the same image and
arguments as in the stored receipts. Each trajectory uses 8 CPUs,
8 Rayon workers, one OpenMP and BLAS thread, 20 GiB and
`timeout 960 python3 -B tree_case.py`. The solver limit is 900 seconds.
Preserve all receipts, progress output, native files, stderr, transports
and `trace.json.gz`.

Replace the scratch copy's controls, continuous receipts and traces
with the new results. Run `check_tree.py --continuous-only` and
`residuals.py` against those files. Only after the continuous checks
pass generate the three follow-up plans with
`python3.12 -B tree_windows.py "$D/plans" --resume`. Each uses its
own verified `restart.bin` from the matched continuous workflow as
`packed.bin`. Submit those separate workflows together at the same
resources. Apply the full receipt check to the new runs.

## Check the supplemental static comparison

The [supplemental design](FORCE_PROTOCOL.md) was fixed at
`802743757` before the four new force evaluations. The wrapper and
plans are at `bd04cd12b`. The standard-library checker compares the
measured proposals in the second companions with proposals computed
from all four force catalogues. It also checks the acceleration
components for the three observed changes and prints their margins.

```sh
python3.12 -B check_force.py | cmp - forces.tsv
python3.12 -B margins.py | cmp - margins.svg
```

To reconstruct the [proposal archive](proposals.json.gz) also
download `native/clock-0002.bin` from each delayed continuous job,
preserving its path below `$D/split/KEY/`. The command below checks
the entire companion digest, position block and midpoint transfer.

```sh
python3.12 -B check_force.py --extract "$D/split" > "$D/proposals.json"
gzip -dc proposals.json.gz | cmp - "$D/proposals.json"
```

For a new static comparison derive the plans with
`python3.12 -B force_plans.py "$D/forces" "$D/split"`. Require that
the six initial windows have passed first. Each key gives the
catalogue and then the force model, either `direct` or `quad` at
θ = 0.30. Launch the four [jobs](forces.json) concurrently. Use the
same resources as for the trajectories. Stage each plan as `plan.json`,
its specified particle packet as `packed.bin`, the identical `solver`,
[force_probe.py](force_probe.py) and [packet.py](../link-traces/packet.py).
Run `timeout 960 python3 -B force_probe.py` on REANA. Retain the receipts,
`forces.csv`, progress and the compressed proposal record
`trace.json.gz`. The wrapper checks every identity, mass and position
against the input. The zero-shift CLI reads the peculiar velocities,
but its instantaneous gravity depends only on masses and positions.
