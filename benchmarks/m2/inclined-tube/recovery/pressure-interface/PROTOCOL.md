# Coupled magnetic pressure interfaces against the Figure 15 tracks

Frozen at `7b3658746` on 30 December 2026 UTC for #9. Keep
the original production defaults, [tube setup](../../PROTOCOL.md),
[stage limits](../rim-coupled/PROTOCOL.md), prior negative results
and [drawing calibration](../phase/PROTOCOL.md). This is one
test-only candidate. No fitting, adjustable weights, changes to
the half-peak fraction or changes after seeing the candidate.

## Why this rule

* [Drift, Jump and Local](../local-32/README.md) traded axial
  leakage, translation and energy against each other at 1/16.
  Drift translated best and had the printed axial ordering.
  Local was closest to the axial values on both grids, but
  reversed their order at all 33 common visible times. It
  reached the energy stroke only at N = 32 and the axial
  stroke only at N = 16. The Local and Jump histories there
  were magnetic treatments on prescribed gas.
* [Local on the rim](../rim-coupled/README.md) kept the ordering
  over two inherited intervals but used the known radius.
  [Local pressure contrast](../pressure-contrast/README.md)
  delayed the reversal by one tick. Only 33–40% of the geometric
  rim faces overlapped. The pressure marks picked up small
  fluctuations in the tails. The fine grid's median scaled
  magnetic pressure among marked cells was 0.000485.
* A magnetic-pressure interface can span both cells adjoining
  a face. On a descending tail the stronger of two samples may
  still be weak compared with the nearby upstream field. Test
  a two-sided correction, with a second layer of neighbors to
  look back past one edge of the numerical transition.

## Interface

At each Heun stage form P = B·B from that stage's cell curls.
For each face define L and H as the smaller and larger P of
its two owners. Define M as the largest P within two graph edges
of either owner, including the owners. Mark **both** owners if

    L < H/2 and H >= M/2.

Use Local on both traces of every face incident on any marked
cell. Use Drift elsewhere. This is the entire rule. Two graph
maxima and a union of marked incident faces suffice. It uses no
global reduction, history, scale, geometry, tube axis, position,
radius, grid spacing, solution or time. Retain the prior Local
moment correction and its degeneracy rule. The original pressure
and geometric rules are unchanged. The method is experimental
and a tail farther from stronger material can still trigger it.

Keep one shared HLLD row including all gas and induction flux
components. Verify each row against full Drift and Local
alternatives on the same state and apply equal and opposite
exchanges. Use the same two screened corrections and the same
gas feedback as in the coupled observer. Retain the original
fallback, CFL, geometric, positivity, pressure, mean field,
budget, solve, finite state and exchange checks. No supplied
material or magnetic history after entry to a trajectory.

## Prerequisites

1. Format, strict targeted Clippy and release MUSL test build.
   Check uniform rotations, zero, thresholds, graph reach,
   both owners, field scaling and sign, orientation and ordering,
   invalid inputs and the old pressure rule. Require N = 8
   equality of the Drift observer with the ordinary evolution
   and mixed coupled changes for pressure and Interface.
   Check a separate reader's graph, clock and archival integrity.
2. Repeat the two prior Pressure trajectories at N = 16 and
   N = 32 starting from the previously paired state at tick 11.
   Require all prior face, decision, budget, state and archive
   digests and metrics through tick 13. At that same input
   run Interface on both grids. Require the same initial vector
   rows, positivity, conservation and independently reconstructed
   opening decisions. Report the two signed axial changes
   without using their signs to select a trajectory. Both
   printed axial curves are clipped at this time.
3. Only after these technical controls pass, advance four coupled
   trajectories on each grid **from the discrete seed** through
   t = 1/16. Drift is the reference, Local acts on all faces,
   Pressure repeats the original one-sided rule and Interface
   applies the rule above. Keep the two-step results separate
   because their entering history is different.

## Reference comparison

Use the identical fixed binary64 N × N × 2N periodic box,
initial pressure and density 1, velocity (1,1,2), γ = 5/3,
μ₀ = 1, magnetic scale 0.001 and step 1/(64 N). Record the
accepted magnetic energy, mean absolute axial component and
mean field at every native step. Retain complete vectors at
ticks 0, 11, 12, 13, 32, 48 and 64 (1 tick = 1/1024). At those
times recover pressure and gas budgets independently, record
the mean vector error against the shifted discrete seed and
the three independent raw RMS divergences (linear least squares,
arithmetic faces, limited faces). Verify direct field summaries
to 10⁻¹⁰ in normalized units. Verify saved opening masks and
selection counts on the two field-based rules. Retain all
stage checks and timings. Compare Drift with all prior matched
scalar entries to 10⁻¹⁰, tick 11–13 vector hashes and seed
hashes bitwise, plus the old full Drift row digest at 1/16.

Reuse the [archived phase samples](../phase/report.json) of the
source-panel vertices and stroke ranges. At every common clock
normalize energy and axial ratios by each grid's own discrete
seed. Evaluate energy at ticks 1–64 and axial ratio at 32–64.
Report mean absolute and signed errors relative to stroke centers,
maximum absolute errors and counts inside each stroke and both
strokes together. Record the sign of the fine-minus-coarse
separation, including when it reverses. Compare directly at
1/32, 3/64 and 1/16 and include every regression against the
old Pressure and Local rules. The drawing points are correlated
and their reading ranges are descriptive. No acceptance criterion
is added. This short interval cannot qualify full transport.

Run all new cases on REANA. Independent jobs within each stage
run concurrently in distinct workflows. Request four CPUs, four
Rayon workers and 16 GiB per grid trajectory. Use one CPU and
3 GiB per software control and independent joint reduction.
Limit support libraries and test harness to one thread.
Bound controls and reductions at 900 seconds and the 64 or 128
step trajectories at 3600 seconds. Recover interrupted transfers
under their original IDs. Stop escalation on failed prerequisites.
