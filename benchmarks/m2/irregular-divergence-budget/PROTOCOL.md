# Signed changes of the localized cubic divergence

Register on 20 December 2026 UTC from `4122d133` before reducing
the frozen arrays. The [matched residuals](../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md#matched-divergence-residual-on-the-original-grids)
report separate RMS values. An earlier [signed attribution](../../../reana/m2c_localized_divergence_attribution.py)
concerns the arithmetic operator with quadratic fits. Here quantify
**changes in raw dimensional RMS** from 8³ to 16³ for all three
operators on the same shared-face 2.5-width cubic fields used by the
trace correction and quartic comparisons. Use only inputs from main.

## Fixed sample convention

Use the original periodic unit box in code units, jittered Voronoi seed 1,
component-z localized xy and xyz potentials, harmonic field (0.3, −0.2, 0.4)
and field scale $1/0.35$. No fluid, time step or EOS is involved.
Read the archived binary64 cubic fields, independent **cell averages**
and their respective native cell least-squares, arithmetic-face and
limited-face divergence arrays. Check source and array digests, metric
and reference identity, positive cell volumes and exact ordering, means,
the signed face budgets and independent arithmetic samples. Keep the
original field L1, reference uncertainty, measured raw and scaled
residuals. Require agreement with the [existing paired records](../../../tests/reference/m2c_shared_face_localized/paired-divergence-residuals/original/verification.json)
at their $2\times10^{-14}$ RMS tolerance. Use the existing $10^{-12}$
scaled arithmetic checks, $10^{-9}$ mean and $10^{-5}$ reference limits.

## Two exact identities

Use each grid's own normalized volume inner product. Never subtract
arrays between different resolutions. Let $a=D(T)$ and $b=D(B)$ for
the integrated reference and cubic field, and $e=b-a$. For the nonlinear
limiter this uses **two independently limited fields**. Set
$A=\langle a,a\rangle$, $E=\langle e,e\rangle$,
$X=2\langle a,e\rangle$ and $R=\sqrt{\langle b,b\rangle}$.
Report signed contributions to $R_{16}-R_8$ by dividing each of
$\Delta A,\Delta E,\Delta X$ by $R_{16}+R_8$. This retains cancellation.

For an independent interpretation, resolve $b=g a+u$ with
$g=\langle a,b\rangle/A$, $U=\langle u,u\rangle$. Then

$$
\Delta R^2=\overline{g^2}\,\Delta A+\overline A\,\Delta(g^2)+\Delta U ,
$$

where bars denote endpoint arithmetic averages. Again divide by the RMS
sum. This separates the change in analytic power at fixed average gain,
the change in gain and the part orthogonal to the analytic response.
Check both decompositions, signed products and orthogonality using the
same arithmetic tolerance. Compare $\sqrt{U_{16}}$ with $R_8$. This
tests whether changing **only** the component parallel to the reference
response could suffice at a fixed coarse RMS. No reference enters a
solver.

As a practical check on an arithmetic-only correction, also report the
16³ remainder of each raw diagnostic after removing its volume projection
onto the arithmetic-face response. A large remainder indicates differences
in the signed spatial patterns. It is not a prediction of the change a
particular field update would produce.

Restrict this analysis to the four published fields. Retain the original
strict divergence decrease requirement and the three-level order 1.8
and finest 10% field-error gates. No method change, new resolution or
evolution follows.
