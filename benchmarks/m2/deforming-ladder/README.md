# Waves on deforming and irregular cells

**26 December 2026.** [The completed C4 matrix](c4/README.md) passes all twelve
families. The eight fixed and rigid families also pass in C3, as required.
The [paired divergence report](c4/DIVERGENCE.md) retains the older raw failures.
See [PROTOCOL.md](PROTOCOL.md) for the criteria and amendments. The earlier
campaigns and their stops are recorded below.

## C1: uniform steps instead of certified contacts — passed

Largest difference in any component from the certified branch. The limit at
b = 3 is 1e−4.

| Case | Interval | b = 3 | b = 4 |
| --- | --- | ---: | ---: |
| standing, regular 8³ | T/16 | 1.8e−5 | 1.3e−5 |
| travelling, regular 8³ | T/16 | 8.0e−6 | 3.7e−6 |
| standing, displaced 8³ | T/16 | 5.5e−6 | 1.6e−6 |
| travelling, displaced 8³ | T/16 | 7.7e−6 | 1.9e−6 |
| standing, displaced 16³ | T/32 | 2.0e−6 | 1.2e−6 |

The largest difference falls from b = 3 to b = 4 in every case. One single
component does not: in the regular standing case the last one reported rises
from 3.10e−6 to 3.38e−6. Over a full period on regular 16³ cells the magnetic
errors are 11.72392% (certified) and 11.72389% (uniform steps).

## C2 and C3: the matrix from one executable

Magnetic error in units of the wave amplitude after one period, and the order
between grids. `sampled` is deforming motion on uniform steps. `k/128` counts
the finished macro intervals of a run that did not end. Source `a11d0bfb`,
executable SHA-256 `fb8c264f…`.

<!-- replay: python3 table.py errors -->

| Wave | Sites | Motion | 8³ | 16³ | 32³ | 64³ | 8³→16³ | 16³→32³ | 32³→64³ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| standing | regular | fixed | 39.30% | 9.93% | 1.35% | 0.17% | 1.98 | 2.88 | 2.99 |
| standing | regular | rigid | 65.01% | 35.30% | 5.82% | 0.75% | 0.88 | 2.60 | 2.95 |
| standing | regular | sampled | 41.34% | 11.72% | 1.61% | stopped at 69/128 | 1.82 | 2.86 | – |
| standing | displaced | fixed | 41.06% | 12.62% | 1.80% | 0.24% | 1.70 | 2.81 | 2.91 |
| standing | displaced | rigid | 67.17% | 47.51% | 9.08% | 1.21% | 0.50 | 2.39 | 2.90 |
| standing | displaced | sampled | 42.58% | 13.87% | 2.00% | stopped at 53/128 | 1.62 | 2.79 | – |
| travelling | regular | fixed | 70.32% | 43.24% | 7.62% | 1.00% | 0.70 | 2.51 | 2.93 |
| travelling | regular | rigid | 71.08% | 54.66% | 10.75% | 1.43% | 0.38 | 2.35 | 2.91 |
| travelling | regular | sampled | 70.58% | 46.17% | 8.35% | stopped at 66/128 | 0.61 | 2.47 | – |
| travelling | displaced | fixed | 70.61% | 51.98% | 10.11% | 1.35% | 0.44 | 2.36 | 2.91 |
| travelling | displaced | rigid | 69.52% | 64.04% | 14.31% | 1.96% | 0.12 | 2.16 | 2.87 |
| travelling | displaced | sampled | 70.63% | 52.13% | 10.15% | stopped at 52/128 | 0.44 | 2.36 | – |

The four 64³ runs on deforming cells were cancelled in C3 because C4 alone decides these families. None had failed.

Every finished period keeps positive states, volume defects up to 9.9e−13 and
solver residuals up to 1.2e−11. From 16³ to 32³ all twelve families converge
faster than the required order of 1.8.

The eight fixed and rigid families pass on 16³–64³:

<!-- replay: python3 table.py families -->

