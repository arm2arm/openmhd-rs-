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
