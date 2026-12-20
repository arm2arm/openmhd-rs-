# Interpolating the centroid does not close the B01 opening error

Requiring each four-width quadratic to reproduce its central sample
lowers the 8³ magnetic error from **69.26% to 31.35%** of the
perturbation amplitude. The projected compact comparison remains
better at 12.93%. The constrained fit also raises the limited-face
divergence above both controls. **Stop at 8³.** This is an offline
single-mode test of the [centroid constraint](PROTOCOL.md), registered
at `fa6fd80c` after the [fit diagnosis](../opening_factors/).

| Opening | Magnetic L1 / 0.1 | Cell LS RMS | Arithmetic-face RMS | Limited-face RMS |
| --- | ---: | ---: | ---: | ---: |
| Active four-width | 0.69256748 | 0.00169240 | 0.00169240 | 0.00189492 |
| Four-width constrained to centroid | 0.31345147 | 0.00169240 | 0.00169240 | 0.09412502 |
| Projected compact | 0.12929179 | 0.08726162 | 0.08726162 | 0.08349788 |

The reference is the analytic magnetic cell average on the 512 periodic
cubes. All numbers are volume weighted. The three RMS columns are raw
divergences in code units. The [full record](result.json) includes
the separate screened four-width control, signed phase values, and
differences from applying each operator to the analytic averages.
The nonlinear limiter was applied separately to each full field.

## Why the two linear columns stay fixed

The quadratics use the same 251 centroid samples and the same weights.
Solving nine unconstrained columns after fixing the intercept changes
each owner's square mean by exactly
$\frac{2353707}{2553260}(A_0-c)$, where $c$ is the free fitted intercept.
This holds for every sample vector, as checked by exact rational rows.
The [derivation](PROTOCOL.md) gives the same factor from three moments.
The change is identical on each of a cell's six faces **before** sharing.
After sharing, the neighbours' shifts differ. The resulting change of
magnetic field is a centred curl, with derivative change proportional to
$(\sin q_x,\sin q_y,\sin q_z)$.

On periodic cubes the two linear divergences both use the same centred
differences. Commutation makes their composition with this correction
zero coefficient by coefficient. Their signed cell changes stayed below
8.89e−16 and 1.78e−15 respectively in binary64. The **original** signed
divergence persists. The limited-face operator has no such cancellation.

The [periodic adjoint bound](../OPENING_DIVERGENCE.md) at the active
arithmetic-face RMS of 0.0016923972559447066 requires normalized
L1 of at least **0.14744302** on this mesh and target. A field reaching
the compact L1 would need arithmetic-face RMS of at least 0.02920555.
This excludes compact accuracy under that particular fixed cap.
The bound leaves room between 0.14744 and the observed 0.31345.
It does not cover the limited operator or a different geometry.

## Checks and scope

Slurm job 7366 used one CPU on nnewl2 and Python 3.12.16 with
source `c0c8d3f3`. Four controls passed, including all ten polynomial
moments, exact composition of the derivative rows, and a direct scatter
of all 1,536 paired faces against the independent symbol. The analytic
wave supplies the input samples and comparison target. The fitted
weights depend only on the geometry.

Both waves in all three frames use the common opening magnetic data.
Keeping the original analytic conserved integrals gives density one,
minimum recovered pressure above 0.09292 and maximum gas budget error
below 7.76e−18. Scaled mean-field drift rounded to zero. The controls
use the [committed pilot values](../../../../tests/reference/m2c_oblique_wave/opening-divergence-20261220/)
without reading live trajectories. No native solver run, higher
resolution, projected variant of this constraint or evolution followed.

To reproduce the archived JSON with SHA-256
`aca5746834f75b69f6f55a9e0c2f2ab3f86ee990600a26a3407623178052ee53`
run from the repository root.

```sh
export PYTHONPATH="$PWD/benchmarks/m2/alfven"
d=benchmarks/m2/alfven/centroid_fit
python3 -B "$d/test_centroid.py" -v
python3 -B "$d/centroid.py"
```
