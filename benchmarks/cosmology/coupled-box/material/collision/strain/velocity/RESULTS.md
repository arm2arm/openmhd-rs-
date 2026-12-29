# All six collisions finish when the closing speed comes from the velocities

**The six-case release passes.** All cases complete, including the one that [stopped before](../RESULTS.md) (256 layers, rate 16).
The [balance reader](../../balance.py) accepted all 198 stored pairs with its original limits. This releases the expanding sheet with this
pressure for registration under its own protocol. It does not resolve the cosmological shock.

## The cause of the stop

The [diagnosis in the protocol](PROTOCOL.md) holds for the Linux release build. The old mode stopped again at step 1,258, and its output up to
the stop is identical to the archived one. Its first eight trials converge. Trials 9 to 32 all change the velocity of layer 148 by
5.0526 × 10⁻¹³, just above the limit of 5 × 10⁻¹³. This is a cycle caused by rounding of the stored positions.

The new mode takes the closing speed from the velocities, which is the same quantity in exact arithmetic. The stopped case now completes its
4,096 steps with at most 10 of the 32 allowed trials. The tolerance, trial limit and clock are unchanged.

## Measurements

The exact shock speed is 0.875, and both sides agree to the digits shown. The L₁ errors use [5/16, 11/16]. The exact increase of log K is
0.09017350 and the exact pressure variation is 4.5. The last column counts samples, out of 32, in which both sides allow the exact pressure jump.

| Layers | Rate | Speed | Density L₁ | Pressure L₁ | Velocity L₁ | Δ log K | Pressure variation | Most trials | Both sides |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 16 | 0.876160 | 0.018292 | 0.028197 | 0.015974 | 0.08989230 | 5.854 | 10 | 25 |
| 64 | 32 | 0.876158 | 0.018297 | 0.028204 | 0.015972 | 0.08989290 | 5.855 | 8 | 25 |
| 128 | 16 | 0.875049 | 0.009860 | 0.016126 | 0.008009 | 0.09000213 | 6.865 | 10 | 30 |
| 128 | 32 | 0.875050 | 0.009857 | 0.016122 | 0.008010 | 0.09000222 | 6.863 | 8 | 30 |
| 256 | 16 | 0.874897 | 0.005383 | 0.008813 | 0.004408 | 0.09005175 | 7.670 | 10 | 31 |
| 256 | 32 | 0.874897 | 0.005364 | 0.008769 | 0.004418 | 0.09005166 | 7.626 | 8 | 31 |

- **Against the old mode:** in the five cases that it completed, no measurement differs by more than 7.9 × 10⁻¹¹. The reporting level was
  10⁻⁶, so the change acts only on rounding.
- **Grid refinement:** all three profile errors fall at both rates, by factors of 1.75 to 1.99 per doubling.
- **Against the local law at 256 layers:** the density, pressure and velocity errors are 23.0%, 21.2% and 12.0% lower at rate 16, and
  23.5%, 22.0% and 11.5% lower at rate 32. The pressure error is higher at 64 and 128 layers.
- **Energy:** the largest drift is 1.5 × 10⁻¹⁴. The smallest entropy ratio is 0.9999999999999991.

## What stays open

- **Pressure still oscillates.** The variation grows from 5.9 to 7.6 with refinement, away from the exact 4.5. This property of the strain
  law is unchanged by the new closing speed.
- **The speed at 256 layers is slightly low** (0.874897). The local law was closer to 0.875.
- The clock changes do not all fall with grid refinement.
- This control has no gravity, expansion, cooling or particles.

## Reproduce

The runs used the locked release build at `b817f7e21`, one CPU and one thread each. The [controls](controls/provenance.json) are 13 Rust tests, four
reader tests and the old mode. The [raw outputs](../../../../../../RAW_OUTPUTS.md) are outside Git. From this directory:

    python3 ../../../../../../raw_outputs.py fetch benchmarks/cosmology/coupled-box/material/collision
    python3 -B release.py | cmp - results.json

The [decision](results.json) contains every measurement and all comparisons. Python 3.9 and 3.14 give identical bytes.
