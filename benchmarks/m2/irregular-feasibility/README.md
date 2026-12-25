# Two linear divergence caps are attainable in the full trace space

**Both 16³ witnesses satisfy the original 8³ cubic cell and arithmetic
RMS caps without increasing physical magnetic L1 error.** Both miss the
separate nonlinear limited-face cap. These are explicit static fields
on the two registered geometries. The construction uses the integrated
analytic target offline. It cannot be used as evidence for a rule that
recovers the field from sampled potential alone.

## Native results

Each pair gives the delivered 16³ RMS and the unmodified 8³ cubic cap,
in code units. The [native observer](../../../crates/mhd-vector-pot/src/operators3.rs)
recomputed all three signed diagnostics including fresh componentwise
limiting. The last column was excluded from the search.

<!-- replay: python3 ../irregular_tables.py feasibility-caps -->

| Potential | Cell LS / cap | Arithmetic / cap | Limited / cap |
| --- | ---: | ---: | ---: |
| xy | 0.31341052 / 0.33219956 | 0.37864488 / 0.38046326 | 0.61606458 / 0.41227839 |
| xyz | 0.07894925 / 0.09216321 | 0.10684874 / 0.10685942 | 0.15585369 / 0.15507676 |

The physical errors use volume-weighted vector norms against the
integrated magnetic averages including the imposed mean. The uncertainty
column bounds the change in each difference due to integration error.

<!-- replay: python3 ../irregular_tables.py feasibility-error -->

| Potential | Original cubic 16³ | Witness 16³ | Difference | Uncertainty |
| --- | ---: | ---: | ---: | ---: |
| xy | 0.03312896938 | 0.03312462751 | −4.342e−6 | 4.81e−10 |
| xyz | 0.00963527004 | 0.00963430650 | −9.635e−7 | 4.49e−10 |

Relative to the integrated analytic fluctuation the errors went from
19.0954% to 19.0929% for xy and from 20.4265% to 20.4244% for xyz.
The small differences suffice to demonstrate feasibility. There is
no claim of minimum error. The signed limited-face excesses are
+0.20378619 for xy and +0.00077693 for xyz. Missing the third cap
in this construction says nothing about whether another witness
could attain it.

## How to verify

[Protocol](PROTOCOL.md) · [xy traces and native record](xy.tar.gz) ·
[xyz traces and native record](xyz.tar.gz) · [Measurement report](review.json)

Each archive holds `traces.bin` with 32,229 little-endian binary64 xyz
triples in the original face order, `witness-native.bin` with the
field and signed responses, and a case manifest. The traces are
**increments** to the original cubic reconstruction. The [verifier](verify_witness.py)
replays every paired Stokes exchange, checks the exact field and input
bytes, independently evaluates all three operators and sums the physical
budgets. The largest scaled sparse or re-limited diagnostic difference
was below 8.71e−15. Scaled paired budgets were below 2.09e−20,
scaled magnetic mean errors below 4.60e−19 for the witnesses and
absolute scaled signed face sums below 4.32e−18.

Protocol `d029fa5e` preceded the [single search per family](feasibility.py)
at `2a2ac2a3`. Slurm preflight 7469 passed eleven controls. Array
7470 used two independent jobs with one CPU and 4 GiB each. Starting at
zero took seven iterations for xy and eleven for xyz. Decisions depend
on the delivered traces and native observations. Job 7481 at `3547e1c3`
passed twelve controls including damaged-trace rejection and reproduced
both observations byte for byte with the original Rust 1.85.1 observer
from `08919c5b`. Replay uses Python 3.9.25, NumPy 1.26.4 and SciPy
1.11.3 on x86-64 Linux.

Run from the repository root in an allocated worker.

```sh
set -eu
d=benchmarks/m2/irregular-feasibility
j=benchmarks/m2/irregular-joint-trace
export PYTHONPATH="$PWD/reana:$PWD/$j"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
python3 -B "$j/test_joint.py" -v
python3 -B "$j/test_review.py" -v
python3 -B "$d/test_feasibility.py" -v
python3 -B "$d/verify_witness.py" "$d" > reproduced.json
cmp "$d/review.json" reproduced.json
```

To repeat the observer, build `cargo build --release --locked -p mhd-vector-pot --example m2c-curl-profiles`
and add `--program target/release/examples/m2c-curl-profiles` to the
verification command. To repeat the search after preflight, use one
separate job per family (xy and xyz) with an empty output path.

```sh
python3 -B "$d/run_witness.py" target/release/examples/m2c-curl-profiles "$family" "$family"
```

The 8³ values are comparison limits, not outputs of this method on a
coarser grid. No field-order, convergence, moving-mesh or acceptance
decision follows.
