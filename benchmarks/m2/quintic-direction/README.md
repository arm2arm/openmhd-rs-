# Can the quintic field guide a correction of the cubic curl?

**The predictor missed two of six signs. Every fixed convex blend of
the three fields also fails both linear divergence trends.** The
interior test reduced physical L1 on all four grids, but all six raw
RMS values increased on refinement. This rules out a fixed blend for
these inputs. It leaves local reconstructions and mesh-dependent
corrections open.

[Registered test](PROTOCOL.md) · [Measured values and exact bounds](report.json)
· [Original quintic data](../quintic-stokes/README.md)
· [Earlier screen](../irregular-screened/README.md)

## What the quintic predicted

The predictor takes the difference between the cubic and quintic
shared-face fields made from the same sampled potential. It estimates
the error of the cubic field. We measured the actual error against
independently integrated **cell averages**. We never supplied these
averages to the predictor. Two directions used as diagnostic controls
came from a separate [reference-assisted calculation](../irregular-components/AXIAL.md)
with a z-only potential correction. They have no role in the blend.

Each entry below gives predicted / measured change in physical
volume-weighted magnetic vector L1. The slope is the right derivative
at the cubic field. The finite change uses the entire recorded
increment. All twelve measured signs are resolved under the
[registered sensitivity estimates](PROTOCOL.md#predict-before-scoring).

<!-- replay: python3 tables.py changes -->

| Potential and grid | Direction | Slope | Finite change |
| --- | --- | ---: | ---: |
| xy 8³ | Screened | +0.000834 / −0.000747 | +0.008304 / +0.005000 |
| xy 16³ | Screened | +0.006214 / +0.003026 | +0.015215 / +0.012651 |
| xyz 8³ | Screened | +0.000437 / +0.000031 | +0.002913 / +0.002573 |
| xyz 16³ | Screened | +0.001289 / +0.000667 | +0.004028 / +0.003633 |
| xy 16³ | With reference | +0.000476 / −0.004883 | +0.005570 / −0.000030 |
| xyz 16³ | With reference | −0.000198 / −0.001414 | +0.001079 / −0.000002 |

The [withheld estimate](../irregular-screened/PREDICTION.md) predicted
three slope signs correctly. The new estimate gets four. A screen
based on predicted finite changes would reject **both** beneficial
reference-assisted controls. For xyz the predicted slope even starts
negative before the predicted finite change turns positive.

### Where alignment improved

Each pair gives the volume cosine of the cubic error with the
withheld-sample estimate followed by the quintic estimate. Positions
are the original periodic cell centroids, grouped only during review.
The cutoff shell covers about 14% of volume. A centroid in the
exterior can still belong to a cell intersecting the support.

<!-- replay: python3 tables.py cosines -->

| Potential and grid | All cells | Plateau | Cutoff shell | Exterior |
| --- | ---: | ---: | ---: | ---: |
| xy 8³ | .197 → .306 | .182 → .320 | .655 → .653 | −.611 → −.174 |
| xy 16³ | .506 → .595 | −.324 → .125 | .597 → .668 | .307 → .466 |
| xyz 8³ | .481 → .624 | .460 → .833 | .744 → .818 | −.451 → .078 |
| xyz 16³ | .588 → .732 | .111 → .705 | .669 → .785 | .281 → .547 |

At 16³ alignment improved more in the plateau than in the cutoff shell
for both potentials. The coarse xy shell lost a little alignment and
its exterior is still anticorrelated. The volume cosine emphasizes
large errors. In the L1 slope each nonzero error contributes through
its unit direction, even when the error is tiny.

## Why changing one set of weights cannot work

The three fields are the cubic $C$, quintic $Q$ and screened cubic
$S$. Consider any convex blend with the same weights on 8³ and 16³.
For each linear diagnostic the [exact calculation](direction.py)
minimizes the difference of squared volume RMS on the entire triangle.
All minima are positive. Each result by itself rules out a strict
decrease for the corresponding family and diagnostic.

| Potential | Cell least squares | Arithmetic face |
| --- | ---: | ---: |
| xy | +0.0188710 | +0.0410601 |
| xyz | +0.00176551 | +0.00377438 |

The calculation treats the recorded binary64 response and volume
words as exact rationals. For a uniform response perturbation bound
$\epsilon=10^{-12} B_*$, the change in each difference is bounded by
$2\epsilon(M_8+M_{16}+\epsilon)$, where $M_n$ is the largest vertex
RMS on that grid. The largest of those bounds is below $7.79\times
10^{-12}$. This sensitivity check does not bound every possible
floating-point implementation. The triangle argument concerns the
recorded linear maps and cannot be applied to the limiter.

### Equal weights with fresh limiting

The original Rust observer measured the prespecified interior field
$C+[(Q-C)+(S-C)]/3$. The last column is the RMS difference between
its re-limited response and the interpolated responses of the three
vertices. The table uses field units for physical L1 and field per
unit length for divergence.

| Case | L1, cubic → blend | Cell fit | Face mean | Face limited | Limiter difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| xy 8³ | .075145 → .072634 | .26966 | .31515 | .32244 | .02685 |
| xy 16³ | .033129 → .032068 | .50347 | .61684 | .66265 | .07597 |
| xyz 8³ | .021376 → .019966 | .07668 | .08962 | .13204 | .01574 |
| xyz 16³ | .009635 → .008912 | .13117 | .16797 | .17973 | .02191 |

The physical adjacent orders were 1.180 and 1.164. No 32³ run,
method adoption or change in the original accuracy and divergence
requirements follows. A useful next test would ask where the L1
slope reverses across the six fixed directions, separating small
errors from large ones with the existing signed data before proposing
a different local correction.

## Evidence and replay

Protocol `e160f347` preceded implementation `d94dff28`. On nnewl2,
job 7837 passed 35 controls and sealed all four predictions before
the reference files became available to the scoring jobs. Array
7838 ran one CPU per case, four concurrent, with 4 GiB each. Job
7839 reduced the results. At `7a062201` job 7849 passed 36 controls,
including an altered-field rejection. Array 7850 repeated the 18
Rust observations, saved the four interior replies and compared
every row with an offline replay. Job 7851 verified byte-identical
results against the original report. Native case time in this
second pass was 2.03–5.15 seconds. Peak process RSS was 106,956 KiB.

All original signed responses were reproduced exactly. The largest
scaled discrepancy between the independent re-limited computation
and Rust was below $9.56\times10^{-15}$. Scaled errors in the harmonic
mean, signed face sums and paired scatters were below $1.04\times
10^{-17}$. Every vertical component stayed at 0.4. The integration
allowance on the L1 changes was below $4.81\times10^{-10}$.

The [reader](archived.py) uses the original signed arrays for the
vertices and axial controls. This directory adds only the four
compressed interior replies. Use Linux x86-64, Python 3.9.25, NumPy
1.26.4 and SciPy 1.11.3 for the exact archived geometry. Start
from the repository root in an allocated worker.

```sh
set -eu
m="$PWD/benchmarks/m2"
j="$m/irregular-joint-trace"
l="$m/irregular-feasibility"
s="$m/irregular-screened"
n="$m/irregular-nonlinear"
d="$m/quintic-direction"
export PYTHONPATH="$PWD/reana:$j:$l:$n:$s"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
for t in "$j/test_joint.py" "$j/test_review.py" "$l/test_feasibility.py" \
         "$n/test_nonlinear.py" "$s/test_screen.py" "$s/test_prediction.py" \
         "$d/test_direction.py"
do
    python3 -B "$t" -v
done
work=$(mktemp -d)
mkdir "$work/sealed" "$work/rows"
for family in xy xyz
do
    for size in 8 16
    do
        python3 -B "$d/freeze.py" "$family" "$size" > "$work/sealed/$family-n$size.json"
    done
done
```

In each of the four independent cases, with `family`, `size` and
the environment above, run the archived replay.

```sh
name="$family-n$size"
python3 -B "$d/audit_direction.py" "$family" "$size" "$work/sealed/$name.json" > "$work/rows/$name.json"
```

For a native repeat, supply the absolute path of the original
`m2c-curl-profiles` executable from `08919c5b` after the seal path.
Its exact SHA-256 is required. After all four cases pass, combine
the records and compare the complete output.

```sh
python3 -B "$d/combine.py" "$work/rows" > "$work/report.json"
cmp "$work/report.json" "$d/report.json"
```