| Wave | Sites | Motion | 64³ error | Fitted order | Largest budget error |
| --- | --- | --- | ---: | ---: | ---: |
| standing | regular | fixed | 0.170% | 2.93 | 1.7e−12 |
| standing | regular | rigid | 0.754% | 2.77 | 2.6e−12 |
| travelling | regular | fixed | 0.998% | 2.72 | 5.3e−12 |
| travelling | regular | rigid | 1.433% | 2.63 | 1.6e−12 |
| standing | displaced | fixed | 0.239% | 2.86 | 4.7e−14 |
| standing | displaced | rigid | 1.212% | 2.65 | 3.7e−14 |
| travelling | displaced | fixed | 1.349% | 2.63 | 7.3e−14 |
| travelling | displaced | rigid | 1.958% | 2.52 | 4.5e−14 |

The limits are 2%, 1.8 and 1e−10. All eight also pass the
[paired divergence rule](../paired-divergence/README.md#evolved-waves). The decision
also requires all twelve families in C4.

**Two mesh failures of the second build, both fixed.** The displaced
`sampled` waves stopped at 52 of 64 intervals, when a site first drifted across the lower box face. On
regular `sampled` cells the volume defect grew to 9.9e−13, just inside the limit
of 1e−12, so 64³ would probably have stopped too. The second amendment
describes both changes. The displaced 32³ mesh now passes the whole period in
`path`. In a test on regular 32³ cells a second solve reduced the defect from
8.7e−13 to 2.7e−17.

**Small margin.** The displaced rigid travelling wave is the worst family. It ends at
1.958%, just inside the limit of 2%. On 23 December, 1.9% was expected from the regular
wave.

`table.py` rebuilds both tables from the [measured errors](../paired-divergence/rows/evolved.txt).
The budget errors and the progress of unfinished cases are in [ladder.tsv](ladder.tsv).
`summary.py DIRECTORY` tabulates the logs.

## Speed

| Work | Before | After | Gain |
| --- | ---: | ---: | ---: |
| 8³ displaced, T/16: 112 certified or 8 uniform steps | 49 s | 4.7 s | 10× |
| 32³ displaced, first T/64, 24 threads, same bits | 313.8 s | 288.4 s | 1.09× |
| One solver iteration, 32³, 2 cases × 24 threads | 6.04 ms | 4.36 ms | 1.39× |
| One solver iteration, 32³, 8 cases × 6 threads | 20.3 ms | 14.1 ms | 1.44× |

The solver rows were measured on prototypes of `MeshScaledResidualOnePass`
with 256 rows per block (4.36 ms) and 128 rows per block (14.1 ms). The method
uses 256 at this size. The solver is limited by memory bandwidth, so one case
per processor socket is the best layout: the older build needed 349 s in total
for eight steps of T/1024 on 48 threads over two sockets, and 354 s for eight
steps of T/512 on 24 threads of one.

**Memory allocation.** The cell cutting copies its corners many times. Since 25 December all copies of a corner share one exact point.
The table gives the seconds for the first two of 64 intervals of the standing wave on 32³ `sampled` cells, on one node with two processes of
23 threads. The magnetic errors agree in every printed digit. jemalloc is loaded with `LD_PRELOAD` and is not part of the program.

| Sites | Program | glibc | jemalloc |
| --- | --- | ---: | ---: |
| regular | C4 | 101.2 | 88.4 |
| regular | `main` before the change | 87.1 | 77.8 |
| regular | shared corners | 83.3 | 77.1 |
| displaced | C4 | 184.2 | 171.0 |
| displaced | `main` before the change | 154.6 | 143.8 |
| displaced | shared corners | 147.1 | 142.3 |

Each value is one run. Two repeats of C4 with glibc gave 101.5 s and 183.0 s.

**Where the time goes at 64³.** Seconds for one of the 128 macro intervals, two
cases per node with 24 threads each:

| Sites | Motion | Solver iterations | Time |
| --- | --- | ---: | ---: |
| regular | fixed, rigid | 0 | 36 s |
| regular | sampled | 25,000–30,500 | 1,760–1,960 s |
| displaced | fixed, rigid | 54,400–55,100 | 1,820–2,000 s |
| displaced | sampled | 54,400–55,100 | 2,820–3,070 s |

The iterative solve of the irregular curl takes about 98% of an interval on
displaced fixed cells. Its diagonal preconditioner doubles the iterations with
each refinement. One case on all 48 cores of a node takes 1,728 s instead of
1,936 s. The same interval on a second cluster gave the same state in every
printed digit.
