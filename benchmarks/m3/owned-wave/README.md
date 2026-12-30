# Owner state on a sampled moving wave (#557)

[Acceptance plan](PLAN.md) frozen at `350b17831` against `a0bf96698`.
This experimental path covers a single synchronized prescribed macro
interval. It changes no benchmark threshold, default solver, physical
source, historical qualification or failure. In particular retain the
[launcher and AVX2 failures](../../m2/shared-solve/README.md), the gauge,
nonlinear-wave and collapse limits and the M3 replicated-state limit.

## Entry and ownership

With the MPI example `moving-wave-mpi`, set `OPENMHD_OWNED_WAVE=1` on
every rank. For the registered first interval use
`standing 16 jitter sampled reuse 128 3 1 2 state.bin`. Replace `reuse`
by `lattice` for the cold-start control. The original CLI identity and
native writer apply, including a native parent for the next single macro.
Only the prescribed jittered standing wave with compact cell averages,
periodic compact metric curl, linear upwind transport and lattice residual
projection is selected. Other profiles, multiple macros, serial CLI,
direct Fourier candidates and gauge traces print the reference fallback on
stderr. The supported branch prints its choice there. A disagreement, bad
packet, unavailable stencil or rejected solve is fatal. No silent retry
through the reference. The legacy paths for rigid or fixed meshes, certified
events, flow, dual energy, individual clocks and galaxy physics are unchanged.

Use periodic unit-box code units, f64, the C02 ideal gas and mean field,
the registered projected initial data, jitter and cyclic shear. Gas entries
are volume integrals. Potential, scalar cleaning field and magnetic field
use the original centroid and cell conventions. Origin and winding, bulk
velocity, mean field, gauge offset, budgets, time, trial and generation are
common scalars or triples. Only the small auxiliary grid (up to 64 corners)
is shared. Its deposits and the volume and gas totals carry running sums in
increasing ID order. Divergence diagnostics remain the independent cell
least-squares trace, arithmetic-face sum and limited-face sum. None is
assumed to vanish identically.

For side n, rank r of p owns the half-open ordinal interval from
floor(r n/p) n² to floor((r+1) n/p) n². Ordinals are positions in sorted
CellId order, never conversions of an ID to a float. This differs from a
balanced cell cut on three ranks. The #554 sparse fixture numbers z planes
first in the cut. The C02 input cuts x planes. The same mapping supplies
#555 with compact defect and history rows. A field packet carries both
ID words, source, destination, round, stage, step, trial and generation.
A face packet also carries the lifted image and both endpoint IDs.
Consumers determine their expected keys before reading the sealed messages.
Each batch requests only missing field samples. A wide halo is split at
the owner count, allowing a single wider row and rejecting any distributed
batch that would require all cells. Each empty rank participates in all
rounds, ordered sums, validation votes and projections.

## Buffer audit

N denotes the complete cell count, F the complete face count, O the
local cell count and I the incident faces or their two-epoch union.
Rows below refer to [moving3](../../../crates/mhd-vector-pot/src/moving3.rs)
and its modules. Sizes are logical f64 payloads, excluding allocator,
index and map overhead. They are separate lifetimes, not additive peaks.

