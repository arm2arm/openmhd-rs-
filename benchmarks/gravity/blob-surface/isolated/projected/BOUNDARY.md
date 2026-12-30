# The largest work mismatch occurs at the periodic gas boundary

28 December 2026 · [#492](https://github.com/arm2arm/openmhd-rs-/issues/492)

The strongest discrepancy occurs where gas sees a periodic neighbour
but the acceleration comes from an isolated mass distribution. A
centered stencil across a seam sees the potential on the opposite
side of the box. On this symmetric cloud those outer potentials are
similar, even though the direct acceleration there is appreciable.

The first table uses the [registered decomposition](TRANSPORT.md).
It compares kinetic work K with signed face work W on the **same**
[archived face-work states](../RESULTS.md). The numbers differ from
the accumulated error of a separately evolved kinetic run. Each row
sums 32 steps in code units. The two spins agree at this precision.

| Grid | Field | K − W | Force across seams | Interior force | Time term | Transfer term |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8³ | Guide | 0.00972111 | +0.0104521 | +0.00070439 | +0.00000058 | −0.00143600 |
| 8³ | Zero | 0.00972096 | +0.0104948 | +0.00070509 | +0.00000059 | −0.00147949 |
| 16³ | Guide | 0.00444089 | +0.0044259 | +0.00018137 | +0.00000068 | −0.00016706 |
| 16³ | Zero | 0.00447338 | +0.00445595 | +0.00018168 | +0.00000069 | −0.00016494 |

At 16³ the seam term is 99.66% of the guide deficit. At 8³ it
exceeds 100% because the actual mass transfer partly offsets it.
The largest residual in the centered work identity or full split
was below 3 × 10⁻¹⁹. This partition depends on the centered reference.
It measures the mismatch between two ways of computing gravity work.
The gas remains in the periodic box.

## Can the final kick alone repair this at the seam?

![Kinetic work required and available by step on 8³ and 16³, with insufficient capacity shaded](boundary.png)

For each opposite pair of boundary cells, preserve the common
impulse and allow any reduction of the opposite normal impulses,
all the way to zero antisymmetric impulse. Leave the first half
kick and every interior degree of freedom unchanged. An individual
pair can save only a [bounded amount of kinetic energy](SEAM.md).
The maxima add exactly, including for corners, because each cell
and coordinate appears only once.

| Grid | Frozen steps | Enough capacity | Too little | Largest shortfall, guide |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 128 | 28 | 100 | 5.103 × 10⁻⁵ |
| 16³ | 128 | 24 | 104 | 1.291 × 10⁻⁵ |

Every 8³ history had enough capacity only in steps 1–7. Every
16³ history had enough only in steps 1–6. On the 52 feasible steps,
direct subtraction of the corrected and uncorrected kinetic energies
confirmed a constructive choice within 2.72 × 10⁻²⁰. All margins
exceeded the 10⁻¹⁰ guard in magnitude. **204 of 256 steps exclude
the entire restricted class**, even with independent choices on
all seam pairs. This is separate from the [220 exclusions for
redistributing energy without changing momentum](../entropy/RESULTS.md).

No trajectory using this restricted correction was launched. The
[opening experiment](opening/RESULTS.md) changes the initial impulse
and recomputes mass transfer from each original state. Its capacity
test applies to those new endpoints. The 204 exclusions here stand.

## Replay

The four [centered flux](transport-controls/provenance.json) and
four [pair capacity](seam-controls/provenance.json) controls ran
individually on REANA. The reductions use all 24 native streams
from the original eight face-work workflows. The compact reports
list the [work terms](deficit.json) and [capacities](capacity.json)
with their column names and one row per accepted step.

Run `python3 -B capacity.py` here to check both reports, their control
receipts and all 256 deficits against the earlier thermal losses. To
recompute from native files, restore `solver.txt`, `record.faces`
and `work.txt` under NATIVE/CASE using the workflow names in the
[original entropy archive](../entropy/results.json), then run

```sh
python3 -B deficit.py NATIVE | cmp - deficit.json
python3 -B capacity.py NATIVE | cmp - capacity.json
```
