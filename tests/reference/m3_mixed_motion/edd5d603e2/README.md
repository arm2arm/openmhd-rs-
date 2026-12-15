# Mixed-clock motion on distributed owners

Solver `edd5d603e2588eb92d70f225b8e934e94552db27` restricts the scalar
motion calculation in the owner Lloyd path. The control was
`029c57b509528f170fb57f14a3e26159291ef0be`. See the [algorithm and measurements](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/MIXED_MOTION.md).

## Scope and build results

The 17 cases follow the [endpoint search campaign](../../m3_drift_sites/029c57b509/README.md).
The 4³ tests move a periodic irregular gas mesh. The 8³ and 16³
tests use the periodic switching wave. These are binary64 ideal-gas
calculations with γ = 5/3 in dimensionless units. On each wave the
measurements include the trace of the cell least-squares magnetic
gradient and two signed sums of face-normal magnetic flux per unit
volume. One sum uses arithmetic means and the other uses limited
linear reconstruction. Each estimator records its maximum, RMS,
signed integral and ordered digest. The gas control has no wave
divergence measurement.

The original trial `1047d39cc6` stopped at an incorrect
diagnostic assertion. It equated owned derivative rows with general
clipping calls. The Cartesian product path has zero such calls.
The revised driver checks field and derivative ownership and checks
clipping separately. The failed trial contributed no timings.

REANA passed formatting, strict Clippy, 1,019 workspace tests and
three MPICH tests. Ten release-scale tests were ignored in this
workspace run. Slurm job 5139 built the release driver and passed
216 vector-potential and 158 moving-mesh tests. The REANA control
for 8³ at 4 × 2 encountered a network error at start. The original
workflow started after all eight uploaded files were verified
again and its job count was confirmed to be zero.

## Evidence

- [Case runner](motion_case.py.txt) and [REANA summaries](reana.json.gz).
  Each of the four distinct compressed native images is stored
  once under its SHA-256 name. The reader checks both seals,
  identifies each executable and compares the build-independent
  bytes, including the pending registers at a two-rank checkpoint.
  Continuation uses four ranks. The 4³ runs with three and eight
  ranks also exercise rejection and replay of an owner migration.
- [Slurm comparisons](slurm.json.gz) from serial job 5141 and
  two-node jobs 5158 and 5159. The [paired runner](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/mean_scaling.py)
  records relative node placement and CPU assignments. Each
  executable reproduced its own serial checkpoint. All six
  paired comparisons covered 688,594 bytes each after verifying
  the build-specific fingerprints and enclosing hashes.
- [Cost accounting](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/motion_rows.py) checks the
  new traffic before comparing the remaining per-rank work and
  diagnostics. Job 5163 passed 252 archive tests, including the
  13 new checks at `27b1af7b55`.

Run the joint replay from the repository root with Python 3.12.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_mixed_motion.py -v
```
