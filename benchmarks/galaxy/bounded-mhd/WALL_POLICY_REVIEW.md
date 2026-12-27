# Independent review of the B-WALL comparison policy

27 December 2026 UTC · Independent AI source review for the fixed, isolated
wall slice. The coordinator owns the scientific decision.

**Return the comparator for a focused correction before freezing it for
implementation.** The contact branch can accept an arbitrarily small
positive CFL speed and even a reversed wave pair. The pressure reduction,
signed vacuum classification and exchange formulas do not depend on
these defects. I found no reason to change a physical threshold or the
252 scalar reference inputs. This review supplies no numerical result.

## Findings requiring correction

### 1. High · the contact CFL requirement is unenforced

`POLICY.md:148–159` specifies the incident fast speed for a stationary
contact. The review at `19f01cfc:REVIEW.md:240–244` calls for an independent
CFL check. In `reduce.py:439–441,455–457` the expected contact waves are
(0,0), but the CFL test uses *only the reported pair* and positivity.
Neither `canonical` nor `compare_pair` (505–549) includes CFL.

A counterexample by inspection is to keep an otherwise passing
`rest-xp-0` row, including its zero waves, and change only `solution.cfl`
to 0.125. The value is finite, positive and above both reported
magnitudes. Every other metric is unchanged. The incident fast speed
is √(5/3 + |Bt₀|²) > 1 in these units. The same defect applies to all
18 contacts. A time-step consumer could take a substantially larger
step even though this algebra case passed.

Freeze the contact CFL comparison against the independently calculated
`q.cf`, with an explicit binary64 rounding rule for a bound. Also
check the nonstationary bound against the independent signal magnitudes,
in addition to the reported pair. A reported fan head or shock speed may
already underestimate a magnitude within the 10⁻¹⁰ state tolerance.
Distinguish a conservative bound from the accuracy tolerance on a wave
estimate. No larger state or algebra tolerance is needed.

### 2. Medium · the ordered pair schema admits reversed contact waves

`POLICY.md:82–83,151–159` requires an ordered pair and fixes [0,0] for
contact. `decode` (89–96) checks ordering only for an interval.
`check_state` enforces strict fan order and equal negative shock speeds
(442–454). Contact gets only the 10⁻¹⁰ V componentwise comparison.
For example, give every rest row the same [1e-13, −1e-13] and a valid
CFL speed. The absolute errors are below the limit, the pairwise
differences vanish and the pair is reversed. This example does not
rely on finding 1.

Require ordered pairs at decoding and exact numerical zeros on both
contact entries, with either sign of zero allowed. Preserve the existing
shock and fan checks. Before adoption, use independent negative archive
controls for an undersized contact CFL, a reversed contact pair, an
ordered nonzero contact pair and an understated nonstationary bound.
These are proposed reducer checks, not executed tests.

## Verified source boundary

I read the committed files with `git show`. All wall paths below are
relative to `benchmarks/galaxy/bounded-mhd/wall/`. These three objects
must be identified separately. The comparator tree has the review and
four policy files. Its parent is the review commit, and the literal
files are on a different line of history.

| Role | Commit | Wall tree |
| --- | --- | --- |
| Comparator | `ae4fce08250d22244738cafa9df361a9da809f2c` | `0a042ca6e5ef65cb961db19dec5ec90c941ea804` |
| Literal and oracle | `c54ead6010ea78ed707d6c279a7a9ee0873a1b02` | `940448ce128a8e14a8064969c90ef0a9e055cc4f` |
| Prior input review | `19f01cfc1c4c601b90020eb01776999ac5160345` | `5ffa30ec42f1074781cc0a42ff253e2c8c92081c` |

| Committed file | SHA-256 from the blob |
| --- | --- |
| POLICY.md | `cbd49e01293135f44237db83425d3adcee2aa89e2fd940ef92efeed3addae5f3` |
| policy.json | `8cf4f3f52f2d5c76a5ad0a0fbd962a70348bc173cf3022dbaa56d281f805e406` |
| candidate.fields.json | `61a7db9c6c7ba132aea8c6ee92fd56f9b00f5b977e79f29a1897ea860b4338d0` |
| reduce.py | `23bb84a2613588e37c316a013086bfb3c2b22aff8013b056f5699db599b425f8` |
| REVIEW.md | `76953f38da8cd8562c9b2733792a9b9fa3201c06e8338ac08952ff9cafbe1d80` |
| REVIEW_INPUTS.md | `b6fe44c39ec05a103c0c9662fd141127d2c9fb1df8d2f1da23b90ed0c2bd1b5d` |
| incidents.jsonl | `53a2e366ac6278fb57b97dffcd9a9e289146d9f18928a8a178452eb3c35b3a19` |
| inputs.py | `692411471621cba99eb9973d2854bf2314335afc24d4cc5e2127d2da67f56351` |
| reference.py | `2591db05f9a8ec959b8bf277ea26fe4a139d17acfb2c296080ae96a96c9e73ab` |

