# Why the initial magnetic divergence rises from 8³ to 16³

14 December 2026 UTC · [Protocol](PLAN.md) · [REANA runs, checksums and toolchain](../../../../../../tests/reference/m3_moving_owners/628eb9b642/checks.json) · [Two-node scaling](../README.md)

**The increase is present before the first timestep.** The initialized
field is closer to the analytic solution at 16³ than at 8³, yet its
three discrete divergence estimates increase. MPI transport, changes
of owner and timestep evolution are unnecessary to produce this ordering.
The two finer controls reverse it again. The limited divergence on
32³ is still slightly higher than on 8³.

The [diagnostic](../../../../../../crates/mhd-vector-pot/examples/moving-wave-initial.rs)
uses the same travelling wave, initial regular mesh and projected field
as the [moving-bin fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs).
All entries are cell RMS values in code units. The first column of
errors uses the Euclidean norm of the difference from the exact magnetic
volume average. The next four use the absolute divergence in field
units per unit length. The least-squares trace and the arithmetic face
mean agree to the precision shown in the centered columns.

| Grid | Field error | Centered, exact means | Centered, initialized | Limited, exact means | Limited, initialized |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8³ | 0.0166660 | 0.2251825 | 0.0493813 | 0.2425769 | 0.0843404 |
| 16³ | 0.0020112 | 0.0989775 | 0.0599459 | 0.1360386 | 0.1473239 |
| 24³ | 0.0004932 | 0.0486748 | 0.0380443 | 0.1053965 | 0.1079729 |
| 32³ | 0.0001707 | 0.0283602 | 0.0245448 | 0.0838212 | 0.0844274 |

## Independent check

On a periodic unit cube, averaging the harmonic with wave vector
$k=(1,2,3)$ over each cell multiplies its amplitude by
$S=\prod_j \sin(\pi k_j/N)/(\pi k_j/N)$. For these cubic cells the
symbol of the centered derivative is $i q_j$, with
$q_j=N\sin(2\pi k_j/N)$. The two transverse polarization vectors
span the plane normal to $k$. Their combined contribution to the RMS
of the divergence on the exact cell means is
$0.1 S\,\lVert q\times k\rVert/(\sqrt{2}\,\lVert k\rVert)$.
At finite spacing $q$ need not point along $k$, so even the exact
magnetic means yield nonzero discrete divergence. Limiting is nonlinear
and has no such prediction here.

Both centered estimates on the exact averages agreed with this
[Fourier calculation](check_initial.py) within 9.5e-16. The largest
absolute signed volume integral over the 24 measurements was below
6.11e-16 and the maximum mean-field component error was below 3.70e-14.
The registered bound for each check was 2e-12. Density and pressure
were positive. A small global integral can coexist with large local
errors.

At 8³ the initialized field gives only 22% of the centered divergence
of the exact cell means. At 16³ the fraction is 61%. This coarse-grid
suppression explains why smaller field error need not give a smaller
divergence estimate. A common-time study on moving cells is still
needed to measure the additional error during evolution. No physical
threshold or solver setting changed.

## Reproduction

REANA built revision `628eb9b642` once with Rust 1.85.1. The 8³ and
16³ controls each used four workers, followed by separate 24³ and 32³
jobs with eight workers each. All used the same executable. The
[tests](test_initial.py) independently difference sampled phase classes,
check the four receipts and reject damaged data. Run from the repository root.

```sh
d=benchmarks/m4/moving-bins/owners/scaling/initial
python3 -B "$d/test_initial.py" -v
cargo build --locked --release -p mhd-vector-pot --example moving-wave-initial
# Run once per (N, workers) pair on a worker with that CPU allocation.
N=8
workers=4
target/release/examples/moving-wave-initial "$N" "$workers" > "wave-$N.txt"
python3 -B "$d/check_initial.py" "$N" "wave-$N.txt"
```
