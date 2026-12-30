# Five original 512² sheet runs recovered

On 30 December 2026 UTC, **76 of 76 newly evolved rows matched**
the archived values in every non-wall column. Both sets of five
zero-step checks passed. REANA created all five longer continuations
at 09:26:25 UTC. At 09:30:48 UTC all were running and each had advanced
past its original end. The targets remain Ωt = 600.

| γ | Ωτ | Archived end Ωt | Rows regenerated | New Ωt | Steps | Halvings | Instantaneous Q | Started UTC | REANA workflow |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| 2 | 10 | 116.25 | 16 | 116.75 | 72446 | 730 | 2.566325938 | 09:27:18 | `sh30exact1-full01-2-10-512-1.1` |
| 2 | 20 | 117.0 | 16 | 117.5 | 72716 | 1458 | 2.501141075 | 09:27:41 | `sh30exact1-full01-2-20-512-1.1` |
| 2 | 50 | 129.75 | 18 | 130.5 | 72844 | 1962 | 2.016335881 | 09:27:33 | `sh30exact1-full01-2-50-512-1.1` |
| 5/3 | 20 | 138.25 | 15 | 138.5 | 72463 | 1451 | 2.363977805 | 09:28:47 | `sh30exact1-full01-53-20-512-1.1` |
| 5/3 | 50 | 128.5 | 11 | 128.75 | 70876 | 1936 | 2.443935384 | 09:28:56 | `sh30exact1-full01-53-50-512-1.1` |

The [launch snapshot](release.json) gives the measured values at that
check. Future rows can change the instantaneous Q substantially. The
averaging window begins at 200. No long-run result or milestone has
been inferred. The three earlier 256² Q failures remain in force.

## What changed

The [runtime comparison](DIAGNOSIS.md) found that changing only the
linked math library separated the gas states on accepted step 35 in
both γ cases. Each reference and accelerated pair agreed in all cell
and driver bytes through the first output when using the same library.
The corrected jobs pin the reference installation's libm.so.6 in
the solver environment and verify its SHA-256 on every start.

The continuations use the original 533b933fe binary and native states.
This preserves the original unconditional cleaning bound and all
driver words. Continuing the interrupted accelerated states would
preserve the discrepancies. No tables were combined across builds.
The accelerated attempts keep their failed replay verdicts. The
short crossed controls do not establish full-duration bitwise
equivalence of the two kernels.

## Evidence

* The [five periodic states](origins.json) contain 2,448 inherited rows
  in their exact history prefixes. Both their whole-file SHA-256 and
  the internal seal were checked. The trailer is outside that seal.
  The [first five restores](restore.json) reproduced the states,
  counters and histories without taking a step.
* Five independent [restart replays](tail.json) regenerated the
  [76 later rows](holdout.tsv) without receiving them. The 2,524
  rows in the resulting five histories include the inherited prefixes.
  The two wall times in the table are shown separately. Across only
  those 76 outputs, minimum pressure was 0.06034609165 and minimum
  density 0.1031112654 in code units. Maximum absolute open budget
  per area was 3.274180926×10⁻¹³ against 10⁻¹⁰.
* The [second five restores](check01.json) reproduced all new
  checkpoints, then the continuations were submitted concurrently.
  Both γ = 5/3 uploads needed recovery. Missing inputs were restored
  to the existing workflows, the inventory checked and both .1 jobs
  started without duplicate submission. The receipts check hashes
  of the actual solver, runtime, history, parent and checkpoint.
* The 24 runtime and timestep controls, 10 zero-step checks and
  five suffix replays finished on REANA. Five full workflows are in
  progress. Each requests 16 CPUs and 16 GiB with a 16-thread Rayon
  pool and single-threaded BLAS and OpenMP. See the [registered
  plan](PLAN.md) and [reproduction commands](REPRODUCE.md).

The controller in results/sheet-fix30/drive.py on the originating
workstation monitors native time stops at 20 hours and verifies a
new zero-step check before each subsequent segment. It requires the
local session and REANA access. A service failure without a valid
native stop requires investigation. Read-only checks use
`python3 -B results/sheet-fix30/progress.py` in that workspace.
