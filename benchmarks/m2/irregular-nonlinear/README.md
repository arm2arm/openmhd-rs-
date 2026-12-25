# All three divergence caps are attainable with unrestricted vector traces

**Both offline 16³ witnesses fall below all three original 8³ cubic
RMS values and retain the cubic 16³ physical L1 accuracy.** They also
introduce a nonphysical vertical magnetic perturbation. The largest
deviation from $B_z=0.4$ reaches **0.12066** for xy. These examples
show feasibility in the full vector trace space. The construction
requires an independently integrated target, and the coarse limits
come from a different field construction. No solver, refinement order
or physical acceptance decision follows.

## Native results

The [unchanged Rust observer](../../../crates/mhd-vector-pot/src/operators3.rs)
recomputed all three signed diagnostics on the delivered fields with
fresh componentwise limiting. Each pair reports **16³ RMS / original
8³ cap** in code units using actual Voronoi volumes.

<!-- replay: python3 ../irregular_tables.py nonlinear-caps -->

| Potential | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| xy | 0.29930227 / 0.33219956 | 0.36216214 / 0.38046326 | 0.41031065 / 0.41227839 |
| xyz | 0.08345510 / 0.09216321 | 0.10682243 / 0.10685942 | 0.13140864 / 0.15507676 |

Magnetic errors use the volume-weighted vector L1 against the integrated
magnetic field, including the imposed mean. The uncertainty allowance
includes both terms of the physical difference.

<!-- replay: python3 ../irregular_tables.py nonlinear-error -->

| Potential | Cubic 16³ | Witness 16³ | Difference | Uncertainty allowance |
| --- | ---: | ---: | ---: | ---: |
| xy | 0.03312896938 | 0.03312024866 | −8.721e−6 | 4.81e−10 |
| xyz | 0.00963527004 | 0.00963430651 | −9.635e−7 | 4.49e−10 |

The resulting errors relative to the integrated analytic fluctuations
are 19.0904% and 20.4244%. No claim of minimum error is made.

## Additional vertical field

Both prescribed potentials have only a z component. Their continuum
curl therefore has zero z component, and the original shared cubic
profiles give exactly the imposed $B_z=0.4$ at every cell. Allowing
three trace components can redistribute magnetic error into z while
retaining a comparable total vector error.

<!-- replay: python3 ../irregular_tables.py nonlinear-vertical -->

| Potential | Field | Volume RMS of $B_z-0.4$ | Maximum absolute deviation |
| --- | --- | ---: | ---: |
| xy | Original cubic | 0 | 0 |
| xy | Witness | 0.01423566 | 0.12066126 |
| xyz | Original cubic | 0 | 0 |
| xyz | Witness | 0.00374057 | 0.02656846 |

These values come from the original cubic array and the exact delivered
native field words on the same cells. The [review](review.json) records
the SHA-256 of each little-endian z column under `z_component`. The
vertical component is supplementary. These fields cannot establish
whether traces restricted to the physically prescribed component
would also succeed.

## Controls and reproducibility

[Protocol](PROTOCOL.md) · [Active limiter derivative](nonlinear.py) ·
[xy archive](xy.tar.gz) · [xyz archive](xyz.tar.gz) · [Verifier](verify_nonlinear.py)

Protocol `6e8d8fec` preceded the two searches at `1bb3cbc1`.
Each began at zero increments, independently of the [two-linear
comparison](../irregular-feasibility/). The search recomputes the
limiter on every trial. Directional tests exercise its derivative
on unchanged active branches. Separate tests check the convention
at tied extrema, tied faces and zero extrapolations. The branch
choices do not imply differentiability at switches.

Slurm job 7487 passed sixteen preflight checks. Array 7488 ran one
single-threaded job per family with 4 GiB each. Searches took eleven
iterations for xy and ten for xyz. The nonlinear objective can admit
local minima. The decisions use the explicit traces, unsmoothed L1
and observed signed responses. Job 7490 at `cc972ee2` passed
seventeen controls and reproduced both delivered fields and native
outputs byte for byte. The largest scaled discrepancy against the
independently evaluated limited response was below 8.24e−15. Scaled
pairing budgets were below 3.69e−20, mean errors below 2.09e−18 and
absolute signed face means below 7.71e−18.

The two archives use the [same format](../irregular-feasibility/README.md#how-to-verify)
with one increment triple per face, a native output and a manifest.
From an allocated worker at the repository root with Python 3.9.25,
NumPy 1.26.4 and SciPy 1.11.3 on x86-64 Linux,

```sh
set -eu
d=benchmarks/m2/irregular-nonlinear
p=benchmarks/m2/irregular-feasibility
j=benchmarks/m2/irregular-joint-trace
export PYTHONPATH="$PWD/reana:$PWD/$j:$PWD/$p"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
python3 -B "$j/test_joint.py" -v
python3 -B "$j/test_review.py" -v
python3 -B "$p/test_feasibility.py" -v
python3 -B "$d/test_nonlinear.py" -v
python3 -B "$d/verify_nonlinear.py" "$d" > reproduced.json
cmp "$d/review.json" reproduced.json
```

To repeat the observation with Rust 1.85.1, build
`cargo build --release --locked -p mhd-vector-pot --example m2c-curl-profiles`
and add `--program target/release/examples/m2c-curl-profiles` to the
verification command. The archived runs reused the observer from
`08919c5b`. To regenerate the witnesses, use a separate job after
preflight for each `family` (xy and xyz) with a new output directory.

```sh
python3 -B "$d/run_nonlinear.py" target/release/examples/m2c-curl-profiles "$family" "$family"
```
