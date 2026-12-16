# Independent cleaning replay through W72

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w68-20261215/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W69–72 added 6,160 accepted intervals on the two deforming 8³
waves across three frames. The endpoint face sets changed in 4,180
of those intervals. W37–72 now covers 55,474 intervals and 38,562
changes in endpoint face sets. Both fits passed 56,805,376 cell-stage
checks each. The largest absolute errors were 5.293956e−22 for SVD
and 4.235165e−22 for the ordered fit against the 2e−13 limit.

The periodic unit cube uses binary64 ideal MHD with γ = 5/3. Job
4884 checked the inputs. The odd-numbered jobs from 4887 to 4933
ran the recorders on four cores each. Job 4935 checked the joined
histories. The [position replay](../b01-origins-w72-20261215/README.md)
uses the same six W68 parents. The endpoints alone cannot verify
intermediate topology. Full-period accuracy and the W1 sensitivity
control remain open.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w72-20261215" 72 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215"
```
