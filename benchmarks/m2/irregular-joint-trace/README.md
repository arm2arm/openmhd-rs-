# One joint trace step fails the first localized refinement

**All six corrected divergence RMS sequences still increase from 8³
to 16³.** Each RMS fell on each individual mesh, but the magnetic
L1 error rose on all four fields. The [registered screen](PROTOCOL.md)
stopped at 16³. No production change, finer run or evolution followed.

## Measured tradeoff

Each entry gives **archived cubic → one joint step**. Magnetic L1
uses the volume-weighted Euclidean field error divided by the L1 of
the integrated analytic fluctuation. The other columns are raw
dimensional RMS values from the original Rust
[external-field diagnostics](../../../crates/mhd-vector-pot/src/operators3.rs).
These include full nonlinear limiting on each delivered field.

<!-- replay: python3 ../irregular_tables.py joint -->

| Potential | Mesh | Relative L1 | Cell LS | Arithmetic face | Limited face |
| --- | --- | ---: | ---: | ---: | ---: |
| xy | 8³ | 49.91% → 54.05% | 0.33220 → 0.19919 | 0.38046 → 0.22677 | 0.41228 → 0.20726 |
| xy | 16³ | 19.10% → 22.50% | 0.61192 → 0.37722 | 0.73640 → 0.43875 | 0.85409 → 0.48163 |
| xyz | 8³ | 53.18% → 60.01% | 0.09216 → 0.05130 | 0.10686 → 0.05477 | 0.15508 → 0.07928 |
| xyz | 16³ | 20.43% → 23.98% | 0.16157 → 0.09575 | 0.20204 → 0.11701 | 0.23202 → 0.11940 |

The physical L1 increases ranged from 0.0016765 to 0.0062292, against
reference uncertainty allowances below 4.81e−10 on each difference.
Adjacent physical L1 orders fell from 1.182 to 1.060 for xy and from
1.150 to 1.092 for xyz. The original three-level order 1.8 and finest
relative limit 0.1 remain unevaluated in this two-level screen.

The [joint operator](joint.py) uses one shared-face potential increment,
chosen without the analytic target. The line minimum uses the starting
limiter coefficients. The new field changes them. Its limited-face
RMS predictions with those coefficients held fixed were 0.21494 and
0.47440 for xy and 0.07484 and 0.12284 for xyz in increasing grid order.
The actual comparisons above use the re-evaluated coefficients.

## Can a different step length repair the two linear diagnostics?

This retrospective calculation uses the saved signed outputs. No
additional field was generated. Let $q$ denote a linear diagnostic at
the original cubic field and $d$ its change at the registered step.
For any scalar multiplier $t$ of that increment the mean square is

$$
P_N(t)=\langle q,q\rangle_V+2t\langle q,d\rangle_V+
t^2\langle d,d\rangle_V .
$$

Each measured difference $P_{16}-P_8$ has a positive quadratic
coefficient and a positive minimum. Even the separate minimum of
$P_{16}$ exceeds the original $P_8(0)$.

<!-- replay: python3 ../irregular_tables.py joint-step -->

| Potential | Operator | Original coarse RMS | Minimum fine RMS | Minimum common $P_{16}-P_8$ |
| --- | --- | ---: | ---: | ---: |
| xy | Cell LS | 0.33220 | 0.37719 | 0.102442 |
| xy | Arithmetic | 0.38046 | 0.43222 | 0.136840 |
| xyz | Cell LS | 0.09216 | 0.09570 | 0.006525 |
| xyz | Arithmetic | 0.10686 | 0.11465 | 0.009794 |

Consequently a common multiplier cannot reverse either increase, and
changing only the fine multiplier cannot match even the unmodified
coarse values. These conclusions concern the measured directions.
They do not apply to a different correction direction or the nonlinear
limiter.

## Verification

[Native observations](observations.tar.gz) · [Full review](review.json)

Protocol `7b495712` preceded the implementation at `e0c434c2`.
Slurm job 7428 passed five independent controls and array 7429 ran four
single-threaded cases, at most two at once with 3 GiB apiece. The
read-only Rust 1.85.1 observer came from the earlier build at `08919c5b`.
Its baseline diagnostics agreed exactly with the archived cubic data.
The largest scaled difference between the fresh native and independent
Python responses was below 9.80e−15. Absolute scaled signed face sums
and magnetic mean errors were below 1.04e−17. The largest paired
exchange budget was below 1.85e−19. No signed-zero condition is
imposed on the separate cell least-squares trace.

At `f5289e39` job 7446 checked all twelve archive members, repeated
the five controls and two review tests, reproduced the corrected field
words and verified the nonlinear diagnostics and line bounds. The archive
uses Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3 on x86-64 Linux.
The replay requires matching geometry and field bytes. Run in an
allocated worker from the repository root.

```sh
set -eu
d=benchmarks/m2/irregular-joint-trace
export PYTHONPATH="$PWD/reana" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 -B "$d/test_joint.py" -v
python3 -B "$d/test_review.py" -v
python3 -B "$d/review.py" "$d/observations.tar.gz" > reproduced.json
cmp "$d/review.json" reproduced.json
```

To regenerate native outputs, build `cargo build --release --locked -p mhd-vector-pot --example m2c-curl-profiles`.
Run each `family` (xy, xyz) and `n` (8, 16) pair once in a separate
job after the controls, with a new output directory.

```sh
python3 -B "$d/run_case.py" target/release/examples/m2c-curl-profiles \
  "$family" "$n" "$family-n$n"
```

Archive the four directories' `result.json`, `baseline-native.bin`
and `step-native.bin` under their original relative names, then pass
the resulting tarball to `review.py`. Binary and tarball hashes can
differ on a fresh build.
