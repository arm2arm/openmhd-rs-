# Independent cleaning replay through W84

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w80-20261216/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W81–84 added 6,164 accepted intervals on the standing and travelling
8³ Alfvén waves in three frames. The endpoint face sets differed on
3,812 intervals. From W37 through W84 the ordered and SVD fits each
passed 75,739,136 cell-stage comparisons across 73,964 intervals,
including 49,974 with different endpoint face sets. The largest error
was 8.470329e−22 for each fit.
The limit is 2e−13.

The periodic unit cube uses binary64 ideal MHD with γ = 5/3. Job 5301
checked the inputs. Odd-numbered jobs from 5303 through 5349 recorded
the runs on four cores each. Job 5351 checked the joined histories.
The [position replay](../b01-origins-w84-20261216/README.md) starts
from the same six W80 checkpoints. Intermediate topology, full-period
accuracy and the W1 sensitivity control remain open.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w84-20261216" 84 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215" \
  --previous "$p/b01-cleaning-w72-20261215" --previous "$p/b01-cleaning-w76-20261215" \
  --previous "$p/b01-cleaning-w80-20261216"
```
