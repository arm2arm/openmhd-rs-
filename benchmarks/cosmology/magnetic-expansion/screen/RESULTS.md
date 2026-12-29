# The screen scale explains most of the initial width dependence

At N = 32, widening the strip changed the signed error of the initial
magnetic induction rate by +1.91504 × 10⁻⁵. In a [crossed comparison](PROTOCOL.md),
**98.95% of that change came from the factor multiplying the diagonal
of the curl solve**. Changing the geometry at fixed factor contributed
the remaining 1.05%. These fractions use the average of both orders
of change. They describe the initial fundamental mode. They do not
measure the cause of an endpoint error in the evolving wave.

## Signed errors relative to the analytic fundamental

Each row holds the physical grid, velocity, target and discrete curl
fixed. Each column holds the dimensionless screen multiplier fixed.
The two diagonal entries repeat the earlier [native rates](../RATES.md).

| Strip | Scale from 32 × 4² | Scale from 32 × 8² |
| --- | ---: | ---: |
| 32 × 4² | −2.31684 × 10⁻⁵ | −4.08101 × 10⁻⁶ |
| 32 × 8² | −2.28303 × 10⁻⁵ | −4.01806 × 10⁻⁶ |

Changing the scale first contributes +1.90874 × 10⁻⁵. Changing it
after the geometry contributes +1.88123 × 10⁻⁵. Their difference in
the second order minus the first is −2.75156 × 10⁻⁷. The signed
mean contributions are +1.89498 × 10⁻⁵ from the scale and
+2.00521 × 10⁻⁷ from geometry. Their sum recovers the native
difference within 4.24 × 10⁻²².

## Independent prediction from the assembled curl

| Native grid | Mean z diagonal | Mode eigenvalue | Scale | Fraction of the defect remaining |
| --- | ---: | ---: | ---: | ---: |
| 16 × 4² | 0.01524439 | 0.009465031 | 0.02480314 | 0.001475592 |
| 32 × 4² | 0.00762220 | 0.001200513 | 0.01562500 | 0.008145334 |
| 32 × 8² | 0.00756088 | 0.001200513 | 0.00620079 | 0.001412632 |

The normal matrix has nearly the same fundamental eigenvalue on
both N = 32 geometries. Its z diagonal changes by about 0.80%.
The scale drops by 60.31% because its denominator includes the
box volume. The measured fractions for the three native and two
swapped systems agree with the two-pass prediction to 1.10 × 10⁻¹⁵
absolute. The largest relative eigenmode residual was 8.51 × 10⁻¹⁵
or less, and the largest reported solve residual was below 9.67 × 10⁻¹².

The [four reader controls](controls/provenance.json) and
[three REANA probes](rows/provenance.json) passed. The Rust probes
used `ee87e0515b`. Native raw, target and corrected biases reproduce
all nine archived values exactly. Recompute the [report](results.json)
with `python3 -B compare.py rows` in this directory.

Neither scale was adopted as a replacement. Reducing the residual
in this well-resolved mode says little about near-null modes or
gauge amplification. The [failed refinement](../RESULTS.md) and
[time cancellation](../TIME_SPLIT.md) remain part of the evidence.
