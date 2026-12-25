# Bars with and without a black hole: protocol

Registered on 25 December 2026. At that time only a pilot without a hole had started, and no result of it was known.

The owner asked for two disk galaxies side by side, one with a black hole, for a movie of the bar in a frame in which the bar
stays horizontal, and for a count of the orbit types.

## Galaxy

`Galaxy::barred()`: 5 × 10¹⁰ M☉ of disk stars, 5 × 10⁹ M☉ of gas, a bulge of 4 × 10⁹ M☉ and a halo of 5 × 10¹¹ M☉. The disk gives 71% of the
squared circular speed at 2.2 scale lengths. The relation of Fujii et al. (2018, MNRAS 477, 1451) then predicts a bar after 1.0 Gyr. The galaxy
of [merger-3d](../merger-3d/PROTOCOL.md) forms none in 2.5 Gyr.

If the pilot forms no bar in 3 Gyr (A₂ ≥ 0.2, below), the galaxy is changed before any run with a hole, and this page says how.

## Runs

| Runs | Level | Start | Hole | Time |
| --- | ---: | --- | --- | --- |
| Scatter | 1 | three random starts | without and with | 3 Gyr |
| Movie | 2 | the first start | without and with | 3 Gyr |

The hole has 10⁷ M☉ at the start and the settings of [BLACK_HOLES.md](../../../docs/galaxy/BLACK_HOLES.md). Both runs of a pair start from the same stars and gas. **Runs with a
hole start only after the bubble test on 64³ cells has passed.**

## Bar

- A₂ is the amplitude of the m = 2 wave of the disk stars, old and new, relative to m = 0, in rings of 0.5 kpc. The strength of the bar is its largest value inside 8 kpc.
- The bar exists from the first time after which A₂ stays above 0.2 for 0.2 Gyr.
- Its angle is the phase of the m = 2 wave inside the radius of the largest A₂. Its pattern speed is the slope of the angle over 0.1 Gyr.

**What counts as an influence of the hole.** For each quantity (time of the bar, strength at 3 Gyr, pattern speed at 3 Gyr) the difference with − without
is taken in each of the three pairs. It is called an influence only if all three have the same sign and their mean is larger than the
standard deviation of the three runs without a hole. Otherwise the text says that no influence is seen. Bars form
at different times from equal galaxies with other random starts (Sellwood & Debattista 2009, MNRAS 398, 1279).

## Orbits

Every 0.1 Gyr the potential of all matter is frozen, made symmetric about the centre and the plane, and turned with the pattern speed. 20,000 disk
stars, drawn at random within 15 kpc, move in it for 3 Gyr. Their main frequencies in the frame of the bar give the class. f_x and f_z belong
to the motion along the bar and across the disk, f_R to the radius, and f_φ is the mean rate of rotation in that frame.

| Class | Condition, in this order | Types |
| --- | --- | --- |
| Irregular | f_x or f_R differs by more than 5% between the two halves | |
| Bar | \|f_R/f_x − 2\| ≤ 0.1 and mean radius inside corotation | along the bar (x1), across it (x2), against its rotation (x4), box |
| 4:1 | \|f_φ/f_R − 1/4\| ≤ 0.025 | |
| Corotation | \|f_φ/f_R\| ≤ 0.025 | |
| Outer Lindblad | \|f_φ/f_R + 1/2\| ≤ 0.05 | |
| Disk | all others | inside and outside corotation |

A bar orbit is a box if \|f_φ\| < 0.2 f_x. Otherwise it is x4 if f_φ < 0, x2 if the root mean square of y is larger than that of x, and x1 if not.
Bar orbits with |f_z/f_x − 2| ≤ 0.1 are also counted as bananas (Portail et al. 2015, MNRAS 450, L66).
The condition for the bar follows the same paper.

| Test of the program | Limit |
| --- | --- |
| Force of a Plummer sphere on the grid, from 1 to 10 kpc | 2% |
| Frequencies of a harmonic oscillator | 0.1% |
| Jacobi energy of the orbits, median error | 10⁻³ |
| Known orbits in a turning logarithmic bar: x1, x2, x4, box, corotation | all five recognised |
| A round disk | no more than 5% bar orbits |

Reported without a limit: how the shares change with twice the time and with other stars.

## What this would not show

One mass and one place of the hole, one galaxy, one feedback model. A hole of 10⁷ M☉ holds 0.02% of the disk mass. Its pull alone is far too weak to
destroy a bar, which takes several percent (Shen & Sellwood 2004, ApJ 604, 614). Any influence must come through the gas.

