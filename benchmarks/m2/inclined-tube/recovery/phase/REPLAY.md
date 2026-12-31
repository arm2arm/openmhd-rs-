# Replay the phase comparison

The [protocol](PROTOCOL.md) was registered at `1e70dfd32` after
the previous endpoints at `0aef9d0ab`. The two readers at
`268d1b6a5` use the Python standard library. The [manifest](runs.json)
lists commands, original workflows, input and output hashes,
image digest, resources and receipts.

## Read the verified results

The [JSON report](report.json) is the comparison job's complete
output. Its `samples` array uses 65 successive clock times, starting
at zero. For each time, `phase` gives the x, y and z fractions of a
cell for the N = 16 and N = 32 grids. For each metric the two
`paper` entries give center, lower and upper readings in that
order or null outside the drawn path. Each treatment has

* `values` for the two resolutions in increasing order.
* `delta` for fine minus coarse, in order of final observable,
  cumulative face contribution and cumulative recovery contribution.
  Local also has the projection and screening parts of recovery.
* `phase_split` for the difference between chords, the difference
  between residuals, and the low and high residual envelope.

All values use energy ratio and axial ratio without scaling.
The `summary` gives counts, extrema, and interval changes. In
`extrema` the three residual ranges refer to the coarse traversal
and the two consecutive fine traversals. `same_phase` gives the two
comparisons with the fine traversals at matching fractional phase.
The `checks` and `calibration` sections give maximum discrepancies
from previous measurements.

## Run the reductions again

Submit a distinct REANA workflow per case with one CPU, one
library thread and 3 GiB. Use the image from
[scripts/reana_cases.py](../../../../../scripts/reana_cases.py)
at the registered source. Submit the four reader controls
concurrently with [extract.py](extract.py), [phase.py](phase.py)
and [test_phase.py](test_phase.py) staged together. Use the
argument vectors from the manifest.

After all controls pass, submit the following five workflows
concurrently. For each archived pair use the `original_pair` name
from the manifest. Download `pairs.bin.xz`, `stages.txt.xz` and
`flux.txt.xz`, plus `recovery.txt.xz` for Local. Place these beside
`extract.py` and the matching result below as `control.json`.
Call `python3 -B extract.py CASE` with the indicated case name.

| Case | Input report |
| --- | --- |
| local16 | [N = 16 Local](../report.json) |
| local32 | [N = 32 Local](../local-32/report.json) |
| jump16 | [N = 16 Jump](../../magnetic-traces/short-16.json) |
| jump32 | [N = 32 Jump](../../magnetic-traces/short-32.json) |

The fifth workflow, `paper`, uses `phase.py`, `extract.py`,
[figure-15.csv](../../figure-15/figure-15.csv) and the [N = 16](../../figure15.json)
and [N = 32](../../rectangular/figure15-32.json) page measurements as
`page16.json` and `page32.json`. Call `python3 -B phase.py paper`.
This uses the original PDF coordinates converted to the printed
axis scales. The page comparison uses all four curves at t = 1/16.

After these five pass, verify the output hashes and place each
JSON output in a fresh workflow as `CASE.json`, alongside
`phase.py` and `extract.py`. Call `python3 -B phase.py comparison`.
Keep new receipts and outputs separate. No evolution is needed.

## Regenerate the plot

Use Python 3 and Matplotlib 3.9.4 at the repository root.
The [script](plot.py) reads only the stored JSON report.

```sh
mkdir -p results
python3 -B benchmarks/m2/inclined-tube/recovery/phase/plot.py results/phase.png
```
