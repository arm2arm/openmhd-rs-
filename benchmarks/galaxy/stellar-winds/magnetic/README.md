# A shared magnetic seed for the fivefold discs

**27 December 2026. Initial data only, t = 0.** The thermal and kinetic
[galaxies](../fivefold/README.md) start with identical samples of a
toroidal vector potential. The owner selected a peak of 0.1 μG. The
first support reached the very dilute atmosphere, where magnetic pressure
exceeded thermal pressure. The [registered repeat](PROTOCOL.md) keeps the
same radial profile and peak and reduces the vertical extent of the field.

The table reports analytic curl samples at the gas volume centroids.
The ratio divides magnetic pressure by thermal pressure in each cell.
Each row reports both discs. The [reducer](summary.py) first checks that
the two cases have the same field digest and diagnostics.

<!-- replay: python3 summary.py -->
| H (pc) | Cells with B | Peak (μG) | Energy (J) | Max pressure ratio | Ambient max | Max Alfvén speed (km/s) | Input check |
|---:|---:|---:|---:|---:|---:|---:|:---|
| 600 | unrecorded | 0.0999992 | 6.82785e+43 | 2.62149 | 2.62149 | 270.93 | FAIL |
| 125 | 60263 | 0.0999910 | 1.25194e+43 | 0.000161417 | 0 | 0.21561 | pass |

The thinner field has less integrated energy. At the peak, its support
is only about one cell thick. A numerical curl on irregular cells may
leak field into the atmosphere or give a different energy. Both effects
need measurement. The current seed supplies A and a zero cleaning scalar.
No magnetic force, magnetic heating or star formation has been applied.

## Evidence

All seven [controls](REPLAY.md) passed for each build. The frame-zero
workflows were `oc3-magini2d1e06c-{thermal,kinetic}.1` for the failed
pair and `oc3-magini8591268-{thermal,kinetic}.1` for the repeat.
The [thermal](second/thermal.log) and [kinetic](second/kinetic.log)
records give the separate physical input digests. Both downloaded
files have valid checksums. Every one of the 227,521 cell identifiers
matches the corresponding original hydro file in order. The two
10,921,008-byte cell payloads are byte-identical with SHA-256
`e57aee83647a8d52dff5877cf7fa7a086b55879616e8cd918677eeae7d8adb08`.

The [M2d boundary checks](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#11-concrete-prospective-reana-fixtures-and-gates)
and a validated moving-mesh update with gravity and stellar sources remain
prerequisites. No 500 Myr magnetic evolution has been submitted.
