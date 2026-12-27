# One inclined-tube crossing at N = 32

Registered 27 December 2026 UTC, after the three [short
histories](../through-32.json) passed their engineering checks.
Both fixed-grid observables disagreed with [Figure 15](../../FIGURE15.md)
at t = 1/16. This separate experiment asks how those discrepancies
evolve to t = 1. Keep the discrepant results. No limit is taken
from the paper, and no reconstruction or timestep is selected
using the printed measurements.

## Setup and controls

Use the [same rectangular method](../PROTOCOL.md) and [original
physical problem](../../PROTOCOL.md) at 32 × 32 × 64 with Δt = 1/2048,
fixed, rigid comoving and jointly boosted generators. Use the same
Rust binary64 solver and feature set with the new duration option at
`a105c3aad4`. No method or default changes. Keep both S and F stage
records at every step. Save full cell states at j = 0, 64, 128, 512,
1024, 1536 and 2048. Require the exact prior output through frame
128 for each motion apart from its header and END line.

Require the full [short-grid release](../RESULTS.md), all eight
example controls, the seven transform controls and every new
Python reader control before the three independent trajectories.
Use the larger geometry budget, offline locked release, 16 codegen
units, LTO off and strict Clippy. As before run each control
separately on REANA with one CPU and thread, 1 GiB for Python or
2 GiB for Rust, except the thread comparison with four CPUs and
four Rayon workers. Submit the three longer cases together in
separate workflows using four CPUs, four Rayon workers, one OpenMP
and BLAS thread and 12 GiB apiece.

    timeout 28800 ./solver rectangular-crossing MOTION 32 4

Here MOTION is fixed, comoving or boost. The short fixed run took
about five minutes. Each moving control finished within half an
hour. Scaling the step count by 16 gives a working budget of eight
hours for each case. Record any timeouts. Do not retry failed
physics or discard incomplete cases.

## Decisions and measurements

Keep all applicable [registered checks](../PROTOCOL.md) for gas
positivity, conservation, mean field, geometry, projection, Fourier
activity and transformed magnetic error. Report iterations and
fallbacks. Test every stored frame and both stages of every step.
At t = 1 require the mean magnitude of the field difference after
undoing the boost, divided by 10⁻³, to be at most 10⁻³. Report the gas
differences. Reuse the original raw divergence operators, magnetic
energy normalized by its own initial value, mean absolute axial
field normalized by its initial RMS field scale and mean vector
error against integer translation of the discrete seed.

Compare the N = 32 and [N = 16 histories](../../crossing/summary.json)
at common saved times without interpolation. For both fixed-grid
observables subtract the [readings](../../figure-15/readings.csv)
at t = 1/16, 1/4, 1/2, 3/4 and 1 from the corresponding N = 32
measurements. Record the signed differences and inclusion in the
stroke-width intervals. Those intervals measure reading sensitivity
only. A single doubling cannot establish convergence. The comoving
case is rigid. The paper omits moving-mesh axial curves.

Archive the original hashes, complete compressed states and
workflow receipts. A single-motion replay can report preliminary
measurements only. From this directory use

    python3 -B full.py rows --motion fixed
    python3 -B full.py rows

An unsuccessful physical check returns 1. Invalid evidence returns 2.

## Preflight log repair before any full crossing

The [seven original reader controls](initial-controls/provenance.json)
passed. The preflight reader then rejected the strip control from
the set of 15 successful Rust tests. With output capture disabled
the test prints STRIP and SCREEN measurements between its name and
the final ok. The first parser required ok on the line with the name.
No full trajectory was submitted.

Keep all Rust receipts. Check the exact name, single execution, both
diagnostic records, their dimensions and finite values, followed by
the separate verdict and the original successful harness summary.
Keep the ordinary single-line format for every other test. Repeat
the seven Python controls plus a new regression in group fct27q.
Require these eight controls and a complete replay of the 15 Rust
receipts and all prior short histories before launching. No numerical
or solver change.

## Launch record

All [23 controls](rows/provenance.json) passed with the revised
reader. The three prior releases matched their archived bytes.
At 09:40 UTC on 27 December REANA accepted the [three independent
workflows](launch.json). The record includes the original binary,
resource requests and hashes of the controls and short release.
No full trajectory is counted at submission.
