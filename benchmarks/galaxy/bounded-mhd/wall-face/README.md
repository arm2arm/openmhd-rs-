# One prescribed contact on a real bounded face

27 December 2026 UTC. **Prospective, awaiting independent input review.**
Base `42e600bc414f87fada14ba65dda84660c6ff6cba`. This is the serial,
fixed-geometry trial proposed in the [wall results review](../WALL_RESULTS_REVIEW.md).
One face contributes to a disposable budget. No physical cell advances.
The prescribed B belongs only to that incident. Extending it uniformly to
the other five walls would violate the conducting box. This one-cell mesh
also touches opposite planes and cannot qualify a physical B-FIT stencil.

Use [input.json](input.json) for the immutable source and opening budget,
[oracle.json](oracle.json) for independent literal expectations and
[cases.json](cases.json) for the 17 ordered action lists. Its SHA-256 is
`8939fb706e922b79a37d5620c3177b669cbadcc99c0991b4a2dd280b01bc9c8e`.
It pins both other files, including final LF. Reject duplicate keys,
unknown fields, names or actions, and missing records. The numerical
inputs are exact dyadics in code units. Decode `gamma_bits` as binary64,
with mathematical γ = 5/3 and μ₀ = 1. Keep expectations, verdicts and
case names outside the provider. No new numerical limits are selected.

## Live geometry and incident

1. Follow [bounded_one_cell_2x3x4](../../../../crates/moving-mesh/tests/geometry3_analytic.rs)
   and its [analytic cuboid](../../../../docs/galaxy/fixtures/geometry3_analytic_v1.json).
   Build twice, old then current, with `moving_mesh::three_d::HalfSpaceOracle3::build`,
   `Domain3`, `Boundary3::Bounded`, one `Generator3` and `Image3::ZERO`.
   Keep both geometries. Resolve `G` and `previous_G` from their distinct
   `epoch().value()` results. Never forge or assume an epoch number.
2. Use `operator_mesh::CellId` with `CellId::new` and the parsed 32-hex
   EntityId, namespace 6 and counter 1. Look up `cell_by_id`, checked
   `cell` and `oriented_faces`. Require six one-sided keys, patches 0–5
   once each. Select exactly `FaceKey3::Boundary { cell, patch: BoundaryPatch3(0) }`.
   Resolve its `FaceRef3` with the current geometry's `face`. Verify handle
   epochs, index agreement with the incidence, left ownership, no right
   owner or neighbour, zero image and translation, and sign +1.
   `previous_xm` is the same key's handle from the earlier build.
3. Use the actual `OrientedFace3::outward_normal()`, shared area and
   generator position plus `centroid_offset()` in the owner's chart.
   The offset (−5/4, 1/2, −1) gives x_f = (−1, −1/2, −1).
   The plane is x = −1, area 3 × 4 = 12 and outward n = (−1, 0, 0).
   Match `Patch::Xm.outward()`. Preserve the analytic fixture's geometry
   checks. Require the exact dyadic face data here and never substitute
   the oracle for a measured quantity.
4. Assemble the trusted `mhd_core::wall::Owner` independently from the
   live key and clocks. Pack `cell.entity()` as namespace in the high 64
   bits and counter in the low 64. Use epochs [G, state 8, time 13].
   Form a separate request with checked cell and face references, full
   key, `wall::Incident`, frozen fractions, raw dt, weight, slot and
   `wall::Limits`. Supply `mhd_core::Primitive` in lab coordinates.
   At t = 0 the entire box translates at W = (2, −1, 1/2).
   The gas has that boost plus tangential slip.
   The reference point is the lab origin at that instant. The face
   normal speed is W·n. Retain dt and weight separately and supply
   `Incident.dt_weight` = 1/32. The limits are 128 and 256.

### Incident binding

Seal the trusted view **before** making any case edits. Carry that
`incident_sha256` with the request and successful record. For a success
hash the actual request, then the same fields with the incident taken
from `Exchange.incident`. Both must match the trusted digest. Retain
the preimages and digests. The process-local epoch makes
this a runtime digest, separate from the static input pin.

Hash the following sequence without padding. Begin with ASCII
`wall-face-v1` and one NUL, then the 32 raw input digest bytes. Use
little-endian integers and binary64 bits, xyz order, including zero signs.
Use u128 IDs, u64 epochs and slot, u32 indices, u16 limits, i64 winding
and u8 patches in Xm, Xp, Ym, Yp, Zm, Zp order starting at zero.

* Domain anchor and widths, generator ID, position, winding, then
  cell and face handles (epoch, index each), cell volume and centroid
  offset. Require bounded domain and boundary variant before encoding.
* Key cell and patch, outward normal, oriented face offset, plane
  distance and area. Require the incidence invariants above.
* Incident owner ID, three epochs, patch, density, pressure, velocity,
  magnetic field, γ, μ₀, wall, face, origin, area, time, weighted duration.
* Cold and metal fractions, dt, weight, slot, expansions and bisections.

## Independent contact and budgets

