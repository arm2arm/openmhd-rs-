# Independent cleaning replay through W76

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w72-20261215/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W73–76 added 6,164 accepted intervals on the standing and travelling
8³ Alfvén waves in three frames. The face sets differed between
endpoints on 4,092 of those intervals. From W37 through W76 the two
fits each passed 63,117,312 cell-stage checks across 61,638 intervals,
including 42,654 with changed endpoint face sets. The largest errors
were 5.293956e−22 for SVD and 4.235165e−22 for the ordered fit.
The limit is 2e−13.

The periodic unit cube uses binary64 ideal MHD with γ = 5/3. Job 5027
checked the inputs. Odd-numbered jobs from 5029 to 5075 recorded the
runs on four cores each. Job 5077 checked the joined histories.
The [position replay](../b01-origins-w76-20261215/README.md) starts
from the same six W72 checkpoints. This comparison checks the
recorded states. Intermediate topology, full-period accuracy and
the W1 sensitivity control remain open.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w76-20261215" 76 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215" \
  --previous "$p/b01-cleaning-w72-20261215"
```
