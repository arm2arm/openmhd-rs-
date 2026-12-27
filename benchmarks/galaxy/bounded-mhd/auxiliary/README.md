# B-AUX-KERNEL v1 · bounded auxiliary velocity

**Author registration for independent review. No numerical execution or acceptance.**
The subject is the fixed-chart O7a algebra in
[§9 and the §11 table](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#9-smooth-auxiliary-velocity-deposition-and-boosts)
at `48d2cd14947e437cdcbb8f5066093c63f623e497`.
The [kernel review](../../../../docs/galaxy/BOUNDARY_MHD_KERNEL_REVIEW.md)
supports the formula and specifies the next controls. The
[M1 decision](../../../../tests/reference/m1_final_acceptance/acceptance.json)
covers its periodic fixed/rigid 2.5D configuration only. M2d remains open.

This packet has no gas update, EOS evaluation, magnetic field, gravity,
sources, timestep or random draw. Length, volume and speed are in consistent
code units. A volume here is a positive deposition weight in length cubed.
No mesh partition or mass is inferred from these algebra samples. The
pressure solver, wall fits, coupled gauge, moving geometry, physical grid
refinement and galaxy validations have separate gates.

## What to review

| File | Meaning |
| --- | --- |
| [registration.json](v1/registration.json) | Source hashes, common chart and policy identities, scales, epoch and jet data |
| [cases.jsonl](v1/cases.jsonl) | One literal input and expected branch per line, including faults |
| [words.jsonl](v1/words.jsonl) | 55 full ordered word arrays, one per deposition case |
| [plan.json](v1/plan.json) | Import preflight, reducer check, 137 first-phase and 33 later reference workflows, resources and row hashes |
| [serialize.py](serialize.py) | Data transcription and Cartesian products of hand-specified word sets |
| [oracle.py](oracle.py) | Single-case rational reference, independent of production code and the serializer |
| [compare.py](compare.py) | Reducer for future instrumented kernel, word, jet, Hermite and rejection records |
| [reducer_check.py](reducer_check.py) | Standalone REANA check of the reducer using the centre fixture and two fault injections |
| [prepare.py](prepare.py) | Single-workflow REANA packager with review and preflight dependencies |
| [SHA256SUMS](SHA256SUMS) | Packet inventory, excluding the inventory itself |

Use SHA-256 on exact bytes. Line digests include the final LF. Each plan
entry binds its case, which in turn binds its word array where applicable.
The digest of `SHA256SUMS` identifies the whole packet for review. Review
the source, derivations and literal arrays before running any reference.
The expected values below are analytic predictions. No local reference
output, measured interval or candidate state is supplied.

## Literal coordinates and independent spline

Real inputs use canonical binary64 hexadecimal strings, interpreted as
exact dyadics. Integer indices and rational reference coefficients are
separate. For the required owner 41, round each nominal input once to
nearest, ties to even. The nominal values follow from §9.

```text
a = (3/10, -1/5, 7/10)       L = (1, 3/2, 3/4)
y = a + (Lx/4, Ly/3, 2Lz/5) = (11/20, 3/10, 1)
V = 1                        v - W = (1, 2, 3)
```

The stored y is the correctly rounded nominal sum. Do not recompute it
from rounded addends. Use the actual stored a and y in the reference.
Derive h=L/n and q=a+k h exactly, including upper endpoints which may need
more than 53 bits. Candidate enclosures must cover the coordinate operations.
The second anchor (1/4, −1/4, 1/2) permits exact plane and knot construction.
For each scalar probe q is its lower x node, h=1 and z=q−r. These are
literal algebra probes, including positions outside the box.

The 35 knot records cover −2, −1, 0, 1, 2 and both sides of each at
distances 2⁻⁸, 2⁻²⁰ and 2⁻⁴⁰. Each contains the knot triple (b,d,e),
side-specific third derivative f and signed displacement t. Its exact
expected triple is

```text
(b + d t + e t²/2 + f t³/6, d + e t + f t²/2, e + f t).
```

At a knot t=0, so no third-derivative continuity is assumed. The four
additional probes at ±1/2 and ±3/4 have values 23/48 and 121/384.
Two [old signed-cubic counterexamples](../../../../docs/galaxy/BOUNDARY_MHD_REVISION_REVIEW.md)
must be detected at −1/2 and −3/4, with erroneous values 17/48 and −41/384.

For an independent derivation, let four coordinates vary in [0,1] and
take the density of their sum minus 2. The unconstrained simplex volume
at sum ≤x is (x₊)⁴/24. Excluding each subset of j coordinates above 1
translates x by −j and contributes the inclusion-exclusion coefficient
(−1)ʲ binom(4,j). Differentiating the volume once and then up to twice
more gives

```text
β⁽ᵈ⁾(r) = Σⱼ₌₀⁴ (−1)ʲ binom(4,j) (r+2−j)₊^(3−d) / (3−d)! , d=0,1,2.
```

[The oracle](oracle.py) evaluates these truncated powers with exact
fractions, including outside support. It checks the stored Taylor data,
even/odd/even parity and strict support. There is no truncation error or
floating fit in this reference. A disagreement blocks the packet.

## Reflections and the unsigned denominator

A complete per-node sum is one independent case. Its words are coupled
terms of that sum. Sort by (CellId, mx, my, mz, σx, σy, σz), retaining all
multiplicities. At n=1 a strictly interior owner gives these per-axis sets.

| Endpoint | (m, σ) |
| --- | --- |
| Lower | (−1,+), (0,−), (0,+), (1,−) |
| Upper | (0,−), (0,+), (1,−), (1,+) |

These sets follow by placing the two signed offsets in consecutive
length-2 image periods. Their products give 64 words at each of eight
distinct nodes. A source on the queried plane keeps only the two words
at zero distance. The pair at distance 2 has zero weight and is excluded.
A source on the opposite plane keeps four words at unit distance. In
`plane-*`, owner 19 on lower x has weight 1/4 and shares the sum with
owner 41. In `corner-*`, owner 23 lies on lower x, upper y and lower z.
These deliberate coincidences are algebra-only. The same plane input
without this allowance must be rejected.

At n=2, `unequal-*` covers the full 3³ node grid including each face,
edge, corner and the centre. The two owners appear in descending ID
order with unequal volumes and signed velocities. In one dimension
each endpoint keeps its direct and wall-reflected contributions. At
the middle node an owner in the lower half keeps the lower reflection,
and one in the upper half keeps the upper reflection. These hand-selected
sets are expanded by the serializer without calling the reference.

Independently, let t=(y−a)/L and form r=k−n(2m+σt) axis by axis.
The oracle scans all m from −4 through 4 with both signs and takes
Cartesian products after applying |r|<2. Every omitted m has
|r|≥n(2|m|−2)≥8. It compares all keys, locates each lower (−m,−σ)
or upper (1−m,−σ) partner, checks signs and equal weights, and verifies
all orders of the incident reflections. Partner indices are zero-based
in the sorted array. Interior directions have null partners.

```text
w = V Πⱼ β(rⱼ)           D = Σ w                 u_relative = N/D
v_image,j = σⱼ(v−W)ⱼ    Nⱼ = Σ w v_image,j       Sⱼ = Σ w |v_image,j|
```

All components share D. For n=1 and distance d=|k−t| the two near and
two far terms sum to 2[β(d)+β(2−d)] = 4/3−2d²+4d³/3. Multiply the
three factors per owner, then sum with V. This is a second exact
denominator formula. The direct word of each real owner contributes at
least V/216. For `center-000` every distance is 1/2, giving D=1, N=0
and S=(1,2,3). Every wall-normal N must cancel before imposing zeros.
Images remain dependencies of the owner and carry no extra mass.

## Rejections and jets

* The two signed support intervals straddle ±2 by 2⁻⁴⁸. Require
  `AuxiliaryImageBoundaryUnresolved`. Exact equality is decidable and excluded.
* Empty input, an injected D enclosure [0,4] at the root and a denominator
  below half the smallest subnormal require `AuxiliarySupportUnresolved`.
  The last uses V=2⁻¹⁰⁷⁴ and d=7/8 in all axes. Each root factor is
  89/128, so D < 2⁻¹⁰⁷⁵ despite exact positivity. No floors or automatic
  constant-velocity rescue are allowed.
* Faults remove distant layers, sign D, merge coincident positions, omit
  or repeat a single word, wrap an endpoint, erase an allowed derivative,
  or retain a forbidden jet. Three interval faults give the correct point
  but include negative β or exceed the D or normal cancellation limit.
  `reject-mutant` identifies a deliberately invalid observation.
  The oracle emits its distinguishing witness. The
  `reject-plane`, `reject-cache` and `reject-coarsening` labels classify
  policy violations in this packet and do not assign Rust enum names.
* Each of 27 independent `jet-*` nodes uses a synthetic tensor product,
  decoupled from deposition. Component c is (c+1) times the normal factor
  [0,1,0] in axis c and the tangential factor [1,2,3] elsewhere, numbering
  components from zero. The corresponding centred differences are
  [1,0,−1]/h and [0,1,0]/h. Products give the value and seven mixed jets
  in lexicographic (αx,αy,αz) order, component first. At a wall j only
  (j=c) XOR (αⱼ=1) makes that axis odd. Keep the exact odd mask as well
  as the value. At node 011 the x derivative of the x component is 8.
  Zeroing it would incorrectly discard a permitted even jet.

## Subsequent algebra controls

Run the grid phase only after the kernel review of results. These controls
do not authorize a physical run.

* `hermite-*` samples each wall and both adjacent elements of each middle
  plane at half-grid transverse offsets. In the first interval with
  grid coordinate t the normal cubic is t+t²−t³ and the tangential cubic
  is 1+2t²−t³. In the second, reflect t about 1 and replace the tangential
  value F by 4−F. These polynomials match the two endpoint values and
  slopes above. Differentiate their product analytically with 1/h factors.
  Compare both traces and all Jacobian entries at shared locations.
* `reorder`, `boost-a` and `boost-b` share the node and relative data of
  `unequal-012`. The chart origin is X0+W(t−t0), with t0=0 and t=1/2.
  Add bt to laboratory positions and b to W and velocities once. Preserve
  word order, D, N, relative velocities and owner identities. Compare
  reordered reductions bitwise. These algebra checks leave the full
  B-BOOST, stage and failed-trial obligations open.
* `covered-4/8/16` place one unit-volume owner at every product of the
  listed odd indices with y=a+kL/n. Use one-based consecutive IDs with x
  fastest. Each axis gives 2/3 on odd nodes and 1/3 on even nodes, so
  D≥1/27 everywhere. Every requested grid must remain active. This
  manufactured coverage does not measure a galaxy support footprint.
* `fallback-*` puts V=2⁻¹⁰⁰⁰ at a+L/1024. The far corner is empty at
  n=4. At n=2 each far-axis factor is 2(2/1024)³/6, so D < 2⁻¹⁰⁷⁵.
  At n=1 the root bound certifies positive representable support. This
  deliberately forces the whole-grid branch 4→2→1 in algebra. The
  restart case requires identical branch, node/word hashes and cache
  identity on rebuild. The physical-policy control rejects coarsening.
  Authentication of actual checkpoint bytes and all rebuilt jets remains
  an implementation gate. `stale-*` changes one cache dependency at a time
  relative to `fallback-algebra`. Every mismatch must reject reuse.

## Comparison contract

Keep the [§11](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#11-concrete-prospective-reana-fixtures-and-gates)
limits. All bounds below include uncertainty. Report absolute errors too.
For a future candidate, record a lower bound, actual binary64 result and
upper bound in that order as three hexadecimal strings per real scalar.
Enclose the exact answer and the computed point. Enclose intermediate
coordinate, support and reduction errors with directed rounding or stronger
certification. An interval crossing an acceptance boundary is unresolved.
A certificate still requires independent audit of how it was constructed.

| Quantity | Required decision |
| --- | --- |
| β, β′, β″ and reflected parity | β lower bound ≥0, strict support classification, absolute error ≤10⁻¹² on unit scales, including knots |
| Complete sorted keys, multiplicities, partner identities and odd masks | Exact match |
| D | Lower bound >0 and error ≤10⁻¹² D_ref |
| Each raw wall-normal Nⱼ | Entire enclosure within ±10⁻¹² Sⱼ,ref |
| Jet and Hermite trace, Jacobian and C1 discrepancies | ≤10⁻¹² on fixed unit scales, odd wall values exactly zero |
| Other algebra diagnostics | §11 unit-conditioned 10⁻¹⁰ bound, scaled by D for weights, Sⱼ for numerator/speed sums and Sⱼ/D for relative velocity, otherwise unit scale |

The input to `compare.py` has the reference fields `id`, `case_sha256`,
`registration_sha256`, `outcome` and a `data` object. Copy discrete field
shapes from the oracle output. Replace measured real scalars by the triples
above. For scalar kernels include r, support and the three derivative
orders. The r interval must establish the support decision. Supply
`raw: true` for pre-zero deposit observations. Include
`node`, all ordered `words` with key, partners, r, beta, w and reflected v,
D, N, S, u_relative, W_lab and anchor_lab. For rejected inputs return
only `committed: false` and `reason` in data, using the root reason or the
registered decision. One file checks a single measurement. Two files
check each reflected kernel pair (zero against itself) or each left/right
Hermite pair. Each pair requires both individual results. A missing member,
wrong branch, unreadable record, nonfinite value or failed enclosure
blocks a pass. Deliberate mutants and whole-grid/restart records use the
separate reference witnesses above. This reducer makes no aggregate
acceptance decision.

### Reducer check before the kernel phase

Source review of `10b6bd28` found that the weight test and its diagnostic
looked for D inside a word. D belongs to the entire node. Both now use
that common unsigned sum. Discrete indices require JSON integers and
interior partners use null. The case inputs, word arrays, reference
formulas and scientific limits are unchanged.

The separate `reducer-check` job builds a synthetic `center-000` observation
from its 64 literal keys. Each axis has |r|=1/2 or 3/2, hence β=23/48
or 1/48. The observation uses direct rational products, mirrored offsets
for partner lookup and adjacent binary64 bounds. The normal reducer must
accept this record, report zero relative D error and zero normal residuals,
and report a nonzero enclosed weight error from rounding. Two independent
copies then widen only the first weight's upper bound to 1 or replace only
its x partner by its own index. Require rejection for the tolerance and
pairing errors respectively. An unrelated exception fails the job.
The check exercises the reducer only. The registered `center-000`
reference workflow remains required.

## REANA plan and custody

The [execution policy](../../../../docs/REANA.md#current-execution-policy-2026-11-11)
requires a separate workflow per independent case, with ready cases
submitted concurrently. Each reference job, the import preflight and the
reducer check request one CPU, one thread, 2 GiB and 300 seconds. Native pools
are fixed at one. Use the image digest in the plan. The packager reads the
configured image from the existing repository runner. It has no client
or submission path.

1. Independently review this exact inventory. The packager accepts the
   reviewer's external decision record with `stage` equal to `literal`,
   `decision` equal to `approved`, a nonempty `reviewer` and `packet_sha256`
   equal to the digest of `SHA256SUMS`. Keep review provenance with the
   coordinator. A digest check alone does not establish reviewer identity.
2. From this directory prepare a fresh import job with
   `python3 -B prepare.py preflight DEST --review REVIEW`. Run only on
   REANA. Require successful terminal status, complete receipt and verified
   output hashes before using its `preflight.json`.
3. Package the separate reducer check with
   `python3 -B prepare.py reducer-check DEST --review REVIEW --preflight PREFLIGHT`.
   Verify successful REANA completion, the receipt, the three expected
   decisions and the output hash of `reducer-check.json`. This record
   binds the packet, environment, review and exact preflight file.
4. Prepare one fresh workspace per kernel row with
   `python3 -B prepare.py ID DEST --review REVIEW --preflight PREFLIGHT --reducer-check CHECK`,
   where `CHECK` is the verified `reducer-check.json`. Both phases require it.
   After independent review of the kernel results, prepare the grid rows
   with the additional `--kernel-review DECISION` for stage `kernel`.
   Each workflow evaluates only the named reference. Parent references
   inside fault cases define the invalid observation. No case launches a
   peer. Do not use the historical aggregate runner.
5. Save the exact commit, inventory, decision files, workflow IDs, input
   and output hashes, runtime receipts, actual CPU/memory limits, raw
   reference JSON and any failures. Retain partial evidence and stop
   escalation on a verified required failure. Missing evidence is unresolved.
   A future production binary requires its own independent review, build,
   preflight and per-case measurements on REANA.

The serializer only expands declared input literals. For an independent
byte review it accepts a new, absent destination directory. The checked-in
v1 files remain authoritative. Any input, code or threshold revision needs
a new reviewed inventory before numerical use.
