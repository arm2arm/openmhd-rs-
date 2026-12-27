# A homogeneous expanding box with a live gravity solve

Both [registered boxes](PROTOCOL.md) passed on 27 December 2026 UTC.
The [11 REANA records](rows/provenance.json) include four separate
Rust tests, five reader tests and the two 32-step histories on the
same Linux release of `expanding-guide` from `d2aa64e700`. See the
[reduction](results.json) for the individual maxima and their steps.

| Quantity | Zero field | Uniform transverse field |
|---|---:|---:|
| Final / initial physical density | 0.512 | 0.512 |
| Final / initial physical pressure | 0.32768 | 0.32768 |
| Final / initial physical field magnitude | undefined | 0.64 |
| Integrated magnetic expansion work | 0 | 3.730193978716296 × 10⁻⁵ |
| Signed cumulative energy defect | +4.49 × 10⁻³⁹ | +5.97 × 10⁻¹⁸ |
| Matching midpoint restart states | 17 / 17 | 17 / 17 |

The physical ratios differ from the analytic values by at most
2 × 10⁻¹⁶. The zero field stayed exactly zero. Across the two runs the
maximum acceleration was 1.224 × 10⁻¹⁷ or less, canonical speeds were
below 1.45 × 10⁻¹⁸ and the relative error in either mass was below
1.14 × 10⁻¹⁴. The initial half-sum of mass times potential was
3.74330 × 10⁻⁵. Symmetry cancels the force while leaving a finite
pair energy.

In the guide run, the maximum cell error in Bc divided by B₀ was
1.52 × 10⁻¹⁸ or less. The mean-field error reached 1.005 × 10⁻¹⁴
or less after summation. The maxima of h |div B*| / (√a B₀) were
1.406 × 10⁻¹⁸ for both the least-squares trace and the arithmetic
face flux and 2.058 × 10⁻¹⁸ for the limited face flux, rounded up.
The largest relative work error of a source half-step was below
6.74 × 10⁻¹⁴. The largest absolute step defect was 6.933 × 10⁻¹⁸
and the sum of absolute defects was 9.874 × 10⁻¹⁷ or less. The
defect uses Δ(E* + Tdm + aU) − (U_old + U_new)Δa/2 − ΔW_B.

Run `python3 -B joint.py rows` here to check the hashes and recompute
the report. Full owner records permit independent reconstruction at
the two ends. Intermediate diagnostics come from the solver. All
restart digests and repeated step diagnostics agreed exactly within
each box. The fixed lattice suppresses peculiar flow, currents and
gravitational growth. Perturbed induction, moving cells, the earlier
[wave discrepancies](../RESULTS.md) and a matched AREPO comparison
remain separate questions.
