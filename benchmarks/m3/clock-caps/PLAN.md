# Testing an owner vote for individual timestep limits

19 December 2026 UTC · [M3 solver revision](https://github.com/arm2arm/openmhd-rs-/commit/a2e3b24cf698f9b8bfb441af7fc28a136b1bb1b2) · [Baseline trajectory halos](../trajectory-halo/README.md)

## Criterion

The common window width is W. Cell i has an agreed ceiling Cᵢ and a positive finite, newly staged CFL limit Lᵢ on its previous owner. The existing input to the dyadic limiter is min(W, Cᵢ, 7Lᵢ/8). When 7Lᵢ/8 ≥ min(W, Cᵢ) for every cell, rebuilding the inputs from the ceilings is exact, including equality and an infinite user cap. Use the same binary64 expression and the existing 2:1 neighbour limiter. Any tighter valid bound selects the original exchange everywhere. Malformed input on any owner must reject the attempt. Neither decision may survive a change of window or an unsuccessful trial. Keep the existing default.

## Cases and stops

Require a clean workspace and MPI build, strict Clippy and Rust tests before running the comparisons on REANA. Check exact equality, one representable value below it, an idle owner, invalid rows, a mixed-clock restart, rollback and a change of attempted width.

Use the [irregular Lloyd fixture](../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs). It evolves periodic ideal MHD in a unit cube in code units, with γ = 5/3, permeability one and binary64 arithmetic. Use the same cell-centred vector potential, shared-face curl, screening, gas update and moving midpoint integrator in both arms. Vary only the clock vote on the continuations. Keep owner magnetic slopes and the trajectory halo enabled.

* One serial reference and one two-rank prefix per size at 4³ and 8³. Write the prefix after two ticks, with 32 and 128 pending cells respectively.
* Resume both sizes with four ranks and two workers each. Also resume 8³ with eight ranks and one worker each. Use the last rank as the reader and audit the reconstructed parent. Give each continuation its own workflow.
* Rerun the existing four-rank fault and retry control. This protects the underlying distributed magnetic and fluid operators. It does not inject a CFL fault.
* Reserve one CPU per worker, 4 GiB for serial and 8 GiB per MPI job. Use a single thread in nested libraries.

Require the same diagnostics on every rank for all 14 remaining ticks, the same native final bytes as serial within the build, an unchanged ownership and stencil inventory and exactly three reopenings at absolute ticks 5, 9 and 13. At every reopening let N be the total number of cells, n the number on one rank and P the number of ranks. The baseline receives 8(N−n) + 112(P−1) clock packet bytes on that rank. For these small, ceiling-limited fixtures require a positive certification and zero per-cell clock packet bytes on every rank. Report the two-word reduction and digest agreement separately. A failure of any check prevents acceptance.

This comparison tests the change in transferred data for one stage. It cannot measure a general speedup or qualify inter-node scaling. The replicated geometry and face catalogue remain outside this change.

## Paired check of magnetic face assignments

Keep the original stops. The initial test at `a2e3b24cf6` failed before any comparisons. Computing the schedule before the storage census materialized all 537 projected metrics in the 4³ audit. Read endpoints only and retain the zero-slot check. The new prerequisite test also expected a configured runner to lose its options on rollback. Check rejection on the fresh runner and keep the repeated enable calls and byte comparisons through rollback.

Run the corrected [clock-only revision](https://github.com/arm2arm/openmhd-rs-/commit/ad6bcc2e102c8fa9d91705d5cc9a869eb81598ff) and [combined revision](https://github.com/arm2arm/openmhd-rs-/commit/6f3bf854ec8c5282303bb418a36f4fc0e0091f71) in distinct allocations. In the latter, pass the sorted face indices for the local rank from the checked moment exchange to the owner magnetic reconstruction on each eligible drift. The list expires with that assembly. Reject a changed geometry epoch, curve, rank or rank count. A reopening still computes the partition afresh.

For F faces and P ranks, require rank r to reuse exactly ceil((r+1)F/P) − ceil(rF/P) faces on each distributed drift, including the two prefix ticks. Require the rank sum to equal F, the same per-rank work inventories across revisions and the original physical and restart checks for both clock settings. The counts measure avoided repeated assignments. Do not equate them to fewer flux evaluations or to elapsed time saved.
