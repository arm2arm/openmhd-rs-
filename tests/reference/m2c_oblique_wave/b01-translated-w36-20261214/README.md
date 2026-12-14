# Faster independent geometry review on deforming wave restarts

14 December 2026 UTC · [Six replay receipts](replays.json) · [Frozen plans and parents](inputs.json)

At window 36, reviewing each strongly boosted wave took over 2½ hours.
Shifting the search bins with the common velocity reduced this to about
14 minutes. The canonical scientific reports matched **byte for byte**
across all 1,540 intervals and 6,192,653 report bytes.

| Wave | Boost index | Original job | Replay | Workers | Intervals | Original seconds | Replay seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Standing | 0 | 2383 | 2645 | 8 | 257 | 840.43 | 845.29 |
| Standing | 1 | 2384 | 2646 | 8 | 256 | 1,061.53 | 891.48 |
| Standing | 2 | 2385 | 2647 | 12 | 257 | 9,296.53 | 843.07 |
| Travelling | 0 | 2387 | 2648 | 8 | 257 | 846.70 | 846.43 |
| Travelling | 1 | 2388 | 2649 | 8 | 256 | 1,062.61 | 886.82 |
| Travelling | 2 | 2389 | 2650 | 12 | 257 | 9,342.59 | 850.38 |

These are single observations of the independent review on the two
cluster nodes with the same worker counts as the originals. The timings
exclude native integration and queue time. The unboosted standing review
was 0.58% slower. Each replay read its own original native stream. The
six new jobs ran concurrently with one thread per worker and 16 GiB per
job.

## Why this helps

For the periodic 8³ deforming B01 Alfvén waves, the original bins stay
fixed while the sites drift. The exact covering radius then includes the
common displacement and the independent geometry search checks more
periodic images. Shifting every bin by the boost times physical time
preserves the partition and its covering argument. The reader keeps
the original positions, windings and exact geometric tests. See the
[earlier comparison](../c02-b01-translated-cover-20261207/verification.json)
for the full reader and the image counts at window 14.

The [replay](../../../../benchmarks/m2/alfven/replay_translated_cover.py)
verifies the native stream, original decision, parent, endpoint, case,
catalogue and other readers. It imports the exact translated reader
from the verified archive and repeats the original independent
checkpoint measurement. The byte comparison includes every ledger,
magnetic diagnostic, boost endpoint and snapshot hash. Only provenance,
case metadata, verdict fields and timing are outside the comparison.
The six native hashes, checkpoints and review hashes also match the
[window-36 gauge inventory](../b01-gauge-w36-20261214/README.md).

The recorded window covers $35T/128$ to $36T/128$. It supplies evidence for
a change to the review cost. Full-period moving-wave accuracy remains open.

## Reproduce the check

Run the following from the repository root. Full replays require the
original cluster archives. The compact test reads only repository data.

```sh
bench=benchmarks/m2/alfven
ref=tests/reference/m2c_oblique_wave
proof=$ref/b01-translated-w36-20261214
python3 -B "$bench/test_translated_cover.py" -v
```

For each wave and boost, use a fresh output directory and one independent
allocation with the worker count above. Set BLAS and OpenMP thread counts
to one. For example, inside a twelve-core allocation for the strongest
travelling boost, use the directory containing both wave subdirectories
as `ARCHIVE`.

```sh
srun --ntasks=1 --cpus-per-task=12 --cpu-bind=cores python3 -B \
  "$bench/replay_translated_cover.py" "$ARCHIVE" \
  "$ref/c02-b01-translated-cover-20261207" travelling 2 travelling-2-replay
```

Compare the science digest with the corresponding entry in
[replays.json](replays.json). Each independent replay has its own job
identifier and timing. The original Slurm controller supplies the
geometry modules and staged `run.py` on `PYTHONPATH` for the next command.
Set `RELEASED` to the archive containing both wave directories for window 37.

```sh
python3 -B "$bench/rehearse_translated_cover.py" \
  "$ARCHIVE" "$RELEASED" travelling "$proof" rehearsal-travelling
```

[Standing job 2672](standing-preflight.json) and
[travelling job 2673](travelling-preflight.json) each reconstructed the
original window-36 and window-37 manifests exactly. In the separate
accelerated preparation for window 37 only the reader, review plan
and preflight receipt changed. All six parent checkpoints, native
programs, case settings and launch scripts stayed identical. Neither
rehearsal submitted a simulation.

## Continue an approved series

Use `--translated-cover-proof "$proof"` once with
[advance_b01_slurm.py](../../../../benchmarks/m2/alfven/advance_b01_slurm.py)
or pass `translated_cover_proof=proof` to `prepare` in the paired controller.
The CLI submits work after its checks. Use the rehearsal above for an
offline comparison. The switch requires a passed, nonterminal parent at
window 36 or later with the exact archived profile and worker counts.
An inherited change must agree across all three frames. The controller
records the first window and the hashes of both qualifications. All
other reader changes must be separate.

The new paired launcher was queued for windows 38–40 with the original
two independent window-37 reviews as prerequisites. The launcher stops
on a failed review or missing input and retains each restart. The
window-37 jobs kept their original plans.
