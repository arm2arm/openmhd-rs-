# The radial profiles converge before the shock position

All 18 physical cases reached t = 1.25, including three softenings,
three base resolutions and separate time, wall and ambient controls.
Every final grid pair met the [1% profile budget](PROTOCOL.md).
**No softening met every shock requirement.** A three-dimensional
comparison cannot yet use this ladder as a qualified radial reference.

## At t = 0.80

Radii are in initial cloud radii. A candidate is the selected pressure
drop, even where an entropy test fails. The last column uses the
512-shell-per-radius reference for the denominator.

| ε | Core cut | 128 | 256 | 512 | Change 256 → 512 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.100 | 0.300 | 0.1328125 | 0.1328125 | 0.1308594 | No supported front |
| 0.050 | 0.150 | 0.1406250 | 0.1406250 | 0.1386719 | 1.408%, inside core |
| 0.025 | 0.075 | 0.1484375 | 0.1484375 | 0.1464844 | 1.333%, outside core |

At ε = 0.1 all six trajectories lacked the entropy rise at 0.75.
The 128 grid also lacked it at 0.80. At ε = 0.05 the density,
pressure, compression, entropy and speed tests passed, but the
measured front lies inside 3ε. At ε = 0.025 the fine radius moved
from 0.125 to 0.146484375 to 0.171875 over the three observations.
The inferred speed was 0.46875 and the upstream Mach number 4.291.
The 256 and 512 runs agreed at the two surrounding times and differed
by one fine face at 0.80. The 128 and 256 values had agreed exactly.
At this radius even one 512-grid spacing is 1.333%, above the 0.5%
budget. Agreement of the two coarser face indices after rescaling
does not determine the shock location within either shell.

## Profile differences

The table gives the largest of the full and resolved scaled L1
differences in each variable, in percent, comparing 256 to 512.
The [full report](through-125.json) also retains the distinct central,
exterior and whole-domain comparisons and the two pieces of the bin
containing the cut.

| ε | Time | Density | Specific internal energy | Radial velocity |
| ---: | ---: | ---: | ---: | ---: |
| 0.100 | 0.80 | 0.09969 | 0.44808 | 0.12452 |
| 0.100 | 1.25 | 0.33733 | 0.69250 | 0.27339 |
| 0.050 | 0.80 | 0.15670 | 0.28620 | 0.09069 |
| 0.050 | 1.25 | 0.20549 | 0.27636 | 0.11521 |
| 0.025 | 0.80 | 0.19901 | 0.27667 | 0.11578 |
| 0.025 | 1.25 | 0.16196 | 0.26605 | 0.10460 |

At 512 cells per radius the largest corresponding differences for
half the step bound, radius 3 and one tenth of the ambient density
were below 0.0105%, 0.00002% and 0.0021% respectively. Each of these
controls selected the same middle face as its primary run. Changing
softening had a much larger effect. Decreasing ε from 0.05 to 0.025
changed the full-cloud density by 7.10% and the specific internal
energy by 17.56% at 0.80. A comparison needs the same softened law.

## Checks and replay

The [58 REANA records](rows/provenance.json) include ten exact Rust
tests, twelve reader controls, 18 [early runs](through-20.json)
and 18 complete runs from source `58ab534eb1`. Every early prefix
reproduced byte for byte. The largest absolute mass and total energy
errors at accepted times were below 9.55 × 10⁻¹⁵ and 2.09 × 10⁻¹⁴.
The independent probe sums agreed within 3.43 × 10⁻¹². The minimum
pressure across both stages exceeded 1.61 × 10⁻¹⁰ without a floor.
The [shell records](rows/) include all output times.

Run `python3 -B radial.py rows --through 20` here for the pilot.
Use `python3 -B radial.py rows --through 125` to reconstruct the
entire comparison. Exit status 1 reports the measured reference
failures. An invalid archive returns status 2. No three-dimensional
or magnetic result follows from this spherical reference alone.
