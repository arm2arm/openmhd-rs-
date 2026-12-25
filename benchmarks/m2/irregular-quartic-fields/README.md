# Quartic shared traces on localized magnetic fields

**The first refinement failed.** The [fixed quartic weights](../irregular-quartic/README.md)
raised all three raw divergence RMS values relative to cubic on both
16³ fields. All six quartic RMS sequences increased from 8³ to 16³.
The [registered comparison](PROTOCOL.md) stopped there. No finer or
moving case followed, and no default or acceptance criterion changed.

## Magnetic accuracy

The fields use the original seed-1 periodic Voronoi meshes, shared
Stokes exchanges and imposed mean. Relative L1 divides the
volume-weighted magnetic vector error by the L1 of the analytic
cell-average fluctuation. The last two columns give physical error
differences and the integration uncertainty on each difference in
code units. A positive change means quartic had the larger error.

<!-- replay: python3 ../irregular_tables.py quartic-error -->

| Potential | Grid | Cubic L1 | Quartic L1 | Physical L1 change | Uncertainty bound |
| --- | --- | ---: | ---: | ---: | ---: |
| xy | 8³ | 49.9139% | 50.8955% | +1.47789e−3 | 4.75e−10 |
| xy | 16³ | 19.0954% | 19.0763% | −3.31748e−5 | 4.81e−10 |
| xyz | 8³ | 53.1833% | 53.9673% | +3.15130e−4 | 4.54e−10 |
| xyz | 16³ | 20.4265% | 20.4333% | +3.21499e−6 | 4.49e−10 |

The sole improvement occurred for xy at 16³. All four differences
exceeded their uncertainty bounds. Adjacent physical L1 orders rose
from 1.182 to 1.211 for xy and from 1.150 to 1.170 for xyz. Larger
coarse errors contribute to both increases. The original three-level
order threshold of 1.8 and finest relative limit of 0.1 remain
unevaluated here.

## Independent divergence

Each pair lists **cubic → quartic** dimensional RMS. The same Rust
[diagnostics](../../../crates/mhd-vector-pot/src/operators3.rs) evaluated
both delivered fields, including fresh limiting in each case.

<!-- replay: python3 ../irregular_tables.py quartic-divergence -->

| Potential | Grid | Cell least squares | Arithmetic face | Limited face |
| --- | --- | ---: | ---: | ---: |
| xy | 8³ | 0.33220 → 0.32877 | 0.38046 → 0.37730 | 0.41228 → 0.40851 |
| xy | 16³ | 0.61192 → 0.61606 | 0.73640 → 0.74169 | 0.85409 → 0.86533 |
| xyz | 8³ | 0.09216 → 0.09118 | 0.10686 → 0.10617 | 0.15508 → 0.15596 |
| xyz | 16³ | 0.16157 → 0.16316 | 0.20204 → 0.20401 | 0.23202 → 0.23583 |

Both weight digests matched the geometry audit. The maximum cellwise
difference from the original cubic fields and diagnostics was below
$2.08\times10^{-14}$ of the field scale. Scaled mean errors, paired
Stokes budgets and absolute signed arithmetic means were below
$10^{-17}$. The independent arithmetic-face replay agreed within
$6.53\times10^{-15}$ scaled. Reproducing quartic polynomials on the
polygons therefore did not resolve this localized divergence failure.

## Evidence and replay

[Raw control and candidate arrays](observations.tar.gz) ·
[Full measurements and verdicts](review.json)

Protocol `a4f3044b` preceded the comparisons. Slurm job 7326 at
`e28f7b07` passed both geometry receipt checks, five moment controls
and three Stokes exchange controls. Array 7327 ran four independent
single-threaded cases with at most two concurrent and 3 GiB per case.
Job 7333 at `eff42795` rechecked all twelve archived members and
recomputed the errors and diagnostics from the original native
responses. Its submission connection dropped. The completed original
job and its output digests were recovered without a repeated case.

Use the same Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3 environment
as the geometry audit on x86-64 Linux. To replay the archived arrays
from the repository root in an allocated worker,

```sh
set -eu
g=benchmarks/m2/irregular-quartic
d=benchmarks/m2/irregular-quartic-fields
export PYTHONPATH="$PWD/reana:$PWD/$g" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B "$g/check_evidence.py"
python3 -B "$g/test_moments.py"
python3 -B "$d/test_fields.py"
python3 -B "$d/review.py" "$d/observations.tar.gz" reproduced.json
cmp "$d/review.json" reproduced.json
```

To regenerate a case, use Rust 1.85.1 to build the
[support exporter](../irregular-quartic/README.md#checks-and-reproducibility)
and `cargo build --release --locked -p mhd-vector-pot --example m2c-curl-profiles`.
After the controls pass, run each family and grid pair in its own
worker with the environment above and a fresh output directory.
For example,

```sh
python3 -B "$d/run_case.py" "$work/support" target/release/examples/m2c-curl-profiles xy 8 xy-n8
```

For a new review, archive only `result.json`, `cubic-native.bin` and
`quartic-native.bin` from each of `xy-n8`, `xy-n16`, `xyz-n8`
and `xyz-n16` under their original relative names. Executable and
archive hashes can differ across builds.
