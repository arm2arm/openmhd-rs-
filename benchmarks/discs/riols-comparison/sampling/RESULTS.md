# How much does a single dust snapshot change the height ratio?

**Endpoint selection moved the D ratio by −0.0663** in the longer
window. Using only the 51 picture times changed the dense-window
ratio by +0.00057. The last frame therefore tells a different story
even when the two sampling cadences agree over the whole window.

The [reduction](results.json) pairs simultaneous gas and dust
centroid moments, combines them using each species' column mass
and takes the ratio of the two RMS heights. The [protocol](PROTOCOL.md)
defines the half-window split and the signed differences. The last
column uses the original layer table with its spatial deposition
and rounding. E, F, D and G cover Ωt = 100–200, followed by the
earlier D/W box comparison.

| Run | Endpoint | Every 0.1 | Every 2 | Layer table | Second half minus first, every 0.1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| E | 0.6961 | 0.6843 | 0.6817 | 0.6859 | −0.0062 |
| F | 0.5518 | 0.5795 | 0.5768 | 0.5795 | +0.0429 |
| D | 0.3987 | 0.4651 | 0.4656 | 0.4743 | −0.0170 |
| G | 0.1965 | 0.2190 | 0.2172 | 0.2396 | +0.0084 |
| D, 50–100 | 0.4419 | 0.4357 | 0.4304 | 0.4384 | −0.0057 |
| W, 50–100 | 0.5261 | 0.4954 | 0.4909 | 0.4961 | +0.0434 |

For the long windows the cadence change shifts the ratio by at most
0.00268. At matched picture times the largest difference from the
layer table is 0.02235 for G. G spans only 0.79 effective cells and
retains its unresolved flag. Differences between successive halves
are descriptive. The samples are correlated.

In the 50–100 window the wider box increases the dense-sample
gas and dust heights by 16.4% and 32.4%, respectively. Neither the
choice of final frame nor the spatial averaging accounts for the
original disagreement. The [failed width and energy decisions](../../dust-layers/README.md)
stand. The [density crossings](../profiles/RESULTS.md) use a different
width definition. A fitted gas profile at the last time and a dust
velocity covariance remain unavailable.

All [six controls](controls/provenance.json) passed on REANA.
Use the standard library from this directory.

    python3 -B sampling.py | diff -u results.json -
