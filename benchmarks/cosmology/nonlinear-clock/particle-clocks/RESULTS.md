# How particle trajectories change with the timestep

At a = 1, halving the particle-mesh (PM) step cap and reducing the
local acceleration parameter η fourfold gave similar RMS displacements
from the coarse run, **0.434 and 0.437 comoving Mpc/h**. The two
changes affected different particles. Of the 2,622 IDs with the
largest displacements under each change, only 955 appeared in both
lists. The two displacement fields had a cosine of 0.505. Both use
the same baseline, so a positive cosine alone cannot establish that
either change moves the solution closer to a reference.

![Displacement percentiles and fraction of the squared displacement carried by the most affected 1% at three epochs](displacement.png)

The contribution from the most affected 1% fell from about 69% to
about 31% of the squared displacement. At the same time the median
grew from less than 10⁻⁵ to over 0.017 comoving Mpc/h. Each tail is
ranked anew at each epoch. This describes how the differences spread
across the catalogue. It does not track a fixed cohort.

| Scale factor | Changed setting | Median displacement | RMS displacement | Median Δv | RMS Δv | Largest 1% share of squared Δv |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 0.353553 | PM cap ÷ 2 | 9.55 × 10⁻⁶ | 0.08057 | 0.00834 | 126.04 | 61.7% |
| 0.353553 | η ÷ 4 | 9.47 × 10⁻⁶ | 0.08387 | 0.00984 | 128.67 | 61.0% |
| 0.594604 | PM cap ÷ 2 | 0.000556 | 0.25685 | 0.375 | 307.61 | 32.6% |
| 0.594604 | η ÷ 4 | 0.000623 | 0.26024 | 0.425 | 308.25 | 32.4% |
| 1 | PM cap ÷ 2 | 0.01722 | 0.43418 | 13.97 | 453.51 | 23.0% |
| 1 | η ÷ 4 | 0.01855 | 0.43717 | 15.19 | 455.96 | 23.1% |

Displacements are minimum-image distances in comoving Mpc/h.
Δv is the magnitude of the peculiar velocity difference in km/s.
At the final epoch, 1,224 and 1,222 particles respectively needed
periodic correction. The two upper velocity tails shared 813 IDs.
See the [complete values](three.json) for all maxima, percentiles,
ID overlaps, vector cosines and native file digests.

## Scope and replay

These are the three 512³ PM [adaptive histories](../ADAPTIVE.md)
with a single setting changed from coarse, all with the same
262,144 ordered particle IDs. The [analysis plan](PROTOCOL.md) was
written after these runs completed and before measuring the differences.
The three-history report excludes the joint and 256³ runs. It cannot
determine the interaction between settings or decide the five-history
power and halo criteria. No issue or milestone closes on this evidence.

All [seven REANA controls](controls/provenance.json) passed before
reduction. Replay with CPython 3.12 and NumPy from this directory.
Use the verified, extracted case directories under `native/` as in
the [adaptive replay](../ADAPTIVE.md). Each contains the original
four catalogues, clock, configuration, snapshot index and receipt.

```sh
python3 -B measure_particles.py native > replay.json
cmp replay.json three.json
python3 -B plot_response.py
```

The plot uses Matplotlib and the archived report. An independent
NumPy reduction of the nine final-state catalogues reproduced both
vector comparisons at all three epochs, including the periodic
corrections, upper-tail IDs and percentiles. Use `--joint` only with
the complete fourth PM512 history and retain that output separately.
For the interaction, the wrap count applies to the final subtraction
of two minimum-image vectors. A zero response has no defined upper
tail for the overlap or cosine comparison.
