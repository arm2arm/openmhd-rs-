# Frozen B-WALL candidate comparison v1

27 December 2026 UTC. This policy fixes the independent comparison for the
source-free, non-evolving, perpendicular gas–conductor face in
[W1–W5](../../../../docs/galaxy/WALL_RIEMANN_SPEC.md) and
[B10–B12](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md). The
[input review](REVIEW.md) contains the literal inventory, uncertainty
argument and edge-sign derivation. This is a proposed freeze for independent
review. There are no candidate results or bounded-MHD approvals here.

## Interface

[reduce.py](reduce.py) uses the Python 3.9+ standard library. The reference
input is the 252 **original** JSON objects printed by `reference.py` from
`c54ead6010ea78ed707d6c279a7a9ee0873a1b02`, one per line. Keep all decimal
strings intact. Extract only the JSON objects from the individual workflow
logs and independently seal the resulting JSONL file. The reducer never
imports the oracle or the candidate. It performs no root search.

From this directory the following commands describe the interface.
Use the reviewed `incidents.jsonl` alongside the reducer, or pass
`--incidents PATH` before the subcommand. The review branch does not
duplicate the incident blob. Its exact Git locator is
`c54ead6010ea78ed707d6c279a7a9ee0873a1b02:benchmarks/galaxy/bounded-mhd/wall/incidents.jsonl`.
The first command only serializes inputs. The second belongs in the
dependent REANA reduction workflow.

```sh
python3 -B reduce.py requests > requests.jsonl
python3 -B reduce.py check \
  --references references.jsonl --references-sha256 "$REFERENCE_ARCHIVE_SHA256" \
  --candidates candidates.jsonl --binary-sha256 "$PREFLIGHT_BINARY_SHA256" \
  > comparison.json
```

[policy.json](policy.json) fixes the profile, geometry, expected rejection
types, edge signs and 11 single-input changes. The reducer checks its
hash, the hash of [candidate.fields.json](candidate.fields.json) and
the reviewed incident hash. The static request stream, in incident order
followed by mutation order with LF after every line, has SHA-256
`b5b6fd9dfd1b8509e9a18f0569b54a0dbd31d388be319db2e574c3690f3e993d`.

* Each request line has `case`, `input_sha256` and `request`. The digest
  covers only the compact, sorted-key ASCII JSON object in `request`,
  without a line terminator. Preserve hex spelling and signed zeros.
  For `rest-xp-0` it is
  `54ace0818ee9749ff687c62ad19a5e0eb16d85b17729014c0ba3a31473ac4209`.
  Verify the digest against the actual consumed bytes. Supply only
  `request` to the numerical routine. Names and verdicts are harness data.
* All real-valued request fields are binary64 hex strings. The profile
  fixes γ = 5/3 mathematically, with the nearest binary64 value as the
  supported EOS identifier. Code μ₀ = 1. Density and thermal pressure
  start at one. Both velocities are laboratory values. The unmodified
  `expected` epochs and patch belong to the immutable owner view.
  The ordered epochs are geometry, state, time. The key is the real
  32-digit CellId plus the physical patch. There is no exterior entity.
* Each candidate workflow returns **one** JSON object. Collect all 263
  objects into JSONL in any order. The 11 mutations have no scalar oracle
  rows. Require the externally verified candidate binary digest on every
  row. Store the immutable source, build, workflow and raw snapshot
  receipts alongside both archives. Input digests do not prove which
  code ran or whether a reported snapshot covers every mutable field.
* Each independent reference and candidate case needs its own workflow
  after matching immutable preflight, with ready cases concurrent. Use one
  CPU, one native and one Rayon thread, 2 GiB and five minutes per case.
  Preserve failures and stop dependent work. Never substitute a partial
  archive for a complete comparison.

## Candidate output

The field map is executable schema data. Start at `row` and follow each
named object. Every listed key is required and additional or duplicate
keys fail. A trailing `?` permits JSON null in the positions below.
Exactly one of `solution` and `rejection` is present as an object.

| Type | Encoding |
| --- | --- |
| `text`, `digest` | Nonempty string, or exactly 64 lowercase SHA-256 hex digits for a digest |
| `count`, `bool` | Nonnegative JSON integer, or JSON boolean respectively |
| `scalar` | Finite JSON number printed to round-trip the binary64 value. Nonzero values that underflow to zero fail. |
| `precise` | A scalar or an exact base-ten string with optional leading minus, fraction and exponent, at most 360 characters and three exponent digits. Use strings for extra precision. |
| `epochs`, `vec3`, `pair` | Arrays of three counts, three xyz scalars, or two ordered wave-speed scalars respectively |
| `interval` | Closed [lower, upper] array of two precise values in increasing or equal order |

