# Independent review of the B-FIT QR proof packager

27 December 2026 UTC. Source and archived reference inspection only.
I ran no project code, numerical checks, builds, preflight or workflows.

**Proceed with the 42 isolated prototype controls after verified,
immutable Rust witness receipts and a matching Python preflight.**
I found no blocking defect in the five registered input paths or the
mutations. The submitted proof widths feed later operations. One
signed-zero check depends on the supplied grid endpoints, so external
binding to the original witness bytes matters. **Hold full export and
candidate comparison** for the separate work below.

## Reviewed identities

The packager `a33e64032efcc0b719ff3f2a1541a5723b281f15` and the
Rust writer `8c363280308232dcce4fd691b0332130a444d860` are sibling
commits on `2114c6aa5b29bca16a07013dc15e10cc41c396f2`. Pin both
sources or verify their exact contents in the staged revision. The
packager alone lacks the Rust producer. Its `fit-proof` tree is
`b5d0d2a4fa2248b0fa20d94c916334f1efec1800`. Both retain the frozen
fit and comparison trees and the two Python digests in their inventories.

| Reviewed bytes | SHA-256 |
|---|---|
| fit-proof/README.md | `e239de938eacfaef97abfcf11013a258337bce5df9bee2a240c517b56ffe6ad2` |
| fit-proof/controls.json | `112a300c2f5bc5e20c8dbdca22185bd8b63c2fe97f7323b18c50715e69e46187` |
| fit-proof/controls.py | `9cd160abd2a46fe45162866da6924e5f784b7a219c52dbc1ff42b69e55e184d0` |
| fit-proof/qr_proof.py | `af6e5db535432f6dbb489872714806676cb1dd0a8db5704370837ff341e69307` |
| bounded/qr/witness.rs | `a8ac1a9dc27443edabc3ee835a61fc588e8de6d7a0b66f76ea8d4d6e990a259e` |
| bounded/qr/witness/tests.rs | `d3e1b5d819d0cfa658cdbb074348182d57c72c365394736d5ca936ffeec6ad41` |
| fit-comparison/enclosures.py | `8bdd61606cd053381ebc20329df74435b274b4f738857f082444855e9bbcc95d` |
| fit/audit.py | `0a39b9cb1692b6940abf6875e311e376855e0219a2c4521fa598b2b41d124499` |

## Representation and propagation

