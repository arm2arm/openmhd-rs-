# Gas growth recovers the predicted response to softening

30 December 2026 UTC · [Protocol](PROTOCOL.md) · [Measured results](results.json) · [Previous centroid calculation](../half/RESULTS.md)

**Reducing the gravitational softening from 1/16 to 1/32 of the box
increased gas growth in all 16 matched pairs.** The previous
centroid calculation gave the opposite sign. With moving planes,
a transverse magnetic field and 64 steps, the gas response at 16³
was +0.001177 against the independent prediction of +0.001271.
The 8³ result was only +0.000265.

![Signed growth changes in thousandths for moving gas and dark matter at two resolutions](comparison.svg)

## What improved?

Both species moved closer to the [two-fluid prediction](../half/contrast.json)
for the **change** in growth in all 16 pairs. Fixed and moving
planes, zero and transverse field, 8³ and 16³, and 32 and 64 steps
all contributed to that count. At 16³ the measured reduction in
gas growth due to the guide field was 0.004040, compared with
0.004109 in linear theory, for moving planes at 64 steps and ε = 1/32.

The separate **absolute growth errors** below use the original
unsoftened continuum reference. Entries are percentages for
the moving guide field with 64 synchronized steps. Each row
holds ε fixed and changes how the force on gas is calculated.

| Cells and particles per species | ε | Gas, centroid | Gas, volume | Dark, centroid | Dark, volume |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8³ | 1/16 | 1.1755 | 1.0637 | 0.0522 | 0.0922 |
| 8³ | 1/32 | 1.7998 | 1.0414 | 0.1711 | 0.0125 |
| 16³ | 1/16 | 0.3300 | 0.3541 | 0.1439 | 0.1460 |
| 16³ | 1/32 | 0.3919 | 0.2553 | 0.0063 | 0.0240 |

Across all 32 perturbed runs, gas error decreased in 24 and
increased in eight, all at 16³ and ε = 1/16. Dark matter error
decreased in the eight 8³ runs at ε = 1/32 and increased in the
other 24. The absolute endpoint energy defect decreased in 16
and increased in 16. The largest defect in magnitude was
−1.1641 × 10⁻¹² in code units. No correction was added to the
thermal energy. The production defaults remain unchanged.

## Physical scope and verification

The [solver](../../../../../../crates/cosmology/examples/expanding_guide/volume.rs)
evolved a periodic unit cube from a = 0.25 to 0.3125 with 16% gas,
84% live dark matter and γ = 5/3. It used the current Voronoi
midplanes to [integrate](../../../../../../crates/cosmology/src/plane_gravity.rs)
gravity over one gas cell for dark matter interactions and both
cells for gas self-gravity. Dark pairs retained the 3D compensated
TSC TreePM calculation with θ = 0. The calculation requires
transverse symmetry and rectangular cells. General moving mesh
geometry, magnetic individual clocks and energy closure remain open.

All 40 histories passed the [original limits](../PROTOCOL.md),
including eight homogeneous controls. The largest growth errors
were 1.111% for gas and 0.1462% for dark matter, below 2%.
The largest absolute phase shift was 6.97 × 10⁻¹⁰ radians and
the largest relative change on doubling the step count was
3.70 × 10⁻⁵. The peak geometric conservation error was
2.78 × 10⁻¹⁷. The magnetic divergence peaks, scaled as
h|div B*|/(√a √ρg/4) with h = 1/N, were 1.05 × 10⁻¹⁶ for
the least-squares trace, 3.55 × 10⁻¹⁶ for the arithmetic face
sum and 3.51 × 10⁻¹⁶ for the limited reconstructed face sum.

Independent [quadrature](volume.py) at 1,832 recorded times
across the 40 histories gave peak force and potential differences
of 4.51 × 10⁻¹⁶ and 8.38 × 10⁻¹⁷. The largest cumulative absolute
residuals were 4.64 × 10⁻²⁰ for separating potential changes from
geometry and mass transfer, and 1.16 × 10⁻²⁰ for face work.
All 936 within-run restart checkpoint pairs matched exactly.

## Replay

The [51 preflight workflows](controls/provenance.json) include
49 original controls and [two reader checks](slice-controls.json).
The first reader rejected two-index plane records. The corrected
reader accepted the same archived homogeneous outputs and rejected
malformed records. No physics job was repeated for this correction.
The old centroid case reproduced all 2,281 physical rows on the
new executable. The 17 cross-build checkpoint fingerprints differ
because the writer identity is part of the checkpoint.

The [40 histories](rows/provenance.json) record the Linux build,
solver digests and workflow IDs. From the repository root with
Python 3.12, replay the [archive verifier](review.py) and rebuild
the [comparison](comparison.py). Both commands read local files.

```sh
v=benchmarks/cosmology/magnetic-expansion/growth/motion/volume
python3 -B "$v/review.py" | cmp - "$v/results.json"
python3 -B "$v/comparison.py" | cmp - "$v/comparison.svg"
```