Set `schema` to `openmhd-b-wall-v1`. Copy the verified case and request
digest. The instrumented executable supplies its `binary_sha256` through
the harness. The following counts are expected before any results.

| Cases | Count | probe | raw | solution | rejection |
| --- | ---: | --- | --- | --- | --- |
| contact and shock | 90 | null | B10 | physical | null |
| fan | 90 | sign check | B10 | physical | null |
| edge and gap | 72 | sign check | B10 | null | typed |
| single mutations | 11 | null | null | null | typed |

### Probe and typed rejection

Compute `a = (v−W)·n`, `b = |Bt₀|²`, `m = b/2`, `P₀ = 1+m`,
`cf0 = √(5/3+b)`, `V = max(cf0,|a|)` using the outward normal.
For a receding incident, return the computed `probe.a` and a conservative
`probe.vacuum` interval [L,H] enclosing Ivac. Compare to the exact
literal subtraction. The reducer checks both the W2 result and its
independent antiderivative inside [L,H]. It records the width and checks
the speed difference against 10⁻¹² V.

Require the sign of a + Ivac to survive the registered solve tolerance.
Use the interval for a from the actual subtraction, add [L,H] and allow
±10⁻¹² V. The reducer includes both the exact literal and reported a in
this check. Classify by physical inputs before consulting any expected
disposition.

| Condition | Disposition | Stage |
| --- | --- | --- |
| Upper end below zero | `WallVacuumEncounter` | `vacuum-sign` |
| Interval contains zero | `WallVacuumThresholdUnresolved` | `vacuum-sign` |
| Lower end above zero | Positive fan solve | — |

The 36 gap rows must return the first type and all 36 edges the second.
The independent signed distances must also match every entry of
`edge_signs` in boost order 0,1,2. Nine rounded edges have positive
mathematical gas and 27 have a gap. The fixture identity check
|δ| ≤ 10⁻¹⁴ cf0 applies only to the reference edge rows. Record mathematical
Π = 0 for vacuum only. None of the 72 rejections supplies a wall exchange.

For each mutation replace exactly the specified path in its base request.
The `reason` and `stage` strings in the machine-readable record are literal
requirements. The stale epochs and patch must disagree with the original
owner view. Check μ₀, γ, density, thermal pressure and Bn before any
repair or projection. Send the largest finite positive binary64 a to the
pressure bracket itself. It must return `WallPressureUnresolved` at
`shock-bracket` on overflow, nonrepresentable compression or exhaustion,
with at most 128 expansions. The separate zero-bisection case starts
from double-xp-0 and must reach `shock-bisection`. All rejected rows have
zero bisections. Only the maximum-speed control may have expansions.

Hash the **actual committed bytes** before and after each rejected call.
Use the same deterministic encoding and field order each time. The state
digest covers the owner, epochs, gas and tracer state. The ledger digest
covers the complete gas and support records including entry counts.
Compare each pair for exact equality. Keep the underlying bytes for
review. An exception, placeholder, discarded output or unrelated failure
cannot supply the required evidence.

### Physical solution and root

Echo `cell_id`, `epochs`, `patch`, `face`, `wall`, `area`, `time` and
`dt_weight` from the actual exchange. The latter is Δt times weight = 1/32.
Report `rho`, thermal `p`, total `traction` Π, wall-relative tangential
`vt` and `bt` at the star, all vectors in global xyz order. Both normal
components vanish. Return
`waves` in the wall frame in ascending order, with equality allowed.
After the [wave-speed review](../WALL_POLICY_REVIEW.md), require a
positive `cfl` speed at least as large as both reported magnitudes and
both independent reference magnitudes. Round the independent maximum
upward to binary64. For contact require two exact numerical zeros and
the least binary64 number greater than or equal to the independent
incident fast speed. Either sign of zero is valid. A small state error
does not permit an underestimated time-step bound.

| branch | root.coordinate | root.point | waves |
| --- | --- | --- | --- |
| `contact` | `fixed` | 1 | [0,0] |
| `fan` | `t` | (ρ★/ρ₀)^(1/3) | [a−cf0, −cf★] |
| `shock` | `x` | (r−1)/(4−r), r = ρ★/ρ₀ | [s,s], s = −a/(r−1) |

