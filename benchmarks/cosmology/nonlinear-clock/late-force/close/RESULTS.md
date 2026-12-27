# The close pairs pass the force limit, with increasing errors on finer grids

All [36 registered comparisons](PROTOCOL.md) passed for the same
late Rust state at a = 1. The largest relative RMS error was 0.04081%
or less against the 5% limit. Both target sets show increasing
absolute and relative error as the PM grid is refined. This extends
the [earlier force sample](../RESULTS.md) to the entire population
inside spline support. It provides no evidence of decreasing force
error with refinement.

The close set contains all **2,339 particles** with at least one
neighbour closer than 0.028 comoving Mpc/h. The dense set contains
the 128 smallest distances to a 32nd neighbour among the other
particles. The reference RMS accelerations are 3,312,982 and
2,205,107 in (km/s)²/(Mpc/h), respectively. The table gives
absolute vector RMS errors in those units with the corresponding
percentage of the reference in parentheses. It uses αL = 6.
Whole-cell shifts give the same numbers at the precision shown.

| PM grid | Close, origin | Close, half-cell shift | Dense, origin | Dense, half-cell shift |
| --- | ---: | ---: | ---: | ---: |
| 128³ | 106.72 (0.00322%) | 107.02 (0.00323%) | 230.44 (0.01045%) | 237.44 (0.01077%) |
| 256³ | 217.22 (0.00656%) | 218.42 (0.00659%) | 545.07 (0.02472%) | 556.28 (0.02523%) |
| 512³ | 289.27 (0.00873%) | 287.33 (0.00867%) | 889.50 (0.04034%) | 899.77 (0.04080%) |

The two Ewald sums agreed to 2.76 × 10⁻¹⁴ relative RMS in the close
set and 3.46 × 10⁻¹⁴ in the dense set. An independent periodic bin
search recovered all 1,197 unordered pairs. Computing the displacement
after dividing both positions by the box length changed the summed
compact pair contributions by 3.96 × 10⁻¹³ relative RMS or less.
Replacing the enclosed spline polynomial with radial quadrature
changed them by 1.53 × 10⁻¹⁵ or less. Neither accounts for the
observed resolution dependence.

At a fixed ε the absolute error here is small relative to the
[50.37% force change under halving ε](../../softening/RESULTS.md)
in the entire catalogue. Those statistics have different denominators
and target sets. Neither decides the timestep, matched power or halo
comparisons in [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).

## Replay

The [geometry manifest](targets.json) was frozen at `f894563b` before
the two direct sums. The [REANA receipts](logs/provenance.json)
identify the three selection controls and twelve force jobs. The
[report](results.json) retains signed biases, absolute and relative
errors and the original packet digests. The [compressed samples](../../../../RAW_OUTPUTS.md)
store both reference vectors and all nine native vectors for each ID.
Use the [registered commands](PROTOCOL.md#execution) and the existing
native packets for a full replay. Write the sample file to a fresh
path when replaying with a different gzip implementation.
