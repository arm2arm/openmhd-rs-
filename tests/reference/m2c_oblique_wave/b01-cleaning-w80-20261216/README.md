# Independent cleaning replay through W80

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w76-20261215/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W77–80 added 6,162 accepted intervals on the standing and travelling
8³ Alfvén waves in three frames. The endpoint face sets differed on
3,508 intervals. From W37 through W80 the ordered and SVD fits each
passed 69,427,200 cell-stage comparisons across 67,800 intervals,
including 46,162 with different endpoint face sets. The largest errors
were 4.235165e−22 for the ordered fit and 5.293956e−22 for SVD.
The limit is 2e−13.

The periodic unit cube uses binary64 ideal MHD with γ = 5/3. Job 5164
checked the inputs. Odd-numbered jobs from 5165 through 5211 recorded
the runs on four cores each. Job 5213 checked the joined histories.
The [position replay](../b01-origins-w80-20261216/README.md) starts
from the same six W76 checkpoints. Intermediate topology, full-period
accuracy and the W1 sensitivity control remain open.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w80-20261216" 80 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215" \
  --previous "$p/b01-cleaning-w72-20261215" --previous "$p/b01-cleaning-w76-20261215"
```