| Stage and reference allocation | Writer and consumers | Owned branch |
|---|---|---|
| `PeriodicMhd3`, native initialization or parent, rebuilt `FrozenEventBranch3` trial and rollback, N state rows (72 B each), closure B (24), primitives (64), accepted rates | Initialization and accepted corrector supply both Heun stages, physical budgets, diagnostics and the next step | Start slices once and the driver drops the full input. Keep the accepted O rows immutable until every rank accepts. No replicated rollback clone. |
| Prescribed generator path, keyed velocities, sampled sites, old and new `Epoch`, support, motion rates and polygons, cell measures and incidences, metric, linear and face-average fits, covariances, curl rows and transpose | Geometry and magnetic stages supply reconstruction, moving curl, CFL, screen and sweeps | Still N sites, velocities, cell metadata and some N-sized fit and matrix indices. Near polygons when cuts agree, complete support with explicit motion targets on uneven cuts. The #554 face certificate alone does not close the wider fits. |
| `magnetic.rs` static curl jets, A, scalar, raw curl, derivative, gradients, limited donor slopes, imported fits | Each endpoint evaluates the static quadratic curl and the checked motion row of the correct departure side. Limiter reads adjacent slopes. | O derivatives, gradient and limiter rows. Read-only imports for required jets, coefficients' samples and one-ring slopes. Retain the separate past and future tangents. Cubic and synchronized local-clock derivatives remain separate. |
| `stage.rs` full packed primitives q, N conservative and B averages, pressure ratios, linear fallback slopes, compact polynomial traces | Each cell owner reconstructs high and low traces using average and linear stencils. Left owner consumes the right trace. | O q and averages plus the required halos. One trace per incidence with the pressure ratio. No foreign primitive reconstruction at the producer. |
| Near stages solve a cut face twice. Divided stages gather solved rows before ordered scatter. Both use face samples, indexed and keyed rates, N induction accumulators and cell limits. | Lower-ID owner solves once and sends the area-weighted eight rates, EMF, B, speed and fallback flag to the other owner. Consumers scatter in FaceKey3 order. | I samples and keyed rates, O induction targets, raw A rate, cleaning rate, defect and averages. Reduce the CFL minimum and counts. Keep self-image cancellation. |
| Auxiliary samples and weights, N mean, gas and field inputs, old-field transport to endpoint | Cell owners close gas with B and compute bulk, mean, minima and deposits for the origin, gauge and rate evaluations. | O samples and weights plus ordered scalar and grid sums, O transported B. |
| `projection.rs` defect, two increments per solve, sum, residuals, previous solutions (up to 4 × 48 B/cell), basis and products | Predictor uses the accepted history. Corrector uses the temporary predictor history at the endpoint. | O input, returned parts and sums. Copy Arc handles on trial. Discard new parts on any rejection. Disabled history is distinct from enabled empty history. Solver-internal workspace belongs to #555. |
| `trial_stage`, Euler and Heun sweeps, old and predicted averages, integrated flux, zero-flux GCL replay, exchanges and cell increments | The shared sweep supplies volumes. Only the left owner integrates the physical rate and applies the same fused correction to it and to zero. Each endpoint adds signed rows in key order with compensation. | I keys and exchanges, right averages only on demand, O sums. Absent endpoint rates are zero. The #556 graph and sweep implementation is independent. |
| Trial N cells, raw A, raw B, target B, magnetic energy transfers, predictor snapshot, corrected state and closure, old/predicted/staged rates, `ledger.rs` keyed endpoint samples and sweep union | Predictor and corrected trial read the same accepted state. Ledger and acceptance callback consume both reports before publication. | O vectors, I records. Publish by replacement. Preserve gas, auxiliary origin, gauge and histories on failure, consume the attempt number and rebuild imports on retry. |
| Diagnostics, exact field, gradients, divergence vectors, checkpoint records, parent image and nested reuse image | Cell owners can evaluate all three divergences directly. Native diagnostics and writer need a full witness. | Synchronized migration routes one sealed row at a time by ID with history. The explicit output bridge gathers N rows per rank and independently checks the rebuilt field and rates. Native output is charged separately. Portable partitioned files remain #558. |

## Validation and compute still required

The Rust controls in [owned/tests.rs](../../../crates/mhd-vector-pot/src/moving3/owned/tests.rs)
exercise sparse IDs, stale stamps, missing, duplicate and wrong-owner
rows, failed acceptance, consumed trials, both reuse modes, restart on
different whole planes and byte comparison of the native output.
These are in-process peer controls. They cannot establish MPI scaling,
maximum resident memory or the registered moving-wave comparison.

