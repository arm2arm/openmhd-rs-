# Replay the substep profiles

The [protocol](PROTOCOL.md) was fixed at
`e1cb9ebd21cd6b2d3d7e6ca5c1fc98ebd7f6154d`. The source for all runs
is `1202c2bb63f9c75859ff1216a127f7a6d66a495d`. No production build
contains the [observer](../../../../../../crates/galaxy-sim/src/magnetic/carried/stages.rs)
or its [sampling points](../../../../../../crates/galaxy-sim/src/system.rs).
The changes to the earlier collision test only expose its endpoint
reducer inside the test module.

## Read the evidence

Run at repository root using Python 3. The first three commands need
only its standard library. The plot commands use Matplotlib 3.9.4.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/stages
python3 -B "$d/cases.py" receipts
python3 -B "$d/reduce.py" --check
python3 -B "$d/reduce.py" --csv > /tmp/paired-stages.csv
python3 -B "$d/plot.py" /tmp/stages-192.png
python3 -B "$d/plot.py" --n 96 /tmp/stages-96.png
```

With no flags `reduce.py` prints all three time intervals and all
five observables. It checks the paired seed hashes, substep continuity,
moment and energy identities, positivity, fit counts, global work
continuity and conservation. The interval difference includes the
change between successive samples. `--check` also requires the eighteen
matching means from the previous collision study to agree within
0.00005. The older [six archive failures](../README.md#six-archive-comparisons-failed)
are a different comparison. Use `--partial` only during collection.

The [archive](rows/) keeps small control logs in plain text and the
per-substep logs in lossless xz. For instance, inspect a profile with
`xz -dc "$d/rows/box-heat-192.txt.xz"`. Each file contains the workflow
run name, submitted script hash, unchanged Rust test output and remote
receipt. The receipt includes execution times, architecture, `nproc`,
cgroup limits, solver hash, exit status and output digest. The receipt
check reconstructs the script and checks those hashes, the workflow
identity and the selected single test before numerical reduction.

- `SEED` records geometry, model, nominal resolution, SHA-256 of the
  serialized carried field bound to the initial system before enabling
  heating, initial mass and gas plus owed plus magnetic energy.
- `STEP` records start time, duration, number and total beginning volume
  of selected cells and minimum density and pressure across all five stages.
- `INPUT`, `FIRST`, `TRANSPORT`, `SECOND`, `HEAT` record global cumulative
  magnetic work and its signed kick increment, then three pairs of
  signed and absolute volume means of specific kick work, total heat
  booked and its deferred part. For each of the five [variables](PROTOCOL.md)
  the next four values are the signed mean, mean absolute value, RMS
  and mean absolute change since the preceding stage. The CSV keeps
  dimensionless fractions. The readable table reports errors in percent
  and changes in percentage points.
- `STATE` and `WINDOW` follow the [earlier format](../REPRODUCE.md).
  The smooth sheet reports the full-volume mean absolute entropy error
  as `ENTROPY` instead of windows. `WORK` is the final cumulative kick
  work over the full box, including unobserved early times.

## Prepare a fresh measurement

Repeat the [cross-build](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the source above, using the same Rust 1.101.0 toolchain, lockfile,
target and profile. Use the reporting scripts from this checkout.
The measured binary SHA-256 is
`587f73d44469b6b5bed982220bd4c06773b33ee43dad06c72242e3ff2f597edf`.
The original executable reproduced all 45 submitted input files
byte for byte with the following staging commands.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/stages
python3 -B "$d/cases.py" controls results/shock-solver results/stage-controls
python3 -B "$d/cases.py" profiles results/shock-solver results/stage-profiles
```

These commands only stage inputs. Submit each directory to REANA with
a unique name and caching disabled, using the [same two-phase process](../REPRODUCE.md).
Run the three controls concurrently. Verify all three before submitting
the twelve profiles concurrently. Each uses one process, four requested
CPUs, four Rayon workers, one thread for the test harness and each
numerical library, and 4 GiB. The receipts report `nproc` of 1 in that
environment, CPU cgroup limit `max 100000` and memory limit 4294967296
bytes. Keep new receipts and outputs separate.

On the original run the solver part for `box-heat-192` failed to upload
before execution. The missing file was uploaded to the same created
workflow. Both remote input files were then downloaded and verified
before its single start.
