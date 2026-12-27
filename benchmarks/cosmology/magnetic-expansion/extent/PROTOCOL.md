# Does a length-based curl screen restore joint refinement?

Registered 27 December 2026 UTC for Rust source `1c5c028799`, before
running either variant. The [crossed static measurement](../screen/RESULTS.md)
attributed 98.95% of the width dependence of the initial induction
bias to the factor multiplying the normal diagonal. The [endpoint
comparison](../RESULTS.md) failed the last refinement at both shrinking
and fixed width on the nominal clock. Preserve those results. Test
whether removing the transverse dimension from this factor also
improves the evolved solution on two clocks.

## One intervention

Use the [original experiment and units](../PROTOCOL.md) throughout.
For cell volume Vᵢ and periodic lengths L, compare two dimensionless
multipliers of the diagonal of Cᵀ V C, where C is the assembled curl.

* **volume** uses `MeshScaledResidual` with sᵢ = (Vᵢ / Σ Vⱼ)^(2/3).
* **extent** uses `LongestSideResidual` with sᵢ = (∛Vᵢ / max L)².

Use the selected scale for both residual passes, including the
preconditioner. The new choice is invariant to permutation of the
axes and to a uniform change of length units. On these strips it gives
1/N² for either width. The diagonal and the remaining coefficients of
the curl can still depend on the width. There is no fitted constant or
change to the default method. Leave the distributed face path and
other study configurations as registered.

Hold fixed the periodic cubic cells on 1 × (S/N)², f64, EdS, H₀ = 1,
G = 3/(8π), γ = 5/3, comoving density 1, P* = 0.005, axial Bc = 1/4,
zero initial periodic potential and q_y = 10⁻⁵ sin(2πx) averaged over
the cells. Use the same Cartesian drift HLLD, linear upwind transport,
topological curl, split Heun update in drift time and external clock
in log a from 1/4 to 5/16. Reassemble after both source substeps and
set the harmonic field from the analytic guide. Keep the original
independent magnetic work and pressure checks. The [equation
questions](../PROTOCOL.md#equation-choice-and-scope) remain open.

## Controls and decision

1. Run each of the seven strip library tests and both compact standing
   wave restart tests for the two multipliers. Include scale, axis and
   unit checks, malformed lengths, a rectangular checkpoint round trip
   and the [actual eigenmode prediction](../screen/PROTOCOL.md) on
   (N,S) = (16,4), (32,4), (32,8). Retain the earlier native and
   exchanged scales in the volume controls. Require all tests to pass,
   including absolute agreement of measured and predicted defect
   fractions within 10⁻⁹. Run the six Python reader controls. Verify
   the original seven [receipts](../followup/provenance.json) and the
   historical refinement decisions.
2. With zero velocity, run both homogeneous controls on 8 × 4² for
   16 intervals. Require all original homogeneous limits and the new
   per-step diagnostics below before any wave evolution.
3. Run each method on (8,4), (16,4), (32,4) and (32,8) for both 2N
   and 4N intervals. Retain all final cell samples. The seven volume
   runs with earlier counterparts must reproduce every parsed physical
   value exactly, including each step and the final plane.

Use every [existing per-step limit](../PROTOCOL.md#execution-and-fixed-limits),
including positivity, CFL, mass, momentum, mean field, work, source
invariants and the three divergence maxima below 10⁻⁹ (cell least
squares, arithmetic and limited face fluxes). At each step compare the
actual multiplier in every cell with its analytic value to 10⁻¹⁴
absolute before and after the second source. Record its first entry,
the true residuals for both Heun stages (each at most 10⁻⁹), and the
largest absolute components of Ac = A*/√a and φc = φ*/a^(3/2).
The potential maxima are finite diagnostics only.

For each field separately, require the original relative RMS limits
of 0.1, 0.03 and 0.01 at N = 8, 16 and 32. On each grid require the
change under time-step halving to be below 10⁻³ of the exact RMS.
On **each** clock require the joint norm of the two relative errors
to fall by at least two on every doubling from 8 to 16 to 32 at
S = 4 and from (16,4) to (32,8) at fixed physical width. Report both
methods separately. A positive result requires all extent limits,
all volume individual and clock limits, and reproduction of the
original failed volume decisions. Retain the [signed time
decomposition](../TIME_SPLIT.md) and report wide minus narrow and
extent minus volume contrasts. No other modes, moving grids,
near-null stability, gauge evolution or coupled boxes qualify here.

## Execution

Require formatting and strict Clippy. Use one locked offline Linux
release with LTO off and 16 codegen units. On REANA use one workflow
per method or history, scheduling independent cases concurrently in
each phase. Request one CPU, one thread including BLAS, OpenMP, Rayon
and the test harness, and 2 GiB for Rust or 1 GiB for Python. Stage
the two Python files and the parent check.py, width.py and
time_split.py together. Keep all receipts, hashes and native output.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_extent.py Extent.test_extent_NAME -v
python3 -B extent.py rows
~~~

The reader returns 0 for a positive comparison, 1 for a measured
failure and 2 for invalid evidence or a failed prerequisite.
