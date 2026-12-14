# Deforming Alfvén waves through window 36

14 December 2026 UTC · [Results and hashes](verification.json) · [First 32 windows](../b01-gauge-20261214/README.md) · [M2 roadmap](../../../../docs/ROADMAP.md)

**All 216 constant-gauge checkpoints matched bit for bit.** The standing
and travelling waves each advanced through 36 of 128 windows in three
frames, covering 28.125% of a period. The compact replay now starts at
time zero and covers 55,548 accepted intervals and 111,096 Heun stages.
All 16 additional comparisons between the unboosted and boosted frames
passed at both ends of their windows. The largest new normalized L1
state discrepancy was 2.67 × 10⁻¹² or less.

| Wave | New stages in windows 33–36 | Total stages | Largest new normalized mean drift | Largest new absolute gauge roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,164 | 55,548 | 5.0422 × 10⁻¹⁵ | 8.8655 × 10⁻¹⁴ |
| Travelling | 6,164 | 55,548 | 5.4773 × 10⁻¹⁵ | 8.8672 × 10⁻¹⁴ |

The original [physical setup and diagnostics](../b01-gauge-20261214/README.md#quantity-and-scope)
apply. The initial periodic unit cube contains 8³ cells. All comparisons
use binary64, γ = 5/3, ideal MHD and a guide field parallel to (1, 2, 3).
Each stage uses the Euclidean norm of the difference between the
volume-weighted mean magnetic field and the guide, divided by
`hypot(1, 0.1)`. The limit remains 10⁻⁹. Gauge roundoff compares
the stored offset with the rational rate integrated over the accepted
binary64 durations. Sequential binary64 replay reproduces every
offset word including sign bits.

These checks cover the constant gauge and magnetic mean. They leave
92 windows per frame, the long nonconstant gauge check and spatial
convergence open. The compact archive cannot reconstruct individual
cell fields or evaluate a different spatial divergence operator.

## Public replay

Run from the repository root with standard-library Python 3.9 or newer.

```sh
python3 -B scripts/check_b01_extension.py
python3 -B scripts/test_b01_gauge.py -v
python3 -B scripts/test_b01_extension.py -v
```

The [checker](../../../../scripts/check_b01_extension.py) first verifies
the sealed quarter-period replay including the recovered standing
checkpoint. Each of the six new gzip files contains only the next
four windows. Each row links to the previous native checkpoint and
review and to the complete three-frame comparison receipt. The
checker replays the gauge from the original zero offset, checks both
stage means at every accepted step and validates both boost pairs,
including the parent hashes, native streams, geometry and state
limits. The [negative tests](../../../../scripts/test_b01_extension.py)
alter clocks, offsets, stage means, parentage, solver identity, boost
limits, job identity and coverage claims.

## Native evidence

Six one-core Slurm jobs with 2 GiB each reread 34,332,037,994 bytes
of native output. The [extractor](../../../../benchmarks/m2/alfven/extend_b01_gauge.py)
checks the submission, input and output inventories, both checkpoint
files, solver identity and the SHA-256, byte count and record counts
of the native stream. It compares each accepted clock and both stage
means with the independent review. The first staging attempt
(2422–2427) lacked a Python import and stopped before reading the
traces. No solver rerun was needed.

| Wave | Unboosted replay | First boost | Second boost |
| --- | ---: | ---: | ---: |
| Standing | 2428 | 2429 | 2430 |
| Travelling | 2431 | 2432 | 2433 |

Jobs 2434 and 2435 verified the same compact files with Python 3.12.16
and 3.9.25. Both passed all eight tests. The original Slurm IDs for
the native simulations, paired digests, limits and two endpoint
comparisons are in the eight plain JSON wave receipts.

## Extract again on the archive host

Keep private paths and native streams outside Git. Set `ROOT33`
and `ROOT34` to the two directories containing the closed runs for
window 33 and windows 34–36. Each contains per-wave window directories
and their comparison receipts. The checkpoint reader imports the
native capture helper as `run`. Stage that helper in a temporary
directory for the import. The extractor reads the completed simulation
and never launches it. Assign a core to each wave and boost, with
a shared fresh `OUT` directory. Run the final collection only after all
six finish. The example uses a single allocation with six cores.

```sh
set -eu
umask 077
mkdir "$OUT"
helper=$(mktemp -d)
cp reana/m2c_spatial_case.py "$helper/run.py"
export PYTHONPATH="$PWD/benchmarks/m2/events:$helper"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
pids=""
for wave in standing travelling; do
    for boost in 0 1 2; do
        python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
            "$wave" "$boost" 36 "$OUT" "$ROOT33" "$ROOT34" &
        pids="$pids $!"
    done
done
failed=0
for pid in $pids; do wait "$pid" || failed=1; done
test "$failed" = 0
python3 -B scripts/check_b01_extension.py --collect "$OUT" --through 36
```

Additional reviewed roots can follow `ROOT34` when extending the
chain. The collector accepts only partial periods with every window
after 32 present exactly once. A full-period decision requires its
own physical review.
