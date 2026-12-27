# Why the narrow strip cannot reproduce the square at Ωt = 18

The [registered four-case comparison](PROTOCOL.md) is infeasible.
In the γ = 5/3 square at both caps, two different rows that a
strip must represent by a single value require mutually exclusive
values. This happens even if the putative strip can choose each
conserved variable independently. No strip histories or finer
grids were run. The accepted [square energy and transport checks](../RESULTS.md)
are unchanged.

## Measurements from the archived cells

The [preflight](PREFLIGHT.md) checked all 12 saved square frames.
Each frame has 128 radial indices, four azimuthal indices modulo 4
and five conserved variables. The counts below are disjoint sets
of permitted values among these 2,560 groups at Ωt = 18. The density
RMS and its upper bound are in code units. A repeated strip must
also satisfy this bound to respect both density requirements.

| γ | Initial cap | Mass | x momentum | y momentum | z momentum | Energy | Transverse RMS | Upper bound |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 1/256 | 0 | 0 | 0 | 0 | 0 | 5.26 × 10⁻¹⁰ | 3.18 × 10⁻⁸ |
| 2 | 1/512 | 0 | 0 | 0 | 0 | 0 | 1.19 × 10⁻⁹ | 3.18 × 10⁻⁸ |
| 5/3 | 1/256 | 40 | 51 | 83 | 0 | 72 | 5.85 × 10⁻⁸ | 3.73 × 10⁻⁸ |
| 5/3 | 1/512 | 40 | 56 | 96 | 0 | 97 | 1.19 × 10⁻⁷ | 3.73 × 10⁻⁸ |

For example, at γ = 5/3 and cap 1/512 the radial momentum per unit
area at column 127 is 0.13647337239301627 in row 33 and
0.13647426566106793 in row 93. Both rows map to strip row 1
with zero-based indexing. Each allows an absolute error of 10⁻⁸.
Even the nearest ends of the two allowed intervals are
8.73 × 10⁻⁷ apart.

No saved frame at 6 or 12 violates either condition. In the
1,153 stress samples per history, the weaker RMS bound based on
the mean and variance first excludes γ = 5/3 at 17.875 for cap
1/256 and 17.65625 for cap 1/512. The γ = 2 histories show no
such exclusion. These are necessary conditions only. The data
do not establish the origin of the transverse variation or
convergence of either radial ridge. Resolving both requires keeping
the transverse degrees of freedom of the full domain.

## Reproduce the decision

Run `python3 -B compatibility.py` here. Exit 1 with the
[recorded report](compatibility.json) indicates exclusion.
The reader checks the archived commands, complete output and
checkpoint hashes against the [balanced release](../through-18.json)
and [radial profiles](../ridges-18.json). Every positive interval
gap uses exact rational comparisons of the binary64 values against
the decimal tolerance. The [20 driver checks](rust-controls/provenance.json)
and [seven reader checks](controls/provenance.json) run individually
on REANA. Neither set can replace the full-width measurement.
