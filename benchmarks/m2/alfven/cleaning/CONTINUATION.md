# Independent cleaning replay after window 36

15 December 2026 UTC · [Original test and migration rules](PLAN.md) · [Earlier measurements](../../../../tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214/README.md)

Apply the same two-stage scalar checks to all six deforming 8³ wave
trajectories in windows 37–40. Extend in contiguous batches through the
last independently reviewed boost window. Keep the 128-window period,
three registered boosts, level-eight resolved limiters, fixed clock
and periodic unit box. Each window must start from the original sealed
parent and match the original endpoint and native stream under the
two-link comparison described in the original plan.

Use the instrumented build at dafd11c50f that reproduced the earlier
window alongside the instrumented reference. Check the exact catalog, parent,
native and endpoint SHA-256 against the independently verified
constant-gauge chain before interpreting any predictor data. Record
both migrated hashes, source and binary identities. No comparison
bytes may be used for restart.

First run the reader, archive, clock and analytic fit tests. Launch
each approved replay in a separate four-core job with 16 GiB. Keep
each BLAS library on one thread. Review the paired accepted and
predictor states using both the SVD fit and the fixed-order fit.
Require the same physical hashes, time coverage, face activity and
control decisions. Both residuals must meet the original 2 × 10⁻¹³
absolute bound independently. Retain any discrepancies. Require
changing volumes and nonconstant scalar, and check sensitivity to
omitting the divergence and damping terms. Record the frozen-source
and frozen-radius controls even when below detection threshold.

Stop each continuation at the first failed comparison. No partial
batch can establish a full period. The cleaning equation and mean
field do not by themselves establish convergence of the advective
potential, magnetic field or topology changes.

## Check a continuation

Use Python 3.10 or later for strict paired iteration in the checker.
Generate the six case descriptions per window directly from the
verified constant-gauge archive. Start with an empty output directory.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/chain.py" "$OUT" 40
```

For each window and frame, supply the original registered input
directory as `$INPUTS`. Use a separate four-core allocation, set the
BLAS thread counts to one and run both fits on the same captured bytes.

```sh
here="$OUT/$window"
python3 -B "$d/replay.py" "$DRIVER" "$here/cases.json" "$label" "$INPUTS" "$here/$label"
python3 -B "$d/review.py" "$here/$label" "$here/cases.json" "$label" "$here/$label-svd.json.gz"
python3 -B "$d/review.py" "$here/$label" "$here/cases.json" "$label" "$here/$label-ordered.json.gz" --ordered
```

After all six chains pass, retain both compressed interval sets and
the cases file per window. Record the reduction once. The second
command checks it without any native files or NumPy.

```sh
python3 -B "$d/chain.py" "$OUT" 40 --record
python3 -B "$d/chain.py" "$OUT" 40 --check
```

The check binds both native and instrumented checkpoint chains to
window 36. It recomputes every residual limit and control decision,
compares each accepted tick with the independent native ledger and
rejects repeated job identities and changed checkpoint ancestry.
This comparison cannot establish scalar coverage before window 36.

## Batch verification in CI

Use the [continuation checker](check_continuations.py) to review the
registered W37–88 cleaning records and W49–88 auxiliary positions.
The earlier position checks and winding controls remain in the
[chain tests](test_chain.py). The scalar reader recomputes every saved
prefix decision in order as it checks both fits. A second reader
independently verifies the native manifest and compares the position
and winding results for each four-window batch. Both readers must pass.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_continuations.py" -v
python3 -B "$d/check_continuations.py" tests/reference/m2c_oblique_wave 88 --parallel
```

Omit `--parallel` for one CPU. To extend coverage, append the explicit
archive suffix to `BATCHES` and update the endpoint in CI after the
gauge, cleaning and position records are available. The checker rejects
a gap or duplicate. Keep the individual archive commands for diagnosis.

### Timing on 16 December 2026

All three jobs used the same archived files on one nnewl2 node. Each
measurement includes launching Python and excludes Slurm queue time.
The new runs include the three new unit tests. Each row is one
measurement of this part of CI. It excludes the solver, other archive
checks and the rest of the workflow.

| Job | Source | Check | CPUs | Seconds |
| --- | --- | --- | ---: | ---: |
| 5603 | `18beb8e9ac` | Previous 20 commands | 1 | 276.174 |
| 5609 | `f6645c0811` | Combined | 1 | 31.907 |
| 5608 | `f6645c0811` | Combined in parallel | 2 | 16.345 |

All decisions agreed over 80,120 intervals, 82,042,880 cell-stage
checks per fit and 240 position endpoints after W48. Job 5612 also
checked three modified copies. The parallel command rejected an
increased interval count in the W52 scalar record, an increased
endpoint count in the W84 position record and an increased final
interval count at W88. The original archive hashes remained unchanged.
