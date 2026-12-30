# Dark matter reverses the initial gas response

**The opposite signs are present before the first drift.** When
the spline softening is halved, gas self-gravity adds compression.
The change due to the dark lattice opposes compression of the gas,
and is larger. Both sources increase dark matter compression. See
the [earlier growth results](../RESULTS.md), [registered
calculation](PROTOCOL.md) and [full measurements](response.json).

The table shows the change in the initial longitudinal compression
source per unit input amplitude. Positive values add compression.
The projection uses the actual target coordinates. Each row gives
the force at 1/32 minus the force at 1/16.

| Target | Gas source | Dark source | Sum |
| --- | ---: | ---: | ---: |
| Continuum, either species | +0.007956 | +0.041767 | +0.049722 |
| Gas at 8³ | +0.001316 | −0.319680 | −0.318363 |
| Dark at 8³ | +0.071586 | +0.039433 | +0.111018 |
| Gas at 16³ | +0.007436 | −0.041580 | −0.034144 |
| Dark at 16³ | +0.022538 | +0.050719 | +0.073257 |

At 8³ each gas centroid sees eight dark particles within the
larger support radius. At 16³ it sees 88. This change in sampling
coincides with a much smaller adverse projection. Equal and opposite
pair forces do not require equal modal responses. The targets
occupy different locations and the observable is a sine projection
of acceleration, not a sum of forces.

## Checks and limitations

All 16 pairs have the same opening positions and masses across
softenings. Fields, step counts and the choice of fixed or moving
planes give identical starting accelerations at each resolution and
softening. The [direct sum](opening.py) reproduced all three
components on every target. The peak absolute error was
4.78 × 10⁻¹⁷ or less, relative RMS below 2.59 × 10⁻¹² and
net force below 4.24 × 10⁻²⁰. The sum uses only the difference in
enclosed mass between the two scaled radii. It is independent of
the production spline evaluation and of the later gas updates.

The [five REANA controls](controls.json) passed before reduction.
Replay from here with Python 3.12.

```sh
python3 -B measure.py | cmp - response.json
```

This accounts for the initial change in force. The later coupled
growth also includes motion, pressure, fluxes and repeated kicks.
