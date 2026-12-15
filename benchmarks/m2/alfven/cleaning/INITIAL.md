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

## Additional signed integral for the W1 control

Registered after the local W1 standing unboosted sensitivity failure,
before measuring the integral. The original per-interval requirement
stays in effect. In job 3541 the largest local residual from omitting
the predicted-state damping was only 1.871 × 10⁻¹⁴. Both quadratic
fits agreed on the failed control. Preserve this failure and stop its
chain. The following diagnostic only reuses existing W1 data.

For each of 512 persistent IDs, measure the signed change in the
cleaning scalar from the initial state through all 256 accepted
intervals. Sum the old-state and predictor half-step contributions
using compensated summation in time, retaining the actual gas,
geometry, scalar and step duration in each term. Separately omit the
predicted divergence and the predicted damping for the entire window.
These are the same two omissions used locally. Keep the old rate in
both controls. Do not feed any altered state into a later interval.
Require the full-integral maximum absolute error to be at most
2 × 10⁻¹³ and both omissions to exceed that same absolute threshold
for each independent fit. Require the registered scalar packets to
reproduce every recorded interval and the native and predictor
hashes to match before evaluating the diagnostic. Report the two
local outcomes alongside the cumulative outcomes. The cumulative
result cannot change the local verdict or authorize a subsequent
window.

## Results

The [archived W1 decision](../../../../tests/reference/m2c_oblique_wave/b01-start-w1-20261215/README.md) records the six failed local controls and the two incomplete SVD repeat attempts. The separate [W10 replay](../../../../tests/reference/m2c_oblique_wave/b01-early-w10-20261215/README.md) passed after the registered chart change. The two segments remain disconnected in this new observer history.
