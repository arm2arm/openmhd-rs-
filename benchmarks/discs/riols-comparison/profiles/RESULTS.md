# Dust crossings from the last four archived maps

Each unmagnetized run has **one crossing on either side** at Ωt = 200.
The mean distance from the midplane decreases from 0.320 H₀ in E to
0.121 H₀ in G. The G layer is narrower than one effective cell height.
Its measurement remains an upper limit. The earlier D/W width and
W energy failures stand.

These are [measurements of deposited density](results.json) in the
original 60 × 200 projected arrays, before colour scaling. The
[observer](PROTOCOL.md) averages the two central samples to estimate
the midplane density and interpolates each side independently at
exp(−½) of that value. No recentering was used. All distances are
in initial isothermal scale heights. The last column changes the
vertical bin size from 0.1 to 0.2 while preserving column mass.

| Run | Below | Above | Mean Hd | Hd / same-map RMS | Change in Hd with coarser bins |
| --- | ---: | ---: | ---: | ---: | ---: |
| E | 0.30876 | 0.33057 | 0.31966 | 0.734 | +10.6% |
| F | 0.30439 | 0.23235 | 0.26837 | 0.480 | +21.4% |
| D | 0.13168 | 0.17570 | 0.15369 | 0.807 | +35.1% |
| G | 0.14394 | 0.09849 | 0.12121 | 1.060 | +49.1% |

F illustrates why a single RMS width can be misleading. Its
density crossing is below E's on average, even though its map RMS
is larger. The coarsening comparison measures bin sensitivity on
the same material. A separate simulation would be needed to test
spatial convergence.

## Which gas measurement is available?

The archived gas density is the mean of 51 pictures over Ωt = 100–200.
Fitting log density against z² for |z| ≤ 1 gives the following widths.
The last column reports the RMS of the natural log residuals.

| Run | Mean-profile Hg | Change with coarser bins | Log residual RMS |
| --- | ---: | ---: | ---: |
| E | 0.46275 | +0.00050 | 0.0721 |
| F | 0.58643 | −0.00127 | 0.0870 |
| D | 0.45508 | +0.00057 | 0.0717 |
| G | 0.45193 | +0.00091 | 0.0651 |

There is no corresponding single-time gas profile in the archive.
The simultaneous crossing-to-fit ratio remains null. Neither the
relative dust velocity flux nor the diffusion coefficient can be
recovered from these images. The [matched RMS comparison](../sampling/RESULTS.md)
uses simultaneous centroid moments for both species.

All [six reader controls](controls/provenance.json) passed on REANA.
Reproduce the measurements here with Python 3 and NumPy.

    python3 -B profiles.py > replay.json
    diff -u results.json replay.json
