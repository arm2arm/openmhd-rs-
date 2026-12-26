# A full period of the oblique Alfvén wave on a moving 3D mesh

26 December 2026 · [Registration and amendments](../PROTOCOL.md) · [Earlier matrix](../README.md) · [Divergence results](DIVERGENCE.md)

**C02 passes for all twelve registered wave families.** At 64³ the magnetic error
ranges from 0.170% to 1.958% of the wave. The travelling wave on displaced cells
in rigid motion is closest to the 2% limit. On deforming cells the errors are
0.206% and 0.262% for standing waves, 1.098% and 1.356% for travelling waves.
All 2,880 intervals keep positive states and meet the conservation, volume and
solver bounds. The 44 periods completed in both campaigns have identical printed
field errors at the endpoint. Small differences occur at intermediate times.

The largest paired error at 64³ is 0.2784% and the lowest order of the scaled
difference is 2.441. The largest raw local divergence is 0.00665, for the
arithmetic face operator on the displaced, rigid standing wave. **The older raw
RMS test fails in eight families.** No result here changes that verdict, the
[gauge failures](../../gauge-moving/README.md) or the separate
[nonlinear wave failure](../../flow-mesh/README.md).

The [analytic waves](../../alfven/README.md#fields-and-conserved-quantities) use
ideal MHD in a periodic unit cube, with γ = 5/3, unit permeability and density,
pressure 0.1, wave vector (1, 2, 3), period 1/√14 and perturbation amplitude 0.1.
The error is the volume-weighted L1 difference
of the magnetic cell averages divided by that amplitude. The code uses binary64, a projected
opening, the compact quadratic curl, the mesh-scaled correction and the lattice solver.
The displaced sites use catalogue key 20261122 with offsets up to 0.15 cell widths per
coordinate. Rigid motion at (2, −1, 0.5) is evaluated in the rest frame.
In the table, `sampled` denotes prescribed deformation. Site velocities are
0.05 (sin 2πy, sin 2πz, sin 2πx) at the initial positions. The calculation takes
uniform steps through neighbour changes. It does not certify the lifetime of
every contact or test a mesh driven by the gas.

## Decision rule

Under the second C4 amendment, the eight fixed and rigid families must meet the limits
in both C3 and C4. C4 alone decides the four deforming families. The four unfinished C3
periods and the earlier failed builds remain in the [original record](../README.md).
The fitted order on 16³, 32³ and 64³ must be at least 1.8, the field error at 64³ at most
2%, and the maximum conservation error at most 1e−10. Density and pressure must stay
positive. The last column gives the largest local h|∇·B|/|B| across all three operators
at 64³, with a limit of 0.01. The [paired test](../../paired-divergence/PROTOCOL.md)
also checks refinement, the signed sum and the response to an injected field error.

## Results

<!-- replay: python3 check.py -->

| Wave | Sites | Motion | 8³ | 16³ | 32³ | 64³ | Order | Max budget | Max local divergence |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| standing | regular | fixed | 39.297% | 9.934% | 1.346% | 0.170% | 2.934 | 1.710e-12 | 8.962e-04 |
| standing | regular | rigid | 65.011% | 35.302% | 5.815% | 0.754% | 2.775 | 2.624e-12 | 9.693e-04 |
| standing | regular | sampled | 41.343% | 11.724% | 1.614% | 0.206% | 2.915 | 8.179e-13 | 2.221e-03 |
| standing | displaced | fixed | 41.064% | 12.619% | 1.796% | 0.239% | 2.862 | 6.049e-14 | 6.169e-03 |
| standing | displaced | rigid | 67.168% | 47.511% | 9.077% | 1.212% | 2.646 | 4.737e-14 | 6.650e-03 |
| standing | displaced | sampled | 42.580% | 13.872% | 1.999% | 0.262% | 2.863 | 5.321e-14 | 6.637e-03 |
| travelling | regular | fixed | 70.320% | 43.244% | 7.615% | 0.998% | 2.719 | 5.267e-12 | 8.910e-04 |
| travelling | regular | rigid | 71.079% | 54.659% | 10.747% | 1.433% | 2.627 | 1.602e-12 | 9.666e-04 |
| travelling | regular | sampled | 70.575% | 46.168% | 8.350% | 1.098% | 2.697 | 4.278e-12 | 2.203e-03 |
| travelling | displaced | fixed | 70.613% | 51.975% | 10.108% | 1.349% | 2.634 | 7.957e-14 | 6.111e-03 |
| travelling | displaced | rigid | 69.519% | 64.041% | 14.311% | 1.958% | 2.516 | 6.557e-14 | 6.601e-03 |
| travelling | displaced | sampled | 70.627% | 52.128% | 10.154% | 1.356% | 2.632 | 6.981e-14 | 6.526e-03 |

```text
C3: 44 periods, 4 stopped, 2608 intervals including stops.
C4: 48 periods, 2880 intervals. Minimum density 0.960838, pressure 0.0935465.
C4 maxima: volume 9.972e-13, solve 1.070e-11, budget 5.267e-12, mean 1.573e-12
Max sum of segment budget maxima: C3 5.267e-12, C4 5.267e-12
Largest C3–C4 difference in printed field errors (44 pairs): 0.000e+00
Across 2608 shared intervals including stops, largest absolute differences:
field error: 1.000e-12 (13/2608 printed values differ)
gain: 1.000e-14 (1/2608 printed values differ)
divergence RMS: 0.000e+00 (0/23472 printed values differ)
cell_ls: min scaled order 2.479, max paired at 64³ 0.169%, raw falls in 10/12
face_mean: min scaled order 2.517, max paired at 64³ 0.189%, raw falls in 8/12
face_limited: min scaled order 2.441, max paired at 64³ 0.278%, raw falls in 4/12
Raw RMS fails to fall on at least one operator in 8/12 families.
C3 fixed and rigid: PASS
C4 all families: PASS
C02: PASS
```

## Reproduction

Run `python3 check.py` and `python3 test_check.py` here with the standard library.
The first command requires 48 complete C4 periods, the [44 published C3 endpoints](../../paired-divergence/rows/evolved.txt)
and the four C3 histories up to their [recorded stops](../ladder.tsv). It compares the
nine raw, exact and paired endpoint norms with the corresponding interval histories
and applies the same divergence script to both stages. For the deciding families it
checks positivity, volume closure (1e−12), true solve residual (1e−9) and conservation
at every interval. The second command checks rejection of malformed evidence and an
intermediate budget failure. It also checks that a single excessive local divergence
can fail a family independently of its field error.

The driver measures a normalized change in mass, momentum and energy relative to
the beginning of each invocation. The table shows the largest such printed change.
As a further check across restarts we sum the maximum of each segment in a period
and report the largest sum. The column `start` is the number of intervals completed
at the start of that segment. The `mean` diagnostic appears only in C4.

The C4 executable was built from `0d36366c834db81b661d59707104367d93ada217`,
SHA-256 `d63e7b4cc4a86e13f461467309c117629fd7570b48c69824ca302c7749b84317`.
One example from the MPI driver, on two 48-core nodes, is

```sh
n=64
mpirun -np 4 --map-by ppr:2:node:pe=24 --bind-to core ./moving-wave-mpi \
  standing "$n" jitter sampled lattice "$((2*n))" 3 "$((2*n))" 23 state.bin
mpirun -np 1 ./moving-wave-mpi divergence 12 state.bin
```

The other arguments are `standing` or `travelling`, `regular` or `jitter`, and `fixed`,
`rigid` or `sampled`. Each period has 2N intervals of eight steps. Resumes use the same
executable and a saved checkpoint. The final regular travelling wave on a deforming
mesh reached interval 127 of 128 at a time limit. Its first continuation was
stopped after a node became unresponsive. It produced no new interval and
reported no numerical error. A single node with eight ranks and five workers
per rank resumed the same verified checkpoint with the same executable. The
SHA-256 of the checkpoint at 127 was
`e06e90dc357084706ffa97899003b21aa5616ee900308aaff4b699ec312cadd0`.

To reduce the original logs and endpoint reports again, run
`python3 collect.py LOGS REPORTS OUTPUT`. For this example the two input names are
`standing-jitter-sampled-64.log` and `standing-jitter-sampled-64.txt`.
The reducer removes timings and repeated identical rank records. It saves the scientific
rows as `intervals.tsv.gz` and `evolved.txt`. The full binary states are outside Git.

To reduce C3 use `python3 collect.py --c3 LOGS OUTPUT`. Its source was
`a11d0bfb7d6af5adfd84531faf0a26252edf195b`, executable SHA-256
`fb8c264fde4b7708dc3e6ac5e756e60f0b188add41759b2cc32f243927c6aafe`.
The file `c3-intervals.tsv.gz` retains partial histories as well as complete periods.
