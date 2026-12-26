# A gas disc that stirs itself

Written on 25 December 2026, before any run of this size. Small trials (12 or 16 wide, at
most 5 cells per unit length, up to t = 16) had only shown that the program works. None
of them had become turbulent.

A disc that cools gets so thin that its own gravity makes spiral waves. Their shocks heat
the gas again. The disc settles where heating and cooling balance ([Gammie
2001](https://doi.org/10.1086/320631)). The program is
`crates/galaxy-sim/examples/disc.rs`.

## Setup

Units: surface density Σ, first speed of sound c and angular velocity Ω are 1. The shear
is q = 3/2 and γ = 5/3. The layer starts isothermal, at rest in its own gravity and that
of the star, with Q = c Ω / (π G Σ) = 1 and smooth random motions of about 0.14 c on each
axis. The box is 20 × 20 × 6 with closed walls at z = ± 3. The heat falls by a factor e in
the time β / Ω.

| Run | Cells per unit length | β | Dust |
| --- | ---: | ---: | --- |
| A | 5 | 10 | – |
| B | 8 | 10 | – |
| C | 5 | 20 | – |
| D | 5 | 10 | 1% of the mass, stopping time 0.1 / Ω in the middle plane |

All run to t = 100 / Ω. Means are taken from t = 50 on.

## Checks

T is the sum of the Reynolds stress and the stress of gravity, integrated over the
height, and U is the heat, both per area.

1. **Energy.** The sides do the work q Ω T. From t = 20 to 100, the change of the energy
   (heat, motion relative to the orbit, gravity, and work owed to the gas) plus the heat
   lost by cooling, minus the heat added by the floor, equals that work to 5% of the heat
   lost.
2. **Balance.** In the mean, q Ω T = Ω U / β to 10%. For γ = 5/3 this means a stress of
   0.1 of the pressure at β = 10 and of 0.05 at β = 20.
3. **Resolution.** The mean stress over pressure of A and B agrees to 15%, and the mean
   speed of sound to 10%.
4. **Mass.** The mass changes by less than 1e-9.

Run D has no limits. It gives the height of the dust layer, for a later comparison with
[Riols et al. (2020)](https://arxiv.org/abs/2003.01167). Clumps are reported and not
judged: in published work, their formation depends on chance and on the resolution.

If the disc is not turbulent at t = 50, checks 2 and 3 fail.

## Amendment 1, 25 December 2026: longer runs

Written after run C had ended and while A, B and D were at t = 88, 13 and 68. No later time of any run was known.

**Run C fails check 2.** Its stress is 0.034 of the pressure where the balance needs 0.050, 31% too little against a limit of 10%. The
energy closes to 3.6%, so check 1 passes. The disc had not settled. A burst of stress at t = 30 to 50 heated it, and it
cooled again until t = 80. Its window from 50 to 100 holds only 2.5 of its cooling times β / Ω. This failure stays in the results.

A run that fails check 2 is continued and judged once more:

- its mean is taken over the last 10 cooling times, and it ends at t = 100 + 10 β: t = 300 for C, and t = 200 for the runs with β = 10;
- the limit stays at 10%, and check 1 is taken from t = 20 to the new end;
- there is no third window. If it fails again, the result is a failure.

## Change of the program during run B, 26 December 2026

Run B would have taken about two days more. Before its window, which begins at t = 50, it goes on from its restart file with revision 78d5769c, in which the
processes [divide the disc](../node-scaling/README.md). This changes the order of the sums and nothing in the method. Run W of the
[dust layers](../dust-layers/PROTOCOL.md) was moved in the same way, and at the one time compared both programs gave the same row. No limit changes.
