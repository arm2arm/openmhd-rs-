# Sharing magnetic stages across two gas clocks

13 December 2026 UTC · [Earlier cost study](../COST.md) · #14, #104, #105

## Hypothesis and scope

With two active bins the current midpoint update solves every face
and projects the full magnetic correction four times per macro
interval. The coarse midpoint costs as much as either fast midpoint.
Test whether a different second-order quadrature can use just the
initial and two fast stages. A partial stencil for a nonzero magnetic
field is outside this test.

Use the same periodic, binary64 ideal-MHD Orszag–Tang problem in
the unit cube with γ = 5/3 and μ₀ = 1. Keep the C03 projected initial
state, Cartesian Drift HLLD reconstruction, total energy, fixed metric
or the rigid-rest chart and full mesh-scaled induction correction.
No change to the original profile, dual energy, moving geometry,
gravity, MPI or the historical verdicts.

## Candidate

Let H denote a macro interval. Each fast cell closes twice and each
slow cell once. A face follows its faster neighbour. A slow face
has two slow neighbours. Use the same rule for cell A and cleaning
rates as for that cell's clock. Evaluate all face solutions, the
induction defect, the projected rates and the CFL bounds at common
times. The stages are

1. At zero use the synchronized rates and solve the initial correction.
2. At H/4 use the usual Euler prediction. Save the midpoint rates
   for fast faces and cells. At H/2 post one shared fine flux to both
   owners, retain the slow deposits and close only the fast cells.
   Check the simultaneous predicted state and its pressure. H/2 is
   a closure with no derivative evaluation.
3. At 3H/4 predict the second fine midpoint from the last fine rate.
   Predict unclosed slow contributions using the initial rate. Retain
   the actual shared fine deposits in the prediction. Use the full
   stage for the second fast step. On each slow row combine one third
   of its initial rate and two thirds of this stage's rate. The weights
   sum to one and their time moment is H/2. Their combination therefore
   integrates an affine rate exactly. Both fast midpoints also have
   the correct first time moment for their own subintervals.
4. Close at H, require empty registers, and evaluate all synchronized
   rates for the next window. Count that evaluation once. Include
   the initial projection and count both samples of every slow row.

The slow Euler prediction and fast extrapolation have O(H²) stage
errors on smooth solutions. Check the resulting accuracy explicitly
on both charts. Keep the original algorithm for deeper hierarchies,
and the existing Heun dispatch for a single occupied bin. Bind the
new choice to checkpoints and the trace schema.

Compare two opt-in choices. The first retains the old macro bound
(halfway between minimum and maximum CFL limits). The second places
the bound two thirds of the way from minimum to maximum. In both
cases retain the 7/8 scheduling reserve, eightfold depth limit, cell
ceilings, neighbour limiter and common-time CFL rejection at every
rate evaluation. The wider choice tests sensitivity to scheduling.
It has no effect on a forced split below all physical bounds.

## Execution and decision

Start with formatting, strict Clippy and the release local-clock
tests. On nnewl2 run independent single-process cases in parallel
using four Rayon workers, one BLAS thread and 5 GiB per case. Use
REANA for the cross-check. Stop extending a failed physical gate.
Retain all failures and verify input, executable and output digests.

- Reproduce one-bin and pending-flux checkpoints, including each
  interior event, wrong-method rejection and conservation. For a
  half-box split require the [original clock counts](../README.md#frozen-short-campaign)
  for closures, shared posts and pending flux. In the new two-bin
  scheme the four events use 1, 0, 1, 1 full face evaluations and
  2, 0, 1, 0 projections. Account for the initial slow sample at
  the first event. Each face has exactly two samples per window.
- At 16³ and t = 1/64 compare forced half-box splits at H = 1/2048,
  1/4096 and 1/8192 against the 1,024-step synchronized reference
  on each chart. Require decreasing relative magnetic error and
  order ≥ 1.8 on each halving. Check the exact projected initial
  data and method, registered constant width and cell counts, zero
  retries, positive pressure and density, no energy or entropy
  injection, budgets and normalized mean field ≤ 1e−10, true solve
  residual ≤ 1e−9 and limited-face divergence RMS ≤ 0.1. Report the
  separate cell least-squares and face-mean RMS. Require relative
  volume L1 errors in density, pressure, velocity and B below 0.005.
- After those checks, compare both CFL-selected variants without a
  split at 16³ and t = 1/8, cap 1/128. Require the same state and
  error limits against the 8,192-step reference, at least two mixed
  windows and positive pending counts. Compare the original automatic
  midpoint and equal-clock runs. Test synchronized controls at 96,
  104, 112, 120, 128, 256 and 512 steps, excluding a control that
  cannot obey its CFL limit. Include denser sampling near any apparent
  crossover before claiming savings. Require each of the four errors
  of the comparator to be no larger than the candidate's corresponding
  error. A saving needs fewer actual Riemann calls and no more
  projections than the least costly matched comparator on both charts.
  A reduction relative only to the old mixed method is insufficient.
  A speedup additionally requires repeated timings on matching hardware.

### Cost control selection, before execution

The smallest CFL limits in the 8,192-step reference traces were
0.0011489492976153614 (fixed) and 0.0012187657536325224 (rigid-rest).
Exclude caps exceeding these values before measuring errors, namely
96 on both charts and 104 on the fixed chart. Recheck each selected
control against its actual limit at each step. For nonbinary caps,
replay the driver's repeated binary64 addition and charge both stages
of any final short step needed to reach exactly t = 1/8. Report
observed step counts separately from the cap labels.
