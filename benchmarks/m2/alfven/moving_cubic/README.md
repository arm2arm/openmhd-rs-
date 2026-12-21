# A fixed cubic curl at the B01 opening and W108

**The 2.5-width cubic curl recovers 63.01% of the magnetic mode from
exact point potentials at W108. The standing wave in the saved potential
is already too weak to recover this way. The travelling wave retains a
large phase error.** All three raw divergence diagnostics increase with
the cubic curl. This rules out adoption on the present evidence.

This comparison uses the same twelve 8³ snapshots as the
[four-width study](../moving_modes/README.md), covering the start and
84.375% of a period for each wave and each of three frames. The
`shared cubic-compact-metric` profile fits a free cubic polynomial at
each volume centroid. It averages both traces over each shared polygon
and scatters a single oriented Stokes flux with opposite signs.
The test holds the cells and gas integrals fixed. It does not evolve
the alternative field.

## How much of the mode is recoverable?

The reference potential $A_*$ is a point sample at the volume centroid.
The magnetic target $T$ is the analytic average over the moving cell.
Magnetic L1 is the volume-weighted vector error divided by the point
amplitude 0.1. The fitted gain and residual RMS use the transverse
energy of $T-G$, where $G=(1,2,3)/\sqrt{14}$ is the uniform guide.
Phases use the [original convention](../diagnose_harmonic.py).
The table gives rest-frame values rounded to the shown precision.
The exact rows replace stored $A$ by $A_*$ on the same cells.

| Time and cubic input | L1 | Gain | Phase in radians | Relative residual RMS |
| --- | ---: | ---: | ---: | ---: |
| Opening, either input and wave | 25.38379% | 0.636080 | 0 | 0.060715 |
| W108 standing, exact | 25.78850% | 0.630105 | 0 | 0.059354 |
| W108 standing, stored | 68.96361% | 0.019341 | −1.6470 | 0.019029 |
| W108 travelling, exact | 25.78855% | 0.630105 | 0 | 0.059358 |
| W108 travelling, stored | 63.03154% | 0.528351 | +1.1362 | 0.088215 |

The active four-width control gives 69.25675% L1 at the opening.
Using $A_*$ at W108 it gives 69.29851% with reversed phase and
gain 0.006533. On $A$ it gives 68.84906% standing and 69.01361%
travelling. Changing the curl therefore improves the response to a
clean input on both geometries. On stored samples it slightly
worsens the standing error and improves the travelling error.