- The [writer](../../../crates/moving-mesh/src/three_d/bounded/qr/witness.rs#L194-L261)
  supplies proof endpoints and binary64 bits separately. The [reader](fit-proof/qr_proof.py#L21-L77)
  checks the nine keys, duplicate decoded keys, integer types, sign,
  exponent, word count, unsigned word range and canonical grid zero.
  For signed little-endian magnitude N, the decimal string for
  N × 5²⁸⁸ with exponent −288 represents N × 2⁻²⁸⁸ exactly. There is
  no intervening binary64 or 120-digit rounding. Every named cut and
  metric is consumed once. Remaining keys reject.
- [Certified arithmetic](fit-proof/qr_proof.py#L80-L195) agrees with
  [the frozen audit](fit/audit.py#L30-L114) on ordered scaled binary64
  norms and independent 120-digit lower and upper computations. Products
  use four corners, division uses reversed positive reciprocal bounds,
  and norm squares use zero as the minimum across the origin. Square
  roots step out from nearest even for √1. An exact zero stays zero.
  A zero score with nonzero proof width survives the zero shortcuts.
- [The replay](fit-proof/qr_proof.py#L285-L358) uses unscaled columns
  in original ID order. It checks every surviving score and ID before
  swaps, breaks ties by smallest original ID, follows the β sign at
  zero, and moves earlier R entries with their whole working columns.
  The first maximal absolute coefficient fixes each completion sign.
  Scores become the required `float.hex()` strings. R has positive
  diagonal and exact lower zeros. Constraint output includes Z and
  null signs. Reduced output includes scales in pre-pivot order.
- Each [cut](fit-proof/qr_proof.py#L226-L261) requires overlap and
  returns the hull of the native proof and the derived interval.
  Sizes feed the unit entries. Winning lengths, vᵀv and τ feed the
  reflectors. Upper R feeds all inverse solves in ascending column,
  descending row and ascending inner order. Later rows consume the
  earlier cuts, and the column-first Frobenius scan uses every inverse
  entry. Both norm cuts feed
  κ. This meets the width rule in [Proof.point](fit-comparison/enclosures.py#L46-L63).
  Divisor scores and lower bounds must stay positive.
- Only reported scale and metric bounds add observations. The metric
  hull also includes the outward binary64 display endpoints. The R
  scores used to compute rounded metrics are the same entries emitted
  in R. Both native and enlarged decisions must equal the wire verdict.
  Any interval with ρ low < 10⁻¹⁰ ≤ high or κ low ≤ 10⁸ < high takes
  precedence over rank ratio, then condition. A failed factor stays
  failed. The [frozen reducer](fit-comparison/enclosures.py#L102-L195)
  must still establish reference agreement and enclosure from its own
  inputs and the actual serialized R.

## Control paths

I matched the [registry](fit-proof/controls.json) and [input literals](fit-proof/controls.py#L32-L81)
to the five [ordinary producers](../../../crates/moving-mesh/src/three_d/bounded/qr/witness/tests.rs#L147-L228).
The 3 × 2 constraint factors have 26 cuts and three metrics. The
5 × 3 reduced factor has 44 cuts and four metrics.

| Producer suffix | Expected passes | Named rejections | Untouched factor |
|---|---:|---:|---|
| identity | 4 | 27 | IDs 0,3, R = I, positive third axis, κ includes 2 and the rounded product above 2 |
| repivot | 1 | 5 | Scales 2,5,7, pivots 0,2,1 and β signs +,−,+ |
| rank_ratio | 1 | 1 | 2⁻³⁴ fails both gates, rank ratio first |
| condition | 1 | 0 | 2⁻²⁶ fails only κ |
| unresolved | 1 | 1 | Exact binary64 literal 1e−10, outward ratio straddles the decimal threshold |
| Total | 8 | 34 | 42 independent workflows |

The first four inputs correspond to the frozen exact, repivot, rho and
kappa controls. The fifth is a completed ambiguous factor, distinct from
the frozen decision injections. For the two nearly parallel columns
the last exact ratio is δ/√(1+δ²) and κ is 2√(1+δ²)/δ. At the literal
1e−10 the fixed-branch ratio is just below its binary64 score. The
outward binary display reaches the preceding float, below the threshold.

The three passing mutations test incoming [0.99,1.01] width, a single
2⁻²⁸⁸ increment through size, R and inverse, and an inverse upper bound
of 2 through its norm and κ. The separate `proof-ambiguity` mutation
adds 2³² to the inverse norm upper bound and must reach `verdict.proof`.
The 34 negative paths cover the wrapper and inputs, transient order and
losing score, signs, inventory, endpoint encoding, reversal, disjoint
cuts, a nonpositive divisor, metric score and both verdict checks.
The [runner](fit-proof/controls.py#L127-L154) first requires a valid
baseline. Only a matching `Rejected` from the mutated package can
satisfy a negative control. Input-only mutations keep the wire unchanged.

## Trust boundary and remaining work

**Signed zero depends on the witness.** At [line 234](fit-proof/qr_proof.py#L227-L237)
a singleton grid zero forces a zero replay score to +0 before the bit
comparison. This accommodates native exact-zero negation even when
decimal padding widened the replay. It also means the check cannot
independently authenticate a simultaneous endpoint and sign change.
For example, repivot's second reflector cancels 4/5 against itself at
`R.1.2`. Its grid interval has width because 4/5 is off-grid. Negating
the cancelled score gives −0. A replacement singleton [0,0] and +0
would intersect the replay and satisfy that local bit check. The hull
still includes the decimal derivation. The identity `exact-negative-zero`
mutation changes only the bits. Keep the original producer digest
mandatory and check the repivot sign against the producer when reviewing
receipts. Overlap alone cannot prove faithful native rounding.

The runner records hashes after packaging. It does not enforce an
external preflight or producer pin. Require the exact selected Rust test,
one pass, the locked release binary, image, original witness including LF
and digest, and a clean pinned Python runtime with matching source,
inventory and case-to-witness mapping. Verify binary64 nearest-even
rounding and the build's contraction and reassociation settings.
Check the bindings before dispatch and
against every returned report. Run ready IDs concurrently on REANA,
one CPU and thread, 4 GiB and 900 s per job. Retain the command, packet,
workflow status, logs, original and tested bytes, factors, reports and
failures. Require exit zero, `proof-control-only`, exact labels and file
hashes. No witness or control success is inferred here.

These controls stop at one factor. For a weighted export, bind the exact
retained rows, IDs, coefficient divisors, design, weights and observation
order. Carry **both** the Z score and full submitted Z interval into
each ordered dot product. For each exact squared weight s, multiply
the dot product by √(1/√(1/s)) in the [specified order](fit-comparison/enclosures.py#L198-L220).
Verify that chain on weighted cases. Preserve empty spaces, incomplete
and failed attempts, typed rejections and the separate retry guard.
The actual map, unscaling, provenance, immutable wrapper and all frozen
B-FIT comparisons and downstream gates remain separate.
