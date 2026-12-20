# Why accurate face fluxes still leave six failed cell tests

**The new Rust edge integral improved the face flux on all four
fixtures. Both ways of reconstructing the cell field from that
potential lost accuracy against the existing cubic cell curl.** All
six first-refinement divergence trends still fail. Keep the existing
cell field, solver defaults and spatial decision. The new
[edge operator](../../../../crates/mhd-vector-pot/src/operators3/edge_flux.rs)
is a static diagnostic on the periodic unit cube.

## What the original tests measure

The two localized potentials have only a vertical component $A_z$.
Each contains a polynomial ($xy$ or $xyz$) and a smooth radial cutoff.
The cutoff spans radii 0.20 to 0.35, just 1.2 nominal cells at 8³
and 2.4 at 16³. Each field is measured three ways. One diagnostic
fits cell gradients and takes the trace. One averages adjacent cell
fields at each face. One limits slopes before extrapolation to the
face. All report the volume-weighted RMS of local divergence in field
per box length. The registered comparison requires each to fall with
refinement.

Even the [independently integrated cell averages](../../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md#divergence-response-on-the-analytic-samples)
give higher readings in all six comparisons. The
[transition region](../../irregular-curl/README.md#where-the-increase-occurs)
accounts for 78.6% and 73.8% of the increases in arithmetic mean
square on the original cubic fields. The measurements alone cannot
separate the effects of mesh jitter, coarse sampling and aliasing.

Consider the arithmetic diagnostic $D$. Compute its cell residual
from interpolating the exact cell means and subtracting the integrated
normal flux. Then compute the additional residual from the difference
between cubic and exact cell means. The signed vectors add before
taking the RMS. The last column is their volume-weighted inner product
divided by the product of their norms.

| Field | Exact cells RMS | Added error RMS | Combined RMS | Cosine |
| --- | ---: | ---: | ---: | ---: |
| [xy 8³](observed/xy-n8/result.json) | 0.62302 | 0.45732 | 0.38046 | −0.794 |
| [xy 16³](observed/xy-n16/result.json) | 1.20208 | 0.77062 | 0.73640 | −0.808 |
| [xyz 8³](observed/xyz-n8/result.json) | 0.20204 | 0.14235 | 0.10686 | −0.863 |
| [xyz 16³](observed/xyz-n16/result.json) | 0.29117 | 0.17611 | 0.20204 | −0.731 |

The two errors partly cancel on every fixture. For xy at 16³, removing
all cell reconstruction error would raise this diagnostic from 0.73640
to 1.20208. The decomposition reproduced the original arithmetic
values within 1.50e−14 scaled. This linear split applies only to
arithmetic interpolation. The native limiter ran afresh for every
cell field below.

## Which flux crosses a face?

The [earlier control](../README.md) produced two different, locally
balanced fluxes with identical cell averages. The [new test](PROTOCOL.md)
compares each signed face total with a physical reference. Each
shared edge receives
one integral of a continuous blend of cubic potential fits. The
[reference](integrals.py) integrates the prescribed potential along
the edges and independently integrates its analytic curl over the
polygons. No reference field enters the Rust estimator.

The entries are relative L1 errors in integrated fluctuating flux,
summed over all faces and divided by the sum of absolute reference
fluxes. Setting the outer trace to zero gives 100% in every case.
The last column uses analytic cell averages as an extra control.

| Field | New edge integral | Sampled corners | Arithmetic, cubic cells | Arithmetic, exact cells |
| --- | ---: | ---: | ---: | ---: |
| xy 8³ | 68.20% | 80.24% | 71.07% | 51.52% |
| xy 16³ | 29.40% | 59.65% | 36.29% | 25.56% |
| xyz 8³ | 73.97% | 88.89% | 80.43% | 58.21% |
| xyz 16³ | 30.72% | 61.50% | 38.05% | 26.85% |

At 16³ the improvement over the cubic arithmetic flux was 18.99%
for xy and 19.25% for xyz. Maximum scaled local flux imbalance
including the uniform background was below 1.50e−14. The scaled
area-weighted line uncertainty was below 1.63e−11 and the
line-to-surface discrepancy below 9.29e−11. The largest scaled
normal discrepancy on a single polygon was 1.67e−7 or less.
The [face test](observed/verdict.json) passed its comparison
criterion. Absolute physical error is still substantial.

## What field does the cell recover?

A face total describes how much flux crosses the polygon. To recover
a volume average from fluxes one also needs the first moment, which
describes where on the polygon that flux passes. The first
[transfer](TRANSFER.md) puts all flux at the face centroid. This
approximation creates a spurious vertical component of up to
0.03334 times the field scale for the new flux. Even using analytic
fluxes it reaches 0.04306. The [second transfer](MOMENT.md)
integrates the missing moment for the same blended potential and
compares with an independent Stokes cell sum. It removes that
vertical fluctuation. The two sums agree to within 5.45e−16 scaled.

Entries are relative volume L1 errors in the magnetic vector against
the integrated cell averages. The analytic-flux column uses reference
data only to isolate the missing moment.

| Field | Existing cubic | One normal per face | With first moment | One normal, analytic flux |
| --- | ---: | ---: | ---: | ---: |
| xy 8³ | 49.91% | 58.73% | 55.20% | 28.13% |
| xy 16³ | 19.10% | 24.56% | 21.20% | 9.99% |
| xyz 8³ | 53.18% | 62.58% | 58.53% | 25.13% |
| xyz 16³ | 20.43% | 26.63% | 23.24% | 10.61% |

All [constant-normal](observed/transfer.json) and
[first-moment](observed/moment.json) comparisons retain the failed
first refinement. With the first moment included the raw RMS values
are as follows.

| Potential | Cell fit, 8³ → 16³ | Arithmetic, 8³ → 16³ | Limited, 8³ → 16³ |
| --- | ---: | ---: | ---: |
| xy | 0.33072 → 0.64379 | 0.38072 → 0.75976 | 0.43703 → 0.85848 |
| xyz | 0.08920 → 0.15893 | 0.10378 → 0.19884 | 0.15281 → 0.21352 |

The first-moment calculation reproduces the discrete Stokes sum
for the chosen quadrature. Its agreement cannot certify exact
integration of a spatially varying blend. These results rule out
adopting either tested transfer under the registered criteria.
No 32³ run, coupled update or new acceptance followed.

## Evidence and reproduction

On 20 December 2026 UTC, Slurm 7596 built Rust `9e8cf522` after
protocol `5b2e19de`. The five Rust controls passed. The executable
SHA-256 was `7dc8fb5ac014aba706193b56e37bbe38d97895ff6a100744fafc6b76d7f635a0`.
Formatting and strict workspace Clippy passed. Job 7597 ran the locked
release workspace with 1,162 passed, zero failed and ten ignored by
default. Its log SHA-256 was
`b467d519c7b647c5336551050f31a9e1f14259d99b955052515a3a6c89aeb154`.
These runs used six CPU cores and 20 GiB per job in sequence.

At `93d07cac`, job 7608 passed the geometry receipts and 18 Python
controls. Array 7609 ran four cases in 3.25–14.75 s each. Job
7610 reproduced all four results from the saved binary64 face
totals in 15.67 s. The eight-byte little-endian values follow
the original metric packet face order and include the harmonic field.

The transfer protocol at `fcfa6861` preceded `d90dd4ab`. Job 7621
stopped on a shell quoting error before any case. The corrected
launcher checked shell syntax and used the identical source archive.
Jobs 7625–7627 passed the controls, ran four transfers in 2.58–7.18 s
each and recorded the negative verdict. The moment protocol at
`625ee6e5` preceded `93a7f34f`. Jobs 7632–7634 repeated the controls
and evaluated all four first moments in 9.75–78.56 s per case.
The independent Python reconstruction matched the Rust flux within
3.65e−18 scaled. Each array used one CPU and 4 GiB per case with
at most two active cases. Peak case RSS was 250,240 KiB.

Use the [support exporter build](../../irregular-quartic/README.md#checks-and-reproducibility)
with Rust 1.85.1, Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3
on Linux x86-64. From the repository root in an allocated worker,
check the archived flux arrays without rebuilding.

```sh
set -eu
g="$PWD/benchmarks/m2/irregular-quartic"
f="$PWD/benchmarks/m2/irregular-quartic-fields"
d="$PWD/benchmarks/m2/irregular-edge-flux"
a="$d/accuracy"
export PYTHONPATH="$PWD/reana:$g:$f:$d:$a"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
python3 -B "$g/check_evidence.py"
python3 -B "$g/test_moments.py" -v
python3 -B "$f/test_fields.py" -v
python3 -B "$d/test_flux.py" -v
python3 -B "$a/test_accuracy.py" -v
python3 -B -c 'from transfer import controls; controls()'
python3 -B -c 'from moment import controls; controls()'
out=$(mktemp -d)
python3 -B "$a/accuracy.py" "$a/observed" > "$out/replay.json"
cmp "$out/replay.json" "$a/observed/verdict.json"
```

For fresh measurements set `work` to the support build directory.
Build both examples once, then submit one independent worker per
family (xy or xyz) and resolution (8 or 16) with shared empty
output directories and the variables above. The transfer workers
read the committed Rust flux bytes. Compare fresh Rust output with
those bytes before running them.

```sh
cargo build --release --locked -p mhd-vector-pot --example m2c-edge-flux --example m2c-curl-profiles
mkdir "$out/transfer" "$out/moment"
profiles="$PWD/target/release/examples/m2c-curl-profiles"
binary="$PWD/target/release/examples/m2c-edge-flux"
```

```sh
key="$family-n$n"
python3 -B "$a/accuracy.py" "$out" --binary "$binary" --family "$family" --n "$n"
cmp "$out/$key/flux.bin" "$a/observed/$key/flux.bin"
python3 -B "$a/transfer.py" "$out/transfer" --profiles "$profiles" --family "$family" --n "$n"
python3 -B "$a/moment.py" "$out/moment" --support "$work/support" --profiles "$profiles" --family "$family" --n "$n"
```

Once all workers finish, reduce the four cases together.

```sh
python3 -B "$a/accuracy.py" "$out" > "$out/verdict.json"
cmp "$out/verdict.json" "$a/observed/verdict.json"
python3 -B "$a/transfer.py" "$out/transfer" > "$out/transfer.json"
cmp "$out/transfer.json" "$a/observed/transfer.json"
python3 -B "$a/moment.py" "$out/moment" > "$out/moment.json"
cmp "$out/moment.json" "$a/observed/moment.json"
```
