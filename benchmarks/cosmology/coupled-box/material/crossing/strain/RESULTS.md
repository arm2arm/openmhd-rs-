# The early heating came from the pressure law, and the gas shock forms later

With the [common-strain pressure](PROTOCOL.md) almost all of the heat before the cold fold disappears. At 128 layers the excess over the reversible run
falls from 2.494% to **0.039%**. Two of three groups pass. **The last group failed:** one run used up its 32 trials at a = 0.569. The gas shock stays unresolved.

## Heating before the fold

All five [runs to a = 0.399](through-98.json) pass. The excess is the gas internal energy over that of the reversible run with the same
grid and clock, minus one. The local law is the one of the [earlier runs](../refine/RESULTS.md).

| Layers | Clock | Excess, local law | Excess, new law | Central density, new law | Central K / K₀, new law |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 384 | 63.889% | 32.272% | −14.559% | 1.56668 |
| 32 | 384 | 27.182% | 5.206% | +2.110% | 1.05036 |
| 64 | 384 | 8.950% | 0.532% | +0.606% | 1.00121 |
| 128 | 384 | 2.494% | 0.039% | +0.045% | 1.00002 |
| 128 | 768 | 2.494% | 0.039% | +0.045% | 1.00002 |

- **Cause:** by the rule fixed in the protocol, 98% of the early heating at 128 layers was a property of the local pressure law, not of the gas.
- **Refinement:** the excess falls by factors of 6.2, 9.8 and 13.6 per doubling. The local law gave 2.4, 3.0 and 3.6.
- **Time step:** halving it changes the excess at 128 layers by less than 0.0001 percentage points.
- At 16 layers a third of the excess remains, so that grid is too coarse for this flow.

## Through the particle crossing

All three [runs to a = 0.461](through-128.json) pass. The central particles pass each other at a = 0.43383 on 128 layers, as before. The gas is still nearly
adiabatic there: its heat exceeds that of an adiabat with the same density by 0.3% at 128 layers. The local law gave 5.9%.

**No sample shows a front.** At all 60 common epochs after a = 0.4, on both sides, the layers around the largest pressure drop are not separated
into two states. This holds on native layers and on the shared intervals. The [earlier candidates](../refine/RESULTS.md#through-the-particle-crossing) at
these epochs existed only in the flow that the local law had heated.

## The group to a = 0.625 failed

The run with 128 layers and clock 384 stopped at step 346 of 384. The change per trial fell by a steady factor of 0.498 and was 7.2 × 10⁻¹³ after 32 trials, above
the limit of 5 × 10⁻¹³. This is slow convergence, unlike the [rounding cycle](../../collision/strain/velocity/RESULTS.md) in the collision. It came close to the epoch
at which the [first pressure law](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit) had failed, a = 0.568. Nothing was retuned.

The [stop audit](stopped.json) checks all 345 accepted steps of that run and the two other runs, which completed. These are single measurements, not a release:

| Layers | Clock | Last a | Heat over adiabat | Same, local law | Front first seen at a |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 384 | 0.6250 | 1.657 | 1.768 | 0.610 |
| 128 | 384 | 0.5695 | 1.213 | 1.268 | 0.537 |
| 128 | 768 | 0.6250 | 1.572 | 1.601 | 0.536 |

- A pressure front appears only near a = 0.54 at 128 layers. Every front sample there **contradicts** the relations of an ideal shock. On the shared intervals no
  front separates up to a = 0.569. By the protocol the shock is unresolved.
- The two central layers stay on their first adiabat (K / K₀ = 1.0002 at 128 layers). The local law gave 1.06.
- At 128 layers and a = 0.625 the pressure has 5.9% more variation than a single peak, against 1.2% with the local law. This law damps oscillations less.

## Checks

The [49 controls](controls/provenance.json) passed before the first run. The five older commands gave their archived output bit for bit, so the shared code did not change
them. In all accepted steps the mechanical energy balance holds to 3 × 10⁻¹⁸, and no layer lost entropy beyond rounding. All starts match the reversible runs byte for byte.

    python3 ../../../../../raw_outputs.py fetch benchmarks/cosmology/coupled-box/material
    python3 -B strain.py rows --through 98 | cmp - through-98.json
    python3 -B strain.py rows --through 128 | cmp - through-128.json
    python3 -B stopped.py | cmp - stopped.json

The replay needs NumPy. `stopped.py` returns status 1. `strain.py rows --through 192` rejects the last group.

## Next

The equations of a step stay the same however they are solved. A faster iteration with the same limit of 5 × 10⁻¹³ needs its own registration, then the last group can be repeated.
This is a one-dimensional sheet without cooling or magnetic field. It qualifies no three-dimensional box.
