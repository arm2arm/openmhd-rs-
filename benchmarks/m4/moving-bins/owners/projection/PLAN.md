# Owner-distributed magnetic correction on mixed moving steps

14 December 2026 UTC · [Gas prediction baseline](../stencil/README.md)

## Aim

Partition the screened conjugate-gradient solve over cell owners.
During a mixed window the gas stencil driver still gathers one packet
per cell per midpoint and repeats the entire magnetic correction on
every rank. That packet stream together with synchronized rates and
fluxes accounted for 66.6% of the 48-rank advance payload. Use an opt-in
path with the same physical method, cap changes, owner decisions,
limiter, failure thresholds and restart format.

Keep the local raw rate, cleaning rate, physical target, timestep limit
and Krylov vectors in permanent-ID order on the owner. Evaluate the
physical curl in face order. For the normal solve exchange only the
entries required by the existing sparse row and transpose stencils.
Do not approximate the physical face integral by multiplying the
assembled matrix. Preserve the reference inner products by folding
individual scalar contributions in ID order, even after migration.
Precompute the communication indices for repeated applications.
Reject invalid local data on every rank before continuing a solve.

The synchronized parent still needs complete rates and fluxes. Keep
the existing Fourier candidate when the geometry qualifies. Report
which stages run distributed and which still require global data.
No speed or memory claim follows from moving the vector work alone.

## Comparisons

- Exercise two corrections, raw and transposed actions, true residual,
  zero and invalid inputs, a pending restart, and single-rank failure
  followed by retry. Check the sparse and local layouts.
- Build one MPI executable on nnewl2. Compare to the original serial
  and gas stencil paths with one thread per task. Check the two-node
  8³ switching wave with 4 → 16 and 4 → 48 ranks, four-level wave
  with 6 → 14, plane Lloyd gas with 4 → 12 and free irregular Lloyd
  motion with 2 → 8. Give each case its own allocation.
- Require exact tick and checkpoint equality, including pending
  exchanges and direct forced migration. Keep the 10⁻¹⁰ conservation,
  10⁻¹² relative volume and 10⁻⁹ projection limits, positive density
  and pressure. Compare native states with the previous driver build.
- Measure exchanged vector and scalar data, iteration traffic,
  timings and resident memory. Account for work on idle ranks and
  inability to amortize communication on small stencils. Retain the
  previous measurements and report slowdowns. Keep the M3 geometry
  and full scaling requirement open until independently demonstrated.
