# Bounded magnetic fits and adjoints

**Author packet v1, pending independent review. No numerical results.**
This packet defines a serial, fixed-geometry algebra experiment for the
[boundary design](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
at `48d2cd14947e437cdcbb8f5066093c63f623e497`.
The [kernel review](../../../../docs/galaxy/BOUNDARY_MHD_KERNEL_REVIEW.md)
supports reviewing these literals. The prior M1 acceptance is scoped to
periodic fixed/rigid 2.5D. M2d remains unaccepted.

The subjects are O1–O3 and O2a–b (specification lines 415–652), O4
(lines 732–808), B9 (lines 298–326), and the B-FIT and B-ADJOINT rows of
section 11. All quantities are dimensionless in a stationary conducting
slip box with no imposed magnetic mean. Time is zero. Gravity, sources,
mesh motion and the fluid solve are absent. No density, pressure, EOS,
galaxy IC or field-strength conversion enters this linear test.

## Frozen inputs

[freeze.json](freeze.json) pins both source documents, the profile, epochs,
resource envelope and gates. [SHA256SUMS](SHA256SUMS) covers the packet except
itself. Record its own digest and the actual packet commit outside the packet.
[serialize.py](serialize.py) reproduces the static catalogues from Cartesian
tables, restriction templates and [controls.json](controls.json). It imports
no numerical oracle. Keep the serialized files as inputs to the review.

[cases.json](cases.json) is the exhaustive case and command index. The
235 independent workflows are distributed as follows.

| Family | Input | Workflows |
| --- | --- | ---: |
| B-FIT | 43 target cells × A and phi × given and reversed order | 172 |
| B-FIT | P1 controls on each lower-plane combination and a rejected P2 scalar corner | 17 |
| B-FIT | 12 support and resolution controls × A and phi | 24 |
| B-FIT | Exact dependence, reduced matrices and interval decisions | 12 |
| B-ADJOINT | Three full meshes × constant and variable cleaning coefficients | 6 |
| B-ADJOINT | Coalesced zero, bad RHS, near-zero and active projection columns | 4 |

Each map is one case. All its admissible polynomial inputs are columns of
one matrix. Reference and candidate phases keep their own per-case workflows.
Expected failures are required controls. No case is silently dropped.

### Geometry and rows

[meshes.json](meshes.json) contains literal generators, cuboid bounds,
centroids, volumes, h, incidences, wall offsets and wall centroids. These
are analytic, clipped tensor-product Voronoi cells. The x bisector of the
graded pair at 1/32 and 3/32 is 1/16. The large cell centroid is 5/16.
Using the generator in its place changes the design. These deliberately
small meshes serve the dense algebra slice only.

| Name | Box | h | Distinguishing property |
| --- | --- | --- | --- |
| unit8 | [0,1]³ | 1/2 | Eight corners, closed-form reference |
| graded8 | [0,9/16] × [0,1]² | 1/4, 1/2 | Volumes 1/64 and 1/8, unequal scaled offsets |
| cube27 | [1/8,7/8]³ | 1/4 | Interior, all six faces, twelve edges and eight corners |

Real IDs use lower-case 32-digit hexadecimal strings. The serialized
coordinate order differs from ID order. Global order is increasing CellId
then x,y,z for vectors. The local gather S uses component then increasing
CellId. Reverse cases reverse the stored cells, neighbour lists and patch
lists before canonicalization. Every successful mesh target is expected to
use its first support. Its incident patches remain fixed even when some
selected neighbours touch the opposite side.

[design.json](design.json) gives the exact, factored M and W for every
target independently of BFS. Each recorded observation is
`[CellId, [dx,dy,dz], w_squared]`. For a basis string abc the M entry is
the product of entries a, b and c from the three displacement tables in
`factors`. Thus 200 means dx²/2. W is the positive square root of the listed
rational squares. The SVD uses another square root. Vector M and W repeat
the scalar blocks three times. Exact comparisons against BFS, chart
displacements and O1 precede any reference decision. All stored coordinates
and offsets are dyadic. Factorials and squared weights are exact rationals.

[basis.json](basis.json) preserves the special P2 order and the different
graded P3 order. [constraints.json](constraints.json) uses the key
`field + degree + ":" + comma-separated wall=offset`. A sparse raw L row is
`[wall, trace, tangential exponent, [[column,value],...], dependency reason or null]`.
Rows and columns are zero-based. The absent normal exponent is encoded as
zero. Both normal signs cancel in ∂n A_n. Components are x,y,z and the
normal derivative follows the two tangential components. On each plane,
trace exponents appear in first-occurrence order in the restricted basis.
The per-map raw hash is SHA-256 over compact ASCII JSON of the first four
fields of each row as a list of lists, without a trailing newline.
The sorted identities, exact dependencies,
normalized QR column identities and signs remain separate records.

The last field freezes which raw rows should increase rank in scan order.
For the component of interest let m_a be 1 on its normal derivative plane
and 0 on any value plane. With axis a restricted, each row fixes all
other exponents t. Write p for the number of earlier value planes.
Their factors have nonzero constant terms in the target chart, so
multiplication by their product is triangular and invertible on Taylor
coefficients through degree q = degree − m_a − p. Higher rows are
dependent. If an earlier normal derivative plane b exists, rows of
degree q with t_b > 0 are also dependent. For q=2 the derivative
condition determines the b² term from the b term and kills the mixed
term. For q=1 it kills the linear b term. The retained low rows differ
from the nullspace exponents in shifted coordinates.

An exact relation for each earlier plane b follows by commuting the two
restrictions. With R_a the row, f_i(j) = offset_i^j/j! and the unchanged
third exponent suppressed, the relation is

```text
sum_{u>=m_b} f_b(u-m_b) R_a(t_b=u) = sum_{v>=m_a} f_a(v-m_a) R_b(t_a=v).
```

Only terms in the declared total degree enter. In coordinates
shifted to their incident walls, each restriction kills the slice of
coefficients with exponent m_a. The `shifted_basis` list retains precisely
the complementary monomials, divided by the exponent factorials. Independent
exact rational elimination materializes the full dependency of every dropped
row on retained raw rows, in scan order with the first nonzero coefficient
as pivot. It checks the independent-row list and both bases.

| Number of distinct incident axes | A P2 | phi P2 | A P1 | phi P1 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 30 | 10 | 12 | 4 |
| 1 | 15 | 4 | 5 | 1 |
| 2 | 7 | 1 | 2 | 0 |
| 3 | 3 | 0 | 0 | 0 |

Only the selected scalar corner changes to P3, giving dimension 1. A
diagnostic zero space emits a zero K and a physical resolution rejection.

### Controls

[support.json](support.json) uses explicit synthetic graphs in scaled
coordinates, with target index 0 and h=1. These graphs isolate the support
policy and make no Voronoi geometry claim. Use integer indices as the
counter order in one test namespace. BFS and the inclusive radius are
intersected at (2,4), (4,6), (6,8). In each successful graph index 11
lies at both limits. Index 12 just misses the radius, and 13 misses the
ring bound. The selected twelve points have exactly the required two
scalar or six vector surplus rows. The eleven-point graph lacks surplus.
The planar graph lacks rank. The thin graph is a full-rank shear with
z=x+2⁻²⁷ z_old. It must fail conditioning, even with nonzero exact
pivots. The 257-owner graph rejects before truncation. Diameter above
8h and opposite target walls reject before fitting. The all-six case
exercises the same guard.

The direct L controls include a duplicate, a zero row, a linear
combination and the distinct rows (1,0,0), (1,δ,0). After normalization
their Frobenius condition is 2 sqrt(1+δ²)/δ and the second rank ratio is
δ/sqrt(1+δ²). The three δ values isolate an admissible tiny pivot,
a condition failure and a rank-ratio failure that also fails condition.
Reduced controls include zero scaling, unequal scales, x0=0, both beta
signs, tied scores, repivoting and literal unscaled left inverses. The
interval injections exercise the decision function only, including
nonfinite bounds, a zero-containing divisor, equality and straddling.
`rank-ratio`, `condition`, `zero-scale`, and `zero-column-rhs` are fixture
reason tags. The registered outer failures retain their specification names.

## Independent references

[algebra.py](algebra.py) builds rational null columns N by elimination.
For M, W and the selected columns it computes

```text
K = N (sqrt(W) M N)^+ sqrt(W)
```

by a 90-decimal-digit thin SVD. The shifted polynomial basis B gives the
second derivation B [(MB)ᵀ W (MB)]⁻¹ (MB)ᵀ W. Left inverse, stationarity,
basis recovery, wall identities and agreement of the two derivations
must hold to 1e-45 times max(1, maximum reference magnitude). These
checks measure internal agreement. They do not certify a floating
implementation. Neither construction uses the QR completion.

[audit.py](audit.py) separately audits the O2a decision. Binary64 scores
use ascending scaled sums of squares and original identities. For the
O1 score path, round the rational 1/w², take its square root, then the
reciprocal and then the outer square root. For each
selected column use v=x−βe₁ and apply y←y−v[(2/(vᵀv))(vᵀy)] in that
order. Keep β signs before canonicalizing R. Q completion signs use the
first maximum magnitude. The zero-based completion ordinal is the
reduced identity. The separate interval path encloses exact normalized
inputs, reflectors, completion, scaling, inverse solves and both norms
for those pivot choices. It uses 120-digit directed decimal endpoints
and outward neighbours for square roots. Direct interval sums of squares
use the wider decimal exponent range. The reported intervals include the
rounded path too. Candidate interval certification remains mandatory.
No numerical rank decision enters the SVD as a deleted column.

[fit.py](fit.py) retains the full K, Kᵀ, S, KS, SᵀKᵀ, KJ, centred and
restored columns, all polynomial samples and analytic values, derivatives,
raw curls or gradients. One owner polynomial supplies the centre, each
wall centroid and all incident edge and corner intersections. The physical
lift is zero. A separate diagnostic intercept for component k is
(k+1)/8 + q_central,k/4. The resulting offset and linear response include
(I−KM) on both terms. The diagnostic has no effect on the physical K.

[adjoint.py](adjoint.py) scatters each coefficient block independently of S
and checks it against the gather. Each global reference contains dense
K_A, K_phi, both transposes and block offsets, C, Cᵀ, G, Gᵀ, D_clean,
D_LS, CG, Kc, H=CᵀMa C, its diagonal and the active set. D_LS is the
divergence of the constrained A polynomial. D_clean=−Ms⁻¹GᵀMa uses actual
volumes. A diagnostic extension E appends 2q₀−q₁ per component. Reading
the first sample as q₀/2 + q₁/4 + q_ext/4 gives the identity after
coalescing. Transposition and diagonal checks include those repeated
dependencies. No ghost enters the fit or the mass matrix.

The constant case has c_h=1 and κ=0. In the variable case ordered cell i
has c_h=1+(i mod 4)/8 and κ=(1+i mod 3)/20, frozen. Probe j is
(((j+1) seed mod 31)−15)/16, with seeds 7, 11, 13 for A, phi and the
transpose probe. Record the instantaneous B9 derivative and the independent
damping prediction. Full singular spectra of C, G and
Kc=Ma^(1/2) G diag(c_h) Ms^(−1/2) are retained. The 1e-14 relative
singular count is descriptive. It never removes a mode. The sampled
sine-product scalar and cosine-sine-sine x component of A use the O4
fields rescaled to each cuboid, including physical chain factors. Report
gradient, divergence and curl errors, C G phi and C on sampled analytic
gradients. These coarse values carry no convergence verdict.

### A closed-form full-matrix reference

[unit8.json](unit8.json) specifies K, C, G, their transposes and both
volume diagonals in factored form before any oracle run. For each target
let s_i be +1 at a lower wall and −1 at an upper wall. Mask bits identify
the coordinates where source and target differ. The opposite corner is
outside the two rings. The admissible normalized polynomial for A_k is
the product of (1+2 s_i d_i) over i≠k. For phi take all three factors.
Its sample vector q, positive-corner coefficient column b and denominator
Z=sum w_j q_j² are listed. Change each coefficient sign by the product
of s_i raised to its monomial exponents. Each owner block of K is exactly
b times the row α_j=w_j q_j/Z. Cross-component blocks vanish.

The G entry is 4 s_i α_j. The C contribution of A_k is
4 α_j (s cross e_k), with its own α. Transpose these indices directly.
Every CᵀMa C diagonal is 174/Z_A² and every GᵀMa G diagonal is 573/Z_phi².
For each scalar channel the weighted sampling matrix is a convolution
on the three-bit cube. Each Walsh eigenvalue has numerator
1+a/√2+b/√3 for integers a,b, which cannot vanish. Thus G and Kc have
rank eight. Each curl block after the invertible channel sampling is
a cross product of rank two. C has rank sixteen and nullity eight.
This count concerns this one discretization.

## REANA protocol and comparison

The commands below are payloads for later REANA workflows. No client,
endpoint, credentials or scheduler access is needed for review. After
independent input review, stage an immutable checkout, this packet and
the two pinned source files in their repository locations. Pin the
Linux image digest, CPython (3.10 or later), pure-Python mpmath 1.3.0
and its artifact hash in the execution record. Use one CPU, 4 GiB,
900 seconds and one native thread per job. Record actual resources,
the source and image digests and each workflow identity separately.
Run from this directory. The sole required import preflight is

```sh
sha256sum --check SHA256SUMS
python3 run.py preflight preflight.json
```

Verify the successful preflight and its receipt hash externally. Supply
exactly that receipt to each matching workflow. Each entry in
[cases.json](cases.json) contains its literal command, for example

```sh
python3 run.py reference fit-cube27-04-A-given preflight.json outputs
```

Use a fresh output directory for each case. Submit all ready B-FIT
references concurrently, one per workflow. Require all B-FIT checks,
the O4 review and matching preflight before B-ADJOINT. One example of
the later payload is

```sh
python3 run.py reference adjoint-graded8-variable preflight.json outputs
```

Keep each input.json, reference.json and result.json or the failure
and partial outputs. A failed gate stops escalation. Archive and
independently review all numeric reference files and pin their SHA-256
digests **before candidate execution**. This checkout contains exact
input and factored references and the materializer. Numeric reference
files, execution receipts, externally reviewed hashes, a candidate and
its build preflight remain pending.

For the later implementation, an adapter must emit a JSON object with
`case`, `manifest` (digest of SHA256SUMS) and `data`. Use the reference
field names and row-major shapes for the corresponding measured quantities.
Vectors stored as matrices are nested one-column arrays. IDs, verdicts,
rational dependency records, identity permutations and hex pivot scores
are exact. Other numeric fields may use finite numbers or decimal strings.
The adapter supplies its own computed values, gates and bounds. It need
not duplicate oracle-only diagnostics. [compare.py](compare.py) specifies
the required fields. Each reverse comparison also needs the matched given
export. Use a separate comparison workflow per completed case, for example

```sh
python3 compare.py fit-cube27-04-A-reverse reference-dir "$REVIEWED_SHA256" reverse.json report.json --peer given.json
```

For each block report maximum absolute error and the error divided by
max(1, maximum absolute reference entry). The basis coefficient and cell
evaluation tolerance is max(1e-10,64·2⁻⁵²·condition), using the larger
accepted O2b upper condition bound. Wall evaluations and raw traces use
1e-10, baseline and order parity 1e-12. For both QR factors require
positive leading pivot, all ρ≥1e-10 and κ_F≤1e8. Straddling decisions
reject. Require interval records enclosing the independent audit.
Projection screening is 1. A zero column fixes the correction at zero and
requires zero RHS. A positive diagonal below 1e-14 max(D) rejects. Check
nonzero diagonals to 1e-12 relative, including the near-column controls.
Adjoint defects use the sum of the two Cauchy product bounds. The B9
defect uses the sum of the absolute A, phi and predicted derivative
terms. Both require positive denominators and errors ≤1e-12. Archive all
failures. A successful comparison covers one algebra case only.

U1–U4, the N=8/16/32/64 regular and jittered qualification ladders,
physical wall fluxes, moving Cdot and GCL, magnetic target and thermal
partition, gravity, feedback and all wind-disc validation remain separate.
Neither a formal negative adjoint nor zero wall traces establish physical
consistency or a validated magnetized galaxy.
