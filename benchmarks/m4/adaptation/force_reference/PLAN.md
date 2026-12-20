# Which forces does the deposition fit change?

20 December 2026 UTC · #15 · [Transport comparison](../LIVE.md)

Measure volume CIC and the transported fit at the **same** gas and
particle positions after the first adaptive block at 4³, 8³ and
16³ PM nodes. Follow all sixteen closing states
on the registered 8³ trajectory. Preserve the nonexpanding periodic
unit cube, G = 1, code units, γ = 5/3, binary64, capped Lloyd
motion, 2:1 gas caps and three dyadic force levels. Use
the quarter-box fast population. The fitted law drives the trajectory.
The two measured accelerations at each close are fresh evaluations.
Neither measurement replaces a kick.

Use the release example `adaptive-mpi serial new
owner-density-probe-live8-mixed-one FILE` with `live4`, `live8` or
`live16`. Change `one` to `end` for sixteen blocks. Use separate
one- and four-worker runs. Require identical traces and checkpoints.
Compare every FIT and DENSITY line with the corresponding archived
case. Preserve the existing restart fingerprint and acceptance checks.

## Independent comparison

Rebuild periodic gas polyhedra using independent bisector clipping.
Integrate exp(2π i k·x) over each cell and divide by its volume.
Use the instantaneous mass of that cell, uniform inside the cell.
Use exp(2π i k·x) directly at each dark matter point. Multiply
the conjugated transform by mass to deposit, apply 2 i k/|k|²
for the periodic unit-box Poisson acceleration and gather with
the original transform. Omit k = 0. Check the sign against a
single sinusoid and compare two quadrature orders. The exact
cell volume and first moments must also be reproduced.

Use **all 26 nonzero modes with max |kᵢ| ≤ 1** for the common
resolved band. This is the full band strictly below the 4³ Nyquist
boundary. Compare unweighted vector RMS errors for gas and particles
separately. Also compare the larger interior band max |kᵢ| < N/2
where N is the PM side. Do not compare larger-band errors as if the
target were fixed. Use both the raw CIC and transported gas weights,
ordinary point CIC for the dark matter and the same modes in
deposition and gathering. Keep gas and particle sources separate
as well as combined.

Check every full-grid acceleration against the actual Rust output
using all modes, with the original axis-wise Nyquist convention.
Require absolute discrepancies below 1e−10 in these accelerations,
net force and independent volume and quadrature comparisons.
Report the signed error change for both species, including any
degradation. This diagnostic can distinguish representation errors
from changes in energy. It cannot certify the short-range force,
total unfiltered force accuracy, collapse or expansion.

## Measurements on 20 December 2026

At solver revision `76b497b565` each of four trajectories produced
the same trace and checkpoint with one and four CPUs allocated.
Both used the serial driver. The worker-count target above remained
untested because the example did not enter a Rayon team. Independent
analysis checked 19 pairs of force evaluations. The single-block 8³
comparison duplicates the first close of the sixteen-block series.
The archived FIT and DENSITY rows agree byte for byte with the
[earlier experiment](../LIVE.md). The native checkpoint payloads,
including the configuration, agree across builds after separately
verifying each binary fingerprint and each nested checksum.

The table reports absolute RMS errors from **combined** sources at
the first close, in code units. A smaller value is better.
The common band includes all 26 signed modes with max |kᵢ| ≤ 1.

| PM side | Gas, volume | Gas, fitted | Dark matter, volume | Dark matter, fitted |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 0.93091245 | 0.93143718 | 1.15901929 | 1.15948718 |
| 8 | 0.18099666 | 0.18016740 | 0.20927984 | 0.20722869 |
| 16 | 0.07309106 | 0.07501511 | 0.09951560 | 0.09836534 |

On 8³ the common-band RMS error falls for both species at every close
when switching from volume CIC to the transported fit. Including all
342 signed modes with max |kᵢ| ≤ 3 changes the conclusion for gas.
The fitted gas error falls in six of sixteen blocks and grows in ten.
The particle error falls in all sixteen. At the final close the mesh
contains 72 cells. The following errors use that same closing state.

| Maximum component | Gas, volume | Gas, fitted | Dark matter, volume | Dark matter, fitted |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.18009149 | 0.17197760 | 0.20754965 | 0.19366568 |
| 3 | 0.62728068 | 0.63517947 | 1.99691699 | 1.99584200 |

On 16³ the first-close interior band through component 7 also shows a
small increase for both species. The fit can preserve the instantaneous
mesh-edit energy while worsening force errors. Retain the original
force and coupled energy gates. The direct sum uses the target
uniform cell density at the current positions and point particles.
It gives no independent trajectory or full short-range solution.

## Reproduction

Run `python3 -B test_probe_archive.py -v` in this directory for the
standard-library checks. The archived `forces.zip` at
`tests/reference/m4_adaptation/76b497b565` contains one trace and
checkpoint per pair, the two job numbers, and the 19 reports in
`comparisons.json`. [The regression](test_probe_archive.py) verifies
the digest, the earlier histories, the configuration and physical
state of the two builds, and each signed change.

[The reference implementation](reference.py) and [the numerical
reader](replay.py) require NumPy. Run `python3 -B test_reference.py -v`
for the analytic controls. To reproduce a report from the archived
traces, run the following in this directory with one BLAS thread.

```python
from pathlib import Path
from zipfile import ZipFile
from replay import measure, read
import json

root = Path.cwd().parents[3] / "tests/reference/m4_adaptation/76b497b565"
with ZipFile(root / "forces.zip") as archive:
    for row in json.loads(archive.read("comparisons.json")):
        n, stop, index = row["side"], row["stop"], row["index"]
        frame = read(archive.read(f"{n}-{stop}.txt"), n, stop, index)
        print(n, stop, index, measure(frame, n)["bands"]["1"]["delta"]["total"])
```

For fresh pairs use `python3 -B replay.py ROOT 8 end 15` for the
last close. ROOT contains `SIDE-STOP-THREADS` folders holding
`trace`, `result`, the extracted FIT and DENSITY rows in `records`,
empty `err` and a `job` line giving job ID, side, stop and thread count.
Record all five digests in `output.sha256`. The two independent
quadrature orders differed by at most 1.46e−15 and the complete native
PM replay differed by at most 4.00e−15. These numbers measure arithmetic
agreement. The much larger force errors are reported above.
