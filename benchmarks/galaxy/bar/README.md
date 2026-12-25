# Bars with and without a black hole: results

Three pairs of galaxies, 3 Gyr each, at level 1 (80,000 disk particles). The [protocol](PROTOCOL.md) fixes the galaxy, the runs, the orbit classes
and the rule for an influence. **With a black hole the bar is stronger and turns more slowly.** The time at which it forms shows no influence.

| | Without: 1, 2, 3 | With: 1, 2, 3 | Mean change | Scatter | Influence |
| --- | --- | --- | ---: | ---: | --- |
| Time of the bar, Gyr | 0.31, 0.19, 0.31 | 0.31, 0.18, 0.17 | −0.05 | 0.07 | not seen |
| Strength at 3 Gyr | 0.323, 0.339, 0.333 | 0.418, 0.436, 0.435 | +0.098 | 0.008 | yes |
| Pattern speed at 3 Gyr, km/s/kpc | 27.3, 26.3, 30.8 | 23.5, 23.8, 22.7 | −4.8 | 2.3 | yes |

`Scatter` is the standard deviation of the three galaxies without a hole. By chance alone all three pairs agree in sign in one of four cases. The
strength changes by more than ten times the scatter, the pattern speed by twice.

Until about 1.7 Gyr the bars of both kinds are similarly strong. Then those without a hole weaken from about 0.40 to 0.33, and the others stay near 0.43.

## Orbits

Means over 2.1 to 3.0 Gyr, in percent of the disk stars.

| Class | Without: 1, 2, 3 | With: 1, 2, 3 | Mean change | Scatter | Influence |
| --- | --- | --- | ---: | ---: | --- |
| x1, along the bar | 9.3, 9.8, 8.7 | 15.7, 16.3, 15.1 | +6.4 | 0.6 | yes |
| Box | 12.7, 14.0, 10.6 | 8.7, 9.2, 9.1 | −3.5 | 1.7 | yes |
| Irregular | 28.4, 25.5, 28.9 | 24.9, 30.4, 29.3 | +0.6 | 1.8 | not seen |
| Disk inside corotation | 20.1, 21.1, 19.6 | 26.9, 21.2, 23.3 | +3.5 | 0.8 | yes |
| Disk outside corotation | 15.9, 16.2, 20.4 | 11.2, 9.6, 11.5 | −6.8 | 2.5 | yes |

Ten classes were compared and eight show an influence. They are not independent: the shares add up to 100%, and a slower bar moves corotation outward, which by
itself puts more stars inside it. The clearest change is that of **x1, by eleven times the scatter**. No star follows an x2 orbit in any
of the six galaxies.

The galaxies with a hole form 37% fewer new stars within 3 Gyr (2.2 instead of 3.4 billion solar masses). There is no rule for this number in the protocol.

## What this does not show

- That the numbers hold at a finer resolution. The pair at level 2 is running.
- How the hole does it. Its mass is 0.02% of the disk, so its pull alone is too weak. The influence must come through the gas, but no run separates the causes.
- Anything about other masses of the hole, other galaxies or other models of the heat.

## Output of the check

<!-- replay: python3 judge.py rows -->

```text
Time of the bar, Gyr
  without 0.31 0.19 0.31, with 0.31 0.18 0.17
  mean change -0.05, scatter 0.069: no influence seen
Strength at 3 Gyr
  without 0.3227 0.3392 0.3334, with 0.4175 0.4357 0.4353
  mean change +0.0977, scatter 0.0084: influence
Pattern speed at 3 Gyr, km/s/kpc
  without 27.34 26.33 30.8, with 23.47 23.79 22.73
  mean change -4.82, scatter 2.3: influence
Strength, mean of 2.1 to 3.0 Gyr
  without 0.3275 0.3429 0.3332, with 0.4144 0.4357 0.4308
  mean change +0.0924, scatter 0.0078: influence
Pattern speed, mean of 2.1 to 3.0 Gyr
  without 27.27 26.55 30.43, with 23.16 23.82 23.65
  mean change -4.54, scatter 2.1: influence
Orbits, irregular, %
  without 28.42 25.48 28.86, with 24.86 30.37 29.34
  mean change +0.603, scatter 1.8: no influence seen
Orbits, x1, %
  without 9.29 9.84 8.74, with 15.73 16.31 15.08
  mean change +6.42, scatter 0.55: influence
Orbits, x2, %
  without 0 0 0, with 0 0 0
  mean change +0, scatter 0: no influence seen
Orbits, x4, %
  without 0.3 0.37 0.27, with 0.16 0.13 0.11
  mean change -0.18, scatter 0.051: influence
Orbits, box, %
  without 12.73 13.99 10.56, with 8.7 9.16 9.08
  mean change -3.45, scatter 1.7: influence
Orbits, 4:1, %
  without 2.69 2.86 2.54, with 2.2 1.48 1.97
  mean change -0.813, scatter 0.16: influence
Orbits, corotation, %
  without 5.27 4.53 5.04, with 6.99 7.6 6.89
  mean change +2.21, scatter 0.38: influence
Orbits, outer Lindblad, %
  without 5.29 5.53 3.93, with 3.34 4.13 2.73
  mean change -1.52, scatter 0.86: influence
Orbits, disk inside, %
  without 20.06 21.14 19.63, with 26.88 21.18 23.26
  mean change +3.5, scatter 0.78: influence
Orbits, disk outside, %
  without 15.93 16.24 20.39, with 11.16 9.63 11.52
  mean change -6.75, scatter 2.5: influence
8 of 10 classes show an influence: x1, x4, box, 4:1, corotation, outer Lindblad, disk inside, disk outside
```

The means over 2.1 to 3.0 Gyr of strength and pattern speed are not part of the protocol. They only show that the result does not depend on the last picture.

## Repeat

```sh
python3 orbits.py bar RUN BAR.tsv
python3 orbits.py orbits RUN BAR.tsv PICTURE ORBITS.npz 0.15
python3 pair.py paths RUN BAR.tsv PICTURE ORBITS.npz PATHS.npz
python3 pair.py movie FRAMES PATHS.npz -- TITLE RUN BAR.tsv ORBITS TITLE RUN BAR.tsv ORBITS
python3 wide.py FRAMES PATHS.npz -- TITLE RUN BAR.tsv ORBITS TITLE RUN BAR.tsv ORBITS
```

RUN is the folder of a galaxy run with its pictures. They are not in the repository. `wide.py` draws the same film in full HD (1920 × 1080).
