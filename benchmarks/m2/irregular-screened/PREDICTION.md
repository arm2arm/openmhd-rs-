# Can withheld samples predict the sign of the physical error?

Diagnostic registered after the failed [screen](README.md), before
making any predictions. This study checks a possible input to a
different objective. It generates no alternative accepted field.

For each of the same four static cases, remove the central potential
sample from its own local fit. Use periodic centroid displacements
divided by $V_i^{1/3}$, a radius of 2.5 in these coordinates, all 20
cubic monomials, and the original row multiplier $(1-r^2/2.5^2)^2$.
Fit the remaining samples, evaluate the polynomial at the omitted
centre, and set $r_i=A_i-\hat A_{-i}(x_i)$. Check full rank and
cubic reproduction, including across periodic seams. Apply the same
Rust compact cubic shared-face Stokes map $K$ with **zero** mean to
$r$. Require unchanged axial component, a vanishing volume mean and
the usual paired budget. Freeze this array before opening any review
data. No optimizer or parameter search is involved.

A smoothing model predicts the missing magnetic variation to be
$K r$. The corresponding estimate of the cubic error is $e_p=-K r$.
For diagnosis only, compare it with $e=B_c-\bar B-B_{\rm ref}$
using the independently integrated fluctuation. Report the volume
cosine, both RMS values and the sign of the physical vector L1 right
derivative along the four fixed screened increments and the two
reference-assisted 16³ increments. Use the full increment norm
where the assumed error is zero. Include the same three regions as
in the [breakdown](attribution.json) for interpretation. The two
reference-assisted directions depend on the target, so this is a
retrospective discrimination check on known failures and controls.

Require positive global alignment on all four fields and every
global sign predicted correctly before considering a proxy-driven
correction. Zero is inconclusive. Reject the model on any miss.
Do not change its sign or tune a coefficient after inspection.
Keep the original accuracy, order and divergence requirements.

## Result

**Rejected.** All four volume cosines were positive. The predictor
gave the correct sign in just three of six comparisons. It assigned
a positive slope to every direction, including both successful
reference-assisted controls. It would have rejected the two
directions that demonstrate feasibility.

| Potential | Mesh | Volume cosine | Direction | Predicted L1 slope | Measured L1 slope |
| --- | --- | ---: | --- | ---: | ---: |
| xy | 8³ | 0.1970 | Screened | +0.004484 | −0.000747 |
| xy | 16³ | 0.5061 | Screened | +0.008175 | +0.003026 |
| xy | 16³ | 0.5061 | With reference | +0.003547 | −0.004883 |
| xyz | 8³ | 0.4814 | Screened | +0.002260 | +0.000031 |
| xyz | 16³ | 0.5883 | Screened | +0.002203 | +0.000667 |
| xyz | 16³ | 0.5883 | With reference | +0.000845 | −0.001414 |

The cosine weights the largest magnetic errors heavily. The vector
L1 derivative weights each nonzero error by its direction and the
cell volume. The regional data explain why the aggregate alignment
is insufficient. At 8³ the error estimate in cells adjacent to
nonzero samples has cosines −0.619 and −0.449. At 16³ the two cosines
are positive but the predictor misses the beneficial sign of the
reference-assisted direction in **every** region. These are local
derivatives at the cubic field. The initial slope for xy at 8³ is
negative even though the full screened correction is harmful.

## Evidence and replay

[Raw signed responses](predictions.tar.gz) · [Verification](verification.json)

Protocol `4004b25f` preceded the computations at `adfd8f43`. On nnewl2
job 7559 passed all 27 controls, including centre exclusion, periodic
image equivalence, rank rejection and a zero-error derivative.
Array 7560 ran one CPU per case, two concurrent, 4 GiB each. Time
was 1.65–1.66 seconds at 8³ and 8.63–8.66 seconds at 16³. All
44–84 neighbour fits reproduced the cubic moments to 1.12e−14.
The largest scaled native operator discrepancy was below 2.49e−15.
Job 7561 checked the input words and all recorded signs after all
four jobs closed. The new calculation reads no target during the
prediction. No corrected field was promoted or advanced.

Use the [screen environment](README.md#evidence-and-replay) and run

```sh
python3 -B "$s/test_prediction.py" -v
python3 -B "$s/score_prediction.py" "$s/predictions.tar.gz" > scored.json
cmp scored.json "$s/verification.json"
```

For each of the four independent cases in a fresh directory, use

```sh
python3 -B "$s/predict.py" "$program" "$family" "$N" "$family-n$N"
```

Use the same native binary as the screen. Retain the four
`result.json` and `prediction.bin` pairs with their directory names
and pass that archive to `score_prediction.py`.
