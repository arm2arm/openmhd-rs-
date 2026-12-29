# Gas heating and particle crossings in an expanding sheet

## Before the cold fold

Each of the six [first histories](through-98.json) reproduced
the smooth reference's initial states and loads byte for byte.
All 882 step records passed the [engineering requirements](PROTOCOL.md).
No particle labels had reversed at a = 0.3990756424. All six
runs already showed irreversible heating.

The table uses the 384 clock. The last column compares integrated
internal energy with the [reversible run](../precursor/through-98.json)
on the same grid and clock. The preceding column divides heat by
the adiabatic prediction for the **current** density profile.
Changing the pressure changes the profile as well. The two
comparisons therefore have different denominators.

| Layers | Mean Δ log K | Central K / K₀ | Heat / current adiabatic | Heat above reversible run |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 0.35546 | 2.16376 | 1.81378 | 63.89% |
| 32 | 0.16603 | 1.49923 | 1.35040 | 27.18% |
| 64 | 0.05796 | 1.16922 | 1.11684 | 8.95% |

On the 64-layer run at 384, the central pair was 8.92% less
dense than in the smooth reference. Its pressure was 0.0645%
higher. The sum of H was 7.7150 × 10⁻⁷, while the sum of heat
increments above reversible compression at each closing width
was 7.7282 × 10⁻⁷. The signed expansion residual summed to
−1.3240 × 10⁻¹⁰. The largest absolute mechanical residual in
any of the six runs was below 4.28 × 10⁻¹⁹.

The mass below the original entropy floor was zero. In contrast
to the [earlier fixed-cell profiles](../../shock-profile/README.md)
there is no cancellation between large positive and negative
entropy changes. The dissipative pressure acts throughout smooth
compression. The large change with resolution makes it unsafe
to attribute this early heat to a gas shock.

The [workflow archive](rows/provenance.json) includes 18 Rust
controls and 19 Python controls. All passed before the first
six evolutions. The Linux release used revision `6e69ad125c`.
Use `python3 -B crossing.py rows --through 98` here to check the
initial states, both force quadratures and every work update.

## First reversal of the central particle labels

All six [histories to a = 0.46050394](through-128.json) reproduced
the earlier releases exactly through END = 98. All 1,152 recorded
steps passed the work and entropy checks. The particle coordinates
crossed without reordering the labels or reversing a gas layer.
The table reports the first zero of the interpolated separation
of labels N/2 ± 1. The last two columns use the 384 clock at the
end of the run.

| Layers | Reversal a at 192 | Reversal a at 384 | Central K / K₀ | Mean Δ log K |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 0.44638900 | 0.44638691 | 2.49899 | 0.49586 |
| 32 | 0.43680781 | 0.43680728 | 1.60742 | 0.24789 |
| 64 | 0.43443012 | 0.43442907 | 1.19761 | 0.09454 |

Each measured reversal came later than the analytic unsoftened
cold fold at 0.4. The maximum absolute density difference on the
same 16 material intervals at 384 increased from 0.03665 on the
16 to 32 comparison to 0.03724 on the 32 to 64 comparison.
The largest clock difference was below 6.60 × 10⁻⁷. The signed
raw expansion defect reached 1.18 × 10⁻¹¹ in magnitude over
one step. The mismatch with its predicted offset stayed below
4.28 × 10⁻¹⁹. The two quantities are reported separately.

The original screen covered 270 samples after a = 0.4 across both
clocks. Both sides gave the same counts. All 90 on 16 layers
lacked support. At 32 layers the two flanks failed to separate
in 12 samples, and the other 78 had incompatible jumps. At 64
layers the two independent interval tests overlapped in all 90
samples, including before the particle reversal. This is a
necessary condition. It does not show that the same jump can
explain the density, velocity, pressure and entropy ranges.
Replay with `python3 -B crossing.py rows --through 128`.

A [retrospective entropy comparison](jump/RESULTS.md) excludes
the same ideal jump for all 90 fine-grid samples on both sides.
At the last sample on the 384 clock, the required ratio of
downstream to upstream entropy variables was at least 2.394.
The largest sampled ratio was 1.370.

## The final group stopped at the iteration limit

**The group failed.** At 64 layers with the 192 clock, step 172
reached a = 0.56810411245. The next Picard solve failed to converge
within 32 iterations. The last twelve accepted steps used 26, 27,
28, 29, 30, 30, 31, 31, 31, 31, 24 and 32 iterations. There is no
state or final velocity change for the rejected step. The other
five runs reached a = 0.625. No clock or limit changed.

The [stop audit](stopped.json) verified the six original digests
and earlier prefixes. It reconstructed all 1,708 accepted steps
in the final group. The largest absolute mechanical residual was
below 8.32 × 10⁻¹⁹. The incomplete run's minimum gas width was
0.00152650 at the last accepted boundary. Its raw expansion defect
had accumulated to −1.4382 × 10⁻⁹.

The completed 64-layer run at 384 used at most 18 iterations.
At the endpoint the thermal ratio relative to the adiabat for
the current density was 1.7681. At 16 and 32 layers with the same
clock the values were 3.5180 and 2.2905. These are measurements
from individual runs. The missing endpoint prevents a paired
fine-grid comparison and holds the last release at 128.

Run `python3 -B stopped.py` in this directory to reproduce the
record. A verified stop prints the complete JSON and returns
status 1. An error in the archive or failed reconstruction does
not produce that report.

The [pressure response](iteration/RESULTS.md) grew near the stop.
A [separate comparison](relaxed/RESULTS.md) reached the endpoint
with smaller trial gas corrections. It retains the original
failure here and finds no common entropy jump in the sampled ranges.
With a [pressure that ignores shared compression](strain/RESULTS.md)
almost all of the early heating disappears.
