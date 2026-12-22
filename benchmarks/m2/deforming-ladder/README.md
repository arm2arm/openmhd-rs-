# Waves on deforming and irregular cells

The plan, the criteria and one amendment are in [PROTOCOL.md](PROTOCOL.md).
Results as of 22 December 2026. **C02 is not passed.** No family has a 64³
period yet.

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

## C2: 8³ to 32³ from the second build

Magnetic error in units of the wave amplitude after one period, and the order
between grids. `sampled` is deforming motion on uniform steps. Source
`0516cf65`, executable SHA-256 `5c819515…`.

| Wave | Sites | Motion | 8³ | 16³ | 32³ | 8³→16³ | 16³→32³ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| standing | regular | fixed | 39.30% | 9.93% | 1.35% | 1.98 | 2.88 |
| standing | regular | rigid | 65.01% | 35.30% | 5.82% | 0.88 | 2.60 |
| standing | regular | sampled | 41.34% | 11.72% | 1.61% | 1.82 | 2.86 |
| standing | displaced | fixed | 41.06% | 12.62% | 1.80% | 1.70 | 2.81 |
| standing | displaced | rigid | 67.17% | 47.51% | 9.08% | 0.50 | 2.39 |
| standing | displaced | sampled | 42.58% | 13.87% | 52/64 | 1.62 | – |
| travelling | regular | fixed | 70.32% | 43.24% | 7.62% | 0.70 | 2.51 |
| travelling | regular | rigid | 71.08% | 54.66% | 10.75% | 0.38 | 2.35 |
| travelling | regular | sampled | 70.58% | 46.17% | 8.35% | 0.61 | 2.47 |
| travelling | displaced | fixed | 70.61% | 51.98% | 10.11% | 0.44 | 2.36 |
| travelling | displaced | rigid | 69.52% | 64.04% | 14.31% | 0.12 | 2.16 |
| travelling | displaced | sampled | 70.63% | 52.13% | 52/64 | 0.44 | – |

34 periods finished, with positive states and solver residuals up to 1.0e−11.
Their 8³ and 16³ errors agree with the first build to all printed digits. On
regular 32³ cells deformation adds 0.3 and 0.7 percentage points to the error
of the fixed mesh. Between 16³ and 32³ every finished family converges faster
than the required order of 1.8. The gate needs that order on 16³–64³.

**Two mesh failures, both fixed.** The displaced `sampled` waves stopped at
52 of 64 intervals, when a site first drifted across the lower box face. On
regular `sampled` cells the volume defect grew to 9.9e−13, just inside the limit
of 1e−12, so 64³ would probably have stopped too. The second amendment
describes both changes. The displaced 32³ mesh now passes the whole period in
`path`. In a test on regular 32³ cells a second solve reduced the defect from
8.7e−13 to 2.7e−17.

**Known risk.** The displaced rigid travelling wave is again the worst family,
with 14.31% at 32³. It was projected at 2.1–3.3% for 64³ before this work. The
qualified regular family fell 7.6 times from 32³ to 64³. The same factor here
would give 1.9%, but this family has converged more slowly so far.

The matrix restarts from 8³ with the build of the second amendment.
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