Follow the [#553 protocol](../../m2/shared-solve/profile/PLAN.md) for
placement, timing, science and checkpoint comparisons. Use an unmodified
reference and a separate owned run. Preserve rank stderr and reject any
fallback. Keep a profiled pair separate from uninstrumented timing pairs.
For each launch retain by-rank capacities, high-water RSS, mean and maximum
RSS, worst sum of rank peaks on one host, the actual slowest rank and the
launcher wall including output. Include separate rejection and migration
records. A lower logical payload alone establishes no saving.

No allocation requested. At ten minutes per launch and three physical
cores per rank, one reference/owner pair at each of one, two and three
ranks costs up to six core-hours per reuse mode at 16³. Budget restart
and instrumented repetitions separately. Require all small gates before
any larger comparison. The archived 64³ and 128³ four- and eight-node
layouts imply about 130 and 1160 core-hours respectively for eight launches
per layout before startup and output. Those are historical planning inputs,
not measurements of this branch. No performance or full-period claim.

### Read a future owner memory capture

Use the #553 Linux rank wrapper (`capture.py rank`) in a fresh directory
with the reviewed MPI binary, `wave-profile` feature, the registered reuse
arguments and both `OPENMHD_WAVE_PROFILE=1` and `OPENMHD_OWNED_WAVE=1`.
Record the command, both switches, input hash, binary and source fingerprints
and stderr beside the capture. Leave the owned switch unset for the control.
The original #553 timing reducer deliberately checks the replicated
baseline. For one owner directory run
`python3 -B benchmarks/m3/owned-wave/inventory.py DIRECTORY 16 3`
from the repository root, substituting the recorded side and rank count.
It checks rank seals, affinity, owner counts, projection history, endpoint
producer totals, storage bounds and full output. It does not award timing
or science acceptance.

The `owned.*`, `trial.*` and `tmp.*` values are per-array capacity maxima
in bytes per window. Keys ending in `_payload` count map entries times
key/value width without nodes. `field_ghosts` is the maximum imported field
row count in one batch. `endpoint_producers` counts corrected-stage Riemann
calls on this rank. Other face counts can peak at different stages.
The initial owner conversion is window 2, the eight steps are 3 through
10, the macro remainder is 11, the full witness and diagnostics are 12
and the native image is 13. RSS includes initialization and full output.
The archive replay with `python3 -B reduce.py archive` in the #553
directory reproduced 129.64 and 1160.31 core-hours of historical MACRO
time under that plan. No owner memory capture is available yet.

### Geometry handoff

For each distributed opening, endpoint and synchronized restart, build
`OwnedGeometry3` from the current local generators and a fresh generation.
Check the rank counts, owned IDs, ghost owners, winding, measures and
ordered incident keys against the wider operator epoch before importing
any fields. Prefix the filtered owned rows by the smaller ranks' counts,
then enumerate in persistent order. The patch slot can have a nonzero ghost
offset. It is only a local lookup. Bind the projection and stage cut to
the resulting range and the checked patch generation. Release the patch
after verification. This extra certificate has a cost and the current
metric curl and sweep still require the epoch adapter.

The sparse two-rank fixture also runs across a seam with changed neighbors,
on uneven three-rank cuts and with an empty middle rank. Require a nonzero
slot offset, a collective stale-generation rejection, bitwise field
delivery and unique producer coverage before and after the crossing.
The MHD parity control uses the same IDs with a displacement below 1/80
cell width so that the regular Fourier shortcut does not mask the metric
projection. Nine peers on eight planes exercise the idle projection path.

### Projection handoff

The predictor and corrector call #555's `ScreenedCurl::owned_parts`
collectively with the checked ordinal range, generation, step, trial,
stage and compact earlier vectors. The predictor uses the accepted mesh
generation and the trial tag. The corrector uses the endpoint generation.
Commit both parts of each solve with the corrected state. The original
reference schedule remains selected for the reference run. No overlap
schedule or #556 sweep mode is selected here. The owner correction
avoids a full correction gather, while the epoch still supplies global
operator metadata and the solver has its own setup and workspace costs.
