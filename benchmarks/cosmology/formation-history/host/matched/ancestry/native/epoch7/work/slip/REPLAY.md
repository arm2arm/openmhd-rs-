# Replay the work comparison on REANA

Use Rust source `5f3448e2698abdb3f56a1893588983a961200fba`.
The two new tests exercise the opt-in gas step directly. Run the
following in the REANA build environment with four CPUs, 16 GiB,
two test threads, two Rayon workers and one thread for each other
numerical library. The [receipts](evidence/receipts.json) identify
the source archives, workflow runs, compiler, commands and output
digests. The root workspace test command builds the executables.
The commands selecting `gas::` actually execute the tests.

```sh
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets --all-features
cargo test --locked --offline -p galaxy-sim --lib gas::tests::work_ -- --nocapture
cargo test --locked --offline -p galaxy-sim --lib gas::
cargo test --workspace --locked --offline --no-run
```

## Temporary diagnostic

Use a private source copy of that revision. The two Python files
in this directory were added separately in `7fd5a0aeb`. In the
REANA root build directory, copy [probe.py](probe.py) next to the
driver. After unpacking the source and applying its checked delta,
run these statements before formatting and compilation.

```python
from probe import instrument, SOURCE
need(SOURCE == record["revision"], "wrong input")
record["probe"] = instrument(remote.SOURCE)
```

Use the same locked formatting and Clippy commands, then run
`cargo test --locked --offline -p galaxy-sim --test cosmic_ids`
and require eight passes. Build with
`cargo build --release --locked --offline -p galaxy-sim --example cosmic-box`,
release LTO off and 16 codegen units. The archived driver records
the original and instrumented digests, commands and binary hashes
in `build.json`. Its `solver.gz` uses gzip level 3 and mtime zero.
A recorded binary is usable only with its matching build report.

## Restart inputs

Use a separate working directory for each of the two workflows.
Set `d` to the [native comparison directory](../../../) and
`side` to 32 or 64. Use the original **native** z = 1.5 directory
from [the matched run](../../REPLAY.md) as `donor`, with its
`box` subdirectory intact. Leave its files read-only. The first
copy made by the script contains the initial pair, restart pair,
motion and history. The opening, restart and dark labels are checked
against the original digests before taking the step.

Stage these inputs with their basenames in the new directory.

- `$d/trajectory.py`, `$d/opening.py`, `$d/../measure.py` and
  `$d/../lineage.py`
- `scripts/cosmic_groups.py` from the repository root
- [measure_work.py](measure_work.py), [probe.py](probe.py),
  `build.json` and `solver.gz`
- `$d/epoch7/evidence/native-$side.json` as `prior.json`

Check every staged digest against the receipt for the selected
case. The 32³ and 64³ steps use 16 CPUs each, with 16 and 24 GiB
respectively. Inside each workflow run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAYON_NUM_THREADS=16
timeout 900 python3 -Bu measure_work.py "$side"
```

Require a finished workflow and a `Verified` digest matching the
downloaded `result.json`. The application prints `STOPPED` on
purpose after writing its first step. The script checks the exact
step count and the new state and ID binding. Discard this private
restart. It contains only the default work.

Each substep records six scaled energies in order. They are the
default sum, candidate sum, signed difference, sum of absolute
default contributions, sum of absolute candidate contributions and
sum of absolute per-cell differences. Subtract the default from the
candidate. Take absolute values before summing over cells and steps.