This is a new dyadic incident. Its reference follows analytically from
[W1–W5](../../../../docs/galaxy/WALL_RIEMANN_SPEC.md) and the
[frozen contact rules](../wall/POLICY.md). Direct subtraction gives
v − W = (0, 1/4, 1/2), a = Bn = 0. Thus r = 1, |Bt|² = 5/16,
Π = 37/32 and cf² = 95/48. Contact has no probe or shock iteration.
Require both zero waves, the fixed root, zero residual and an outward
positive pressure interval containing Π with width ≤ 10⁻¹² Π. For
endpoints in [1, 2), their binary64 bit difference D must satisfy
`32 × 10¹² × D ≤ 37 × 2⁵²` in u128. Endpoints outside this binade
cannot meet both containment and width. Check
the unique upward binary64 speed independently. For 1 < c < 2 set
M = c × 2⁵² as an integer. In u128 require
`48 (M−1)² < 95 × 2¹⁰⁴ ≤ 48 M²`. A padded speed fails too.

[B11–B12](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#6-wall-riemann-states-ale-fluxes-and-ledgers)
give outward momentum flux (−37/32, 0, 0), wall energy flux zero
and lab energy flux −37/16. Use the returned lab ALE flux once.
Mass, cold, metal and induction fluxes vanish exactly. The relative
cross product is (−3/16, 0, 0), so the signed normal A source is +3/16.
Adding W × Bt gives lab EMF (−11/16, −1/2, 1).

* Subtract the outward flux times 12/32 from the real owner's trial
  integrals. Independently compare the gas ledger with I = (111/256, 0, 0),
  x_f × I = (0, −111/256, 111/512) and W·I = 111/128. Support takes
  their negatives. Record (cell centroid − x_f) × I separately. It
  vanishes analytically. Using the generator would give a false torque.
* `mhd_core::Conservative` orders densities as ρ, three momenta and
  total energy. The independent energy density is 3/2 + 89/32 + 5/32
  = 71/16. The five budget words are **integrals**, using volume 24.
  Add only the current delta. Cold and metal masses stay 6 and 3/8.
* The earlier ID [G, 7, 12] with the same key and slot seeds both
  nonempty journals and the applied set. This synthetic opening balance
  is already accounted for. The xmin and all-patch totals initially equal
  the seed. After one addition the gas impulse is (143/256, 0, 0).
  Check all seven words on each side against `after_one` for both totals,
  the unchanged prefix and zero other patches. Require equality to the
  dyadic exchange and budget literals, allowing either sign for a result
  zero. Check the centroid representation term using the measured cell
  centroid and the 10⁻¹² algebra gate with scale (12/32) Π × unit length.
  Keep the existing 10⁻¹⁰ state and 10⁻¹² root, ALE and budget gates.

## Transaction and evidence

Each row starts fresh at `opening` with a private trial. A `set` replaces
one named request field, with zero-based vector indices. Only
`scratch.support.last.work` addresses the staged support journal.
`xor_byte` flips the specified mask at the zero-based digest byte.
All untouched data and the trusted view remain fixed.

* `stage` checks live handles, full key, then uniqueness of (key, three
  live epochs, slot) against staged and published IDs. Check face data,
  primitive, EOS, units, tracers, wall and reference point, quadrature,
  limits and the supplied digest against the trusted view. Compare the
  carried digest here, leaving recomputation until solve succeeds. Delegate
  incident owner identity to `wall::solve(incident, expected, limits)`.
  Preserve its actual typed errors. Before staging a successful result,
  require the full recomputed bindings above. Stage the outward integral,
  trial balance, both `wall::Ledger` entries, patch and global sums, ID
  and complete exchange with its provenance. Retain the actual stage image.
* `publish` independently rechecks staged records against the bound
  exchange and budgets before an atomic replacement of the disposable
  balance. In `late_work` the real staged support work is flipped after
  all additions. Detect it against the negative of gas work before checking
  aggregate sums. Save both staged images. `begin` opens a new trial
  against the last publication. Duplicate checks precede another solve.
* `trial.*` strings are required harness diagnoses, separate from existing
  Rust errors. Stop on the first failure and discard all unpublished data.
  Match the exact diagnosis, solve calls, successful stages, publications
  and final budget in each row. A panic or missing observation fails.
  For `duplicate_published` preserve the first publication byte for byte.
  Every other rejection preserves the opening bytes.

Capture actual before/after bytes and hashes at each transaction boundary.
Include live owner, incident, tracers and clocks, five integrals, both
tracer masses, all journal entries with identities and provenance,
per-patch and global totals, applied IDs and any other mutable counters
or caches. Use deterministic field order, explicit counts, sorted sets
and lossless bit encodings. Compare bytes directly, including zero signs.
Keep scratch evidence and observation counts outside the committed state.

After independent review and matching immutable build preflight, pin the
source, packet, case list, executable, scripts and image. Use one REANA
workflow per row, ready cases concurrent, one CPU, one native and Rayon
thread, 2 GiB and five minutes each. Retain all receipts, failures and raw
witnesses. This packet supplies no fit, moving-stage, restart or galaxy
qualification. No implementation or run is included.
