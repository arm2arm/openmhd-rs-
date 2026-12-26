# Reconstruct the hydrostatic comparison in Figure 4

Registered 26 December 2026 before solving. Use the owner's [arXiv
version](https://arxiv.org/pdf/2503.13136#page=9) of Rendon Restrepo,
Ziegler, Villenave & Gressel (2025), §§4.1–4.2 and Appendix E.
The PDF SHA-256 is
`cc02d4c5dbb048726fbb7fb26fb4dcffa0288015b9cb4107082a9ee69a20ac13`.
Use the paper's constant stopping time, constant effective speeds and
plane-parallel self-gravity for both components. The experiment is an
independent one-dimensional equilibrium calculation. It has no time
evolution, mesh motion, magnetic field or turbulent-box measurements.

## Equations and sampling

Set $H_g=\tilde c_g/\Omega_K=1$ and define $x=z/H_g$, $\xi=\tilde\xi$,
$u=\ln(\rho_g/\rho_{g,\rm mid})$, $A_i=\sqrt{\pi/2}/Q_i^{3D}$ and
$k=(1+A_g+A_d)^{-1/2}$. The normalized dust density is $\exp(\xi^2u)$.
For $s=x/k$ start at $u=u'=0$ and use the even solution of Eqs. 19 and 21,

$$
u''(s)=-k^2[1+(4/\pi)(A_g e^u+A_d e^{\xi^2u})].
$$

Equation 23 gives $A_i=\pi^2 G\rho_{i,\rm mid}/\Omega_K^2$. The numerical
equation has $4\pi G$ while the approximation includes the $\pi/4$
rescaling discussed after Eq. 82. Keep these coefficients distinct.
The model from Eqs. 22–23 is

$$
u_m=-k^2[s^2/2+A_g\Theta(s)+A_d\Theta(\xi s)/\xi^2],
\qquad \Theta(t)=e^{-t^2/2}-1+\sqrt{\pi/2}\,t\,\mathrm{erf}(t/\sqrt2).
$$

For each of $\xi=1,10,100$ draw gas profiles at $(Q_g^{3D},Q_d^{3D})$
equal to (0.05, 0.05), (50, 0.05), (50, 50), (0.05, 50) and (1, 1).
Sample 301 values of $x$ from 0.01 to 10 on a logarithmic grid.
Use 101 logarithmic values from 0.01 to 100 for each Q axis. These two
grid counts are our choices. For the map use 50,000 log-spaced values of
$s$ from $1/(100\xi)$ to 5 inclusive and add the midplane per footnote 2.
Take $N_z=50{,}001$ including the midplane. Use Eq. 25 as printed,

$$
\log_{10}\left(\frac{\sqrt{\sum_j [\mathrm{expm1}(u_m-u)]_j^2}}{N_z}\right).
$$

This normalization differs from an RMS by a factor $1/\sqrt{N_z}$.
Keep the full calculated range even when the colour scale clips.
Record any discrepancy with the published profiles or error contours.
Do not infer a different physical convention by fitting the plotted colours.

## Numerical checks

Use binary64 and independent workflows for the three rows after preflight.
Integrate with DOP853. Check the non-self-gravitating Gaussian, the gas
and dust exchange symmetry at $\xi=1$, and the pure self-gravitating
isothermal sheet with the stellar term disabled. Check all 15 profile
cases against independent scalar RK integration or first-integral
quadrature. Require absolute normalized density differences below $10^{-8}$,
and less than $10^{-5}$ difference in log error for the independent
reduction at the test points. These are checks on our numerics only.
No physical acceptance limit is inferred from this figure. Preserve
failures. Only the derived profiles, maps and checks are published.
