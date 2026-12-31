# Replaying the public radiation and cooling comparisons

The [thermal reference](reference/REPLAY.md) and
[table controls](../cooling-tables/REPLAY.md) have independent scripts.
This page covers the coupled gas runs. All execution belongs on REANA.
Use only the public synthetic model and zero UV. No FG20 member,
credential or private location is an input.

## Build and stage

Start at the repository root in a clean checkout. Use the versions
named in the [case records](evidence/cases.json) to reproduce an
individual archive. The first public radiation build used `e8cf7a3f3`.
The coupled build at `9f183e1c2` repeats the UV tests and includes
the six [table source controls](../cooling-tables/coupled/PROTOCOL.md).
Use the current staging scripts with the integrated sources for a new
campaign. Byte identities may change between builds.

The following local commands only stage uncompressed source archives,
locked registry inputs and job descriptions. Set `ROOT` to an empty
ignored results directory.

```sh
U=benchmarks/cosmology/ultraviolet
ROOT=results/radiation-replay
python -B "$U/prepare.py" "$ROOT"
```

In each of `root` and `mpi` under that directory, submit
`reana-client run -w "$(cat intent)" -o CACHE=off` concurrently.
The builder verifies the source archive, registry, driver and toolchain
digests. It runs formatting and Clippy on the worker, builds the
release executables with LTO off and 16 codegen units, and checks
MPI dynamic linkage. Each build uses 4 CPUs and 16 GiB. Download
the listed outputs to each workflow directory's `out/`. Require
zero exit status for every command in `build.json`. A nonempty
`fmt.diff` can be applied to the source before submitting a corrected
build. The compiler runs only on Linux workers.

```sh
python -B "$U/stage.py" "$ROOT" units
python -B "$U/stage.py" "$ROOT" coupled
python -B "$U/stage.py" "$ROOT" negative
```

Submit each printed directory as a separate workflow with the same
command. The negative cases check a rank disagreement, missing private
input, changed clock and corrupted receipt. Require every control to
finish and emit a passing `result.json`. Do not count an empty test
filter or a panic as a successful negative case. All production
workloads use one numerical thread per rank. Each workflow has its
own pinned input plan, resource declarations and progress record.

## Evolve

Use `P64` and `P32` for the retained source-free a = 0.2 binaries from
the [parent checks](../cooling-tables/coupled/parents/PROVENANCE.md).
The registered SHA-256 digests are also enforced on each worker.
A different realization requires new provenance. No large snapshot is
stored in Git.

```sh
python -B "$U/stage.py" "$ROOT" transfer --parent "$P64"
python -B "$U/stage.py" "$ROOT" gridcheck --parent "$P64"
python -B "$U/stage.py" "$ROOT" lowcheck --parent "$P32"
```

Wait for the identity, physical row and volume checks before the
corresponding continuations. Run the independent cases concurrently.

```sh
python -B "$U/stage.py" "$ROOT" evolve --parent "$P64"
python -B "$U/stage.py" "$ROOT" gridbox --parent "$P64"
python -B "$U/stage.py" "$ROOT" lowbox --parent "$P32"
```

After `prefix` finishes, download its public `state.zip` and
`result.json` into `prefix/out`. Stage `resume` as follows.

```sh
python -B "$U/stage.py" "$ROOT" resume --parent "$P64"
```

The [worker](case.py) checks solver and parent bytes before launch,
then verifies all MPI completion records. The [reader](volume.py)
checks header and page digests, thermal positivity, row counts,
inventory, clock limits, the sink epoch and the publication of
each snapshot. The user-facing `sources.tsv` mass columns use
10¹⁰ M☉/h. The reduced CSV adds elapsed Myr and names its history.

## Compare

Save the client status JSON in `status.last` and the logs in
`logs.last` for each job. Save the single status object with
`name`, `run_number`, `status`, `started` and `ended` as `done`.
Build a separate comparison for each of `uv`, `grids` and `lower`
with `python -B "$U/collect.py" "$ROOT" SECTION`. Submit each resulting
`reduce-SECTION` as above. The comparison can also run independently
from a retained `cases.json` using [reduce.py](reduce.py) and the
two hashes `cases` and `source` in the matching `summary.json`.
Inspect all numerical gates, including failed ones, separately from
the completion status.

