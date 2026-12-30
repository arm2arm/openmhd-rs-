# Read-only audit of restored 512² histories

Registered 30 December 2026 after the four bounded prefixes and
before reading any new restored histories. The saved prefixes are
known examples. No new evolution, test run or gate change. This
audit addresses replay against 533b933fe only. Record the solver
and workflow provenance separately. No TSV can prove binary identity.

* Require the five case names and the entire immutable reference
  for each. Check the uncompressed digests. Read all available
  rows of each candidate, including rows after the reference ends.
  Reject wrong headers, ragged or unfinished rows, non-finite
  columns, gaps, noninteger counters, nonpositive pressure, Q or
  density, inconsistent extrema, negative kinetic energy, decreasing
  cumulative cooling, or nonzero magnetic diagnostics. Both clocks
  must start at zero. Steps increase, halvings never decrease. Retain
  the final repeated-step fraction, with the original 5% limit
  applying at 600. Elapsed seconds are excluded from equality.
* Compare every common row at the exact quarter time. Both integer
  counters and all three cell extrema must agree exactly. For pressure,
  Q, Reynolds, gravity, viscous, kinetic, potential and cumulative
  cooling report exact equality separately from the one-last-digit
  diagnostic of 52e2d1600. Use decimal arithmetic on the ten
  significant figures printed by both solvers. At a decade boundary
  allow the smaller of the two decimal increments. No relative
  epsilon or absolute floor. The budget column open is a maximum
  absolute balance per area. Report its differences separately and
  require each actual budget to satisfy 0 ≤ open ≤ 1e-10. No budget
  allowance transfers to the physical columns or clocks.
* Report the earliest discrepancy per column and category, both
  values, line number, largest difference and counts. Keep coverage,
  exact and print-level results separate. Missing or short cases
  stay incomplete, even with exact agreement on their overlap.
  A split fails even on short input. The original paper comparison,
  energy, pair and saturation limits still apply independently.
* For verification use only the captured γ = 2 and 5/3, τ = 20
  restored and conditional 512² histories, checked against their
  original output digests and binaries. Do not assign those captures
  to other cooling times or call them full restored replays.
