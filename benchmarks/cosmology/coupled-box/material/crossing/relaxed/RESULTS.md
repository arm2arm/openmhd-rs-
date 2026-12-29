# Both clocks reach a = 0.625 with smaller gas corrections

The [fixed relaxation factor](PROTOCOL.md) let the 64-layer run at
192 complete step 173 in 16 iterations. The final change before
relaxation was 1.124 × 10⁻¹³ against 5 × 10⁻¹³. Both clocks reached
the requested endpoint within the original 32 iterations per step.
The [original failed run](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit)
still ends at step 172. The change applies only to the separate
`relaxed` command.

## What changed along the common history

The [first pair](through-128.json) passed all checks at a = 0.460504.
The [longer pair](through-192.json) reproduced both shorter histories
byte for byte through their final states. Initial data matched the
original solver exactly. Each row below counts iterations over the
common accepted steps only. The last column gives the largest absolute
gas density change at any matched layer and epoch, in the
[original units](../../PROTOCOL.md).

| End | Clock | Shared steps | Original iterations | Relaxed iterations | Max absolute Δρ |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 128 | 192 | 128 | 1,060 | 1,834 | 2.601 × 10⁻¹³ |
| 128 | 384 | 256 | 1,652 | 3,584 | 2.733 × 10⁻¹³ |
| 192 | 192 | 172 | 1,999 | 2,494 | 5.978 × 10⁻¹³ |
| 192 | 384 | 384 | 3,372 | 5,447 | 4.644 × 10⁻¹³ |

Relaxation increased the total work on each shared history. At
coarse step 172 it reduced the iteration count from 32 to 15.
The full coarse run needed 2,830 iterations with a peak of 18.
The fine run needed at most 15. The largest changes in gas and
particle canonical velocities on the shared histories were below
2.50 × 10⁻¹³ and 1.39 × 10⁻¹⁶.

The largest absolute mechanical residual was below 1.75 × 10⁻¹⁸.
The accumulated raw expansion defects were −1.7440 × 10⁻⁹ and
−4.3601 × 10⁻¹⁰ in clock order. At a = 0.625 the internal energy
relative to the adiabat for the current density was 1.76777 and
1.76805. On the common 16 mass intervals, the maximum absolute
density difference between clocks rose from 6.5974 × 10⁻⁷ at
the first endpoint to 4.2508 × 10⁻⁵ at the second. These differences
measure time sensitivity at one spatial resolution.

## The sampled flanks still do not support a common shock

The [entropy diagnostic](ENTROPY.md) used the last pair once.
The two sides yielded identical [counts](entropy.json). The first
two rejection columns come from the original pressure screen.
Every candidate that reached the entropy comparison failed it.

| Clock | Frames after a = 0.4 | Flanks inseparable | Incompatible jump | Disjoint entropy | Remaining |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 192 | 94 | 3 | 58 | 33 | 0 |
| 384 | 188 | 7 | 115 | 66 | 0 |

After the measured central particle reversal, 16 and 31 candidates
respectively reached the entropy test. The negative result therefore
persists after reversal. This test constrains the sampled locations.
It also rejects some profiles of a [known shock](../jump/RESULTS.md#control-with-a-known-shock).

## Reproduce the comparison

The [receipts](rows/provenance.json) include 22 Rust controls, eight
reader controls and four trajectories on the Linux build at
`e8c5fb61c0`. The initial report code used the final original verdict
for both lengths. Before reducing the histories, the label was
corrected to use the requested endpoint and [three reader controls](report-controls/provenance.json)
passed again. The original verdict is true at 128 and false at 192.
From this directory run

~~~sh
python3 -B relaxed.py rows --through 128
python3 -B relaxed.py rows --through 192
python3 -B entropy.py
~~~
