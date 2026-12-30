# Replaying the paired clocks

Use a verified MPI build and the two matched C2 snapshots from the
[public UV campaign](../REPLAY.md). The archived solver was built at
`9f183e1c2` and the [clock driver](paired_clock.py) was staged from
`ce5d59fbc`. The sixteen inputs are public controls. Keep the two
physical snapshots and all large temporary outputs outside Git.

## Prepare and submit

Use the current benchmark scripts for staging. The original source
clock is the `fine` history in [cases.json](../evidence/cases.json).
The staging script verifies that archive's SHA-256, preserves the
binary64 values, and bisects each interval to make the second clock.
For an independent build use the [build instructions](../REPLAY.md#build-and-stage)
and run the required tests and parent checks before applying the
[registered protocol](PROTOCOL.md). Use a new results directory for a
new campaign. Keep `mpi/build-input.json`, `mpi/out/build.json`,
`mpi/out/solver.gz`, the build status, worker log and MPI runtime script
together in that directory.

Set `ROOT` to this directory and `P64` and `P32` to the two
[verified parents](../../cooling-tables/coupled/parents/PROVENANCE.md).
From the repository root, stage all sixteen inputs with

```sh
P=benchmarks/cosmology/ultraviolet/paired
python -B "$P/prepare.py" "$ROOT" "$P64" "$P32"
```

Submit the printed directories concurrently as separate workflows using
`reana-client run -w "$(cat intent)" -o CACHE=off` inside each directory.
Record the exact workflow number. If an upload times out, inspect its
existing workflow and compare the file names and byte counts in
`reana-client ls -w "$run" --json` with `inputs.files` in `reana.yaml`.
For a workflow still in `created`, upload the missing files, check the
list again, then start that same workflow with
`reana-client start -w "$run" -o CACHE=off`. Each worker verifies hashes
before executing the solver. Avoid a second start after a slow response.

Each workflow runs all the consecutive intervals for one initial state,
radiation field, clock and random seed. It uses a fresh temporary directory
on the worker, checks the source history after each MPI exit, keeps
`restart.bin` for the next interval and removes intermediate copies of
the same snapshot. The final state is checked before the scratch directory
is released. Only the small reports and process output are retained.
The production solver and timestep selection code are unchanged.

## Check and archive

For each finished job download the files in `outputs.files` to its
`out` subdirectory. Save the REANA worker logs as `logs.last` and
the status object containing `name`, `run_number`, `status`, `started`
and `ended` as `done`. The staging commands only assemble verified
inputs. For each directory they print, submit the workflow and retrieve
the same records before continuing.

1. Run `python -B "$P/stage_comparison.py" "$ROOT"` to stage the reduction.
   It verifies the plan, process output, solver, requested steps and seed,
   and retains the hashes of the original reports. Temporary directory
   names and duplicate histories in converted units are omitted.
2. Run `python -B "$P/archive.py" "$ROOT"` to stage the offline report.
   A mismatch with the uninterrupted reference prevents rendering.
3. Run `python -B "$P/archive.py" "$ROOT" "$ROOT/verified"` to collect
   the final comparison in a new directory.

The two dependent jobs use one worker CPU and 2 GiB each. To replay only
the analysis on REANA, stage the archived `cases.json`, the earlier
[case archive](../evidence/cases.json) as `reference.json` and
[compare.py](compare.py). Run `python3 -Bu compare.py CASES REFERENCE SOURCE`,
where each argument is the SHA-256 of the corresponding file, in order.
For rendering, stage [report.py](report.py), `summary.json` and
`evolution.csv` together. Run `python3 -Bu report.py RENDERER SUMMARY`
using the first two files' SHA-256 values.

## Early 32³ comparison

The lower resolution can be checked as soon as its four runs finish.
Use `python -B "$P/stage_comparison.py" "$ROOT" lower`, submit the
printed workflow and verify the reports against the manifest and logs
as above. An offline input replay on REANA adds `lower` after the three
hashes on the `compare.py` command line. The [lower report](LOWER.md)
has no 64³ replay verdict or seed ensemble. Its `matched` field
is null until the separate reference comparison.
