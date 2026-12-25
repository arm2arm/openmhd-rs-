# Quartic polygon averages on the original irregular supports

The [geometry audit](PROTOCOL.md) passed for every face on both
seed-1 meshes. One scalar trace row shared between the two cells can
reproduce the 35 local monomials through total degree four using the
union of the two existing 2.5-width cubic stencils. The test used the
native periodic image labels and the original clipped polygons.
It did not measure magnetic accuracy, divergence or evolution.

<!-- replay: python3 ../irregular_tables.py quartic-moments -->

| Measurement | [8³](n8.json) | [16³](n16.json) |
| --- | ---: | ---: |
| Shared polygons | 4,067 | 32,229 |
| Crossing periodic images | 843 | 3,372 |
| Distinct lifted samples per polygon | 72–119 | 67–120 |
| Minimum rank | 35 | 35 |
| Minimum normalized QR pivot ratio | 0.0891 | 0.0820 |
| Maximum triangular 1-norm condition number | 191.67 | 208.04 |
| Minimum singular-value ratio | 0.0183 | 0.0173 |
| Largest degree-four defect of cubic row | 1.054 | 1.068 |
| Largest defect through degree four after correction | 1.91e−14 | 2.29e−14 |
| Largest change in lower moments | 8.16e−16 | 6.58e−16 |
| Largest normalized discrepancy under orientation reversal | 3.23e−15 | 4.31e−15 |
| Largest normalized paired-exchange discrepancy | 3.26e−15 | 4.34e−15 |

The minimum Euclidean correction has a cost. On **every** face the
sum of absolute trace weights increased. This sum bounds how much
unit-bounded sample errors can affect the face average before pairing.
The median increase was 12.1% on 8³ and 12.2% on 16³. The largest
increase was 24.7% on 16³. The largest corrected sum was 2.722.
The estimated application roundoff remained below $3.24\times10^{-14}$.
The amplification matters separately from roundoff when the sampled
potential carries spatial error.

## Checks and reproducibility

Protocol `a2d6464d` preceded the audit implementation `9a13d972`.
Slurm job 7298 passed five independent controls and the 8³ gate.
Commit `ccdb3faa` recorded the complete coarse result before job 7301
ran 16³ with the identical executable and audit sources. Each job
used one CPU and a 3 GiB allocation. Both matched the original metric
and third-moment words. The coarse submission connection dropped
after Slurm accepted it. The original job completed with exit code zero
and its original output digest. No replacement job ran.

The reports include per-metric extrema and face indices, median values,
the source and support digests, and a digest over the ordered lifted
keys and corrected weight words. The second report binds the first.
From the repository root, the following command checks both report
identities and re-evaluates the thresholds without external packages.

```sh
python3 -B benchmarks/m2/irregular-quartic/check_evidence.py
```

To recalculate, use Python 3.9.25, NumPy 1.26.4, SciPy 1.11.3 and
Rust 1.85.1 on x86-64 Linux. The geometry digest requires the original
floating-point input words. Use a fresh target directory to identify
the two default-feature libraries. Build once in an allocated worker.

```sh
set -eu
d=benchmarks/m2/irregular-quartic
work=$(mktemp -d)
deps=$work/release/deps
cargo build --target-dir "$work" --release --locked -p moving-mesh -p mhd-io
rustc --edition 2024 -D warnings -O "$d/support.rs" -L "dependency=$deps" \
  --extern moving_mesh="$(echo "$deps"/libmoving_mesh-*.rlib)" \
  --extern mhd_io="$(echo "$deps"/libmhd_io-*.rlib)" -o "$work/support"
export PYTHONPATH="$PWD/reana" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B "$d/test_moments.py"
python3 -B "$d/audit.py" "$work/support" 8 "$work/n8.json"
```

Only after the 8³ report passes, use a separate worker with the same
environment and shared work directory for the matched geometry.

```sh
python3 -B "$d/audit.py" "$work/support" 16 "$work/n16.json" --coarse "$work/n8.json"
```

The optional `--saved` path checks the original native xy input packet
directly. The archived potential samples enter only the digest check.
The reversed-chart SVD uses independently integrated polygon moments.

## Next discriminating comparison

Apply these fixed weights to the existing localized xy and xyz samples
in four independent cases. First reproduce the native cubic control.
Then compare cell-average magnetic L1, all three raw divergence RMS
values, signed face exchange and imposed mean with the original limits.
The fourth-degree improvement could increase resolved small-scale
content and therefore raw divergence. Keep the first-refinement stop.