At W108 the [centered potential](../moving_modes/README.md#amplitude-phase-and-spatial-residual)
has gain 0.03019 standing and 0.83780 travelling. The cubic field
inherits this difference. The travelling phase of +1.1362 radians
is close to the potential phase of +1.1342. Its squared phase error
is 0.61175 of target power, compared with 0.22245 from gain loss.
The standing squared gain loss is 0.96169. The phase of such a weak
mode is a poor speed estimate.

## Signed error budget

With $C$ the independent cubic curl and $B$ the native cubic reply,
form $s=G+CA_*-T$, $p=C(A-A_*)$ and $r=B-(G+CA)$. The signed L1
terms are volume averages projected on the cellwise total error
direction, in percentage points of 0.1. The squared terms use $0.1^2$
as the denominator. The signs show that the change in the potential
reinforces the spatial error on both waves.

| W108 rest | Signed spatial | Signed potential | Spatial squared | Potential squared | $2\langle s,p\rangle$ | Total squared |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standing | 25.45697 | 43.50663 | 0.06653912 | 0.19117738 | 0.21813989 | 0.47585638 |
| Travelling | 21.70759 | 41.32395 | 0.06653934 | 0.19174404 | 0.14091184 | 0.39919521 |

The [full budgets](records/verification.json) include the replay term,
both cross terms with $r$, the vector L1 of each component and the
magnetic mean for each case. The signed diagnostics are archived by
cell, including the complete nonlinear limitation for each input.

## Raw divergence blocks adoption

The volume-weighted RMS has units of field per box length.
Each entry is the maximum over the three frames. The limited-face
column uses a fresh limiter for each input. The W108 four-width
exact controls and the
analytic target values are from the
[original replay](../moving_modes/README.md#raw-divergence-at-w108).

| Wave, field and input | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| Opening, four-width | 0.00169240 | 0.00169240 | 0.00189492 |
| Opening, cubic | 0.112838 | 0.112838 | 0.103500 |
| Standing, four-width stored | 0.00007490 | 0.00007308 | 0.00025887 |
| Standing, cubic stored | 0.00399436 | 0.00421219 | 0.00372460 |
| Standing, four-width exact | 0.00141088 | 0.00147059 | 0.00164213 |
| Standing, cubic exact | 0.09205472 | 0.09692645 | 0.09433237 |
| Standing, analytic averages | 0.190250 | 0.198825 | 0.216017 |
| Travelling, four-width stored | 0.00123508 | 0.00127136 | 0.00151973 |
| Travelling, cubic stored | 0.07984480 | 0.08391970 | 0.08367801 |
| Travelling, four-width exact | 0.00141078 | 0.00147059 | 0.00164468 |
| Travelling, cubic exact | 0.09204460 | 0.09692533 | 0.09448829 |
| Travelling, analytic averages | 0.190231 | 0.198824 | 0.216811 |

The exact averages have even larger discrete divergence on these
coarse cells. This does not relax any gate. For the cubic fields, the
largest normalized mean drift was below 2.58e−15. At fixed mass,
momentum and energy the minimum pressure remained above 0.10037.
Relative to the rest frame, both boosts changed cubic L1 by less than
1e−14, gain by less than 2.86e−14 and phase by less than 7.31e−13
radians. These comparisons concern only instantaneous observations.

A useful next check is to project the
[recorded W40 Heun terms](../cleaning/ADVECTIVE.md) onto the centered
complex potential mode on each accepted interval. Keep the two endpoint
projection functionals separate. For $L_i$ the linear functional on the
potential at endpoint $i$, decompose the change as
$L_1(A_1-A_0)+(L_1-L_0)A_0$. The second term accounts for moving
centroids, changing volumes and the rotating reference. In the first,
weight the guide and scalar source, distortion, electromotive and donor
rates by $\Delta t/2$ at each stage. Add half the old screened increment
and the full predictor screened increment. Check complex
closure before attributing gain or phase changes. W40 alone could
identify local contributions, without establishing the history through
W108. Changing the curl throughout the evolution would also change
the coupled trajectory.

## Replay and provenance

The [protocol](PROTOCOL.md) was registered at `bc1ad886`. Slurm job
7652 at `039e4cf1` verified the seven W108 history prefixes, all twelve
[original snapshots](../moving_modes/records/verification.json) and
20 tests before running the native four-width profile on each stored
potential. Maximum differences from the original simulation were
1.12e−16 per magnetic component and 8.83e−15 per signed divergence.
Each W108 frame required exact dyadic reconstruction of 390, 499 or
517 faces (rest, first boost, second boost) including thin wedges within
larger faces. The remaining faces use the positive oriented triangles
formed from the saved local vertex coordinates and polygon centroid.
All faces enter the component limiter. The smallest certified area was
5.93e−55. The 1.08e−34 value from the earlier
[observer stop](../moving_modes/PROTOCOL.md#observer-correction-after-the-first-stop)
used rounded coordinates. Field agreement tests absolute errors, so it
does not by itself certify relative accuracy for such tiny polygons.

The independent SVD had 81 rows per cell initially and 72–78 at W108.
The largest column-scaled condition number was 5.312 or less. The
minimum distance to the normalized squared radius cutoff exceeded
3.55e−4. The maximum polynomial reproduction error was below 2.18e−14
and the constant gauge residual below 9.77e−15. Direct degree-three
triangle quadrature agreed with both native cubic fields to 2.23e−16
per component. The independent reapplication of all three signed
divergences agreed to 6.67e−15.

The [Rust exporter](../../../../crates/mhd-vector-pot/examples/m2c-curl-profiles.rs)
from job 7212 at `08919c5b` had SHA-256
`f5e3928366e3177c72b3921ef00c581f8dcd0c63cc257bdf35e21e9c4e9e9921`.
Each job verified the read-only source and binary receipts. The
imported metric reader, profiles, operator and three-dimensional
geometry sources are unchanged through `10d5bd29`.
Array 7653 used one CPU and 2 GiB per trajectory with at most two
active. Job 7654 checked all six outputs and ran the independent
replay with Python 3.12.16, NumPy 2.5.5 and SciPy 1.18.1.
Job 7663 repeated the controls and verified the committed replies at
`4fcd204f` in 77 seconds, including the prior physical and gauge histories.

Each `records/*.bin.gz` is a concatenation of six unmodified exporter
replies. For each of W1 opening and W108 final the order is four-width
stored, cubic exact, cubic stored. Replies contain the labels, cell count
and each cell's three magnetic components and three signed diagnostics.
[Verification](records/verification.json) includes the hashes of all
six input messages per path, reply files and original snapshots.
Input hashes require byte-identical metric encoding. Use the recorded
numerical environment for a strict replay. To regenerate the signed
per-cell residual, subtract the independent SVD field plus guide from
the native field in owner order.

From the repository root with Python 3.12, NumPy and SciPy run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
d=benchmarks/m2/alfven
python3 -B "$d/cleaning/test_screen.py" -v
python3 -B "$d/moving_modes/test_measure.py" -v
python3 -B "$d/wave_errors.py" tests/reference/m2c_oblique_wave/b01-errors-w108-20261220 --through 108 --check-prefixes
python3 -B "$d/moving_modes/measure.py"
python3 -B "$d/moving_cubic/test_cubic.py" -v
python3 -B "$d/moving_cubic/probe.py"
```

To collect fresh replies use a new empty directory `OUT` and a release
build of `m2c-curl-profiles` as `PROGRAM`. Run `probe.py --control
--program PROGRAM` before any cubic reply. Then run `probe.py OUT
--collect LABEL --program PROGRAM` for each of the six labels and
`probe.py OUT --record` when they all pass. No simulator run is needed.
