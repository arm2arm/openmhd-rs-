# Do the sampled states agree on a single compression?

**None of the 90 fine-grid samples from the expanding sheets
passed the additional entropy check on either side.** The original
density and velocity interval tests overlapped in all 90. The
[retrospective test](PROTOCOL.md) asks whether the entropy jump
also fits the same range of gas compression.

## What the overlapping intervals missed

At the last sample on 64 layers with the 384 clock, the right
flanks give the following bounds. The [full record](jump-128.json)
keeps the original and additional outcomes for every side.

| Quantity | Lower | Upper |
| --- | ---: | ---: |
| Measured density ratio | 3.30384 | 5.74695 |
| Density ratio inferred from pressure | 2.91331 | 3.47133 |
| Common compression | 3.30384 | 3.47133 |
| Entropy ratio required at that compression | 2.39422 | 3.06256 |
| Measured entropy ratio | 1.29022 | 1.37044 |

The required lower bound exceeds the measured upper bound.
This discrepancy also occurs in the samples before the measured
particle reversal. The strongest pressure drop on the right
lay at face 36 on steps 197–199, face 37 on 200–252 and face
38 on 253–256. During the middle segment the face moved inward
from x = 0.532500 to 0.520856. An outward change in selected
index alone cannot measure a shock speed.

At 16 layers all 90 samples lacked support. At 32 layers the
original checks rejected 78 jumps and could not separate the
ranges in the other 12. None reached the additional entropy test.

## Control with a known shock

The [Mach-two calculation](../../collision/RESULTS.md) provides
a check on what can be inferred from rejection. Counts are per
rate for the 32 positive sample times. The two sides and both
rates gave the same counts.

| Layers | Insufficient support | Disjoint entropy | Remaining overlap |
| ---: | ---: | ---: | ---: |
| 64 | 10 | 2 | 20 |
| 128 | 4 | 2 | 26 |
| 256 | 2 | 1 | 29 |

All six final control samples retained overlap. Some earlier
samples of this known shock failed even with sufficient cells
for the original test. The additional condition can exclude
a single ideal jump between the sampled ranges. It cannot
exclude a wider transition or one at a different location.

All six [reader controls](controls/provenance.json) passed
separately. From this directory use
`python3 -B recheck.py --end 128` to reproduce the comparison.
The later group stopped on a failed solve. This test uses the
last fully released histories and does not pool repeated prefixes.
