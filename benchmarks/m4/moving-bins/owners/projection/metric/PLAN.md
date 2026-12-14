# Moving geometry on Peano–Hilbert cell owners

14 December 2026 UTC · [Earlier timing](../relay/README.md) · M3 and M5

Measure and reduce repeated computation in mixed moving windows.
In the previous 16³ wave the repeated vector transfers on 16 ranks
used less than a second of a 49.51 s advance. A common moving
geometry, field prediction and complete synchronized parent remain.

## Method and checks before execution

* Measure the opening, drift and operator construction, prediction,
  rates and intermediate correction separately. Use the existing
  rank team for independent CPU work. Enter MPI only on the caller.
  Keep operator summation order, widths, tolerances and complete
  shared-face conservation checks unchanged.
* Restrict the quadratic geometric curl derivative to the local
  permanent IDs on intermediate stages. Evaluate incident contributions
  in the original order, including both one-sided limits. Require all
  ranks to agree on success. Never install a partial operator on the
  synchronized parent. Test empty and noncontiguous owners, wrong
  indices, changing ownership and replay with pending transfers.
* Test an owner-only physical magnetic prediction. Deliver B to
  the gas stencil and to the rotating mean-field reviewer. Preserve
  the full vector potential and gauge inputs for the existing fits.
  Keep the dense Fourier and cubic derivative paths available.
* Run release MPI tests, failure and retry controls and workspace
  checks on nnewl2. Compare 8³ prescribed switching and plane Lloyd
  motion before the larger timing runs. Use independent two-node jobs.
  Require serial equality of native files and every tick. Reject
  nonpositive density or pressure, rejected trials, GCL above 1e-12,
  conservation error above 1e-10 or projection residual above 1e-9.
* Compare the same 16³ four-window wave with a serial run, direct
  distributed correction, rank-team work and owner-local operators.
  Use at least two MPI ranks per node with disjoint CPU masks. Repeat
  paired timings and report all slowdowns, memory and exchange cost.
  Do not change defaults or infer a production scaling qualification.
