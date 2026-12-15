# Linear donor transport on the six W40 deforming waves

15 December 2026 UTC · [Predeclared checks and retained failures](../../../../benchmarks/m2/alfven/cleaning/DONOR.md) · [Results and hashes](verification.json)

**The independently reconstructed transport term passed in every old
and predicted state of all 1,540 intervals.** The largest absolute
component difference was 7.425e−16 (rounded up), below the 2e−13
limit. These are the six [advective potential trajectories](../b01-advective-w40-20261215/README.md)
at 8³ cells in the periodic unit cube, from 39 T/128 through 40 T/128,
T = 1/√14. Code units, γ = 5/3 ideal gas, unit magnetic permeability
and binary64 states apply.

| Wave | Boost index | Stages | Faces recovered across snapshots | Maximum absolute error, rounded up | Job |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 0 | 514 | 99 | 8.154e−17 | 3253 |
| Standing | 1 | 512 | 34 | 1.250e−16 | 3255 |
| Standing | 2 | 514 | 17 | 2.429e−16 | 3257 |
| Travelling | 0 | 514 | 99 | 2.429e−17 | 3254 |
| Travelling | 1 | 512 | 34 | 9.173e−17 | 3256 |
| Travelling | 2 | 514 | 17 | 7.425e−16 | 3258 |

Boosts 0, 1 and 2 are (0, 0, 0), (2, −1, 0.5) and (10, 7, −3).
Each stage tested all 512 cells. The checker integrated the motion
of each bisector with triangle quadrature and fit limited donor traces
by area-weighted least squares. Across 19,169,496 oriented incidence
evaluations, 467,736 were below the limiter resolution threshold.
They all remained in the fit. There were no near ties at the
registered 1e−13 diagnostic cutoff.

Three changes each exceeded the comparison limit on all 3,080 stages.
The maximum difference was 0.03638 for reversed upwinding, 8.461e−5
without limiting and 2.426e−4 using the generator velocity for centroid
motion. These controls demonstrate sensitivity on this sample.

## Why the first two attempts stopped

The vertex-only reader lost positive areas after binary64 conversion.
The second reader correctly recovered the exact periodic face but
expected each rational coordinate to be rounded once. The stored
representation divides the leading bits of the homogeneous components.
The final reader reproduced the stored words with exact support triples
and formed the triangle weights from rational differences. A mismatch
still stops the audit. No simulated trajectory or gate changed.

The 300 recovered faces occurred in 184 of 1,546 snapshots, counting
a shared endpoint once per trajectory. The same geometry was used for
596 stage-face evaluations. Standing and travelling trajectories are
counted separately. The original two check failures remain documented
in the protocol.

## Recheck

From the repository root with Python 3.10+ and its standard library,
run the following to check all six ledgers and their predecessors.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_donor_archive.py" -v
python3 -B "$d/donor_archive.py"
```

For the per-cell comparison, follow the
[W40 reconstruction](../../../../benchmarks/m2/alfven/cleaning/ADVECTIVE.md#repeat-one-trajectory)
with the pinned recorder binary and keep the raw inputs. Then run the
following in that shell with NumPy. The first call to the reader checks
the first pair and the second covers the whole trajectory.

```sh
python3 -B "$d/test_donor.py" -v
python3 -B "$d/read_donor.py" "$work/run" "$label"
python3 -B "$d/read_donor.py" "$work/run" "$label" --output "$work/donor.json.gz"
```

The raw-input reader requires the exact recorded executable identity
and stream hashes. Rebuilding with a different compiler or linking
environment can change those identities. Job numbers in the original
archive identify the registered extractions. A new job produces a
separate record. The portable check reads the committed summaries.
The per-cell check used revision `1aba4ee30fabbcc2c4e5ee3b9d1767b7b44955ea`
and jobs 3246–3252 for controls and initial pairs. Jobs 3259 and
3260 checked the archive and repeated its reduction.

This validates the donor term in one window. The [flux](../b01-flux-w40-20261215/README.md)
and [screen](../b01-screen-w40-20261215/README.md) checks now cover
that same window. The remaining period and coupled convergence
remain open.
