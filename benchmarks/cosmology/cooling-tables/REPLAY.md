# Reproducing the #547 controls

The [protocol](PROTOCOL.md) was committed at `75ac0b843`. The release
run uses source `fe1b08d10f15c6d996e35f8795d3708ad4fac0f2`. The
[model contract](MODEL.md) specifies how physical and manufactured
samples are derived and how the table identity is calculated.

## Inspect the saved run

The [receipts](evidence/runs.json) include the Rust and compiler hashes,
the exact test commands, worker resource readings and outputs. The
[summary](results.json) and [reduction receipt](evidence/reduction.json)
come from a separate REANA job.

To repeat the reduction, stage [reduce.py](reduce.py) and
`evidence/runs.json` as `runs.json` in a fresh REANA workflow. Request one
CPU and 2 GiB and use the image digest in the reduction receipt. In the
worker run the following command and compare `replay.json` with the
published `results.json`.

```sh
python3 -B reduce.py runs.json > replay.json
cmp replay.json results.json
```

The reader checks the named inventory, workflow order, test binary and
script digests, captured output, gas temperatures, interpolation errors,
CMB signs, rates, integration and time refinement. The phase controls are
Rust assertions in
[tests.rs](../../../crates/galaxy-ism/src/cooling_table/tests.rs)
and [zones.rs](../../../crates/galaxy-ism/src/cooling_table/tests/zones.rs).

## Repeat from source

Use a clean checkout at the release revision. With Python 3.11 or newer
and the locked Cargo registry archives already present, the following
commands perform only lightweight staging and submission from the
repository root. Choose a new workflow name for each execution.

```sh
d=benchmarks/cosmology/cooling-tables
work=results/cooling-rerun
python3 -B "$d/stage.py" "$work/compile"
cd "$work/compile"
reana-client run -w "$(cat intent)-repeat" -o CACHE=off
```

[stage.py](stage.py) uses the project
[Linux staging script](../../../scripts/prepare_linux_build.py). The
registered plan has SHA-256
`769399fe750004146ae83d11755dd40cd9bb05cc36fc374dcdb4987197667d9b`.
The [worker](build.py) places source, toolchain, dependencies and build
products under a temporary directory on Linux. It requests four CPUs
and 16 GiB. Formatting, strict Clippy for `galaxy-ism` and the release
test build must pass. Check `build.json`, its digest in the job log and
the `unit.bin` digest before reusing the executable. Rust 1.101.0, LTO
off and 16 codegen units are fixed here. This small binary traveled as
one raw part. No local compression or decompression is needed.

For each of the 14 controls whose last path component does not begin
with `zone_`, stage `unit.bin` as `unit.part000` and the corresponding
command in `evidence/runs.json` as `execute.sh`. Use a distinct workflow
per command, one CPU, one thread and 2 GiB each, in the same pinned
environment. Submit all ready jobs together. Each worker runs
`bash execute.sh` and returns `receipt` and `progress`. Verify the input
hash, the script and progress hashes and exactly one passing test
before releasing the eight `zone_` workflows together. With a newly built
binary adjust the launcher's expected digest to the verified build.
Keep original receipts immutable. The reader pins names and run numbers
to this execution, so record the actual names and runs of any repeats.

## Preflight history

The first remote formatting pass compiled 21 controls. A twenty-second
case was added to detect neighbouring interpolated energies that collapse
to one binary64 number. The ensuing
[format check](evidence/format-failure.json) on
`om26-ct547-eb6ba7f22d-build.1` stopped before Clippy or any test.
The [corrective worker](evidence/format-correction.json) at
`om26-ct547-a21037fcf1-build.1` wrapped the long assertion and passed
the checks. The final workflow rebuilt the committed bytes without a
formatting pass. No numerical condition changed.

At submission, the enriched eight-step workflow
`om26-ct547-769399fe75-zone-enriched-8.1` was created with all inputs
uploaded but remained unstarted. After checking the run number and
uploaded file sizes, the same workflow was started. Its receipt verifies
the same binary and the registered command. No duplicate was run.
