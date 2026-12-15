# Independent cleaning replay through W68

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w64-20261215/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W65–68 adds 6,160 accepted intervals from the two 8³
waves and three frames. The cumulative W37–68 replay now covers
49,314 intervals, including 34,382 changes in endpoint
face sets. Each fit passed 50,497,536 cell-stage comparisons.
The maximum absolute errors were 5.293956e-22
for SVD and 4.235165e-22 for the ordered fit.
The limit is 2e−13.

The periodic unit cube uses binary64 ideal MHD with γ = 5/3. Job
4733 checked the inputs. The even-numbered jobs from 4734 through
4780 used four cores each. Job 4782 joined the histories. The
[position replay](../b01-origins-w68-20261215/README.md) starts at
the same W64 parents. Intermediate topology and full-period accuracy
remain separate checks.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w68-20261215" 68 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215"
```
