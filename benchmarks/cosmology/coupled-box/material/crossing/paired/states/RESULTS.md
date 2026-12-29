# One pair of gas states can satisfy all jump conditions wherever the ranges overlap

**In the paired-pressure sheets every epoch that passed the earlier overlap test also admits one consistent pair of gas states, on both sides at once.**
This holds for 140 of 188 epochs on clock 384 and 279 of 375 on clock 768. The [protocol](PROTOCOL.md)
was registered before the calculation. It uses the stored histories only. No new gas evolution was run.

This is still a necessary condition. The pair may combine values from different layers of a flank.
It establishes no shock speed and no convergence. On the same physical intervals as the 64-layer run
[entropy ruled out a common jump](../RESULTS.md) at all 60 shared epochs, and that verdict stands. **The gas shock remains unresolved.**

| History | Epochs | Overlap before | One consistent pair | Ruled out now | Undecided |
| --- | ---: | ---: | ---: | ---: | ---: |
| Isolated collision, 64 layers, both rates | 32 | 20 | 17 | 3 | 0 |
| Isolated collision, 128 layers, both rates | 32 | 26 | 15 | 11 | 0 |
| Isolated collision, 256 layers, both rates | 32 | 29 | 17 | 12 | 0 |
| Paired pressure, 128 layers, clock 384 | 188 | 140 | 140 | 0 | 0 |
| Paired pressure, 128 layers, clock 768 | 375 | 279 | 279 | 0 | 0 |
| Original pressure, 128 layers, clock 384 | 188 | 0 | 0 | 0 | 0 |
| Original pressure, 128 layers, clock 768 | 375 | 0 | 0 | 0 | 0 |

The counts are per side. Left and right agree in every row.

- **After the particles reverse,** 105 and 210 epochs of the paired sheets admit a pair. These are all epochs with an overlap in that interval.
- **The check can miss a real shock.** The isolated collisions contain a known Mach-two shock, and yet 3 to 12 of their 32 epochs are ruled out.
  The two samples on a flank do not always contain the exact states, so an exclusion does not show that the shock is absent.
- **Numerical limits played no part.** The longest search visited 24 intervals of the allowed 8,192. The largest residual of a pair in the jump equations is 2.3 × 10⁻¹⁵.

## Checks

All eight synthetic checks passed on REANA ([records](controls/provenance.json)). Three of them never started on 27 December:
the exact Mach-two shock, the change of units and velocity offset, and the projection. They ran on
29 December as group `wit29p` with the same files, commands, container and resources. The histories were reduced after all eight had passed.

[Counts and extremes](results.json) come from the first command. The second also prints the state pair of every epoch. Both need the
[raw outputs](../../../../../../RAW_OUTPUTS.md).

```sh
python3 -B review.py | cmp - results.json
python3 -B review.py --full
```
