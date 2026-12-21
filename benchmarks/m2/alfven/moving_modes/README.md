# Why W108 still loses nearly the whole Alfvén wave

**Using the exact centroid potential on the measured W108 mesh still
gives 69.299% magnetic error for both waves.** The active four-width
shared curl returns just 0.6533% of the target magnetic mode, with
opposite sign. On the initial cubes this fraction was 0.6591%.
The near-zero response persists after deformation.

The [protocol](PROTOCOL.md) compares the six native W1 openings and W108
endpoints at 84.375% of a period. The single-mode fit uses the average
field on each moving polyhedron. Its transverse RMS starts at 0.0688033
in field units, so a field consisting solely of the guide already misses
roughly 69% of the prescribed point amplitude 0.1. The
[physical histories](../../../../tests/reference/m2c_oblique_wave/b01-errors-w108-20261220/)
use volume-weighted vector L1 divided by 0.1. Keep this normalization
separate from the harmonic fit below.

## Spatial response and the evolved potential

Write $s=G+CA_*-T$ on the measured cells, with guide $G$, shared
curl $C$, exact point potential $A_*$ and analytic cell-mean field $T$.
Let $p=C(A-A_*)$ for the evolved point samples. Their signed projections
on the local total error direction sum to the native L1 up to the
independently checked reconstruction residual $r=B-(G+CA)$.
Values are rest-frame percentage points.

| Endpoint | L1 with exact potential | Signed spatial | Signed potential change | Native L1 |
| --- | ---: | ---: | ---: | ---: |
| Opening, both waves | 69.25675 | 69.25675 | 0 | 69.25675 |
| W108 standing | 69.29851 | 69.29836 | −0.44930 | 68.84906 |
| W108 travelling | 69.29851 | 69.29724 | −0.28363 | 69.01361 |

The small negative contributions reflect cancellation. The squared
RMS budget below uses volume weights and divides by $0.1^2$.

| W108 | Spatial squared | Potential squared | Interference $2\langle s,p\rangle$ | Total squared |
| --- | ---: | ---: | ---: | ---: |
| Standing | 0.48032568 | 0.00002387 | −0.00622406 | 0.47412550 |
| Travelling | 0.48032568 | 0.00003050 | −0.00394081 | 0.47641537 |

All 6,144 signed per-cell residual vectors are archived by owner.
Their maximum absolute component was 2.23e−16 or less in field units.
The [full results](records/verification.json) include $r^2$ and both
cross terms involving $r$, all six frames and the source hashes.

## Amplitude, phase and spatial residual

For each field project the transverse components on the complex
reference in the [original orientation](../diagnose_harmonic.py).
The gain is relative to that field's own reference. The residual is
the vector RMS after fitting, divided by the transverse reference RMS.
Use the cell mean for $B-G$ and the centroid point sample for $A$.
The potential rows subtract the measured and reference volume means
separately. Results without this subtraction are also archived.

| Rest frame | Gain | Principal phase, radians | Relative residual RMS |
| --- | ---: | ---: | ---: |
| Opening magnetic | 0.006591 | π | 0.000293 |
| Opening potential | 1 | 0 | <3e−16 |
| W108 standing magnetic | 0.000148 | +1.6514 | 0.002721 |
| W108 travelling magnetic | 0.005436 | −2.0290 | 0.004750 |
| W108 standing potential | 0.030190 | −1.6323 | 0.029081 |
| W108 travelling potential | 0.837798 | +1.1342 | 0.129736 |

The squared magnetic error divided by reference power separates as follows.

| W108 | Gain loss | Phase | Remaining transverse | Axial |
| --- | ---: | ---: | ---: | ---: |
| Standing | 0.99970477 | 0.00031903 | 6.80426e−6 | 5.97040e−7 |
| Travelling | 0.98915748 | 0.01568097 | 2.13396e−5 | 1.22577e−6 |

Gain loss accounts for **99.97% standing** and **98.44% travelling**
of the squared magnetic error. Both boosts agree with the rest-frame
magnetic gains to within 1.3e−15 and phases to within 1.1e−12 radians.

These two error budgets describe the same data. The principal phase
of an almost absent magnetic mode gives little information about
propagation speed. The two potential endpoints differ.
By W108 the standing mode has nearly disappeared. The travelling
potential still has considerable amplitude but a large phase error.

A useful reduced test for an independently chosen curl is to apply it
to both $A_*$ and $A$ on these same polygons. Compare signed gain,
physical L1, all three raw divergences and magnetic mean before a new
evolution. The first input tests whether the curl can deliver the mode.
The second tests what survives in the stored samples. Changing the
curl would also change the coupled trajectory. These two time slices
cannot identify which term in the induction update changed $A$.

## Raw divergence at W108

Each RMS is volume weighted, in field per box length, maximized over
the three frames. The analytic averages themselves have substantial
discrete divergence. The very low raw values on the delivered fields
coincide with severe attenuation of the wave.

| Wave and input | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| Standing, evolved potential | 7.49044e−5 | 7.30849e−5 | 2.58873e−4 |
| Standing, exact potential | 1.41088e−3 | 1.47059e−3 | 1.64213e−3 |
| Standing, analytic field averages | 0.190250 | 0.198825 | 0.216017 |
| Travelling, evolved potential | 1.23508e−3 | 1.27136e−3 | 1.51973e−3 |
| Travelling, exact potential | 1.41078e−3 | 1.47059e−3 | 1.64468e−3 |
| Travelling, analytic field averages | 0.190231 | 0.198824 | 0.216811 |

## Replay and provenance

At `21336149` Slurm job 7598 checked the controls and all seven
physical histories. Array 7599 verified each original W1 and W108
stream and its signed review. Each of six workers used one CPU and
2 GiB with at most five active. Each `records/*.xz` file holds the two
unmodified snapshots for one frame, including both face incidences.
The hash of the W108 payload also matches the original checkpoint
review. For W1 there is no preceding snapshot. Extraction checked its
complete stream against the gauge packet. Offline replay uses the
archived slice hashes and repeats the physical and gauge checks.

Job 7600 stopped on a discrepancy in the limited-face observer.
[Jobs 7611 and 7614](PROTOCOL.md#observer-correction-after-the-first-stop)
isolated centroid errors on very thin faces. Keeping all faces and
recovering their fan weights from the original dyadic generators
reduced the worst limited-face discrepancy across the six frames from
8.651e−9 to below 8.682e−15. All three signed values matched within
8.82e−15. Job 7620 at `29305912` completed the measurement from the
same snapshots. Job 7624 replayed the committed evidence at `40d9b360`,
including all 14 controls, seven physical histories and per-cell
residuals on Python 3.12.16 with NumPy 2.5.5 and SciPy 1.18.1.

Run from the repository root with Python 3.12, NumPy and SciPy.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
d=benchmarks/m2/alfven
python3 -B "$d/cleaning/test_screen.py" -v
python3 -B "$d/moving_modes/test_measure.py" -v
python3 -B "$d/moving_modes/measure.py"
```

To collect again on the archive host use an empty output directory.
For each of the six labels run `measure.py OUT --collect LABEL --root ROOT
--inventory INVENTORY` with the original capture root and pinned W1
inventory. Once all six succeed, run `measure.py OUT --record`.
This diagnostic leaves every solver option and validation gate unchanged.