Return the internal `point` **before** rounding the star density.
`bracket` is the enclosing interval in the same coordinate. Contact
uses [1,1] and both counts zero. Fan starts at [0,1]. For shock,
keep the lower bound zero and double the upper bound from one until
it first brackets a. Report actual `expansions` e and `bisections` k,
with e ≤ 128 and 1 ≤ k ≤ 256 for nonstationary solutions. The final
split endpoints are consecutive multiples of 2^(e−k), with e = 0
for fans. Preserve the dyadics exactly. The reducer checks that history
with fractions, both endpoint signs, and containment of the point and
reference coordinate. For the fan it obtains t from √(p★/ρ★).

The `pressure` interval must enclose the entire mapped bracket, supplied
oracle Π and returned Π. The reducer compares endpoint pressures as
exact rational numbers. The `velocity_error_bound` is an absolute upper
bound for the residual at `point`. The reducer checks the bound, the
residual and the wave speed implied by the returned density against
10⁻¹² V, and the full enclosing pressure width against 10⁻¹² P₀.
Use stable compensated or higher precision arithmetic as needed. On
the 18 strongest shocks distinct binary64 h endpoints already map to
too wide an interval. Preserve x through the pressure map.

The reducer evaluates W2 by its direct antiderivative and W4 by eliminating
the velocity jump in the energy relation. In shock coordinates,
`h = 3x/(1+x)`, `Π−P₀ = x[5+(6+h)m]` and
`a_wave² = (Π−P₀)3x/(1+4x)`. It uses 400-digit Decimal arithmetic
for residuals, comparisons and jumps. The W2/W4 workflow remains the
independent reference. The reducer checks its pressure and speed to
10⁻¹³ P₀ and 10⁻¹³ cf0 and preserves the 10⁻⁸⁵ internal consistency check.
This does not replace the oracle's two-precision calculation.

### Fluxes, budgets and comparisons

* Supply each outward `flux` per unit area. In both frames, mass, cold,
  metal and vector induction fluxes are exactly zero and momentum is Π n.
  Energy is zero in `wall_flux` and W·(Π n) in `lab_flux`. Apply the ALE
  transform once. Return lab `emf = (W+vt) × bt` and wall-relative
  `normal_emf = n·(vt × bt)`. The normal source can be nonzero.
* The gas ledger has impulse I = −Π n/32, torque (face−origin) × I and
  work W·I. Support receives their negatives. The reducer also checks
  the gas increments against the actual lab flux and the work and torque
  against the returned impulse.
* `raw` is a separate B10 diagnostic on the unmodified rows. Report the
  explicit HLL and requested HLLD normal tractions, actual HLLD fallback
  flag, their intermediate thermal pressures and the signal-weighted
  completion thermal pressure. Capture full intermediate conservative
  states before completion. `FaceFlux` alone omits pressure. Use the
  selected HLL fallback data when HLLD fails. The reducer derives the
  symmetric mirror comparators, records their absolute and scaled
  differences without a new pressure tolerance, checks the fallback
  flag and requires the negative recede control. In particular with
  S = |a|+cf0 and z = 1+a/S, both tractions are P₀+a(a+S). Both
  intermediate thermal pressures are
  `(γ−1)[z(3/2+a²/2)+(z−1)−m(z−1)²]`. The signal-weighted pressure
  is `1+a²/3`. No raw pressure can replace physical Π.
* Check positive states, frozen Bt/ρ, entropy, fan isentropy, wave speeds,
  both W4 equations and the mass, vector momentum, total-energy and
  induction jumps of F−sU at 10⁻¹⁰ in incident units. Apply shock jumps
  only to shocks. Use 10⁻¹² for algebra, rotation, boost and constructed
  exchange identities. Componentwise maxima use density 1, field √P₀,
  pressure P₀ and speed V. Use V, P₀, P₀ V and V√P₀ for mass flux,
  stress, energy flux and EMF. Multiply by 1/32 for integrated exchanges
  and unit length for torque.
* For each positive family compare all five other patches with xp at
  each boost (150 pairs). Compare each moving wall with its own rest
  row (120 pairs). Undo the laboratory frame and project onto the proper
  signed basis. For rotations translate torque to the box centre first.
  For boosts also compare direct lab work, torque, energy and EMF shifts.
  Use the unboosted incident scales for the pair. Do not repair literal
  rounding or use the candidate as its own reference.

The JSON report records file hashes, counts, per-case failures, absolute
and scaled errors and worst scaled cases. A null metric limit means
diagnostic only. Exit 0 requires a complete comparison with every gate
passing. Exit 1 preserves failed comparisons in the report. Exit 2
indicates invalid archive input or invocation. Keep raw records and
review the candidate source independently, including interval arithmetic,
rollback coverage and provenance. A comparison cannot certify the
implementation from its self-reported metadata alone.
