# Independent review of the B-WALL export

27 December 2026 UTC. Subject `cd6c23e3feea3e74e2a7bc520119e09f8c60064a`,
including kernel correction `99789b2cb364cea10391866a917c08a971b95376`
and receipt archive `0674e6c8af3d7cace045b75f996df5145dd1a441`.
I inspected committed source and receipts only. I ran no project code,
build, numerical case or workflow.

**Proceed to immutable preflight. After a successful matching preflight,
proceed with all 263 independent candidate workflows.** I found no
blocking defect or reason to skip a case. This decision covers one
prescribed Cartesian face, fixed geometry, frozen tracers and the two
proposal journals. It grants no numerical pass, mesh rollback guarantee
or permission for a galaxy run.

## Kernel corrections and receipts

Both findings in [the kernel review](WALL_KERNEL_REVIEW.md) are resolved
for this scope. In `crates/mhd-core/src/wall/pressure.rs:227–276`, W5
with h = 3x/(1+x) cancels x before division. The entering wave is
`−(1+x) √([5p+(6+h)m]/[3ρ(1+4x)])`. The outward interval uses the
entire x bracket, contains the reported magnitude and has width at most
10⁻¹² V. Its upper end supplies CFL. The independent pressure enclosure
still uses separate x endpoints, including for the strongest shocks.
The gas-only control follows from `3|s|² + 2a|s| − a² = 5` and checks
2⁻²², 2⁻⁴³ and 2⁻⁵⁰. The mixed contact now tests the ceiling and its
predecessor by exact integer squaring at denominator 2⁵⁵.

`src/wall.rs:233–258,285–290` keeps the supplied laboratory tangents
and replaces only the normal component with the wall velocity for the
lab EMF. The relative normal source still uses n·(vt×Bt★). TwoSum
checks the tangential subtraction tail against the incident speed
tolerance. The 2⁵⁵ example rejects as `RelativeVelocityUnresolved`.
The 2⁻⁴⁵ slip at wall speed 1024 survives in the lab EMF. The single
ALE energy transform and opposite impulse, torque and work are unchanged.

I matched all 19 archived script and output SHA-256 pairs to their
receipts in `wall/unit-corrected.json`. The listing precedes the 18
individual successes, covers the source tests and uses the same
`fda74db2…a1a1e` test executable throughout. The archive digest matches
`unit_report.py`. These records cover the corrected kernel. The later
export example, mirror and Python adapter need their own preflight.

## Mirror and wire audit

* `src/wall/diagnostics.rs:29–81` subtracts W once, reverses only the
  normal velocity and keeps the tangential field at Bn = 0. It uses
  the interior `face_signals`, `physical_flux` and unmodified `hlld`
  with θ = 1. The HLL flux, state and signal average match
  `src/lib.rs:648–673`. A missing HLLD result selects both HLL vectors
  and sets the fallback flag. Signed thermal pressure subtracts kinetic
  and magnetic energy. The three stored eight-component states are
  in the solver's local face basis. Traction is normal momentum flux.
  No comparator feeds the physical solve. For a negative-traction
  cross-check, `recede` gives P₀−cf₀ < 0 and signal pressure 4/3.
  The symmetric formula predicts fallback for `recede`, `gas`, both
  edge and gap families for gas and mixed fields, `minus` and `half`.
  That is 144 expected flags. Check each flag independently.
* `wall/observe.py:31–77` checks the canonical packet, externally supplied
  request hash and binary hash. Its 41 tokens match the Rust reader in
  `examples/wall-measure.rs:228–259`. Hex binary64 words preserve signed
  zero and MAX. Only the request crosses stdin. Expected epochs and
  patch precede the incident view. The normal check uses the expected
  patch, so the stale patch reaches the typed identity check.
* Lines 119–225 and 267–289 emit the frozen fields. Round-tripping JSON
  numbers preserve binary64 dyadics through `reduce.py:81–104`.
  The 180 physical results and 72 vacuum decisions carry B10 data.
  Only fans, edges and gaps carry probes. The 36 edges remain unresolved
  and the 36 gaps require encounter errors. All eleven mutation reason
  and stage strings agree with `policy.json`, with no mirror or probe.
  MAX fails the shock bracket before doubling. The zero-step control
  reaches the double shock's bisection stage. Unmapped errors fail the
  workflow. A mapped error on the wrong case fails reduction.

## What the snapshots prove

`Fixture::snapshot` surrounds `apply` on the same live fixture. Each
state is 276 bytes. Two 42-byte owner records each contain a little-endian
u128 ID, three u64 epochs and a two-byte patch. Then come 24 little-endian
binary64 values in this order — ρ, p, γ, μ₀, v, B, cold and metal fractions,
W, face, origin, area, time and weighted duration. The fractions are
frozen fixture state. The original dt, weight, limits and supplied normal
remain in the retained wire. This fixture has no evolved cell state.

Both actual journals start empty. Each writes a u64 length followed by
seven binary64 values per entry, gas first. The solve must succeed before
either append. The 16 zero bytes on rejection therefore represent both
counts. On success the adapter checks 128 bytes against both printed
entries and checks unchanged state. On failure it hashes the four actual
files and the reducer checks equality. Independently decode and compare
the retained bytes against each request and both candidate digest pairs
for all 83 rejections. Equal strings alone cannot establish coverage.

## Preflight and collection

| Reviewed input | SHA-256 |
| --- | --- |
| `src/wall/diagnostics.rs` | `ca33c94e3ce8ce49ae5eeeaed1e4d1250ba4d3886d06c757a7395eebd1af3b1a` |
| `examples/wall-measure.rs` | `b045fb497da00466ceee66edc9ceb146aae9632f697b2ba1cbb9dbd8c478eb05` |
| `wall/observe.py` | `30343cba5333b5b60494fa6ee13675b2e576b33988daae68b19ce3cb46f8d546` |
| `wall/reduce.py` | `98184299c0565aa09806f30ad1a0f8115538391c6a57da26dc5b6c6b4fc8e4c7` |
| `wall/references.jsonl` | `96c43c45438a8eaa8eeb258f81cb674043cd0463653df927520d5cb7e7587bf5` |

Bind the exact export build, adapter, wrapper and image to the successful
preflight. Verify the [frozen request stream](wall/POLICY.md) and supply
its per-case hashes independently. The Rust example reads one request
from stdin and has no test-list mode. Use the same binary for every case,
one separate REANA workflow each, ready cases concurrent, one CPU, one
native and Rayon thread, 2 GiB and five minutes. Preserve failures.

Collect each `candidate.json` as one row. Adapter stdout lists artifact
hashes. Retain the request, wire, raw output, stderr, mirror vectors,
snapshots and receipts. Check the actual fallback states and signed
pressures separately. Require the complete frozen reduction with all
150 rotation and 120 boost pairs and the negative archive controls in
[the correction review](WALL_CORRECTION_REVIEW.md).
