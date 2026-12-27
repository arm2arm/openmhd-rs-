# Location of field errors in the rejected layered disc

Registered 27 December 2026 after the [two failed screens](LAYERED_FRAME.md).
The physical reports and all nine physical hashes agree. Rebuild only
the thermal frame for attribution with exactly the same 0.1 μG seed,
500 kpc closed cube, gas and collisionless tuples, energy floor,
centroids, volumes and supports. The failed decision stands independently
of this analysis. No mesh changes or physical steps are allowed.

## Registered measurements

Use the [same two-ring count and curl](../../../../crates/galaxy-sim/src/magnetic/resolution.rs).
Record every overfull cell, including zero-potential cases, with its stable
ID in namespace 1, xyz centroid relative to the box centre and cube root
of volume (kpc), count, active and missing flags, recovered magnitude (μG),
magnetic to thermal pressure ratio, analytic magnitude times volume and
vector error magnitude times volume (code units). Active means at least
one nonzero potential in the support. Also report the first maximum in
cell order of recovered magnitude, pressure ratio and volume-weighted
vector error. A missing fit must be a capacity error on an active
atmospheric cell with zero analytic field. Assign zero only as in the
original failed report.

Partition in centroid coordinates by disc or atmosphere, direct shared
face with the other population or none, cylindrical radius with edges
3, 6, 7.5 and 9 kpc, and absolute height with edges 50, 100, 125, 140,
200 and 500 pc. An edge goes in the upper bin. Output nonempty bins
only. For each, report total, overfull, active overfull, missing,
above 0.101 μG and at or above pressure equality. Sum both volume
integrals and take both maxima. Check the original nine physical
digests, all 2,585,239 cells, 849 overfull supports and seven failed
fits. Require the original peak and relative vector error within
10⁻¹³ and the pressure maximum within 10⁻¹² in absolute units.
These are reproducibility checks on the failure, with no change in
acceptance criteria.

## Execution

After source review and immutable Linux release preflight, repeat the
[twelve controls](frame_controls.py) and run
`magnetic::resolution::locations::bin_edges` and
`magnetic::resolution::locations::count_boundaries` in the library.
Require a separate successful REANA workflow per exact test name, one
CPU and 4 GiB each, one thread per library. Then run [the wrapper](locate-frame.sh)
with argument `thermal` in a fresh workflow with four CPUs, four Rayon
threads, single-thread native libraries and a 12 GiB request and limit.
Keep both original timeouts and verify the sealed original binary,
control inventory, exact single selection and unchanged checkpoint.
Retain incomplete runs. A passing location report only locates errors
in this rejected sample. A direct shared face does not by itself
identify the mechanism or show that an interior stencil is unaffected.

## Results on 27 December 2026

The [independent review](LOCATIONS_REVIEW.md) covers the original
failures, sampling and controls. The [Linux build](layered/locate-build.txt)
at `9ccb726d2` passed [preflight](layered/locate-preflight.sh) and all
14 individual checks. The [full archive](layered/locations.json.xz)
has SHA-256 `275aa07b1bd50c16771f9367712dc7fa0d5ff2cadc0210e69b6679c7664f348c`.
The [replay](location_report.py) verifies the original nine physical
digests, common geometry and phase budgets, two volume integrals and
three maxima. The thermal restart was unchanged. Each row labelled
as having a direct interface face shares at least one Voronoi face
with the other population. A missing curl contributes zero error here
because the target and diagnostic substitution both vanish.

<!-- replay: python3 location_report.py -->

Of 849 overfull supports, 7 touch nonzero potential and 7 lack a curl.
194 cells exceed 0.101 μG and 10 reach or exceed pressure equality.

| Population | Direct interface face | Cells | Overfull | Missing | Share of vector error |
|:---|:---|---:|---:|---:|---:|
| disc | no | 1,172,661 | 0 | 0 | 18.321% |
| disc | yes | 1,008,803 | 0 | 0 | 57.631% |
| atmosphere | no | 213,535 | 0 | 0 | 2.848% |
| atmosphere | yes | 190,240 | 849 | 7 | 21.200% |

| Radius (kpc) | Overfull | Missing | Above 0.101 μG | Pressure ratio ≥ 1 | Share of vector error |
|:---|---:|---:|---:|---:|---:|
| 0–3 | 0 | 0 | 189 | 10 | 57.842% |
| 3–6 | 2 | 2 | 5 | 0 | 33.521% |
| 6–7.5 | 17 | 5 | 0 | 0 | 6.301% |
| 7.5–9 | 21 | 0 | 0 | 0 | 2.335% |
| ≥ 9 | 809 | 0 | 0 | 0 | 0.000% |

| Maximum | Cell ID | Radius (kpc) | Absolute height (pc) | Owners | Field (μG) | Pressure ratio |
|:---|---:|---:|---:|---:|---:|---:|
| peak | 1548988 | 1.6263 | 92.500 | 80 | 0.14392 | 0.0168549 |
| pressure | 3576837 | 0.7938 | 150.375 | 165 | 0.0561507 | 1.324 |
| error | 3576837 | 0.7938 | 150.375 | 165 | 0.0561507 | 1.324 |

Cells on either side of the interface account for 78.831% of the vector error.
Every excessive field magnitude is in disc gas 50–125 pc from the plane with an atmospheric neighbour.
All pressure violations are in atmospheric gas 140–200 pc from the plane within 3 kpc of the centre.
The missing curls span radii 5.659–6.514 kpc and absolute heights 151.5–164.8 pc.

The largest field is in a disc cell with only 80 owners. The largest
pressure ratio and largest contribution to the integrated error occur
in the same atmospheric cell, with 165 owners. Both are well below the
256-owner limit. Enlarging that limit alone would leave these failures.
The sharpest capacity problem occurs at the outer edge, where the
reference field already vanishes. A single cut at the 6.8 kpc peak of
the analytic field would miss most of the error.

For a new design, test the inner vertical transition and the outer
radial transition separately. Measure how far into the disc a cell with
an atmospheric face can reach, including second-ring neighbours. Preserve
the same physical field, collisional and collisionless mass budgets,
support limit, and the failed sample. These spatial associations alone
do not establish the cause of the error or survival under refinement.
