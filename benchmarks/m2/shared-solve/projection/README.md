# Which projection work can run during an exchange?

[Decision rules](PLAN.md) were frozen in `4d676353f`. #555 is an experiment
under #552. **No schedule has been selected for performance.** The
[archived table](../layouts.tsv) has maximum MACRO durations but no
breakdown for the rank that set that maximum. The rank-zero totals include
initialization and nested calls. They cannot establish a dominant wait.
Keep the [original failures](../README.md) and all science limits.

## Selecting a schedule

Build the MPI example separately for each schedule. Set
`OPENMHD_PROJECTION_ROWS` **when compiling** the Rust crate. Launch the same
executable on all ranks. Keep the setting alongside the source revision,
compiler flags and binary digest in the run manifest. It is not a runtime
option. Unset means `reference`. Use the original #553 A and B builds for
the first profile. Do not mix the following candidates into that control.

| Build setting | Shared lattice projection on the current mesh |
| --- | --- |
| `reference` | Existing cached team, synchronous exchange and fused block kernel |
| `split` | Post, finish exchange, evaluate interior then boundary curls, ordered transpose |
| `overlap` | Post, evaluate interior curls during exchange, finish exchange, evaluate boundary curls, ordered transpose |

The two split schedules use the same posting notification and buffers.
The initializing thread posts nonempty receives and sends, signals the
driver and enters MPI wait-all. Only the driver and its Rayon team compute
curls. In the synchronous control the callback does no work. The
`run_here` adapter and local peer mock finish the exchange before the
callback. They cannot demonstrate MPI progress. A block can mix both
kinds of rows. A row is independent only if every structural column belongs
to the local plane cut. Save one weighted curl per owned row, then apply
the transpose in the original row order and merge in the original block
order. A reordered scatter would change rounding even on owned columns.

Build subscriptions from the current operator once per correction. Reuse
them across products, both refinement solves and defect refreshes. Drop
experimental plans at return or error, including abandoned trials. Pay
setup again even if a retry retained the same operator. Neither checkpoints
nor reusable increments retain import positions. Both precision paths keep
their existing weights, packing, ordered scalar products and preconditioner.
The experiments require a recomputed f64 residual at the 1e-11 target
even after switching directions to double. Reuse keeps the existing common
absolute floor in the second solve.

## Correction handoff to #557

On the communicating thread call `ScreenedCurl::owned_parts` collectively
with a `projection::OwnedStage`, the local defect, interval, and
`Option<&projection::Earlier>`. All ranks enter, even with no planes.
Use increasing persistent ID order. The range is the prefix sum of
rank counts, with endpoints equal to the lattice plane cuts
`floor(rank*N/size)*N²` and `floor((rank+1)*N/size)*N²`. A CellId is
never an array index. Match generation, step, trial, stage, interval,
matrix distribution and history depth on all ranks. The caller validates
the persistent IDs, operator epoch and provenance of compact earlier parts
before entry. Preserve the difference between no history feature and an
enabled but empty history. Resolve any incompatible cut or unsupported
operator collectively before using the existing full path.

This entry point always uses the unsplit owner schedule. It returns two
owned increments in the same order. Only the owners apply their sum
and retain the parts after accepting the trial. C and Cᵀ use distinct
sorted subscriptions, with only owned and imported values in the product
workspace. Factor actions need no vector gather. The replicated driver
continues to gather its corrections until the #557 stage is connected.
The matrix headers, volumes, diagonal and preconditioner setup still have
global storage. A small or dense stencil can require every foreign value.
This interface alone cannot establish bounded memory for the moving step.

## Pending runs

Follow the [#553 guide](../profile/README.md) and its frozen comparison
order. After authorization and the profile preflight, first require the
16³ parity checks. Compare also with reuse off, the existing rank-changing
restart controls and the independent field, gauge, divergence and energy
diagnostics. Retain every failed run. Test overlap only on evidence from
the slowest rank. Compare split against overlap, then any proposed change
against the original control with profiling disabled in both builds.
Use independent paired comparisons for the owner handoff and integration.

Per additional two-build comparison, the #553 planning caps are 8 core
hours for builds, 3 for the three 16³ pairs, 384 for the two 64³ layouts,
and 3,072 for the two 128³ layouts. These are estimates, excluding restart,
no-reuse and extra diagnostics. No cluster allocation, MPI progress result,
eight-step speedup or physical qualification follows from the unit tests.

## Reading the projection trace

Run `python3 -B benchmarks/m2/shared-solve/projection/iterations.py parity ROOT PROFILE_SHA`
on a complete #553 parity capture. Replace `parity` with `campaign` for the
registered timing campaign. This runs the #553 verifier first. For each
profiled launch, retain the rank with the longest entire MACRO interval
even if another rank spends longer in projection. The report divides
exclusive seconds, calls and directed logical bytes by the matching
iteration count for that rank's macro and for each accepted step.
Warm-ups are marked separately. Keep the original raw logs and reduction
for totals, maxima, memory, checksums and paired noise estimates.
Only the registered A/B instrumentation captures use this verifier.
Uninstrumented candidate comparisons require separate timing records.
Do not classify an unprofiled binary as the #553 profile.

The #555 profile separates the following work on top of #553.

| Trace | Interpretation |
| --- | --- |
| `projection_setup`, `projection_interior`, `projection_boundary` | Subscription and operator construction, peak row counts for the two passes |
| `halo`, `light_halo` | Input halo in double and packed single precision |
| `partial_columns`, `light_partial_columns` | Return of block partial sums, distinct from input values |
| `sums`, `projection_check` | Ordered scalar reductions and solver consistency checks |
| `vector_gather`, `correction_gather` | Complete factor input and final correction distribution |
| `true_residual` | Recomputed residual calls and exclusive work outside nested products and reductions |
| `fourier`, `transpose` | Lattice preconditioner and its distributed transposes |

For split input exchanges `mpi_post` ends before the MPI thread signals
the driver. `mpi_callback` covers the callback on nonempty exchanges, empty for split and the
interior pass for overlap. `mpi_empty_callback` tracks batches with no payload. `mpi_wait` then measures the driver's exposed
completion tail including reply handoff. `mpi_reply_ready` counts nonempty replies
already queued at the first check. Compare nonempty batches with the
synchronous split control. An early reply can include time before the
callback began. It is not a measurement of network latency. Do not add
server wait-all to callback time or treat an empty exchange as proof of
progress. For unsplit input and for partial sums the ordinary #553 wait
still covers wait-all on the MPI thread.
