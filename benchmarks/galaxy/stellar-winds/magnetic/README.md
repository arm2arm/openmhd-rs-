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

The thinner field has less integrated energy. The current seed supplies
A and a zero cleaning scalar. No magnetic force, magnetic heating or star
formation has been applied.

**Update, 29 December 2026.** After the gas has settled for 100 Myr, a mesh with cells of at most 48 pc
[holds the 0.1 μG field for 5 Myr](SETTLED.md#cells-of-48-and-40-pc-with-the-graded-limit) in both galaxies.
The field itself does not evolve there. In a [later step](CARRIED.md) the gas carries the field along, without a force
of the field on the gas, then [with it](FORCE.md), and then with [heat from the energy that the field loses](HEAT.md). The force is [unstable in strong fields](SHOCK.md), which [damping between cells](DAMPING.md) prevents. The sections below describe the unsettled discs.

## Can the mesh represent the field?

**The 125 pc seed fails on both 5× galaxies.** In the 1,556 disc cells
inside the seed between radii 6.6 and 7.1 kpc, the median full vertical
support spans only 1.33 local cell lengths. Even sampling the analytic
field directly gives large independent divergence measures. Taking the
numerical curl of the stored potential also leaks field into the tenuous
atmosphere. See the [registered test](RESOLUTION.md) and the separate
[local resolution study](PATCH.md).

Both L1 columns below give Σ V h |div B| / Σ V |B|. The first uses a
fresh linear gradient, the second shared arithmetic face fluxes. The
limit for the reconstructed field is 0.1 for each. The two-ring fit
exceeded 256 rows in 104 active stencils. For diagnosis alone, zero
replaces each unavailable curl. These partial numbers cannot qualify a
field for evolution.

<!-- replay: python3 resolution/report.py -->
| Field | Peak (μG) | Energy (J) | Max ambient pressure ratio | Gradient L1 | Face L1 |
|:---|---:|---:|---:|---:|---:|
| Analytic | 0.099991 | 1.25194e+43 | 0 | 1.01771 | 0.982507 |
| Partial curl | 0.860688 | 8.05542e+43 | 56.5577 | 0.606299 | 0.57268 |

Both cases FAIL with 104 rejected stencils, vector L1 5.01890, energy ratio 6.43434 and atmospheric energy 2.08780 times the total reference energy.
The atmosphere contains 32.45% of the partial curl's magnetic energy.

The [independent review](SPATIAL_REVIEW.md) shows that even filling in
every missing value cannot reduce the present peak or energy. A separate
[all-owner census](SUPPORT.md) finds 180 overfull supports in each
galaxy. All are in the atmosphere, with a maximum of 935 real owners
against the limit of 256. The 100,000 disc cells reach at most 203.
Changing only the field cannot remove these geometry failures.
The [local ladder](PATCH.md) finds a first passing irregular spacing of
5 pc for the compact potential and 10 pc for the alternative gauge.
Those are sampled local results. Neither changes the full-mesh verdict.

The [thermal](resolution/thermal.log) and [kinetic](resolution/kinetic.log)
measurements used source `7d18db53` with ten separate passing
[REANA controls](resolution/controls.json). The [runner](resolution.sh)
recreates frame zero using the original fivefold driver, checks the
snapshot and the new seed, then runs `wind-disc magnetic-resolution
MODE frames/restart.bin field.seed`. The two workflows
`oc3-magres7d18db5-{thermal,kinetic}.1` each recorded exit 1 for the
scientific failure and verified the input bytes after the comparison.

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

The [anisotropic spacing study](LAYERS.md) selects 100 pc horizontally and 5 pc vertically for a new frame-zero test. The original pair remains rejected.

Changing just the [atmosphere](GRADED.md) eliminates all 180 overfull
supports per galaxy. The old disc still fails the field tests, including
a reconstructed peak of 0.28642 μG. See the [replacement gas design](REDESIGN.md)
and [isolated sampling protocol](LAYERED_DISC.md) for the next checks.

The revised disc sample has 2,181,464 sites and preserves all 1,275,000
stars and dark matter particles. After the first atmosphere proposal
exhausted its site budget, the [volume-based rule](VOLUME_GRADE.md)
placed 403,775 atmospheric sites. The [paired Voronoi and field
screen](LAYERED_FRAME.md) rejected both starts. All nine physical
digests agree across modes. In each mesh 849 atmospheric cells exceed
the 256-owner limit. Seven curl fits fail. Even with zero error assigned
to those seven, the recovered peak is 0.14392 μG, the maximum magnetic
to thermal pressure ratio is 1.324 and the relative vector error is
10.96%. Both revised hydro controls and both magnetic runs remain on hold.
