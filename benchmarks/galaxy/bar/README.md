# Bars with and without a black hole: results

Three pairs of galaxies, 3 Gyr each, at level 1 (80,000 disk particles), and [one finer pair](#the-same-pair-with-four-times-as-many-particles). The [protocol](PROTOCOL.md) fixes the galaxy, the runs, the orbit classes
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
itself puts more stars inside it. The clearest change is that of **x1, by eleven times the scatter**. In this window no star follows an x2 orbit in any
of the six galaxies. While the bars form, up to 18% are classified as x2 (second start without a hole, 0.4 Gyr).

The galaxies with a hole form 37% fewer new stars within 3 Gyr (2.2 instead of 3.4 billion solar masses). There is no rule for this number in the protocol.

## The same pair with four times as many particles

One pair ran at level 2, with 320,000 disk particles, from the first start. A single pair has no scatter, so there is no verdict. The question is only whether
the changes above have the same sign.

<!-- replay: python3 judge.py rows fine -->

| | Without | With | Change |
| --- | ---: | ---: | ---: |
| Time of the bar, Gyr | 0.46 | 0.3 | -0.16 |
| Strength at 3 Gyr | 0.339 | 0.379 | +0.04 |
| Pattern speed at 3 Gyr, km/s/kpc | 26.9 | 21.8 | -5.1 |
| Strength, mean of 2.1 to 3.0 Gyr | 0.355 | 0.39 | +0.035 |
| Pattern speed, mean of 2.1 to 3.0 Gyr | 29.1 | 22.1 | -6.9 |
| Orbits, irregular, % | 31.9 | 27.4 | -4.5 |
| Orbits, x1, % | 6.84 | 11.3 | +4.5 |
| Orbits, x2, % | 0.32 | 0 | -0.32 |
| Orbits, x4, % | 0.12 | 0.07 | -0.05 |
| Orbits, box, % | 13.3 | 12.2 | -1.1 |
| Orbits, 4:1, % | 1.94 | 2.44 | +0.5 |
| Orbits, corotation, % | 4.27 | 5.34 | +1.1 |
| Orbits, outer Lindblad, % | 4.84 | 3.56 | -1.3 |
| Orbits, disk inside, % | 16.9 | 25.7 | +8.8 |
| Orbits, disk outside, % | 19.6 | 12 | -7.6 |

**The main changes repeat.** The bar is stronger and slower with the hole, more stars follow x1 orbits, and more of the disk lies inside corotation. The pattern speed and the
share of x1 change by about as much as before. The strength changes by less than half as much.

**Others do not.** The share of box orbits hardly falls, by 1.1 instead of 3.5 percentage points. The bar with the hole forms 0.16 Gyr earlier, but the times of the coarse runs scatter by 0.07 Gyr
and gave no clear sign. The 4:1 orbits, 1% to 3% of the stars, change in the other direction.

The galaxy with the hole forms 41% fewer new stars, 2.2 instead of 3.6 billion solar masses.

## What this does not show

- That the numbers have converged. One finer pair confirms the direction of the main changes, not their size.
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

`maps/` holds the reduced maps of the two still pictures in the paper: the finer pair at 0.5, 1, 2 and 3 Gyr, and the disk stars of the three pairs by orbit class.
`stills.py` made them from the snapshots and orbit files, and [make_bar_maps.py](../../../paper/final/figures/make_bar_maps.py) draws them.
The shares it finds are those of the table above. The maps are smoothed for display, so measure on the snapshots and not on them.

```sh
python3 stills.py time maps/pair.npz FINE_NONE_RUN FINE_HOLE_RUN
python3 stills.py orbits maps/orbits.npz ORBITS rows
```
