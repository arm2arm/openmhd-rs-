# Halving the gravitational softening in a growing magnetic wave

**All eight 16³ dark matter errors decreased. Every gas error
increased, as did all eight dark matter errors at 8³.** This
satisfies the [specific 16³ test](PROTOCOL.md). It gives no
reason to change the default. All 20 physical histories passed the
unchanged limits against the unsoftened reference. All 468
checkpoint pairs matched within their respective histories.

## How large is the difference?

The entries are absolute relative errors in growth, in percent.
Each arrow follows the change from ε = 1/16 to 1/32 of the box
at fixed resolution. The field is a uniform comoving transverse
guide. The 64 steps span a = 0.25 to 0.3125. The [full
comparison](contrast.json) includes the zero field and 32 steps.

| Cells per species | Gas mesh | Gas error (%) | Dark error (%) |
| --- | --- | ---: | ---: |
| 8³ | Fixed | 0.4424 → 1.1379 | 0.0483 → 0.1823 |
| 8³ | Moving planes | 1.1755 → 1.7998 | 0.0522 → 0.1711 |
| 16³ | Fixed | 0.1280 → 0.2008 | 0.1436 → 0.0088 |
| 16³ | Moving planes | 0.3300 → 0.3919 | 0.1439 → 0.0063 |

At 16³ with moving planes the guide reduced gas growth by
0.004024 at 64 steps against the zero-field case. Linear theory
gives 0.004109. At 8³ the measured reduction was only 0.003455.
The largest relative change on doubling the step count was
3.50 × 10⁻⁵. The largest gas error was 1.852%, near the 2% limit.

## The continuum prediction misses the sign for gas

The spline response at the fundamental rises from 0.955575 to
0.988723. With the guide, the [two-fluid calculation](transfer.py)
predicts increases of 0.001271 in gas growth and 0.001293 in dark
growth. The moving 16³ calculation gives **−0.000737** for gas
and **+0.001878** for dark matter at 64 steps. At 8³ the
corresponding changes are −0.007440 and +0.002792. The
[opening force calculation](force/README.md) traces the
gas sign to dark matter acting on gas centroids. Averaging this
interaction over the gas volume restores the positive sign in
the initial state. The measured histories still use centroids.
The softened prediction has no role in the pass decision.

## Numerical checks and scope

The [physical records](results.json) give maximum relative
species mass error below 9.05 × 10⁻¹⁴, total momentum below
4.09 × 10⁻²¹ and geometric conservation residual below
2.78 × 10⁻¹⁷. The normalized divergence maxima for the
area-weighted least-squares trace, arithmetic faces and limited
faces are below 1.09, 3.69 and 3.67 × 10⁻¹⁶ respectively, in
the [same units](../PROTOCOL.md). At 16³ and 64 steps the moving
guide has a [material flux](../flux/README.md) RMS error of
6.69 × 10⁻¹¹ in guide units, or 5.03 × 10⁻⁷ of the signal.

The energy ledger closed within 7.82 × 10⁻²⁰. The physical
energy defect at 16³ and 64 steps with a guide was −1.68 × 10⁻¹²
on the fixed mesh and −3.42 × 10⁻¹³ on moving planes. These
are synchronous, planar tests using point masses at gas
centroids on a rectangular product mesh. General mesh motion,
volume gravity and shock heating remain open.

## Reproduce the comparison

The original [cross-build check](REPLAY.md) failed on 17
writer-bound checkpoint digests. Both same-build repeats
matched their complete archives byte for byte. All 2,281
physical rows were identical between builds. The [34 controls
and repeats](controls/provenance.json) used 18 Rust tests,
11 motion reader tests, two continuum tests and three baseline
runs. The [20 physical workflows](rows/provenance.json) used
solver `4db0a0c1b` and reader `1a76ce551`. All 54 REANA jobs
verified. Replay from this directory with Python 3.12.

```sh
python3 -B ../motion.py rows | cmp - results.json
python3 -B compare.py | cmp - contrast.json
```

The second command also reconstructs the [original
study](../product/RESULTS.md), checks the receipts and compares
both sets of measurements before evaluating the contrasts.
