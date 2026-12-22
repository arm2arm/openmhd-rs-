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

## C2: 8³ and 16³ from the first build

Magnetic error in units of the wave amplitude after one period, and the order
between the two grids. `sampled` is deforming motion on uniform steps.

| Wave | Sites | Motion | 8³ | 16³ | Order |
| --- | --- | --- | ---: | ---: | ---: |
| standing | regular | fixed | 39.30% | 9.93% | 1.98 |
| standing | regular | rigid | 65.01% | 35.30% | 0.88 |
| standing | regular | sampled | 41.34% | 11.72% | 1.82 |
| standing | displaced | fixed | 41.06% | 12.62% | 1.70 |
| standing | displaced | rigid | 67.17% | 47.51% | 0.50 |
| standing | displaced | sampled | 42.58% | 13.87% | 1.62 |
| travelling | regular | fixed | 70.32% | 43.24% | 0.70 |
| travelling | regular | rigid | 71.08% | 54.66% | 0.38 |
| travelling | regular | sampled | 70.58% | 46.17% | 0.61 |
| travelling | displaced | fixed | 70.61% | 51.98% | 0.44 |
| travelling | displaced | rigid | 69.52% | 64.04% | 0.12 |
| travelling | displaced | sampled | 70.63% | 52.13% | 0.44 |

All 24 periods finished with volume defects up to 1.6e−13, solver residuals up
to 1.0e−11 and positive states. Deformation adds 0.2 to 2.9 percentage points
to the error of the fixed mesh at 16³. These grids are too coarse to judge the
order: the four qualified regular families start in the same way and reach
orders of 2.6 to 2.9 on 16³–64³.

**Known risk.** Before this work the displaced rigid travelling wave was
projected at 2.1–3.3% for 64³, above the 2% limit. It is again the worst
family here.

The matrix now restarts with the build named in the amendment.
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
