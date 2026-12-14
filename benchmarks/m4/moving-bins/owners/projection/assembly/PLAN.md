# Distributed assembly for the moving midpoint

14 December 2026 UTC · [Profile](../metric/README.md) · M3 and M5

Use the same Peano–Hilbert decisions, rank teams, motion, midpoint
clock, tolerances and spatial discretization as the owner-local
derivative and field experiment. The four-rank 16³ run spent
12.36 s building geometry and operators in a 19.22 s advance.
Check which storage and work can be removed without changing a
bit of the state.

* Form the quadratic screened curl on owned rows and its adjoint
  on owned columns. Keep the two incidence orders and compute
  the preconditioner in original row order. Validate global column
  scaling. Derive sparse subscriptions independently from the
  shared-face support, including structurally zero coefficients.
  Keep a complete operator at synchronization, for cubic stencils
  and for potential spectral solves.
* Fit the cell-average gas polynomial only at endpoints assigned
  to this rank's Riemann solves. Check both endpoints even when
  their owners differ from the face producer. Keep all required
  means, stencils and periodic images.
* Compare row, transpose, diagonal, sparse plans and gas fits to
  the full calculation. Include empty ranks, uneven ownership,
  a rejected action and retry, forced migration and pending restart.
  Fail on missing collective agreement, positive-definiteness
  failures, nonpositive gas states, rejected steps, GCL over 1e-12,
  conservation error over 1e-10 or projection residual over 1e-9.
* After Rust and MPI preflight on nnewl2, run the 8³ switching wave
  and plane-constrained gas in separate jobs. Test a 4³ irregular
  Lloyd case independently. Require serial identity of every tick
  and native endpoint. Repeat 16³ timings on 4 × 4 and 8 × 2 in
  paired alternating order at least twice after both 8³ cases pass.
  Count stored coefficients, gas fits, extra traffic, memory and
  time. Publish slowdowns as well as improvements. These are
  fixed-incidence controls. Keep the new path opt-in.
