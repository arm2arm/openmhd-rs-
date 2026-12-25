# How much magnetic error is unavoidable under fixed 8³ divergence limits?

On the original jittered **16³** cells, keeping both linear divergence
RMS values at or below the original **8³ cubic** values requires
relative magnetic L1 error of **at least 8.480% for xy and 7.432% for
xyz**. The measured 16³ cubic errors are 19.10% and 20.43%. These bounds
leave a gap. They establish neither feasibility nor infeasibility for
the unchanged spatial test. They say nothing about the 32³ error limit.

The caps matter. If the coarse comparator is instead the independently
integrated 8³ analytic field, the demonstrated floors fall to 5.283% and
2.890%. A new method with different coarse responses needs its own
comparison. The nonlinear limited-face diagnostic remains a separate gate.

## Conditional lower bounds

L1 uses the actual cell volumes, Euclidean vector errors and the L1 of
the integrated analytic fluctuation as denominator. Each entry is rounded
down to 0.001 percentage point after the reference-uncertainty allowance.
The joint column uses the strongest of the separate and simultaneous
witnesses. The two 8³ rows measure what the cubic caps cost on the coarse
mesh itself.

<!-- replay: python3 ../irregular_tables.py bounds -->

| Grid | Potential | 8³ cap source | Cell fit only | Arithmetic only | Both required |
| --- | --- | --- | ---: | ---: | ---: |
| 8³ | xy | Cubic | 7.730% | 7.347% | 7.738% |
| 8³ | xyz | Cubic | 11.357% | 10.193% | 11.357% |
| 16³ | xy | Cubic | 7.909% | 8.415% | 8.480% |
| 16³ | xyz | Cubic | 6.483% | 7.379% | 7.432% |
| 16³ | xy | Analytic | 4.776% | 5.283% | 5.283% |
| 16³ | xyz | Analytic | 2.007% | 2.890% | 2.890% |

The [protocol](PROTOCOL.md) gives the volume-adjoint inequality. Each
stored scalar test vector supplies a lower bound for **any** delivered
field under the stated caps. There is no assumption of a particular
curl, polynomial order or imposed mean preservation by the candidate.
The optimization only finds test vectors. It supplies no proposed field
and no proof that a lower bound is sharp. For the analytic caps the
simultaneous witness adds no information beyond the arithmetic one.

The calculation uses the real linear maps defined by the stored binary64
coefficients. The largest scaled difference from the saved cubic, analytic
and perturbed native responses was below $8.71\times10^{-15}$. Constant
and linear-fit affine checks were within $1.50\times10^{-14}$ and the
largest scaled transpose defect was below $1.92\times10^{-16}$. The
reference allowance includes the archived cellwise integration
uncertainty. Floating-point verification uses tolerances and provides
no directed-rounding certificate.

## Evidence and replay

[xy results](xy.json) · [xy witnesses](xy.npz) ·
[xyz results](xyz.json) · [xyz witnesses](xyz.npz)

The protocol was pinned at `7fed4dba` and the offline analysis at
`82fbff2d`. Slurm job 7266 compiled the read-only row exporter and
passed four controls. Array 7267 processed xy and xyz separately using
one CPU and 2 GiB each. Both read the saved native metric packets.
Job 7269 regenerated the same metric bytes from the published generator
words, required the original digests and reproduced the JSON byte for
byte from the saved witnesses without optimization. No additional native
resolution or evolution ran. The environment used Rust 1.85.1,
Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3 on x86-64 Linux.

Run from the repository root in an allocated worker. A fresh target
directory keeps the two default-feature libraries unambiguous.

```sh
set -eu
d=benchmarks/m2/irregular-bound
work=$(mktemp -d)
deps=$work/release/deps
cargo build --target-dir "$work" --release --locked -p moving-mesh -p mhd-io
rustc --edition 2024 -D warnings -O "$d/rows.rs" -L "dependency=$deps" \
  --extern moving_mesh="$(echo "$deps"/libmoving_mesh-*.rlib)" \
  --extern mhd_io="$(echo "$deps"/libmhd_io-*.rlib)" -o "$work/rows"
export PYTHONPATH="$PWD/reana" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B "$d/test_dual.py"
for family in xy xyz
do
  python3 -B "$d/study.py" "$work/rows" "$family" --verify "$d/$family.npz" > "$work/$family.json"
  cmp "$d/$family.json" "$work/$family.json"
done
```

Use `--inputs DIR` for saved `DIR/xy-n8/input.bin` and the other three
cases. The cubic moment extension is unnecessary here. Replacing
`--verify` with `--generate` and a fresh output filename repeats the dual
calculation.

## Proposed short test, unexecuted

The original shared-face row averages two cubic polynomial fits. For
each polygon, lift their existing support union into one periodic chart.
Preserve all 20 face moments through degree three and seek the
minimum-norm row correction that also matches the 15 independent quartic
moments. Solve in the null space of the lower moments with scaled
coordinates. This uses only sample locations and polygon integrals.

First check rank, conditioning, row amplification, constant shifts,
orientation reversal and all 35 reproduced moments on the same 8³ and
16³ geometry. Reject unstable or deficient rows. If these checks pass,
a separately registered four-case test could measure the physical L1
and all three original divergence RMS values. A single shared trace keeps
opposite Stokes exchanges paired. Greater polynomial consistency alone
does not ensure decreasing raw divergence on a localized field.
