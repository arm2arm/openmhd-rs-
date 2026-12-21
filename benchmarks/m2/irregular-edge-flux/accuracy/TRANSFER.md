# Does replacing a face by one normal flux recover accurate cell averages?

Follow-up registered on 20 December 2026 after the four static face
[comparisons](observed/verdict.json) passed their own checks. Keep
the previous 8³ and 16³ fixtures. Use the already frozen edge output.
This test asks whether the lowest-order face moment is enough. It
does not qualify a new staggered representation or a time update.

On each face take $B_n$ constant with the known integral $\Phi_f$.
For each cell reconstruct

$$
\bar B_i^{(0)} = B_0 + \frac{1}{V_i} \sum_{f \in \partial i}
                 s_{if}(x_f-c_i)\,\Phi'_f .
$$

Here $\Phi'_f$ removes the harmonic part. Use the correct centroid
image on each side. Repeat using the analytic line integral as a
diagnostic input only. This isolates the effect of replacing
$\int_f(x-x_f)B_n\,dS$ by zero even with accurate flux. It does
not establish a lower bound for methods with more moments. Compare
with the unchanged cubic cell fields and independent volume means.

Require uniform-vector and periodic image controls, replay of the
original cubic divergence, independent arithmetic divergence and
signed face budget to $10^{-12}$ scaled. Check the original
$10^{-9}$ mean limit. Report relative vector L1, all three raw
volume RMS values from the original Rust observer, and any spurious
$B_z$ fluctuation. The two localized fields have only $A_z$.
Check L1 differences against the volume integration allowance and
propagate the line uncertainty through the centroid sum for the
analytic control. Require no L1 loss beyond uncertainty on any
input and all six strict first-refinement decreases before considering
the constant-normal approximation further. No tuning or 32³ run.
Preserve the complete original verdict in either outcome.
