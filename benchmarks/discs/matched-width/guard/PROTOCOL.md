# Isolating the scheduling change

Registered 29 December 2026 UTC after observing the archived integer
step differences and before running either control. The original
[hydro limits](../../sheet-turbulence/PROTOCOL.md) stand. No run
here is eligible for that gate. No changes to the external solver.

Use a git archive of 1705bdaecbaed51407890f6dbc53761f867c5e24
(Cargo.toml, Cargo.lock, rust-toolchain.toml, crates, apps) in scratch
space. Compare that conditional build against the same source with
only the unconditional cleaning bound restored in shearing.rs. Keep
the optimized reductions, face scheme, timestep selector and solver
inputs identical. Use the same locked x86_64-unknown-linux-gnu release
target with LTO off and 16 codegen units. Check formatting, strict
example Clippy and input hashes. No checkpoint moves between builds.

First run one independent identical-state decision probe per build
on REANA with one CPU and 2 GiB. Use a stationary unit-spacing 8²
sheet with γ = 2, density 2, pressure 1, zero velocities, gravity
coefficient 0.2, zero orbit rate and no potential or cleaning scalar.
Here cs = 1, r = 1/√π and the cleaning bound is 0.15r. Use the same
trace-contact call as the random driver. Both must accept 1/16.
Only the unconditional build must reject 1/8, specifically on the
cleaning bound, with unchanged checkpoint. Require a nonzero scalar
to restore the rejection in both builds. This controls the switch
without establishing where it first acts on a seeded trajectory.

If the probes pass, the archived quarter-unit rows cannot identify
the rejected trial. Run the two matched solver builds to the first
different output **only**, in four independent REANA workflows. Use
48 CPUs and threads, 16 GiB each, single-threaded BLAS and OpenMP,
no MPI, 3600 s process timeout, 0.9 h native stop, 512², seed 1,
τ = 20, γ = 2 through 8.25 and 5/3 through 8.5. All cooling times
share these prefixes since cooling turns on at 10. The extra τ
values would duplicate that work. Retain the output on timeout.

Require contiguous histories from zero, matching steps and halvings
between builds until the last row, then the original 533b933fe
integer pair in the unconditional build and the archived 1705bdaec
pair in the conditional build. Compare all common printed physical
values through the last row to both historical traces and retain
every discrepancy by column, including the open and cooled ledgers.
Only wall time is excluded. Exact equality between new variants in
the preceding rows and a split matching the historical clocks at
the last row identifies a sufficient cause for the observed clock
change. Report cross-platform differences separately. Any earlier
split, truncated input or differing clock outcome leaves attribution
open. Do not extend these runs or use them to waive the replay failure.
