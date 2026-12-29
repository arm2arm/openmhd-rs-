# Late-time force response to spline softening

Register this isolated comparison before any new force capture. It
addresses the separate force-resolution and softening studies in
[C1](../../../../docs/ROADMAP.md#c1--periodic-dark-matter-cosmology)
and [issue 66](https://github.com/arm2arm/openmhd-rs-/issues/66).
Keep the [matched-history](../HISTORY.md) failures and all their
limits. The particles do not move. This checks how a specified change
of the spline affects every acceleration at fixed positions. It cannot
establish an optimal physical softening or convergence of halo counts.

## Frozen input and release

Use the [late restart](../LATE.md) at a = 1, the matched third-epoch
`rust512-half.gz` decompressed as `initial.csv`. The 60,198,332-byte
input has 64³ equal masses sorted by ID. Read the stored binary64
comoving positions and specific canonical momenta q = a v_pec. In the
100 comoving Mpc/h periodic cube use H₀ = 100, Ωₘ = 0.308 and
G = 43.0187083681447. Velocities are in km/s and masses in 10¹⁰ solar
masses/h. The output acceleration is −∇ₓ(a Φ) in the solver's units.
The input inherits all errors of its earlier history.

Reuse the exact [REANA release and prerequisites](../../../../tests/reference/c1_nonlinear_clock/late-1d7e6b3b46/provenance.json)
from revision `1d7e6b3b4644b535b36dd5622f53b03e8a318333`, build 612791.
Its five periodic controls and two CSV controls passed before the
late restart. Require both SHA-256 digests before each solve.

| File | SHA-256 |
| --- | --- |
| initial.csv | `01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c` |
| solver (cosmology-box) | `58a99bfebb103e970ad027705fd43fb08f2125a7c108b4aa394e99b9d18335d9` |

Keep the direct bucket correction, compensated TSC assignment and
512³ PM mesh. Change only the comoving Plummer-equivalent spline
softening ε in Mpc/h. Cases `eps005`, `eps010`, `eps020` use
0.005, 0.01 and 0.02. All three translations are (0, 0, 0) in cell
widths. The [command](../../../../crates/cosmology/examples/cosmology-box.rs)
for the middle case is

```sh
./solver --threads 8 --gaussian-split-tsc 0.01 --initial-forces initial.csv 100 512 0.308 100 43.0187083681447 1 0 0 0
```

## Independent reference for changes in force

For all three unordered choices compare the smaller ε minus the
larger ε. The [production split](../../../../crates/cosmology/src/split.rs)
has Gaussian width 1.5 × 100/512 and short cutoff eight widths,
2.34375 Mpc/h. Even the widest spline has support only to 0.056 Mpc/h.
Thus all PM, uniform-background, screened subtraction and far-image
terms are common to the two accelerations. They cancel in the difference.
Use neither a point-force approximation inside the support nor a finite
mesh as ground truth for this difference.

Let h = 2.8 ε. For the cubic spline integrate its normalized density
directly to obtain the fraction of enclosed mass at q = r/h.

    w(z) = 1 − 6z² + 6z³   for 0 ≤ z ≤ 1/2
         = 2(1 − z)³        for 1/2 < z ≤ 1
    M(q) = 32 ∫₀^min(q,1) z² w(z) dz

Use three-point Gauss–Legendre quadrature on each polynomial piece.
It integrates through degree five exactly in real arithmetic. Above
1/2 compute one minus the remaining outer shell. This avoids using
the Rust force polynomials. For target i and source j let d be the
nearest image of xᵢ − xⱼ and r = |d|. Sum

    Δgᵢ = −G Σⱼ mⱼ d/r³ [M(r/h_small) − M(r/h_large)].

The [reader](check.py) visits each unordered pair once using a sparse
periodic bin list with bin width at least the largest support. It adds
both reactions using the opposite particle's mass. Reject coincident
distinct particles in this fixture. A particle is affected if it has
at least one neighbour strictly inside the larger support. Keep all
other rows in the checks. No target subsampling or tree opening enters
the reference.

## Checks and reporting

Require all three command and digest receipts, finite fields and
exactly 262,144 rows in each file. Require unchanged ordered IDs,
masses and **unshifted** coordinates on every row. Each force must
satisfy the [existing momentum check](../../../../docs/C1_TREEPM.md#pre-run-checks),
|Σ m g| / Σ m |g| < 10⁻¹¹. For every softening pair require a nonempty
affected set and a nonempty unaffected set. Outside the support require
exact numerical equality component by component.

Let D be the measured force difference, A the independently integrated
difference and e = D − A. Require nonzero A and both of these new
implementation checks for every pair.

* Relative RMS, √(Σ m |e|² / Σ m |A|²), below 10⁻¹⁰.
* Relative peak, max |e| / max |A|, below 10⁻¹⁰.

These limits check equality of two calculations of the same operator.
No bound is placed on the size of the physical response. Report the
pair count, affected particle count, discrepancies outside support,
the two residuals, response Σ m D·A / Σ m |A|² and RMS change relative
to the RMS force at the larger ε. For affected targets report the
median, 99th and 99.9th percentiles and maximum of |D| normalized by
the same full-catalogue RMS force. Use nearest-rank percentiles. All
masses are equal. Keep all failed checks and stop on invalid input.
A correct difference can coexist with a common error in both absolute
forces. A separate mesh and independent periodic reference are needed
to assess that error.

## Execution and replay

Use Python 3.9 or later and the standard library only. Run each of
the five [reader controls](test_softening.py) on REANA in its own
workflow, concurrently, with one CPU and 1 GiB. Supply `check.py`,
`test_softening.py` and `softening_case.py`. Invoke
`python3 -B test_softening.py Softening.TEST -v`, substituting each
exact method name.

| Method | Required behaviour |
| --- | --- |
| `test_spline_mass` | Exact rational mass fractions at both pieces and their join, and rejection of invalid arguments |
| `test_periodic_pair` | Correct directed unequal-mass pair across the seam, zero balance to roundoff, strict cutoff and rejection of coincidences |
| `test_inventory` | Reject changed positions, masses, order, missing or extra rows and nonfinite fields |
| `test_discrepancies` | Detect signed force errors and a change on an unaffected row |
| `test_capture_identity` | Reject a different release, input, shift, softening or malformed digest |

Only after all five controls pass, submit one independent REANA workflow
per case concurrently. Use eight CPUs, eight Rayon workers, one thread
per BLAS or OpenMP team and 20 GiB. The [capture](softening_case.py)
limits each solver call to 900 seconds. Supply the two pinned files and
the wrapper. Run `python3 -B softening_case.py CASE`. Save stdout as
`logs/CASE.txt` and `forces.csv.gz` as `native/CASE.csv.gz`. Keep the job
receipts and all return codes. The compact report includes the digests
of each compressed file and the exact native CSV. Preserve REANA
workspace identifiers for later retrieval of these larger files.

With all three captures, reduce from this directory using

```sh
python3 -B check.py initial.csv logs native > results.json
```

The reader verifies the invocation, solver, initial-state and both
output digests. With archived `logs/provenance.json` it additionally
checks each REANA input, stdout, return code and resource declaration.
The report records the reader and wrapper digests. Recomputing the
all-row response requires all three native CSVs and the original input.
