# Chaining the two QR proofs in a weighted fit

These are prospective **serial, fixed-geometry diagnostics**. They connect
the [reviewed single-factor packager](../fit-proof/README.md) to the six
weighted Rust witnesses from the synthetic graphs. They stop at the QR
audit for one support. They produce no coefficient map, candidate comparison
or physical qualification.

## Input boundary

Use the [Rust archive](../records/serial/witness.json.xz) from
`7a90b82528ce3ad5f5520c3445de34876bdca158`, SHA-256
`7b7db8824444c1a1f0cd878db622c5d4e0395c470017c2ddc99d3dd6109bcea5`.
[controls.py](controls.py) verifies this digest before decompressing the
archive. It selects only the original `witness.json` bytes for the named
producers. It also accepts a directory containing those files under the
names below. Both routes require the independent SHA-256 pins in `PINS`,
including the original final newline. The pins are fixed in the source
and never taken from an incoming receipt. Keep the executable, matching
preflight and Rust workflow receipts with the archive.

| Control | Original files by producer suffix | Constraint and reduced cuts | Required outcome |
|---|---|---|---|
| `scalar` | `scalar_constraints.json`, `scalar_reduced.json` | 1029 and 15 | Admissible P3 corner, 19 retained rows and one free coefficient |
| `vector` | `vector_constraints.json`, `vector_reduced.json` | 2117 and 92 | Admissible three-component P2 corner, 27 retained rows and three free coefficients |
| `interior` | `interior.json` | No constraint and 317 | Admissible third support, after 8 and 10 observations lacked surplus |
| `thin` | `thin.json` | No constraint and 317 | Completed rank-ratio rejection at full exact rank ten |

The [literal graphs](graphs.json) contain only input data derived from
`8c363280:crates/moving-mesh/src/three_d/bounded/qr/witness/tests/graphs.rs`.
Their SHA-256 is `ed36f289e8da746c5732ecee26c43aa33a9838d0063c0fa6247f00669bd35a9f`.
Each point is the exact displacement from owner 0 in units of h. The unit
cube has h = 1/2, centroid coordinates 1/4 or 3/4 and three low planes at
scaled offset −1/2. Its IDs are the ascending xyz masks with x the high
bit. The interior and thin graphs have h = 1, no incident planes and
the original index order. There is no conversion to the persistent ID
order of the separate mesh cases.

[inputs.py](inputs.py) traverses the graph before the radius cut. It
selects masks 0 through 6 at the corner and IDs 0 through 11 in the two
completed interior designs. Vector observations repeat the same ordered
IDs for x, y, then z. The P2 order places pure squares before cross terms.
P3 uses increasing total degree, then decreasing x and y exponents. M
uses the full exponent factorials. L groups equal tangential powers in
first-occurrence order for each wall trace. Only the normal exponent
contributes a factorial in a row of L, after differentiation if required.
The exact fractions already include the P3 common divisor of three.
No rounded monomial or display weight is an input.

## Reusable interface

Use [chain.py](chain.py) from a clean directory with the sibling
`../fit-proof/qr_proof.py` at `a33e64032`. The loader checks SHA-256
`af6e5db535432f6dbb489872714806676cb1dd0a8db5704370837ff341e69307`
and imports those exact bytes. Only the standard library and that module
are required. The packager has no reference, fixture or comparison imports.

```python
from chain import Design, Wire, package, retained_indices

keep = retained_indices(raw_L)
rows = tuple(raw_L[i] for i in keep)
ids = tuple(range(len(M[0]) - len(keep)))
design = Design(keep, rows, M, W_squared, ids, components)
constraint = Wire(constraint_bytes, constraint_sha256) if keep else None
reduced = Wire(reduced_bytes, reduced_sha256) if reduced_bytes is not None else None
audit = package(design, constraint, reduced)
```

Supply independently selected rows, observation order, original bytes and
expected digests. The caller owns support provenance and routing of retries.
Use integers or `fractions.Fraction` for every L, M and W² entry. L and M
are row-major. The W² vector is in M row order, including component repeats.
Use one or three components. Completion IDs are zero-based in ascending
column order. The packager checks dimensions, surplus, exact independence
of retained L, full stacked rank and positive weights before QR.

With no constraints the basis is exactly I. Otherwise each entry of Z
pairs the checked binary64 score with **both submitted decimal endpoints**
from the constraint proof. No score hull enters the next operation. For
each exact s = W², convert the rational 1/s, take the square root, take
the reciprocal, then take the outer square root. Multiply this result
by the ordered dot product of the M row and each Z column. This retains
the rounded score path and the 120-digit outward proof path through
normalization of the reduced factor.

The result contains `constraint` (null when absent), `fit` and `verdict`.
A completed failed constraint requires an absent reduced witness and
returns only `constraint` and its `verdict`. A completed reduced rejection
retains its own proof and verdict. Invalid inputs, missing required
witnesses and incomplete factors fail the job. Empty physical spaces and
pre-QR failures cannot use this interface to claim a completed audit.

## Registered REANA commands

Use a clean source snapshot with the five Python and JSON files in this
directory, the pinned sibling module and the Rust archive. After source
review and the coordinator's immutable preflight, run one separate workflow
for each of the **nine IDs** in [controls.json](controls.json). Submit ready
jobs concurrently using the pinned Python image, one CPU, one thread,
4 GiB and 900 seconds each. From `fit-chain/` use a fresh output directory.

```sh
python3 -B controls.py "$ID" ../records/serial/witness.json.xz out
```

For staged raw files, replace the archive path by the directory containing
the matching producer suffix files. Each negative control first requires
its own unmodified baseline. The mutations change only the independent
design or a copy of the submitted constraint factor. Both Z probes call
the same continuation as the baseline. Only the exact registered
`Rejected` label succeeds.

| ID | Change and discriminating check | Required label |
|---|---|---|
| `z-width` | Widen each scalar Z proof pair to include [−2,2] without changing scores. All MZ intervals now span zero. The first size loses its positive lower bound. | `reduced.positive:size.0` |
| `z-score` | Set the first vector Z column scores to zero and keep every interval. The first reduced size score changes. | `reduced.score:size.0` |
| `wall-order` | Swap the first two retained vector rows while retaining their IDs. The constant and linear tangential rows have distinct norms. | `constraints.score:size.0` |
| `owner-order` | Exchange the +x and −x interior observations at equal weight. The first two norms are unchanged and the first nonzero x entry flips sign. | `reduced.score:unit.1.1` |
| `thin-rounded-weight` | Replace owner 5's exact 2⁵⁴/(2⁵⁴+1) by 1. The binary64 score survives while the first size interval separates from the compiled proof. | `reduced.disjoint:size.0` |

For `thin`, require pivots 0,2,1,7,6,5,3,9,4,8, a strictly positive
last diagonal lower bound, 0 < ρ low ≤ ρ high < 10⁻¹⁰ for the final
ratio and κ low > 10⁸. Ambiguity would fail this control.

Require exit zero, a fresh `report.json` with `chain-control-only`, the
registered case and matching observed and expected labels. Check all
source and file hashes externally. Preserve the original witness files,
exact `inputs.json`, baseline `audit.json`, any `changed-constraint.json`
or `changed-design.json`, logs and failures. A successful diagnostic
does not authorize map use, full B-FIT export or physical evolution.
