# Why the 8³ B01 wave opens with a large magnetic error

The four-width quadratic fit strongly attenuates this particular
high-frequency mode. At $N=8$ the discrete derivative has only 0.4544%
of the continuum magnitude. Its direction is 176.40° from the physical
wave vector. The independently reconstructed symbol reproduced all
6,144 time-zero cells in the [matched experiment](../split-projection-20261215/README.md).
The largest component differences were below 1.055e−14 for B, 4.470e−15
for A and 2.776e−16 for the analytic cell averages.

The [registered calculation](../../../benchmarks/m2/alfven/SPLIT_SYMBOL.md)
uses exact rational least-squares weights, integrates each side of a
unit square and folds periodic copies before forming the normal
diagonal. For derivative vector $d$ the curl acts on a complex
potential as $C A=i d \times A$. On the plane perpendicular to $d$,
$C^* C$ is $|d|^2 I$. Each screened correction divides the adjoint
residual by $|d|^2+D$, where $D$ is the positive normal diagonal.
The residual parallel to $d$ cannot be removed by this curl. The
unscreened fit would require a potential about 151 times the original
norm on the coarse four-width grid. This is a poor basis for starting
a moving-mesh run.

## Magnetic L1 error as a percentage of the wave amplitude

These are opening-state predictions for the regular Cartesian mesh.
Only the four-width 8³ entries have been checked here against the native
split solver. All projected columns use two ordinary screened corrections.
The [full table](response.json) also includes the two mesh-scaled solves
and the unscreened minimum-L2 fit.

| Cells | Four widths, sampled | Four widths, projected | 2.5 widths, projected | 2.25 widths, projected |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 69.2567% | 68.8079% | 12.9292% | 12.4439% |
| 16³ | 32.9565% | 2.4515% | 1.1944% | 1.1988% |
| 32³ | 3.6230% | 0.2523% | 0.1553% | 0.1528% |
| 64³ | 0.2611% | 0.0298% | 0.0250% | 0.0208% |

Test 2.5 widths first. Its 81 regular samples give more support for
deformation than the 57 at 2.25 widths. Both predictions need checks
on actual moving cells. The larger support could still lose rank or
worsen divergence and gas errors. Keep the four-width solver, original
trajectory and all acceptance thresholds unchanged.

## Independent reproduction

nnewl2 job 4008 ran both Python interpreters at
`2f4eda453abe794be8f824fc142424ccb93e7bae`. The two JSON reports differed by at
most 9.175e−12 in any numeric entry. This archive retains the Python
3.12 report. CI recomputes the symbol and checks the reduced pilot
with a 2e−11 absolute tolerance. The separate stream check requires the
original raw traces or byte-identical copies.

```sh
d=benchmarks/m2/alfven
p=tests/reference/m2c_oblique_wave
python3 -B "$d/test_split_symbol.py" -v
python3 -B "$d/test_split_symbol_archive.py" -v
python3 -B "$d/verify_split_symbol.py" "$RAW" "$p/split-projection-20261215/summary.json" response.json
```

This analysis covers time zero only. The first-step and full-period
comparisons retain their own criteria.
