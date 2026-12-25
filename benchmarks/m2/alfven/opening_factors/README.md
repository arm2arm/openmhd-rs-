# Where the 8³ B01 opening loses the Alfvén wave

**The four-width fit has already lost the wave before face sharing.**
Using one owner's fitted polynomial on all six faces gives an error of
69.2151% of the transverse amplitude. Sharing each trace with its neighbour
changes that to the measured 69.2567%. The standing and travelling waves
agree in all three frames. This is a time-zero result on regular cubes.

The [protocol](PROTOCOL.md) was fixed at `36ca2511`. The earlier
[Fourier analysis](../SPLIT_SYMBOL.md) measures the composed stencil.
This [independent calculation](factor.py) separates its owner fit from
recovery of the shared surface averages.

## Which initialization runs

The [checkpoint selector](../evolution_inputs.py) uses
`metric-event-split-resolved-limiters-checkpoint`. Its
[initializer](../../../../crates/mhd-vector-pot/examples/m2c-alfven.rs)
and the original one-step pilot take the [conserved gas and centroid
potential](../../../../crates/mhd-vector-pot/src/benchmarks/oblique3.rs)
through `from_conserved_integrals_with_split_translation_and_faces`.
This sets [PeriodicMetric](../../../../crates/mhd-vector-pot/src/moving3.rs)
and hence a [four-width magnetic reconstruction](../../../../crates/mhd-vector-pot/src/moving3/magnetic.rs).
The resolved limiters select gas face reconstruction.
The separate `metric-event-split-projected-step` additionally supplies
the analytic magnetic mean for two initial screened solves.

All numbers below are volume-weighted vector L1 divided by the transverse
amplitude 0.1. The physical reference is the **cell average**. Its
perturbation has magnitude 0.688032735 in these units. The constant
guide field cancels. The [measured](../../../../tests/reference/m2c_oblique_wave/b01-errors-w52-20261215/)
centroid potential error is only 4.04e−18 in absolute code units.

<!-- replay: python3 tables.py errors -->

| Magnetic field being compared | Error to cell average |
| --- | ---: |
| Exact point value at the centroid | 0.311967265 |
| One owner's fitted curl, before sharing | 0.692151289 |
| Active shared curl | 0.692567475 |
| Separate screened initialization | 0.688078738 |
| Shared curl using exact Taylor coefficients | 0.173544211 |

The active perturbation itself has L1 0.004539195, with the derivative
nearly reversed. Its error to the **point** field would be 1.004534732.
Changing that reference would mask the required volume averaging. The
screened pilot lowers the physical error by 0.004488737 in these units.

## How much each operation contributes

Write $E=S-T$ for the final error in each cell. Project each term $E_j$
onto its direction $E/|E|$ before taking the volume average. This
signed quantity sums to the measured L1, including cancellations.
The separate magnitudes of the terms are in [result.json](result.json).

<!-- replay: python3 tables.py owner -->

| Difference in the owner path | Signed contribution |
| --- | ---: |
| Exact point field minus cell mean | −0.311967252 |
| Fitted owner curl minus point field | +1.004118533 |
| Shared curl minus owner curl | +0.000416194 |
| Sum | +0.692567475 |

The last term accounts for 0.0601% of the error along this path. This
comparison drops pairing only to isolate the fitted gradient. An unshared
field would abandon the common face required by the method.

A second path holds [face integration and pairing](../../../../crates/mhd-vector-pot/src/operators3/shared_face.rs)
fixed. In cell units let $c,g_j,d_j$ be the fitted intercept, linear
coefficients and coefficients of $r_j^2$. The positive and negative
square means are $c\pm g_j/2+d_j/4+\sum_{t\ne j}d_t/12$. Mixed terms
integrate to zero. Averaging each with its neighbour and differencing
gives the derivative

$$
D_j=iN\sin(q_j)\left(c+d_j/4+\sum_{t\ne j}d_t/12\right)
    +N(1-\cos q_j)g_j/2 .
$$

<!-- replay: python3 tables.py shared -->

| Term with the shared operator fixed | Signed contribution |
| --- | ---: |
| Exact quadratic Taylor curl minus analytic mean | −0.165168104 |
| Replacing Taylor intercept with fitted intercept | +0.440680168 |
| Replacing Taylor gradient with fitted gradient | +0.704997035 |
| Replacing normal curvature | −0.194934040 |
| Replacing transverse curvature | −0.093007583 |
| Sum | +0.692567475 |

The fitted intercept is −0.00363516 times the stored central sample.
The gradient ratios to the exact derivatives are −0.00384356,
−0.00396120 and −0.00421903 along x, y and z. Both parts of the fitted
potential are strongly suppressed. The Taylor control requires analytic
derivatives and still has a finite physical error. These two paths
diagnose the same discrepancy and must be read separately.

## Verification

Slurm job 7353 used one CPU on nnewl2 with Python 3.12.16 and
source `2d059313`. It passed five checks including the ten basis
polynomials, all 1,536 real-space face contributions and signed closure.
The archived [result](result.json) SHA-256 is
`b46822b7cb28680139037b90486678e15983431f407a9ead29dd37dff941ae6e`.

* Predicted minus measured L1 equals zero for all six W1 starting rows.
  The original [one-step pilot](../../../../tests/reference/m2c_oblique_wave/split-projection-20261215/)
  differs by +1.11e−16 and its projected arm by zero, in every frame.
* The largest absolute difference from the [rational derivative](../../../../tests/reference/m2c_oblique_wave/split-symbol-20261215/)
  is 4.45e−16 or less. Only the optional screened calculation takes its
  folded diagonal from that record. Signed closure residuals are
  −1.11e−16 for both paths.

Reproduce from the repository root using only the Python standard library.

```sh
export PYTHONPATH="$PWD/benchmarks/m2/alfven"
d=benchmarks/m2/alfven/opening_factors
python3 -B "$d/test_factor.py" -v
python3 -B "$d/factor.py"
```

This checks pinned measurements. It does not reread raw native streams,
repeat the polyhedral integrations, test the deformed stencil or establish
C02 convergence.
