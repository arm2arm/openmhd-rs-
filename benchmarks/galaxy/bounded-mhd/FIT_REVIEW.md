# Independent review of the bounded fit and adjoint references

Reviewed 2026-12-27 by a separate Codex worker. The subject is
`benchmarks/galaxy/bounded-mhd/fit/` at
`92dfb616d405f451a6ffa61abcbaaa955cdfe7b4`, based on
`48d2cd14947e437cdcbb8f5066093c63f623e497`. File and line references
below refer to that snapshot. The governing documents are the
[boundary specification](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
(B9, O1–O4 including O2a–b, §11) and the
[kernel review](../../../docs/galaxy/BOUNDARY_MHD_KERNEL_REVIEW.md).

## Decisions

| Family | Reference generation on REANA | Candidate comparison |
| --- | --- | --- |
| B-FIT | **Approve the 225 reference jobs after matching immutable preflight** for these analytic geometries and algebra controls. | **Hold.** The reducer can accept an unresolved QR decision and omit a required diagnostic zero map. |
| B-ADJOINT | **Approve the O4/B9 reference construction conditionally.** Release its ten jobs only after the B-FIT reference checks, expected failures and first-support maps have been reviewed, with the same successful preflight. | **Hold.** The reducer can accept inconsistent projection matrices and diagonals. It also leaves candidate operator and diagnostic checks incomplete. |

These are source decisions for generating and freezing independent
references. Neither family has a numerical verdict. I inspected a Git
archive, checked all 17 entries in `SHA256SUMS`, matched the two design
hashes in `freeze.json` and inspected the catalogue, code and algebra.
I ran no packet code, preflight, numerical test or evolution. The fit tree
is `9714fb888344f67f13356e0a903f7977a5a6433f`. The SHA-256 of
`SHA256SUMS` is
`4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400`.

## Findings to resolve before comparing candidates

1. **B-FIT, unresolved QR can pass.** In `compare.py:57–76` a failed
   factor needs only one matching per-pivot reason. For `control-kappa`,
   retain the declared condition failure and all other reference fields,
   but widen the first ratio enclosure to `[0,2]`. It still encloses 1.
   The first decision is now `BoundaryQRDecisionUnresolved`, the second
   is `condition`, and membership accepts the latter. Apply the full
   precedence in `audit.py:129–134` to the candidate bounds and require
   agreement with both the declared and expected decisions. Check positive
   R diagonals, scale bounds and the candidate's enclosure derivation
   separately. Matching scores and enclosing an independent result alone
   cannot establish outward rounding throughout a candidate QR.
2. **B-FIT, rejected spaces and traces.** `fit.py:146–149` emits a
   diagnostic zero K for empty spaces. `compare.py:102–103` returns before
   checking its presence, dimensions or entries. A missing or nonzero
   diagnostic would pass with the right rejection metadata. Require the
   zero map and physical rejection together. At lines 118–126 whole-block
   scaling can give a zero wall component the scale of a larger unrelated
   component. Check the prescribed zero rows (tangential A, raw normal
   curl, div A and phi) explicitly, as in `fit.py:195–204`. Verify that
   the submitted evaluations use the same K and physical chart.
3. **B-ADJOINT, inconsistent H can pass.** In `control-column-near`
   and `control-column-active` the last diagonal is respectively
   `2^-48` and `2^-46`, on opposite sides of `1e-14 max(D)`. Setting
   only `H[2,2]` to zero changes the unit-scale block by less than
   `1e-12`. The separate diagonal and classification still pass
   `compare.py:163–175,220–221`. Check each H diagonal against the
   corresponding coalesced column norm and reported D at its own relative
   scale, with exact structural zeros. Use the literal entries and masses
   for the controls. Preserve the bad-RHS and near-column rejections.
4. **B-ADJOINT, incomplete cross-checks.** `compare.py:130–161` checks
   the weighted adjoint, pairings, spectra and derivative from reported
   rates. It compares CG, Kc and rates to reference blocks separately.
   Reconstruct these quantities from the candidate operators, masses and
   frozen B9 probes too. Retain the candidate singular counts and the
   separate smooth-field G, D_clean, D_LS, curl and CG errors. Only the
   reference currently emits the sample errors, and the reducer discards
   the candidate spectral counts. The counts are diagnostic.

These examples follow from the source and literal inequalities. The
reference path imports `compare.py` during preflight and never calls its
reducer. Correcting it will change the inventory. Preserve the original
reference provenance and review any revised manifest, preflight and
reference binding before use.

## B-FIT derivation and coverage

The 225 cases comprise 43 owners × two fields × two input orders, 17
lower-plane/degree diagnostics, 24 graph and resolution cases, and 12
constraint, reduced-matrix and interval controls. The 79 constraint
records and 43 factored design records encode the following checks.

- **Geometry and support** (`serialize.py:37–106,146–183`,
  `fit.py:35–88,115–145,212–233`). The graded generators 1/32 and 3/32
  bisect at 1/16. The right centroid is 5/16. The two volumes are 1/64
  and 1/8, with h of 1/4 and 1/2. Thus the cross-cell x displacements
  are 9/8 and −9/16. Combining them with transverse displacements 2
  and 1 gives the listed squared weights 64/401 and 256/593. The small
  cell's lower x offset is −1/8. Both eight-cell meshes exclude the
  opposite corner at two rings. On cube27 the corner, edge, face and
  interior counts including self are 10, 12, 15 and 19. CellId sorting
  follows the BFS/radius intersection. Reversing cells, neighbours and
  patches preserves the target's own planes and canonical order.
- **Support controls.** At (2,4), (4,6) and (6,8), point 11 is on both
  inclusive bounds, 12 exceeds the radius and 13 exceeds the ring count.
  Twelve samples give exactly two scalar or six vector surplus rows for
  unconstrained P2. The eleven-point set, planar points, the invertible thin shear,
  257 owners, diameter 129/16 and opposite or all-six walls exercise
  distinct failure paths. These graphs isolate selection and rejection.
  They supply no evidence of mesh construction. Check the thin factor's
  actual audit reason in the output, since `fit.py:80–84` groups failed
  factors under `condition`.
- **Identities and redundancy** (`serialize.py:10–22,109–143`,
  `algebra.py:47–124`). P2 keeps pure squares before cross terms. P3
  uses graded decreasing x then y exponents. Restriction retains the
  first occurrence of each tangential exponent. Axis/side, tangential
  component then normal derivative order and the two cancelling normal
  signs agree with O2a. For example, in `A2:xlo=-1/2,ylo=-1/2` the first
  y-component trace is `c10−c11/2+c14/8`. With zero-based raw rows,
  `R18=2 R16−2 R12+R13` and `R20=R14`. Exact first-nonzero elimination
  records these dependencies. Tangential differentiation checks the raw
  coefficients. The shifted basis excludes exponent zero at a value
  plane and one at its own derivative plane. For zero through three
  incident axes the P2 dimensions are (30,15,7,3) for A and (10,4,1,0)
  for phi. The selected P3 scalar corner has only shifted xyz.
- **Map and audit independence.** `algebra.py:127–169` uses exact null
  columns N and the thin SVD of `sqrt(W) M N`. Its second solve in the
  shifted basis checks the normal equations, stationarity and every basis
  column. W is the positive square root of the literal squared weights.
  `fit.py:91–209` restores KJ times the central samples, gathers component
  rows into owner columns and expands the diagnostic lift through
  `I−KM`. Physical lift is zero. One K supplies each cell, incident wall
  centroid and intersection, with derivatives divided by h.
- **O2a–b.** `audit.py:30–211` normalizes retained rows, completes Q,
  then scales only the reduced columns. Binary64 tail norms are recomputed
  in row order. Ties use original identities, zero takes positive sign,
  R diagonals are canonicalized and completion signs use the first largest
  coefficient. Triangular solves and column-major Frobenius scans have the
  specified order. Directed decimal arithmetic with outward square-root
  neighbours propagates the exact fixed-branch expressions. Reported
  bounds also include the observed rounded path. For rows (1,0,0) and
  (1,δ,0), the second ratio is δ/√(1+δ²) and κ_F is 2√(1+δ²)/δ.
  The three dyadic δ values separate acceptance, condition failure and
  joint failure. The scaled control has scales (2,4,8) and κ_F=3.
  Repivoting gives (0,2,1) and inverse first row (−1/2,−3/8,0,0,0).
  Direct interval injections test classification only. Inspect actual
  enclosures and failures before freezing the numeric reference.

## B-ADJOINT derivation and coverage

`adjoint.py:73–109,147–207` scatters local columns independently of the
gather and checks both. It rebuilds with `do_audit=False` and requires
first-support maps. It does **not** consume B-FIT receipts. Check those
supports, maps and QR decisions externally before release. The six full
cases use three meshes with zero or variable damping. Four further cases
isolate projection columns. The optional extension reads
`q0/2+q1/4+(2q0−q1)/4=q0` before transposition and diagonal formation.

For unit8 the normalized wall factors are `1+2 s_i d_i`, with s positive
at lower walls. Their product omits axis k for A_k. The A_x mask samples
are (1,3,3,9,1,3,3,0), and phi has (1,3,3,9,3,9,9,0). Thus
`Z_A=1+19/√2+99/√3` and `Z_phi=1+27/√2+243/√3`. With `α=w q/Z`,
each column contributes `4α(s × e_k)` to C or `4αs` to G. Volume 1/8
gives diagonal numerators `4(1+19/2+99/3)=174` and
`6(1+27/2+243/3)=573`, each over its own Z squared. The channel Walsh
numerators `1+a/√2+b/√3` cannot vanish for integer a,b. Invertible
channel sampling followed by eight rank-two cross products gives rank
16 for C. G and Kc have rank eight. This supports `unit8.json` and
`adjoint.py:35–70,198–200` independently of the numerical solve.

With actual volumes in Ms and repeated component masses Ma,
`Ms D_clean=−Gᵀ Ma` cancels the two mixed B9 terms. The remaining frozen
energy derivative is `−Σ V_i κ_i phi_i²/c_h,i²`. The scaled Kc has
the required square-root masses. The rescaled analytic sample in
`adjoint.py:127–144` carries the cuboid chain factors. D_LS and C G
remain separate diagnostics. This fixed-mass identity proves no spatial
consistency, moving-stage stability or gauge cleanliness.

## Evidence required after preflight

Use the immutable repository layout and both pinned documents.
`run.py:44–98` checks inventory and source hashes, arithmetic settings,
imports and receipt equality. Pin the actual image, CPython, pure Python
mpmath 1.3.0 artifact and successful receipt hash externally. The receipt
alone does not establish workflow success or the family dependency.
Use one REANA workflow per case, ready cases concurrently, one CPU and
one native thread, 4 GiB and 900 seconds each. Keep original input,
reference, result or failure files. A reference file can be written
before its verdict is checked. Require successful status, expected verdict
and reviewed hashes for every case before accepting a reference freeze.

Keep the 90-digit SVD, 120-digit audit, 65-digit serialized multiprecision
values and internal `1e-45` residual checks. Internal agreement supplies
no certified forward-error bound. Preserve ρ ≥ 1e-10, κ_F ≤ 1e8,
uncertainty rejection, `max(1e-10,64·2^-52·condition)` algebra tolerance,
1e-10 wall checks and 1e-12 baseline, order, adjoint and energy limits.
Archive absolute and scaled errors. Time is zero in stationary,
dimensionless conducting slip boxes. No EOS or evolution enters. U1–U4,
the regular and jittered convergence ladders, bounded moving MHD and
wind-disc qualification remain open.
