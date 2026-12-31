# Synchronized owner sweeps (#556)

The [frozen protocol and baseline inventory](PLAN.md) precede the
implementation. The two entry points use the same local graph. Neither
changes the default algorithm. This is a geometric closure experiment
for #552. It does not qualify the moving wave or remove the M3 limit.

## Two entry points

* `moving_mesh::three_d::sweeps::OwnedSweeps3::{euler,heun}` take
  [owned patches](../owned-geometry/README.md), the local velocities
  supplied to `drift`, the interval and the peer team. Both endpoints
  need the same increasing ID cut, including any empty ranks. The
  endpoint certificates, step and quadrature must agree across ranks,
  and local drift must reproduce each generator and winding. Drop an
  abandoned ledger and retry with a fresh endpoint generation. No graph,
  route or potential cache is reused. A changed cut needs redistribution
  before the step. The API does no implicit migration.
* Set `OPENMHD_OWNED_SWEEPS=1` **at build time** to opt into this matrix in
  the wave's `SharedSweeps3::for_step` **when at least one endpoint has
  near faces**. Use one binary on all ranks, with the default projection
  schedule for the isolated comparison. Both
  endpoints may still carry global cell metrics. The legacy output
  holds global IDs and incidence offsets, and its state exchange still
  gathers increments. These are separate from the owner graph. A full
  endpoint pair stays global, including the one-rank control. Use the
  owned API for an end-to-end local *geometry and sweep* comparison.

