# Scheduling the ten release-scale mesh tests

Ordinary CI runs the [launcher and replay tests](../.github/scripts/test_geometry_release.py)
through Python discovery. The ten ignored Rust tests in
[dynamic_tessellation3](../crates/moving-mesh/tests/dynamic_tessellation3.rs)
run on Slurm. Their names are checked against the compiled executable
before the array starts.

| Release group | Cases | Checks |
| --- | ---: | --- |
| Rigid motion | 2 | Multiple periodic wraps on 4³ and 8³ cells |
| Smooth displacement, bounded | 4 | 4³ cells at step denominators 128, 256, 512 and 1024 |
| Smooth displacement, periodic | 4 | Same four increments across periodic boundaries |

These are M01 geometry regressions. The separate [physical benchmark
matrix](VALIDATION.md#physics-benchmark-matrix) also needs resolutions,
budgets, convergence evidence and scientific review before release.

## Schedule one run

Use a committed checkout and Python 3.9 or later. The submit host and
compute nodes need a shared directory, Slurm, a working Rust toolchain
and the dependencies from `Cargo.lock` cached for offline use. Load
any site modules before submission. Each run uses a fresh directory.

From the repository root on the submit host, prepare the tracked source
at HEAD and schedule it one hour from now. The preparation step prints the source
revision and the input manifest digest. Local edits are excluded.

```sh
set -eu
run=release-m01-$(git rev-parse --short HEAD)
python3 -B scripts/slurm_geometry_release.py prepare "$run"
pin=$(sha256sum "$run/inputs.json" | cut -d' ' -f1)
python3 -B "$run/release.py" submit "$pin" --begin now+1hour --limit 4
```

For a separate preparation host, copy the new directory to Slurm and
use the original printed digest. To wait for another successful job,
add `--after JOB_NUMBER`. The start time is the earliest eligibility
time. Slurm assigns the actual allocation. This command schedules a
single run. It installs no recurring reservation or credentials.

The [launcher](../scripts/slurm_geometry_release.py) submits one four-core,
16 GiB build, an array of ten one-core, 3 GiB cases and a one-core,
2 GiB review. Each job has a 28-minute time limit. The example admits
four simultaneous array tasks. Each task runs exactly one named test
with one Rust test thread, one Rayon worker and single-threaded BLAS.
The array waits for a successful build. Review requires success from
every array element. Missing inventory, changed inputs or a failed
case stop the dependent work.

## Verify the results

Keep the directory intact. The launcher writes `jobs.jsonl` as it
submits each job. After a partial submission inspect those job numbers
in Slurm before scheduling again. A previously used directory refuses
a second submission. After the review succeeds run

```sh
python3 -B "$run/release.py" verify "$pin"
```

Verification reopens the manifest, source archive, executable, job
records and raw output for every case. It rejects missing or duplicated
rows, a substituted binary, a different test, or a zero-test success.
The portable records below retain hashes and plain Rust test output.
The original executable and site logs stay with the Slurm run.

## Two verified schedules on 15 December 2026

| Trial | Small checks | Build | Array | Review | Passed |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Immediate](../tests/reference/m5_geometry_release/cf28e59510/summary.json) · [outputs](../tests/reference/m5_geometry_release/cf28e59510/outputs.json) | 4609 | 4610 | 4611 | 4612 | 10/10 |
| [Delayed](../tests/reference/m5_geometry_release/2e75ddd856/summary.json) · [outputs](../tests/reference/m5_geometry_release/2e75ddd856/outputs.json) | 4633 | 4634 | 4635 | 4636 | 10/10 |

The first run used `--begin now`. The second used `--begin now+1minute`.
Slurm recorded a 60-second gap between submission and eligibility.
Both runs waited for their respective small checks. Both produced the
same release executable with the site's Rust 1.97.1 toolchain. Each
case was built into the same test target. Durations can differ.
The archive test checks both pinned summaries, their input digests,
the common binary identity and each exact output hash and test name.

Run the portable checks with

```sh
python3 -B .github/scripts/test_geometry_release.py -v
```
