# Starting the B01 history from the catalogue

15 December 2026 UTC. Check the original strict-chart section
from W1 to W9 against the [registered inputs](EARLY.md).
Keep the original ideal-MHD 8³ wave family and the two independent
[cleaning fits](PLAN.md) with the same physical units, tolerance,
time stamps and moving geometry. The original source is
`2e09bd5504d8521c7f0f2134516a3ca90de949fa`. Use the same observer
as W36. Run one four-core job per independent frame on nnewl2,
16 GiB each and one thread per BLAS library.

W1 has no input checkpoint. Require the exact catalogue, original
terminal checkpoint, source, executable, native job and full accepted
output hash. The initial link must remain the literal dash. Only
the terminal link may be replaced for comparison. W2–9 require
the original signed parent and the two-link comparison. Require the
observer to reproduce every physical byte of both available states,
including both identity length fields and the entire derived witness.
Check the native output before reading predictions. Never pass a
comparison digest to the solver as a checkpoint.

Only the initial old state at t = 0 may have a constant cleaning
scalar. Require every initial scalar to equal zero. Require a
nonconstant old scalar on all subsequent intervals. Retain the
2e−13 maximum absolute tolerance at each Heun stage and the
omitted-divergence and omitted-damping sensitivity checks for each
complete window. Use the actual unit cube anchor and zero winding
at time zero in the independent auxiliary-origin integration.
Require a continuous observer chain into W10 while retaining the
separate registered original W9 build transition.

Run the negative controls and generate one native sample as follows.

```sh
d=benchmarks/m2/alfven/cleaning
python3.12 -B "$d/test_initial.py" -v
python3.12 -B "$d/initial.py" "$driver" "$cases" "$label" "$inputs" "$terminal" "$out"
```

All six original frames must pass each stage before granting coverage.
If a comparison fails, stop its chain and retain the evidence. These
shorter histories alone cannot establish full-period performance.