Each endpoint temperature diagnostic is a separate one-CPU, 4 GiB
REANA step on the original workspace. After the
[temperature decoder controls](../cooling-tables/coupled/temperature/README.md)
pass, upload the recorded `temperature.gz` and
[diagnose.py](../cooling-tables/coupled/diagnose.py). Run only
`python3 -Bu diagnose.py SOURCE_SHA256 RESULT_SHA256` in the
follow-up specification. The inputs are the SHA-256 digests of
that script and of the earlier `result.json` or `audit.json`.
Use `reana-client restart -w WORKFLOW -f thermal.yaml -o CACHE=off`
with that specification. Download `temperature.json` into
`temperature/out/` and retain status and logs in `temperature/`.
The [archiver](archive.py) binds the temperature rows, reduction,
time series and case bundle to their receipts.

## Recorded technical failures

- Builds `om26-uv-db95344fa7-root.1` and `om26-uv-e3508ca557-mpi.1`
  caught the moved receipt path. The correction borrows the path.
- `om26-uv-f3844fdd68-unit0.1` and `om26-uv-6938dbd68b-unit1.1`
  selected digest labels and ran zero methods. The named replacements
  ran exactly one method each. The builder now stores method names
  separately from binary hashes.
- `om26-uv-db3cb2590b-rank.1` correctly rejected mixed command lines
  before UV selection. The repeated test checks that earlier guard.
- An interrupted upload left four created workspaces. The missing
  parts were uploaded and all sizes checked before starting them.
- Zero, public, fine and resume at `e8cf7a3f3` completed their MPI
  solves. The first reader treated hexadecimal parent IDs as decimal
  numbers. Both the failed workflow and successful follow-up number
  are recorded. [audit.py](audit.py) reran only the reader in each
  workspace with the corrected module as `audit_volume.py`. It
  verified the earlier solver, progress, original inputs, endpoint
  and all page digests. The records use `reader/out/audit.json`.
- `om26-uv-a2c2597aed-root.1` and `om26-uv-59a47cb0fe-mpi.1`
  recorded formatting differences. The coupled results use the
  corrected, formatted build. `om26-uv-21f7d2bd7c-lookup-2.1` and
  `om26-uv-166d69b617-lookup-4.1` had passing Rust methods whose
  measurement lines broke the launcher's text check. Both repeated
  successfully with the same executables.
- The initial `om26-uv-3b71ce983d-compare.1` summary used zero for
  missing prefix metal data. The corrected reduction marks the
  unavailable measurement as null.

## Offline report

REANA `om26-uv-581e6882b2-report.1` produced
[the standalone comparison](evidence/radiation.html) with SHA-256
`005d96399777dee7af65f8312a5e0bc69c1c7b59b274f170987be20112a6ae86`.
Stage [report.py](report.py), the UV `evolution.csv`, and the three pairs
of `summary.json` and `measurements.json` from `evidence` and the
[lower](../cooling-tables/coupled/lower/summary.json) and
[higher](../cooling-tables/coupled/higher/summary.json) resolution archives.
Name the summaries `uv.json`, `lower.json` and `grids.json`, respectively,
and the matching files `uv-measurements.json`, `lower-measurements.json`
and `grids-measurements.json`. On one worker CPU with 2 GiB, run
`python3 -Bu report.py 581e6882b23fcadfb644e8884051dc685aa6a14f952c15efd15441e442ac566a`.
The HTML embeds all curves and has no network dependencies.

## Workspace preflight

Two independent REANA jobs checked the Rust sources at
`a9fe37d7d38a6523f8f043a156132e9bce4eeb68`. The [root](evidence/preflight/root.json)
and [standalone MPI](evidence/preflight/mpi.json) manifests passed
`cargo fmt --all -- --check` and
`cargo clippy --locked --offline --all-targets --all-features`
with zero warnings. The two jobs compiled 117 and 2 test programs,
respectively, using `cargo test --workspace --locked --offline --no-run`.
Only the targeted tests described above were executed.

For the same preflight, stage the source revision with
[prepare_linux_build.py](../../../scripts/prepare_linux_build.py)
in two clean directories, passing `--mpi` for the second directory.
Copy the [worker entry point](evidence/preflight/preflight.py) to each
and add it to `inputs.files` in `reana.yaml`. Add its SHA-256 to
`drivers` under `preflight.py` in each `build-input.json`. Set the
plan's `profile` to the two environment variables recorded in the
[receipts](evidence/preflight/receipts.json). Serialize the plan as
sorted, two-space-indented JSON with one trailing newline. Check
its SHA-256 against `input_sha256` for that manifest. Set the step
command to `timeout 3600 python3 -Bu preflight.py <input_sha256>`
and the outputs to `build.json`, `build-1.log` and `build-2.log`.
Submit both workflows in parallel using 4 CPUs and 16 GiB each.

The original download helper expected a field called `plan`.
Both results use `input_sha256`. After retrieval, we checked that
field against each staged input, each build digest against the
worker log, and the Clippy and test compilation logs against their
recorded digests. Both formatting logs had the digest of an empty file.
