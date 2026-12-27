# The 2,048 grid resolves the radial shock comparison at three times

At ε = 0.025 all four pairs passed the [registered comparison](PROTOCOL.md).
The largest displacement of the discrete pressure drop was one fine
face at t = 0.85, or **0.2865%** of the fine radius. At every time
both the displacement and the fine spacing were below the 0.5%
limit. The [previous doubling](../finer/RESULTS.md) met the original
middle-epoch criterion but could not resolve that budget with one face.

| Time | Radius at 1,024 | Radius at 2,048 | Shift in fine faces | Fine spacing / radius |
| ---: | ---: | ---: | ---: | ---: |
| 0.75 | 0.12402344 | 0.12402344 | 0 | 0.3937% |
| 0.80 | 0.14648438 | 0.14648438 | 0 | 0.3333% |
| 0.85 | 0.17089844 | 0.17041016 | −1 | 0.2865% |

Halving the step bound, moving the wall from radius 2 to 3 and
lowering ambient density tenfold each gave the primary 2,048
position at all three times. Every run passed the outward shock,
core exclusion and thermodynamic checks. The fine primary speed
from the two outer times was 0.463867 in code units. The upstream
Mach number at 0.80 was 4.261.

## Profile changes

Each entry is the largest of the six scaled L1 changes in density,
specific thermal energy and radial velocity across the whole and
resolved regions, in percent of the fine primary normalization.
The limit is 1%. Both grid maxima came from the full thermal profile.

| Comparison | t = 0.80 | t = 1.25 |
| --- | ---: | ---: |
| 1,024 to 2,048 | 0.036262 | 0.054024 |
| Half step bound | 0.000225 | 0.002691 |
| Wall radius 3 | <0.000001 | <0.000001 |
| Ambient density 10⁻⁷ | 0.000616 | 0.000894 |

This establishes discrete agreement at the sampled times for the
unmagnetized spherical model at one softening. It leaves the
sub-cell location and three-dimensional collapse unresolved.
The [earlier failed comparisons](../RESULTS.md) stand, including
the other two softenings.

## Replay

The [38 REANA records](rows/provenance.json) cover ten Rust and
18 reader controls, five [early runs](through-20.json) and five
[full histories](through-125.json) on the Linux build at `290bf4a9fc`.
All 110,935 full-history steps passed the engineering checks. Maximum
mass and total energy drift were below 2.38 × 10⁻¹⁴ and 4.86 × 10⁻¹⁴.
The independent field error was below 1.80 × 10⁻¹¹ and the minimum
pressure exceeded 1.58 × 10⁻¹⁰.

Run `python3 -B resolution.py rows --through 125` here. It replays
the earlier ladders, requires byte-identical 1,024 outputs at both
releases and checks all five early prefixes against the full runs.
