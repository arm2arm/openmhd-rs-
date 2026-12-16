# Independent cleaning replay through W88

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w84-20261216/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W85–88 added 6,156 accepted intervals on the standing and travelling
8³ Alfvén waves in three frames. The face sets differed between the
endpoints on 3,554 of those intervals.

Across W37–88, the ordered and SVD fits each passed 82,042,880
cell-stage comparisons in 80,120 intervals, including 53,528 with
different endpoint face sets. Both fits had a peak absolute error of
8.470329e−22 against the 2e−13 limit. This tests the cleaning equation.
Wave accuracy, intermediate topology and the W1 control remain open.

The periodic unit cube uses binary64 ideal MHD with γ = 5/3. Job 5483
checked the inputs. Even-numbered jobs from 5486 through 5532 recorded
the runs on four cores each. Job 5534 checked the joined histories.
The [position replay](../b01-origins-w88-20261216/README.md) starts
from the same six W84 checkpoints.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w88-20261216" 88 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215" \
  --previous "$p/b01-cleaning-w72-20261215" --previous "$p/b01-cleaning-w76-20261215" \
  --previous "$p/b01-cleaning-w80-20261216" --previous "$p/b01-cleaning-w84-20261216"
```
