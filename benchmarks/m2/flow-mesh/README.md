# A strong wave on a mesh that follows the gas: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**The check failed on one limit, for both waves.** All limits on accuracy,
order, budgets, steps and contacts pass. In the divergence part, the largest
value of h\|∇·B\|/\|B\| in a single cell at 32³ is 1.61e-2 for the
arithmetic-face estimator. The limit is 1e-2.

Revision `09b08797`, one executable for all runs. At 32³ about 220,000 faces
appeared and 231,000 vanished during the period.

## Accuracy, budgets and steps: passed

Errors are volume-weighted L1 over 0.5 for the field and the velocity and over
the mean value for density and pressure. `control` has fixed sites and no
limits. `half` has twice as many intervals.

<!-- replay: python3 summary.py rows -->

| Wave | Sites | N | B | Velocity | Density | Pressure | Born | Died | Longest path |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| strong | control | 8 | 39.363% | 39.396% | 0.617% | 119.328% | 0 | 0 | 0.000 |
| strong | control | 16 | 6.576% | 6.579% | 0.330% | 27.070% | 0 | 0 | 0.000 |
| strong | control | 32 | 0.844% | 0.848% | 0.153% | 4.375% | 0 | 0 | 0.000 |
| strong | flow | 8 | 41.012% | 41.430% | 0.631% | 122.164% | 2447 | 2547 | 0.035 |
| strong | flow | 16 | 6.910% | 7.043% | 0.589% | 28.133% | 26490 | 27370 | 0.038 |
| strong | flow | 32 | 0.954% | 0.989% | 0.475% | 4.667% | 219666 | 231144 | 0.039 |
| strong | half | 16 | 6.910% | 7.042% | 0.589% | 28.132% | 26484 | 27365 | 0.019 |
| strong-standing | control | 8 | 16.238% | 16.270% | 0.669% | 69.402% | 0 | 0 | 0.000 |
| strong-standing | control | 16 | 1.932% | 1.968% | 0.174% | 12.461% | 0 | 0 | 0.000 |
| strong-standing | control | 32 | 0.243% | 0.264% | 0.051% | 2.314% | 0 | 0 | 0.000 |
| strong-standing | flow | 8 | 41.012% | 41.430% | 0.631% | 122.164% | 2447 | 2547 | 0.081 |
| strong-standing | flow | 16 | 6.910% | 7.043% | 0.589% | 28.133% | 26490 | 27370 | 0.083 |
| strong-standing | flow | 32 | 0.954% | 0.989% | 0.475% | 4.667% | 219666 | 231144 | 0.084 |
| strong-standing | half | 16 | 6.910% | 7.042% | 0.589% | 28.132% | 26484 | 27365 | 0.042 |

```text
strong field: order 2.713, finest 0.954%
strong velocity: order 2.694, finest 0.989%
strong half intervals at 16³ change the field error by 0.00%
VERDICT strong pass

strong-standing field: order 2.713, finest 0.954%
strong-standing velocity: order 2.694, finest 0.989%
strong-standing half intervals at 16³ change the field error by 0.00%
VERDICT strong-standing pass
```

The two waves differ only by a stream of the gas at speed 1. On sites that
follow the gas they agree in all printed digits. On fixed sites the error of
the wave that crosses the mesh is 3.5 times larger at 32³. On this smooth wave
the following mesh has no smaller error than fixed sites: 0.95% against 0.84%
and 0.24%.

The pressure is the least accurate quantity. At 32³ its error is still 4.7%,
against 4.4% and 2.3% on fixed sites. It only had to fall at both refinements.

## Contacts: passed

Largest difference between uniform steps and steps that locate every contact.
The limit is 1e-4.

| Wave | N | Density | Velocity | Pressure | Field |
| --- | ---: | ---: | ---: | ---: | ---: |
| both | 8 | 2.68e-5 | 4.18e-5 | 1.76e-5 | 4.49e-5 |
| both | 16 | 4.93e-6 | 7.95e-6 | 1.88e-6 | 4.94e-6 |

## Divergence: failed

<!-- replay: python3 ../paired-divergence/verdict.py --flow rows/divergence.txt -->

```text
evolved-strong-jitter-flow: field L1 41.012% 6.910% 0.954%, order 2.713
  cell_ls      raw 0.0734 0.0591 0.0314 | exact 0.1186 0.0597 0.0303 | pair 0.0532 0.0159 0.0090 | order 2.29 | relative 0.165% | max 3.7e-03 | injected 10.15% | strict pass
  face_mean    raw 0.0992 0.1275 0.1363 | exact 0.1666 0.1346 0.1381 | pair 0.0743 0.0186 0.0098 | order 2.46 | relative 0.180% | max 1.6e-02 | injected 10.15% | strict fail
  face_limited raw 0.4054 0.2321 0.0967 | exact 0.7659 0.2529 0.0985 | pair 0.3755 0.0377 0.0167 | order 3.25 | relative 0.308% | max 7.0e-03 | injected 10.27% | strict pass
VERDICT evolved-strong-jitter-flow meshes=[8, 16, 32] FAIL face_mean largest

evolved-strong-standing-jitter-flow: field L1 41.012% 6.910% 0.954%, order 2.713
  cell_ls      raw 0.0734 0.0591 0.0314 | exact 0.1186 0.0597 0.0303 | pair 0.0532 0.0159 0.0090 | order 2.29 | relative 0.165% | max 3.7e-03 | injected 10.15% | strict pass
  face_mean    raw 0.0992 0.1275 0.1363 | exact 0.1666 0.1346 0.1381 | pair 0.0743 0.0186 0.0098 | order 2.46 | relative 0.180% | max 1.6e-02 | injected 10.15% | strict fail
  face_limited raw 0.4054 0.2321 0.0967 | exact 0.7659 0.2529 0.0985 | pair 0.3755 0.0377 0.0167 | order 3.25 | relative 0.308% | max 7.0e-03 | injected 10.27% | strict pass
VERDICT evolved-strong-standing-jitter-flow meshes=[8, 16, 32] FAIL face_mean largest
```

**Why.** The estimator does not vanish for an exact field on irregular cells.
After the failure we measured the same quantity for the exact solution on the
same cells (`WORST` rows, revision `65f8d16d`). No limit uses these numbers.

| Largest h\|∇·B\|/\|B\| on following sites | 8³ | 16³ | 32³ |
| --- | ---: | ---: | ---: |
| Arithmetic faces, computed field | 3.91e-2 | 3.02e-2 | 1.61e-2 |
| Arithmetic faces, exact solution | 6.28e-2 | 2.99e-2 | 1.65e-2 |
| Cell least squares, computed field | 2.78e-2 | 1.38e-2 | 3.69e-3 |
| Cell least squares, exact solution | 3.99e-2 | 1.27e-2 | 3.85e-3 |
| Limited faces, computed field | 9.45e-2 | 3.43e-2 | 7.03e-3 |
| Limited faces, exact solution | 1.55e-1 | 3.53e-2 | 6.60e-3 |

The exact solution misses the limit too, by slightly more than the computed
one. On this mesh the limit cannot be met by any method, so it does not measure
the solver here. It was taken over from the C02 waves, where it applies at 64³
and to a field that varies five times less. The verdict stays failed.

## What this does not show

The contacts were located on short windows only. The 64³ waves of C02 are a
separate gate.

The owner closed the roadmap item on 24 December 2026 with this failure on
record ([closure](closure.json)). No limit changed.
