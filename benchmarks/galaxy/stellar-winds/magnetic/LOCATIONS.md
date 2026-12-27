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