## Amendment 1, 25 December 2026: the orbit program

Made while the program was tested on known orbits and on the round disk at the start of the pilot. No bar and no orbit of a barred galaxy had been
measured. The bar, the runs and the rule for an influence are unchanged. With the first version 40% of the orbits
in the round disk counted as irregular, where there should be almost none, and the box orbit of the test counted as x1.

| Before | Now | Why |
| --- | --- | --- |
| Potential symmetric about the centre and the plane | Also mirrored at the long axis of the bar, and only its even waves up to m = 8 are kept | The noise of the particles, frozen into the potential, scattered the stars. In a disk averaged around the centre the radial frequency of 0.1% of the orbits changes, against 12% |
| Irregular: f_x or f_R differs by more than 5% between the halves | Irregular: the main line of f_x or f_R in one half is missing in the other. It counts as present if a peak at least half as high as the highest one lies within 5%, or within a quarter of a turn per half | Orbits with two lines of nearly equal height jumped between them. Near corotation a star turns less than once in the frame of the bar |
| Box: \|f_φ\| < 0.2 f_x | Box: \|f_φ\| < 0.9 f_x | x1, x2 and x4 turn exactly once around the centre per swing, so \|f_φ\| = f_x. A box passes the centre on both sides and has less |

Two limits are added: no more than 10% irregular orbits in the round disk, and no more than 10% of the regular orbits of a logarithmic bar called irregular.
Both were set after the first values were known. The program finds 59% of the chaotic orbits of that bar. The others change their
frequencies by less than 5% within the time, so **the irregular class is a lower limit**.

| Test | Result | Limit | |
| --- | ---: | ---: | --- |
| Force of a Plummer sphere, largest error | 0.9% | 2% | pass |
| Frequencies of an oscillator | 0.0013% | 0.1% | pass |
| x1, x2, x4, box, corotation | all five | all five | pass |
| Regular orbits called irregular | 7.0% | 10% | pass |
| Round disk at 40 and 30 km/s/kpc: bar orbits | 0.02%, 0.24% | 5% | pass |
| The same: irregular orbits | 5.7%, 6.9% | 10% | pass |
| The same: Jacobi energy, median error | 2 × 10⁻⁶ | 10⁻³ | pass |

`orbits.py test` and `orbits.py round RUN SPEED` repeat them. The x4 orbit is tested in the plane, because this family tips out of it when pushed (Heisler, Merritt & Schwarzschild 1982, ApJ 258, 490).

## Amendment 2, 25 December 2026: where the bar ends

Made after the first 0.7 Gyr of the pilot and 0.5 Gyr of the two other runs without a hole. No run with a hole had started.

The strongest ring inside 8 kpc can lie in a spiral arm. In the second start its angle then followed the arm and not the bar, and the pattern
speed fell to zero. Now the bar reaches from the centre as far as the direction of the m = 2 wave stays within 20° of its direction farther in.
Strength, radius and angle are taken inside that region. The limits (A₂ ≥ 0.2 for 0.2 Gyr) and the rule for an influence are unchanged.

The time of the bar in the pilot moves from 0.13 to 0.31 Gyr. The other two starts give 0.19 and 0.31 Gyr. All three bars form earlier than the 1.0 Gyr
predicted. They differ by up to 0.12 Gyr between galaxies that are equal except for their random start.

## Amendment 3, 25 December 2026: how orbit shares are compared

Made after all runs without a hole had finished. No run with a hole had started. The orbit program and the limits are unchanged.

A share at one time is noisy. In the third run without a hole the irregular share lies between 20.7% and 40.7% within the last 1 Gyr. It
follows the measured pattern speed (correlations of 0.63, 0.70 and 0.82 in the three runs, ten times each), so part of the scatter comes from the slope of the angle over only 0.1 Gyr.
The share of a run is therefore its mean over the ten times from 2.1 to 3.0 Gyr.

| Mean, 2.1–3.0 Gyr | Run 1 | Run 2 | Run 3 | Standard deviation |
| --- | ---: | ---: | ---: | ---: |
| x1 | 9.3% | 9.8% | 8.7% | 0.6% |
| Box | 12.7% | 14.0% | 10.6% | 1.7% |
| Irregular | 28.4% | 25.5% | 28.9% | 1.8% |

The rule for an influence stays: all three pairs have the same sign, and their mean difference is larger than this standard deviation. By chance alone
all three signs agree in one of four cases. With several classes, one that passes narrowly is no evidence, and the text must say how many were compared.
