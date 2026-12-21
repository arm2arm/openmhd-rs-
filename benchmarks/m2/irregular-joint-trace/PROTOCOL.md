# One joint correction to the shared potential traces

Register on 20 December 2026 UTC at `4122d133` before any tests or
measurement. The signed analysis at `0af0cf3d` shows that the fine
limited-face responses have large components perpendicular to the
arithmetic-face responses. Test whether including the other two maps
alongside the arithmetic map repairs the first refinement. This
standalone benchmark has no production selector.

## A single direction

Use the published periodic unit-box xy and xyz z-component potentials
on the seed-1 jittered 8³ and 16³ Voronoi meshes, in binary64 code units.
Use the archived 2.5-width cubic shared-face fields $B_0$ with imposed
mean $(0.3,-0.2,0.4)$ and scale $1/0.35$. No fluid, time step or EOS
enters. Keep the same support and metric words, independent integrated
magnetic reference, and all three [native operators](../../../crates/mhd-vector-pot/src/operators3.rs).

Stack in $L$ the independent cell gradient trace, arithmetic-face
divergence and a linear surrogate for the limited-face divergence.
Reconstruct one-ring linear gradients using the face-area-weighted
free-intercept fit on neighbouring centroids in each local periodic
chart. Compute the native componentwise neighbour-extremum limiter
coefficients $\alpha_{ik}$ on $B_0$. Hold these coefficients fixed
only in $L$. This operator reproduces the full limited response at the
starting field and is not its derivative. Use equal weights for all
three diagnostics in their common physical units.

Let $C$ scatter $S_f n_f\times F_f$ from a shared face trace $F_f$
with opposite signs to its two cells and divide by their volumes.
Use cell volumes for all cell inner products and face pyramid volumes
$S_f d_f/3$ for traces, where $d_f$ is the periodic generator separation
along the face normal. With adjoints under these weights take

$$
q=LB_0,\quad G=C^*L^*q,\quad s=LCG,\quad
\lambda=\langle q,s\rangle/\langle s,s\rangle,\qquad
B_1=B_0+C(-\lambda G).
$$

A zero denominator leaves $B_0$ unchanged. This minimizes the sum of
the three squared surrogate RMS values along one line. There is no
damping parameter, reference field in the update, repetition, line
search on the true limiter or tuning to improve a gate.

## Controls, measurements and stop

* Validate the weighted transposes individually and jointly, orientation
  reversal, constants, paired mean cancellation and line orthogonality.
  Check the original metric, array and geometry identities. Require the
  original field through the external native observer to reproduce its
  archived diagnostics, and $LB_0$ to reproduce them too.
* Compute **fresh** nonlinear limited, arithmetic and least-squares
  responses on $B_1$ with the unchanged native observer. Compare all
  three to an independent evaluation including recomputed limiter
  coefficients. Keep the predicted frozen-limiter response separately.
  Require the two linear predictions to match their native values.
  Check signed flux sums on both face operators, mean field, independent
  arithmetic scatter and the paired exchange. Retain the $10^{-12}$
  scaled operator tolerances, $10^{-9}$ scaled magnetic mean and
  $10^{-5}$ scaled reference uncertainty.
* Report raw volume-weighted RMS for each operator, magnetic vector
  L1 and its ratio to the integrated analytic fluctuation, with the
  physical L1 uncertainty allowance. Compare 8³ and 16³ within the
  **same** method. Any failure of strict raw decrease blocks a larger
  successor. The three-level order 1.8 and finest relative limit 0.1
  remain unchanged and unevaluated in this two-level screen. No
  evolution, higher resolution or adoption is part of this test.
