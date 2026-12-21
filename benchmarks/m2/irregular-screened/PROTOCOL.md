# Can a shared potential correction predict the first refinement?

Registered 20 December 2026 UTC, before the four measurements.

The [axial construction](../irregular-components/AXIAL.md) required
the correct magnetic field and the coarse-grid limits. Here each
process starts from its own generator coordinates and sampled
potential. It has no reference magnetic field, coarse diagnostic,
target error, previous correction or fitted parameter. Only the
later reviewer reads the reference solutions. This is a static
numerical experiment in binary64, with no EOS or fluid evolution.

## Single rule

Use the original periodic unit cube, seed1, $N=8,16$ sites per axis,
both compact $xy$ and $xyz$ potentials with only $A_z$ nonzero and
background $\bar B=(0.3,-0.2,0.4)$. Regenerate the shared compact
cubic cell averages $B_c$ with the unchanged Rust example. Use the
original oriented polygon Stokes scatter $C$ to apply one scalar
potential correction per shared polygon. The new field is
$B=B_c+C(0,0,f)$. Minimize the following dimensionless energy from
zero, with volume averages denoted by angle brackets.

$$
J = \frac{\langle |B-B_c|^2\rangle +
       \ell^2\sum_d \langle |D_d(B)|^2\rangle}{2s^2},
\qquad s^2=\langle |B_c-\bar B|^2\rangle,\quad \ell=L/(2\pi).
$$

$L$ is the periodic cube side. The length is the inverse of the
smallest nonzero angular wavenumber. It gives the same cost to a
unit field change and its derivative at that wavenumber. Use all
three diagnostics with equal weights in physical units. They are
the cell least-squares trace, arithmetic face flux divergence and
component-limited face flux divergence. Recompute the active
limiter and its branch derivative at each evaluation. This
deliberately tests whether penalizing these operators also preserves
the independently integrated field. An improved objective alone
cannot establish that.

For a constant field return zero. Otherwise set
$f_f=s(L/N)x_f/\sqrt{w_f}$, where $w_f=S_f d_f/(3L^3)$ is the
fractional volume of the two face pyramids and $d_f$ is the normal
generator separation. Use a single L-BFGS-B call, 12 history pairs,
40 line-search steps, relative reduction tolerance $10^{-15}$,
gradient tolerance $10^{-10}$. Fix a 64-iteration budget for this
screen at every size to bound cost. Keep only the terminal result,
report the stopping reason and make no claim of optimality. Reject
nonfinite data, increased energy, nonzero axial magnetic changes,
failed independent operator or signed budgets and invalid receipts.

## Decisions

First test a constant, an irregular mesh directional derivative,
the paired scatter, the axial constraint and rejection of malformed
inputs. Run four independent single-threaded jobs. Record the trace,
the native cubic and delivered field and all signed diagnostics.
An independent review must validate the original cubic inputs,
reconstruct the delivered field, recompute the limiter, compare
native and independent responses within $10^{-12}$ scaled units,
and check the two signed face means at $10^{-12}$ and magnetic
mean at $10^{-9}$ with $B_* = 1/0.35$ in code units.

Report all six strict comparisons of raw volume RMS from 8³ to
16³. Compare physical magnetic vector L1 against the cubic at each
size with twice the volume-averaged integration uncertainty. Include
the adjacent order and normalized L1 for context. Stop if any trend
fails or any L1 regresses beyond uncertainty. Do not select any
iteration or tune length or weights against these results. Even a
pass permits only further investigation. The original 8–32 fitted
order, 32³ accuracy, further refinement, independent divergence and
moving-mesh tests remain necessary. No solver defaults change.
