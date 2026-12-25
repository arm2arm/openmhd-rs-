# One trace correction on localized Voronoi fields

**The first refinement fails.** One shared-face potential correction
lowered all three divergence RMS values on every individual grid. It
also increased the magnetic L1 error in all four cases. Every corrected
RMS still increased from 8³ to 16³. The [registered screen](PROTOCOL.md)
stopped there. The three-level order, finest error and full CF-SPACE
acceptance remain open. No production selector or solver default uses
this step.

## Measurements

Each entry gives **original cubic → corrected**. The baseline uses the
2.5-width cubic shared-face curl. L1 is relative to the integrated
magnetic fluctuation. The other columns are dimensional RMS in code
units from the unchanged [native operators](../../../crates/mhd-vector-pot/src/operators3.rs).
The 512 and 4,096 jittered Voronoi cells have 4,067 and 32,229 shared
faces respectively.

<!-- replay: python3 ../irregular_tables.py curl -->

| Potential | Grid | Relative L1 | Cell least squares | Arithmetic face | Limited face |
| --- | --- | ---: | ---: | ---: | ---: |
| xy | 8³ | 49.91% → 55.76% | 0.33220 → 0.18093 | 0.38046 → 0.17404 | 0.41228 → 0.30855 |
| xy | 16³ | 19.10% → 24.23% | 0.61192 → 0.36999 | 0.73640 → 0.33689 | 0.85409 → 0.74658 |
| xyz | 8³ | 53.18% → 60.18% | 0.09216 → 0.04414 | 0.10686 → 0.04114 | 0.15508 → 0.09935 |
| xyz | 16³ | 20.43% → 25.87% | 0.16157 → 0.09546 | 0.20204 → 0.08574 | 0.23202 → 0.19086 |

All four native cubic outputs matched the original bytes. The external
diagnostics of the archived control fields also matched exactly. The
largest scaled discrepancy against the independently summed arithmetic
flux was $8.40\times10^{-15}$ or less. Scaled mean errors and absolute
signed face sums stayed below $10^{-17}$. The largest scaled reference
uncertainty was $1.19\times10^{-8}$ or less. See the [complete report](review.json)
and [raw corrected fields and native diagnostics](observations.tar.gz).

The registered line minimum of the **fine arithmetic** RMS is below the
**uncorrected coarse** RMS by 0.04358 for xy and 0.02112 for xyz. That
specific obstruction did not occur. Applying the same procedure to the
coarse level lowered its RMS too.

## Can one damping factor repair the increase?

This and the spatial analysis below are retrospective checks on the
saved outputs. Let $t$ multiply each grid's own optimal trace increment.
For either linear diagnostic let $q$ denote its baseline and $d$ the
change observed at $t=1$. At fixed geometry its mean square is

$$
P_N(t)=\langle q,q\rangle_V+2t\langle q,d\rangle_V+
t^2\langle d,d\rangle_V
$$

using weights normalized by total volume. Write $P_{16}-P_8=a+bt+ct^2$.
All four measured values of $c$ are positive. Their minima
$a-b^2/(4c)$ are also positive.

<!-- replay: python3 ../irregular_tables.py curl-damping -->

| Potential | Minimum increase in cell-fit mean square | Minimum increase in arithmetic mean square |
| --- | ---: | ---: |
| xy | 0.092754 | 0.083203 |
| xyz | 0.005944 | 0.005659 |

Consequently no common real multiplier repairs either linear diagnostic
on these measured directions, even allowing extrapolation. For xy,
even the smallest possible 16³ cell-fit RMS exceeds the original 8³
value by 0.02096. These statements concern the measured lines in field
space. Other directions, repeated steps and the nonlinear limiter are
outside the quadratic argument.

## Where the increase occurs

Partition the volume-weighted mean-square change in two separate ways.
The first counts cells with centroids in the prescribed cutoff transition
$0.2<r<0.35$ about the box center. The second uses an orthonormal discrete
Fourier transform of $\sqrt{V_i/\sum V}\,q_i$ in the stored row-major
generator index order. Parseval gives the original mean square. At 16³,
sum power where **any** index frequency has magnitude greater than 4,
beyond the 8³ Nyquist range. The table divides each contribution by
the total 16³ minus 8³ mean square for the arithmetic diagnostic.

<!-- replay: python3 ../irregular_tables.py curl-growth -->

| Field | xy transition | xyz transition | xy beyond coarse range | xyz beyond coarse range |
| --- | ---: | ---: | ---: | ---: |
| Analytic cell average | 84.2% | 100.0% | 119.5% | 170.7% |
| Original cubic | 78.6% | 73.8% | 99.6% | 108.6% |
| Corrected cubic | 61.1% | 59.5% | 83.4% | 91.9% |

The partitions overlap. Values above 100% mean the complementary
contribution fell. For the analytic cell averages this happens in the
coarse frequency range for **all six** diagnostic and potential pairs.
The new fine-scale content therefore accounts for the increase even
with the independently integrated field. The index representation
includes jitter, volume weighting and possible aliasing on the coarse
mesh. These data cannot uniquely separate those effects from physical
structure in the cutoff.

## Reproduce

The protocol was pinned at `08919c5b`. Slurm job 7212 built the
unchanged Rust example from that source. At `b256c778`, job 7219
passed five controls and array 7220 ran four independent one-core
cases, each with a 4 GiB limit and one native thread. Job 7242 packed
the four case receipts and corrected binary records. Job 7245 at
`382da989` independently recomputed the field errors, all RMS values
and the post-run decompositions. The environment used Rust 1.85.1,
Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3 on x86-64 Linux. The
original geometry digest is checked byte for byte.

From the repository root in an allocated worker, the saved-output
review uses the three existing archive digests in `replay.py` and
`review.py`. It requires no Rust rebuild.

```sh
export PYTHONPATH="$PWD/reana" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
d=benchmarks/m2/irregular-curl
python3 -B "$d/test_trace_step.py"
python3 -B "$d/test_review.py"
python3 -B "$d/review.py" "$d/observations.tar.gz" > reproduced.json
cmp "$d/review.json" reproduced.json
```

To regenerate a case, build once with
`cargo build --release --locked -p mhd-vector-pot --example m2c-curl-profiles`.
After the controls pass, use the same environment in a separate worker
for each pair of `xy` or `xyz` and `8` or `16`. For example,

```sh
python3 -B "$d/replay.py" target/release/examples/m2c-curl-profiles xy 8 xy-n8
```

Each case creates a new directory. Archive its `result.json` and
`step-native.bin` under the four case directory names (`xy-n8`,
`xy-n16`, `xyz-n8` and `xyz-n16`) for a fresh review. Executable
hashes and archive metadata may differ across builds.
