# The smallest-softening radial reference agrees at the middle epoch

For ε = 0.025 the 512 and 1,024 grids put the strongest pressure
drop at r = 0.146484375 at t = 0.80. All three 1,024 controls did
too. The front passed the density, pressure, velocity and entropy
screens at each observation and moved outward. The primary fine
upstream Mach number was 4.277. The [registered discrete comparison](PROTOCOL.md)
passed. The two surrounding times show the limit of that agreement.

| Time | Radius at 512 | Radius at 1,024 | Difference in fine cells | h/r at 1,024 |
| ---: | ---: | ---: | ---: | ---: |
| 0.75 | 0.1250000 | 0.1240234 | −1 | 0.787% |
| 0.80 | 0.1464844 | 0.1464844 | 0 | 0.667% |
| 0.85 | 0.1718750 | 0.1708984 | −1 | 0.571% |

One fine face still spans more than the 0.5% radius budget.
The test compares the discrete locations at the registered time.
It cannot establish that the physical shock is localized to 0.5%
between faces, or that its displacement meets this budget at the
surrounding times. The [earlier grid pair](../RESULTS.md) failed
the same middle-epoch test. Both larger softenings retain their
failed support decisions. No three-dimensional run is released.

## Changes in the gas profiles

The entries give the **largest** of the six scaled L1 changes in
density, specific thermal energy and radial velocity across the
whole and resolved cloud, in percent. All use the primary 1,024
run for the denominator. The limit is 1%.

| Comparison | t = 0.80 | t = 1.25 |
| --- | ---: | ---: |
| 512 to 1,024 | 0.090766 | 0.115796 |
| Half step bound | 0.000486 | 0.004905 |
| Wall radius 3 | <0.000001 | 0.000014 |
| Ambient density 10⁻⁷ | 0.000617 | 0.005110 |

The [34 REANA records](rows/provenance.json) include ten Rust tests,
14 reader tests, five [early runs](through-20.json) and five [full
histories](through-125.json) on the Linux release at `3b0b4da755`.
The 512-grid histories reproduced the earlier release byte for byte.
All five full histories reproduced the early prefixes. Over the full
histories mass drift was below 1.67 × 10⁻¹⁴ and total energy drift
below 3.05 × 10⁻¹⁴. The largest independent field difference was
below 6.77 × 10⁻¹². The minimum pressure exceeded 1.59 × 10⁻¹⁰.

Run `python3 -B finer.py rows --through 125` here to recompute the
profile and shock comparisons, both stages and the previous ladder,
including the three original negative decisions.
