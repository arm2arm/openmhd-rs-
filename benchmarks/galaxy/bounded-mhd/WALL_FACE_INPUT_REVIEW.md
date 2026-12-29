# Independent review of the prescribed Xm contact packet

27 December 2026 UTC · Codex worker · source and literal review of
`79d63c45ab6a748deff4914f9e9eb7c4fc71fe6e` on
`42e600bc414f87fada14ba65dda84660c6ff6cba`. I inspected Git blobs,
checksums, interfaces and the algebra by hand. I ran no project code,
geometry build, numerical test or job.

**Allow implementation of the 17 prescribed one-face tests.** I found
no blocking input error or necessary change to a literal or limit.
This follows the [wall results review](WALL_RESULTS_REVIEW.md) for a
serial fixed-geometry trial with a disposable budget. It authorizes
neither execution nor a physical update. The new field, area and
quadrature have their own analytic checks below.

| Frozen object | SHA-256 including final LF |
| --- | --- |
| [Instructions](wall-face/README.md) | `2bfc0ac0dc647d370c2c466f2a7fe5caee533141753c5d53e2c0dbf5e0c18b92` |
| [Cases](wall-face/cases.json) | `8939fb706e922b79a37d5620c3177b669cbadcc99c0991b4a2dd280b01bc9c8e` |
| [Input](wall-face/input.json) | `06af731b101c1f5f2b5ba3ff7694c49c4721e8cd992f7eb03d9e0d7865a2ad7c` |
| [Expectations](wall-face/oracle.json) | `1f0798334101a2ae5b8cc8f96c58b8535c899c547b3e05af33945704c8e04ac9` |
| [Geometry fixture file](../../../docs/galaxy/fixtures/geometry3_analytic_v1.json) | `69fd92fc2009df207d076441527161825eb50ae911a2ec2a8e398d687306f288` |

## Live geometry and incident identity

The [analytic test](../../../crates/moving-mesh/tests/geometry3_analytic.rs)
uses namespace 6, counter 1 and generator (1/4,−1,0) in the stated
2 × 3 × 4 box. Volume is 24, centroid (0,−1/2,−1) and central moment
diag(8,18,32). Each of the six patches has one left incidence. For
patch 0 the normal is −eₓ, area 12 and plane distance 5/4. The oriented
offset (−5/4,1/2,−1) is relative to the generator. Adding it gives
the lab point (−1,−1/2,−1) at t = 0. Keep the fixture checks on all
six faces and the exact selected-face checks. Use measured values.

I checked `three_d/{types,oriented,oracle}.rs` and `oracle/assembly.rs`
in moving-mesh. The two builds return distinct process-local epochs.
Use current checked lookups, including `face(old_handle)` for the
negative case. An equal key and local index cannot renew a handle.
Check bounded variants, positive incidence sign, left index, absent
right and neighbour, zero image and translation before using the
orientation. `three_d::operator_mesh` re-exports the typed `CellId`.
Pack its namespace high and counter low. The counter comes first in
the little-endian u128 byte sequence.

The specified incident preimage is **555 bytes** without padding.
The prefix including NUL and raw input digest takes 45 bytes, domain
through cell centroid offset 168, key through measured area 81, incident
through weighted duration 217, and fractions through limits 44. The
input digest also binds the profiles and opening history. Check the
actual initialized balance, journals, totals and applied IDs against
that history. Treat the prefix entry as synthetic opening data and
retain its input provenance. Do not replay it as a new exchange.

Seal the trusted view before edits. Preserve all binary64 bits including
signed zeros, both area occurrences, both handles, independent owner
epochs, dt, weight, their product, slot and limits. Retain the actual
request and returned incident preimages on success. A changed field sign
can preserve pressure, and a changed dt/weight pair can preserve duration.
A carried digest alone proves neither input. Reject duplicate or unknown
keys and any missing, extra or altered row. Keep case names, expectations
and counters out of the provider's decision.

## Independent contact and exchange

[W1](../../../docs/galaxy/WALL_RIEMANN_SPEC.md) gives v − W = (0,1/4,1/2),
a = Bn = 0, unchanged star density and pressure 1, |Bt|² = 5/16,
Π = 37/32 and cf² = 5/3 + 5/16 = 95/48. Keep γ bits
`3ffaaaaaaaaaaaab` at the API and exact 5/3 in the reference. Require
contact, no probe, point 1, bracket [1,1], zero iterations and residual,
and two numerical zero waves. The [contact policy](wall/POLICY.md)
requires the least binary64 upper bound on cf even with both waves zero.

