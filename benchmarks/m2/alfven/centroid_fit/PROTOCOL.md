# One constrained-intercept B01 diagnostic

Register on 20 December 2026 UTC from `60f913e1` before calculation.
The [active opening analysis](../opening_factors/) found that the
four-width fit suppresses both its intercept and its gradient. Test
one change, requiring the fitted polynomial to interpolate the stored
potential at its own centroid. Refit all nine other coefficients by
the same weighted least squares. Leave the 251-point support, weights,
paired square means, harmonic field, point samples and conserved gas
unchanged. No projection, target fitting, parameter search or new
production method.

## What can change

For a scalar sample $u$, let $c$ be the unconstrained intercept. In
units of the cell width write $w=(16-|r|^2)^4$ for $|r|<4$,
$M_2=\sum wx^2$, $M_4=\sum wx^4$ and $M_{22}=\sum wx^2y^2$.
Put $\delta c=u_0-c$. By reflection symmetry gradients and mixed
coefficients stay fixed. The $x^2,y^2,z^2$ normal equations are
permutation symmetric with diagonal $M_4$ and off-diagonal $M_{22}$.
Each quadratic coefficient shifts by $-\delta c\,M_2/(M_4+2M_{22})$.
All six owner square means therefore shift by $\alpha\delta c$, with

$$
\alpha=1-\frac{5M_2}{12(M_4+2M_{22})}\geq\frac7{12}
$$

since integer offsets imply $M_4\ge M_2$. Sharing averages the two
neighbouring shifts. With $h=1/N$ and $q=2\pi k/N$, the derivative
change for a mode of unit amplitude is
$iN\sin(q_j)\alpha(1-\widehat c)$ in direction $j$.
The [measured symbol](../opening_factors/result.json) of the intercept
is far from unity and the three B01 sines are nonzero.

Thus the magnetic correction is the **centred curl** of
$\alpha(A-c)$ on this periodic lattice. Centred differences commute.
Both the linear cell least-squares divergence and the arithmetic-face
divergence on cubes are centred, so each signed value must be unchanged.
There is no such identity for the nonlinear limited-face diagnostic.

## Decision and checks

Use the [previous signed divergence replay](../OPENING_DIVERGENCE.md)
to evaluate its necessary L1 bound at the **original unprojected**
8³ arithmetic-face RMS cap. The fixed cap is a consequence of this
correction on regular cubes. It does not impose a new acceptance limit.
The archived numbers already exclude improving on projected compact
at that cap. Restrict this diagnostic to 8³ and stop before refinement,
native solver changes or evolution.

Use the [same B01 opening conventions](../opening_factors/PROTOCOL.md).
Recover the constrained positive-face interpolation row from a rational
nine-column solve and check the full row identity above, all polynomial
moments and constant cancellation. Compare paired real-space face sums
to the independent correction symbol on the original 512 periodic cubes.
Retain the six wave/frame controls on common magnetic data. Check
conserved gas and positive pressure, the periodic mean and all three
signed divergence responses. Use the existing [Cartesian tolerances](../CARTESIAN_OPENING.md).
Report the candidate and original errors to analytic volume averages,
the projected compact comparator and any divergence increase. These
are single-mode offline diagnostics. A moving or irregular geometry,
a different curl and a different cap all require separate analysis.