For the [#557 state adapter](../owned-wave/README.md), build with the
same sweep flag and set `OPENMHD_OWNED_WAVE=1` at launch. Both predictor
and corrector call `SharedSweeps3::for_step`. The state ledger reads the
canonical correction on the lower-ID producer, multiplies it by the
stage average and routes the signed result. No second volume solve is
needed. At 16³ the two-rank whole-plane and cell cuts coincide. The
three-rank cuts differ, so #557 requests complete geometry and the
sweep records `sweep.fallback.full_geometry`. Keep that layout as a
parity control only. Leave the state switch unset for isolated #556
timings. Integrated state, energy and checkpoint parity remain unmeasured.

On a fixed periodic domain in f64 code units, the high-ID rank sends
the negative incidence's lifted displacement and its own velocity. The
low-ID rank uses the same face-rate kernel as prescribed motion and
returns one volume flux. Euler uses the old sample. Heun gives each
endpoint half weight. The union retains absent endpoints with zero
sample, including Euler births with zero graph weight. The weight is
the similarly averaged area divided by the square of the longest box
side. Self-images have no net transfer. A positive sweep enlarges the
lower-ID cell.

Each process shares only count and ID extrema for routing. Cut owners
first exchange lengths and compare the incident list in canonical order
including both 64-bit ID words, the relative trajectory image, raw sweep
and weight. A mismatch fails collectively before fixed-count products.
Each product sends one value per distinct subscribed cell per peer.
Reachability from the smallest ID is checked before solving. Reject
disconnected graphs, a halo that would complete a global vector,
incompatible volumes, malformed steps and unsuccessful solves. The
strict API has no global recovery mode.

Rows sum in key order. The compatibility sum and all dot products use
the mixed-clock solver's exact integer reductions of rounded binary64
terms. The rounded mean is removed before grounding the smallest ID.
The existing sparse Jacobi-preconditioned CG iteration recomputes its
true residual. A lower-ID producer alone evaluates and accumulates
`weight * (potential_lo - potential_hi)`, then sends the correction
to the other owner. Each owner sums its own signed incidences with
compensation. Refine the remainder at most twice. Only publish after
the global maximum relative defect passes 1e-12. As for the legacy
step path, the unrequested condition witness is NaN.

## Read the evidence

Enable the [#553 profile](../../m2/shared-solve/profile/README.md)
separately. In the rank traces, reject **any** `sweep.global.*` or
`sweep.fallback.*` peak for a claim of distributed closure. Require
`sweep.path.owned` in every measured step on each rank. Missing records
are inconclusive. Tags accumulate within a window, so a later successful
solve cannot erase a global path.

| Peak suffix | Meaning |
| --- | --- |
| global.full_geometry, fallback.full_geometry | Both endpoints complete, respectively without and with the opt-in request |
| fallback.single_rank | Near faces requested with no remote peer |
| global.near_reference, global.condition_reference | Legacy near path selected by default or by the reference API |
| global.shared_rows | Finished rows shared, Fourier solve repeated |
| fallback.no_lattice, fallback.no_average | Unsupported cell count or unusable averaged Fourier operator |
| fallback.disconnected, fallback.lattice_solve, fallback.refinement | Disconnected rows, failed Fourier iteration or failed repeated solve |
| global.edge_gather | All edges gathered after a failed near shortcut |
| global.lattice, global.sparse, global.dense | Full component solve with Fourier, diagonal or small dense factors |

`SweepStats3` is per call. The profile reports maxima per rank and
window. Read `sweep_rows`, `sweep_entries`, `sweep_ghosts`,
`sweep_produced`, `sweep_iterations` (sum over refinements),
`sweep_refinements`, `sweep_worst_ns` (maximum rank from directory
setup through closure, excluding endpoint construction and final time
reduction) and `sweep_residual_bits` (largest accepted true infinity
residual in volume units, decoded by `f64::from_bits` on 64-bit hosts).
The `sweep_owned` stage records local time. Count its nested MPI calls
under the same caller with the existing exclusive-time rules.

* `tmp.local.sweep_graph` counts allocated CSR, diagonal, endpoint slots
  and route capacities. `tmp.local.sweep_vectors` budgets five owned
  scalar arrays and an owned-plus-ghost product input at full iteration.
  `tmp.local.sweep_messages` is the maximum sum of outbound and inbound
  payload for one data exchange. These are separate storage indicators.
  They exclude transport copies, the comparison copy of cut keys,
  assembly maps and sets, the ledger, allocator and thread scratch.
  Report process high-water marks separately.
* `sweep_sent_bytes` and `sweep_received_bytes` describe directed
  application data including cut checks, reachability, halos and
  corrections. The owned patch API also includes the rate exchange.
  Directory summaries, length handshakes and reductions are separate.
  Use #553 peer records for total MPI payload, including collectives.
  The per-window maxima of individual calls are not traffic totals.

## Outstanding runs

After authorization, use the locked compiler and release settings of
[#553](../../m2/shared-solve/profile/PLAN.md). After the build run the
following independent controls, one workflow each, one thread per
nested math library, four cores and 8 GiB for up to ten minutes each
(2 core-hours total planning allowance).

```sh
cargo test --locked --release -p moving-mesh --lib three_d::sweeps::owned
cargo test --locked --release -p moving-mesh --lib peers_with_near_faces
cargo test --locked --release -p moving-mesh --test owned_sweeps -- --nocapture
```

The two-rank fixture has 256 rows each and, before deformation, 128
remote columns each by plane counting. The independent scatter uses
constant density 1, velocity (1,2,−1), pressure 1, gamma 5/3, B=(0,0,1)
and permeability 1. This checks volume transport only. Full energy and
magnetic diagnostics require the integrated wave.

After these controls, compare A at a0bf96698 and the isolated change
with the opt-in build variable above. Record that variable in the build manifest.
Follow the #553 16³ matrix and compare the sealed checkpoint bytes,
STATE including all three divergence estimators, MEAN, BUDGET, iteration
counts and restart. Budget 6 core-hours for three paired launches
(1, 2 and 3 ranks, 3 cores/rank, 10 minutes per launch). Stop on failure.
A single rank using the full reference cannot demonstrate distribution.
The [archive](../../m2/shared-solve/README.md) records 185 diagonal
iterations against 15 Fourier iterations at 32³ and changed checkpoint
bits on a previous solver switch. The new path may cost more or fail
byte parity. Do not waive that gate. Only after parity, the shared
64³ and 128³ timing plan costs about 1,290 core-hours at archived
durations before overhead. The old AVX2 whole-file and launcher
failures remain on record. No new wave, memory or timing result is
claimed here.