For finite 1 < c < 2 the significand M = c 2⁵² and its predecessor
M−1 have the same unit. The condition 48(M−1)² < 95·2¹⁰⁴ ≤ 48M²
excludes both underestimation and padding. It agrees with the sign test
in `mhd-core/src/wall/predicates.rs` without using that test as an oracle.
For ordered pressure endpoints enclosing Π in [1,2), the width is the
bit gap D times 2⁻⁵². Thus 32·10¹² D ≤ 37·2⁵² is exact. Check range,
order and containment before unsigned arithmetic. Both comparisons fit
u128 when widened before multiplication.

For [B11–B12](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#6-wall-riemann-states-ale-fluxes-and-ledgers),
W·n = −2. The outward momentum flux is (−37/32,0,0) and energy flux
changes from zero in the wall frame to −37/16 in the lab. Mass, both
tracers and induction have zero flux. The relative cross product is
(−3/16,0,0), so projection on −eₓ gives **+3/16** for the normal A
source. Adding W × Bt = (−1/2,−1/2,1) gives lab EMF (−11/16,−1/2,1).

Subtract the returned lab flux once with area times duration 3/8.
The gas receives I = (111/256,0,0), face torque (0,−111/256,111/512)
and work 111/128. Support receives their negatives. The measured
centroid representation torque is separate and analytically zero
because the arm is parallel to I. The generator is off that line.
Energy density is 3/2 + 89/32 + 5/32 = 71/16. The five opening
integrals and both frozen tracer masses agree. After one application
the x momentum and energy are 48.43359375 and 107.3671875. Combining
the two journal entries gives cumulative gas x impulse
143/256, torque (0,−143/256,143/512) and work 143/128. Xm and global
totals agree, the other patches stay zero and each journal and the
applied set have two entries.

## Expected routes and evidence

Counts are calls to solve, successful stages and publications. I checked
the five owner errors against `Incident::validate` in
[mhd-core](../../../crates/mhd-core/src/wall.rs) and the remaining
routes against the declared transaction order.

| Case | Expected outcome | Counts | Final budget |
| --- | --- | --- | --- |
| `contact_xm` | `accepted` | 1/1/1 | after_one |
| `old_handle` | `GeometryError3::EpochMismatch` | 0/0/0 | opening |
| `key_cell`, `key_patch` | `trial.key` | 0/0/0 | opening |
| `owner_cell`, `owner_patch` | `CellMismatch`, `PatchMismatch` respectively | 1/0/0 | opening |
| `old_geometry`, `old_state`, `old_time` | `GeometryEpochMismatch`, `StateEpochMismatch`, `TimeEpochMismatch` respectively | 1/0/0 | opening |
| `offset_as_point` | `trial.geometry` | 0/0/0 | opening |
| `stale_field`, `stale_tracer` | `trial.incident` | 0/0/0 | opening |
| `same_product` | `trial.quadrature` | 0/0/0 | opening |
| `bad_digest` | `trial.digest` | 0/0/0 | opening |
| `duplicate_staged` | `trial.duplicate` | 1/1/0 | opening |
| `duplicate_published` | `trial.duplicate` | 1/1/1 | after_one |
| `late_work` | `trial.support_work` | 1/1/0 | opening |

Check uniqueness against both sets using the live key, epochs and slot.
The seed [G,7,12] differs from [G,8,13]. Check the carried digest before
solve but defer full recomputation until success so the five owner faults
reach the actual typed wall errors. Recheck the staged support work
against negative gas work before aggregate checks. Retain both scratch
images around that mutation and compare complete committed bytes at
each boundary, including the first publication on duplicate retry.
Numerical zero equality never permits changing a committed zero sign.

Keep exact dyadic exchange and balance checks, the 10⁻¹⁰ state gate
and 10⁻¹² root, ALE and budget gates. Scale representation torque by
(3/8) Π times unit length. Require implementation review and matching
immutable preflight before the separate REANA cases. Preserve all
failed evidence. The one cell touches opposing walls
and the prescribed field applies only to Xm. This cannot qualify a
reconstructed wall trace, global field, moving stage, restart or galaxy.
