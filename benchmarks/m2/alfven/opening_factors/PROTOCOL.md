# Factor the active B01 opening error

Register on 20 December 2026 UTC at source `4122d133` before calculation.
This is one offline diagnosis. Use only the six committed W1 `before`
measurements, the twelve matched [initialization controls](../../../../tests/reference/m2c_oblique_wave/split-projection-20261215/)
and the [four-width response](../../../../tests/reference/m2c_oblique_wave/split-symbol-20261215/).
No other radius, mode, resolution, evolution, acceptance test or solver change.

## Scope

Read the active split resolved-limiter checkpoint opening through
`m2c-alfven.rs`, `benchmarks/oblique3.rs`, `moving3.rs`,
`moving3/magnetic.rs` and `operators3/shared_face.rs` in
`crates/mhd-vector-pot`. The opening uses point potential at the centroid,
conserved gas integrals and a constant harmonic field. The projected step
is a separate pilot. Keep its two initial screened solves distinct from
the induction correction used during evolution.

Take the original periodic unit box in code units, permeability and
density one, $p=0.1$, $\gamma=5/3$, $N=8$, $k=(1,2,3)$ cycles,
$a=0.1$. Both waves and all three boosts share the same opening magnetic
data. Subtract the harmonic unit vector parallel to $k$. Use binary64
and the polarization $U=e_2-i e_1$ of `oblique_wave.py`. In units of $a$,
the point field is $U$, the sampled potential is $U/(2\pi |k|)$, and
the magnetic target is $T=U\prod_j\mathrm{sinc}(q_j/2)$ with
$q=2\pi k/N$ and $\mathrm{sinc}(x)=\sin(x)/x$. Take the real part
after multiplying by the centroid phase. All eight phases have equal
volume because $k_x=1$ and $\sum k_j/2$ is integral.

## Independent calculation

Fit the scalar mode $\exp(i q\cdot r)$ with a free quadratic at each
cell using the four-width metric weights $(16-|r|^2)^4$ for $|r|<4$
in cell units. Split the normal equations by cubic symmetry into
constant and radial, linear, traceless diagonal and mixed moments.
Compute owner square means and average neighbouring traces on each
face. Apply Stokes with both orientations. Check all ten polynomial
columns, analytic face means against $T$, and the shared response
against an explicit periodic face sum in real arithmetic.

With $O$ the curl of one owner's fitted polynomial alone and $S$ the
actual shared curl, compare the following two exact decompositions of
$E=S-T$.

1. $(U-T)+(O-U)+(S-O)$ separates the point/volume reference difference,
   fitted gradient and change from sharing. $O$ drops the shared-face
   constraint and serves only to diagnose loss before recovery.
2. $(H-T)+(S-H)$ holds face recovery fixed. $H$ uses exact local
   second-order Taylor coefficients of the wave. Split $S-H$ into
   intercept, gradient, normal and transverse quadratic contributions
   under the same linear map. The analytic jet is a diagnostic control.

Report each term's own volume-weighted vector L1 and its signed
contribution $\langle E_j\cdot E/|E|\rangle$ in physical space. Only
the signed quantities sum to the measured error. Report the intermediate
fields against the same physical target to distinguish cancellation
from small terms. Reproduce the separate screened projection using the
archived folded diagonal and independent shared derivative. Record
signed differences to the original rational symbol, the native pilots
and the [actual W1 starting values](../../../../tests/reference/m2c_oblique_wave/b01-errors-w52-20261215/).
Pin the reference digests before comparison. Stop on inconsistency
using the existing $2\times 10^{-11}$ [opening tolerance](../SPLIT_SYMBOL.md).
Do not extrapolate to later geometry or infer any evolved accuracy.
