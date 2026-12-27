# Matching the volume work changes the force

At the end of the expanding four-step example, differentiating
the binding energy through the moving planes closed the instantaneous
power balance. It changed the mass-weighted RMS gas acceleration
by **34.72%** of the RMS force from the same analytic potential.
The result gives a reason to check spatial force accuracy separately
before adopting this rule. The production force is unchanged.

## Comparison on the same cells

Reconstruct the 27 boxes and 27 particle coordinates at a =
0.2501221150. Hold a fixed and use the [finite periodic Gaussian
interaction](PROTOCOL.md) with modes through 12 per direction and
smoothing length 0.05. The table shows signed residuals
a(Σ q·F + dU/dτ) in code units. The last column compares just the gas
acceleration with the volume average of the analytic force.
The point–point residual vanishes in all three rows.

| Gas force | Gas self | Gas–particle | Total | Relative gas RMS difference |
| --- | ---: | ---: | ---: | ---: |
| Physical volume average | +9.396 × 10⁻⁸ | +1.615 × 10⁻⁷ | +2.555 × 10⁻⁷ | 0 |
| Laboratory momentum interpolation | +9.396 × 10⁻⁸ | +7.267 × 10⁻⁸ | +1.666 × 10⁻⁷ | 19.39% |
| Derivative including both plane motions | 0 | 0 | 0 | 34.72% |

The static offset endpoint shows the same tradeoff. Its total residual
falls from +1.021 × 10⁻⁶ through +6.656 × 10⁻⁷ to −2.118 × 10⁻²².
The corresponding relative gas force differences are 0, 19.39% and
34.72%. The static uniform case has no resolved relative force scale.

## Independent checks

All [seven synthetic controls](controls/provenance.json) passed on REANA.
The [full report](results.json) separates five archived samples and five
transverse probes. With archived velocities, the absolute relative
mass transfer summed over faces never exceeded 1.34 × 10⁻¹⁹. Adding
the transverse velocity gives at least 4.13 × 10⁻⁴ on each sample.
At the expanding endpoint the probe gives absolute gas self-work from
mass transfer of 1.06 × 10⁻⁷ before scaling by a, yet the signed sum
is only −2.77 × 10⁻²⁴. Cancellation explains why the net residual
alone cannot verify this term.

Across all ten evaluations the largest independent derivative error
was 2.31 × 10⁻¹⁶, the largest net force component 3.06 × 10⁻¹⁸
and the largest moving-force residual 2.12 × 10⁻²². The fixed-mass
source check changed log entropy by at most 3.34 × 10⁻¹⁶. This
does not measure entropy transported across moving faces. The test
omits explicit expansion work, the original TreePM split, skew
faces and time evolution. It leaves C2 open.

From this directory the [reader](adjoint.py) needs Python 3.9+
and the eight archived parent runs.

    python3 -B adjoint.py ../rows | diff -u results.json -
