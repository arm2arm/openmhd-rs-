# Gain loss and phase drift in the W40 potential update

**Donor transport accounts for 98.2% of the net standing-wave gain
loss in this window. The travelling potential retains most of its
amplitude but advances by only 2.73% of the expected phase.**
These results describe the original W40 solution from $39T/128$
through $40T/128$, where $T=1/\sqrt{14}$. They concern the centered
point potential in the recorded gauge. A different magnetic field
reconstruction or transport update would change the coupled solution.

## Observed changes

The [projection](PROTOCOL.md#endpoint-projection) fits the transverse
potential to its own analytic point samples at the moving centroids,
after subtracting both volume means. Gain is the magnitude of the
complex coefficient. Phase in radians is relative to that reference.
The table gives rest-frame values. The largest difference from the
rest-frame changes was below 6.67e−16 in gain and 1.18e−15 in phase
across the two boosts.

| Wave | Initial gain | Final gain | Initial phase | Final phase | Relative gain loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 0.24314520 | 0.23517878 | −0.54607493 | −0.55941889 | 3.2764% |
| Travelling | 0.94093984 | 0.93946224 | −1.79247546 | −1.84022258 | 0.1570% |

In the travelling frame with the common boost removed, the analytic
reference advances by $2\pi/128=0.0490873852$ radians. The measured
phase relative to that reference changed by −0.0477471206. Restoring
the reference rotation gives +0.0013402646 radians for the projected
mode relative to a pattern fixed in these coordinates. This is a local
phase measurement on changing cells. It does not determine the
full-period propagation speed.

## Signed contributions

At each interval the observed complex difference equals
$L_1(A_1-A_0)+(L_1-L_0)A_0$, where $L_j$ uses endpoint $j$ and
$A_j$ is the measured potential. The first term contains both Heun
stages. The second separates the change of measurement due to volume,
centroid motion and the rotating reference. The
[finite change formulas](PROTOCOL.md#finite-gain-and-phase-differences)
give the following contributions to dimensionless gain and phase in
radians. Each row is summed over the entire window before rounding.

| Term | Standing gain | Standing phase | Travelling gain | Travelling phase |
| --- | ---: | ---: | ---: | ---: |
| Guide source | +1.554e−7 | +9.567e−7 | −6.467e−9 | +2.186e−7 |
| Scalar gradient | −1.232e−10 | −2.778e−10 | −1.705e−10 | −6.216e−11 |
| Distortion | −8.520e−10 | +6.296e−11 | +7.259e−12 | −2.712e−9 |
| Electromotive source | +0.00417974 | +0.01220717 | +0.00075630 | +0.00545777 |
| Donor transport | −0.00782353 | −0.02069355 | −0.00155808 | +0.00003288 |
| Screened correction | −0.00427396 | −0.00467274 | −0.00060162 | −0.00408579 |
| Volume weights | +3.187e−10 | +9.789e−10 | +5.970e−11 | +6.815e−10 |
| Moving centroids | −0.00004884 | −0.00018580 | −0.00007405 | −0.00006469 |
| Reference rotation | 0 | 0 | −1.325e−7 | −0.04908752 |
| Total including residual | **−0.00796643** | **−0.01334396** | **−0.00147759** | **−0.04774712** |

The standing electromotive source and screened correction nearly
cancel in gain. Their sum is −0.00009421. The donor contribution is
−0.00782353, or 98.2% of the net loss. On the travelling wave the
donor contribution exceeds the net loss because the other terms
partially offset it. These percentages are signed ratios, so they
can exceed 100%.

The travelling electromotive contribution alone supplies +0.00545777
radians in this allocation. The screened correction cancels 74.86%
of that contribution. Their sum is +0.00137199 radians. Volume changes
contribute less than 1e−9 to either quantity for both waves. The
small nonzero gain assigned to travelling reference rotation reflects
the allocation of simultaneous changes along each complex segment.
Rotating a reference alone preserves gain. The exact rotation used to
restore the phase above is independent of this allocation.

The update residual contributes less than 7e−17 to either total.
Across all six paths, individual terms agreed with the rest-frame
sums within 9.39e−13 in gain and 3.04e−13 radians in phase. The clocks
have 257, 256 and 257 intervals in the three frames. These comparisons
use complete window sums. The largest relative complex step was below
0.000187, well inside the registered bound of 0.5.

## What to check next

Use the [existing donor audit](../cleaning/DONOR.md) at the same
fixed stages to separate the average of forward and reversed donor
rates from half their difference. The latter isolates the part that
changes sign when the donor selection is reversed. Keep the same
traces, face fit and velocities, then report the signed limiter
difference separately. Project each contribution with the same
endpoint functional. This would test which part of the transport
accounts for the standing gain loss. The present decomposition cannot
predict the gain after removing any term or explain the full history.

## What is archived

The [protocol](PROTOCOL.md) was registered at `029c80f4`. The
[W40 rate archive](../../../../tests/reference/m2c_oblique_wave/b01-advective-w40-20261215/)
identifies the six input runs from jobs 3164–3169. Each collector
rechecked the native stream, both checkpoint links with their original
identity comparison, predictor file, gauge file, catalogue, owners,
ticks, signed auxiliary origins, stage gas means and analytic point
reference. It checked the raw sum and the predicted and accepted
potential in each cell. The [existing guide audit](../cleaning/ADVECTIVE.md)
and separate [donor](../cleaning/DONOR.md), [electromotive](../cleaning/FLUX.md)
and [screen](../cleaning/SCREEN.md) audits cover the recorded rates.
This diagnostic uses those measured terms without solving again.

Each `records/LABEL.json.gz` retains the recorder and input digests
and one signed record per accepted interval, always in original tick
order. Complex values are real and imaginary pairs. Each stage contains
five projected rates, their recorded sum and the screened increment,
all projected on the accepted endpoint with the original units.
`mixed` holds $L A_0$ for the four combinations below in order.

1. New volumes, old positions, old time.
2. Old volumes, new positions, old time.
3. New volumes, new positions, old time.
4. New volumes, new positions, new time.

Positions are measured after subtracting the frame boost. Each volume
change recomputes both the centering and the normalization. An
independent scalar sum checks every accepted complex coefficient.
The [summary](records/verification.json) retains integrated signed
stage projections, complex terms and the allocated gain and phase
pairs in that order. The physical checks are maxima over the original
records. The compact replay checks the projection identities, clocks,
bounds, source references and digests. Repeating the per-cell extraction
requires the original three streams for each label.

The largest signed component errors were 3.47e−18 for the raw rate,
zero for the predictor and 8.68e−19 for the corrector. Omitting or
doubling the predictor screened increment exceeded 2e−13 in all 1,540
intervals. The independent projection differed by less than 4.45e−16.
The maximum complex closure errors were below 2.67e−16 per interval
and 2.85e−15 per path.

## Reproduction

On nnewl2 at `0287a678`, job 7694 passed 13 tests including the
previous six-path verification. Slurm array 7695 used one CPU and
2 GiB per case with at most two workers. Job 7696 checked all six
receipts and reduced the results. Job 7713 repeated the tests and
verified the committed projections at `3bc2cf39`. No native evolution
was run.

Run from the repository root with Python 3.12.16 and NumPy 2.5.5.
The summary comparison is exact on this environment.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
d=benchmarks/m2/alfven
python3 -B "$d/cleaning/test_advective.py" -v
python3 -B "$d/cleaning/test_advective_archive.py" -v
python3 -B "$d/moving_increments/test_increments.py" -v
python3 -B "$d/moving_increments/measure.py"
```

To collect from an existing recorder directory for each label, use
`measure.py OUT --source RUN --collect LABEL`. Use an empty output
directory, the original `native.raw`, `predictors.txt` and `gauge.txt`
plus the existing catalogue and checkpoint files. Once all six pass
use `measure.py OUT --record`.