The [pressure contract](../../../docs/galaxy/WALL_RIEMANN_SPEC.md)
(W), [bounded contract](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
(B) and [interior solver](../../../crates/mhd-core/src/lib.rs) agree
between the literal and comparator subjects. Their hashes match
`REVIEW.md:37–43` at baseline
`48d2cd14947e437cdcbb8f5066093c63f623e497`. The two executable policy pins
match their blobs. The incident and reference-source pins match the
literal commit. I did not generate the example request or stream digest
quoted in `POLICY.md:39–47`.

## Reduction audit

**Inventory and rejection.** A text inventory gives 252 distinct names,
14 families with 18 entries each and all 18 signed-axis/boost suffixes.
There are 18 contacts, 90 fans, 72 shocks, 36 thresholds and 36 gaps.
`reduce.py:38–153,552–641` rejects duplicate keys, duplicate names, wrong
inventories, unexpected fields, wrong schema, binary or request digest,
nonfinite scalars and underflow to a false zero. Each request binds the
chart, unit area, face centre, torque origin, CellId, epochs, source-free
profile, cold and metal fractions and iteration caps. The expected patch
and epochs are copied before mutation. The numerical request excludes
the branch label. The eleven single changes in `policy.json:32–44` match
the ten rest changes and the zero-budget double shock in the prior review.
They require the specific reason and stage with both diagnostic objects
null. All 83 rejections forbid a solution and require equal before/after
state and ledger hashes. They permit no bisections. Only the maximum-speed
bracket rejection allows expansions, capped at 128.

**Physical side versus production branch.** Lines 178–199, 238–301 and
560–574 reconstruct a from the hex lab and wall velocities. The W2
antiderivative follows from integrating 3√(g+b u) with g=5/3 and
b=|Bt₀|². The zero-field limit is separate. The two edge-sign tables
agree with the prior review, including the three gas and six mixed
positive distances. The oracle's copied threshold label alone cannot
pass. Both the independently reconstructed and archived signed distances
must have the specified signs. The 10⁻¹⁴ cf₀ bound identifies these
literals only. The actual probe interval must contain both vacuum
values. The decision encloses the literal and reported a, accounts for
±10⁻¹² V and separates certified gaps from uncertain edges. Only the
mathematical vacuum side records zero pressure. Positive near-vacuum
edges still reject without an exchange. Probe width is diagnostic.
The policy does not promise a narrow Ivac interval on a rejected edge.

**Precision and enclosures.** The separate oracle uses a symmetric-panel
series for W2 and a momentum-eliminated energy jump for W4, 320 halvings
and 115/145-digit agreement to 10⁻⁸⁵. The earlier review's tail and
shock-slope bounds support this reference on these literals. The reducer
uses 400-digit Decimal arithmetic, checks the original a, the signed
distance identity to 10⁻⁸⁵ and pressure and velocity consistency to
10⁻¹³ P₀ and 10⁻¹³ cf₀. Its density check uses the state limit. Keeping
the decimal strings intact is essential. The reducer cannot attest that
both oracle passes ran.

For h=r−1, x=h/(3−h), W4 gives Π−P₀=x[5+(6+h)m] and
a²=(Π−P₀)3x/(1+4x). For a fan, √(p/r)=t since r=t³ and p=t⁵.
Lines 335–395 check the last doubling, exact consecutive dyadic endpoints,
the 128/256 caps, independent coordinate coverage, endpoint signs,
point residual, returned-density residual and pressure coverage.
The pressure endpoint inequalities use exact fractions and include both
the reference and returned Π. The pressure width and velocity gates
remain 10⁻¹² P₀ and 10⁻¹² V. The prior strongest-shock warning still
applies. Preserve x through the pressure map and use the precise string
fields for long dyadics. A rounded h interval can already exceed the
pressure budget. Decimal sign checks and final endpoints do not prove
directed rounding or every internal solver decision.

**State and physical exchange.** Lines 398–496 apply 10⁻¹⁰ state and
shock-jump limits on incident scales. The independent shock fluxes are
j, jv+Πn, (vn−s)E+vnΠ and (vn−s)Bt with j=ρ(vn−s). They retain tangential
kinetic and magnetic energy. W4 is checked separately. Fans use the
isentrope, head and tail. The raw B10 diagnostic at lines 315–332 has the
correct mirror traction P₀+a(a+S) for S=|a|+cf₀. The collapsed HLLD
branch and fallback are consistent with the interior solver at
`lib.rs:292–341,503–550,604–684`. Thermal recovery subtracts the
intermediate magnetic energy, while the signal-weighted completion
gives 1+a²/3. Raw errors have no invented tolerance. Only fallback and
the required negative receding counterexample are gated there.

B11 is applied once. Mass, cold, metal and induction exchanges vanish
exactly. Lab energy is W·(Πn). The normal A source retains the sign of
n·(vt×Bt). Gas receives I=−Πn/32, work W·I and torque (n/2−d)×I
about the displaced origin d. Support receives their negatives.
Subtracting I×d in the canonical frame restores torque about the centre.
The signed tangent basis is proper on minus faces. Lines 499–549 and
612–641 require 150 rotation pairs and 120 boost pairs on unboosted
incident scales, with 10⁻¹² constructed exchange and pair limits.
These checks apply to the isolated face. The cell-centroid representation
channel in B12 requires an actual finite-volume update.

## Evidence still needed

Digest equality alone also accepts two identical placeholder strings of
64 hex digits. The policy explicitly requires retaining the actual
committed bytes. Independently hash those snapshots, verify field and
ledger coverage, and inspect the maximum-speed pressure path and fallback
diagnostics. The expected reference-source hash in the report is copied
from policy. Verify the actual workflow scripts, request bytes, preflight
binary, sealed reference digest and complete candidate archive separately.
A passed reducer cannot replace those receipts.

I used source inspection, manual algebra, Git blob hashes and text
inventory only. No subject script, candidate, numerical case or REANA
workflow ran. The scoped M1 decision and the prior scalar-reference
review are unchanged. After the corrections, B §§11–12 still require
independent review and registration of the operator packets and matching
immutable preflight. Use one REANA workflow per independent case, ready
cases concurrent, one thread, 2 GiB and five minutes each for B-WALL.
This review grants no B-WALL, bounded moving-MHD or wind-disc acceptance.
