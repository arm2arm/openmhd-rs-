# Populated apertures on isolated barred discs

**30 December 2026 UTC.** Four archived 500 Myr endpoints provide
coeval stars, dark matter and gas. Across all **29 retained groups**
the observer's assigned stellar and gas masses, overlaps and field totals
agree with an independent Euclidean reduction. Each primary contains
over 100,000 stars. Two bulge particles and four gas cells fell within
more than one aperture across the four runs. Each was counted once.

This is an isolated-system check of the [observer](../INTERFACE.md).
It does not measure a cosmic population or validate any release.
[Registration](PROTOCOL.md) · [Reader](isolated.py) ·
[Counts, ID hashes, positions and masses](report.json) · [SHA-256 inventory](SHA256SUMS)

## Central selection

Use the [original](../../../galaxy/stellar-winds/README.md) and
[fivefold](../../../galaxy/stellar-winds/fivefold/README.md) thermal and
kinetic runs. The gravity is isolated and the gas walls reflect.
Link the live dark particles by ordinary Euclidean separation at most
0.2 × 500 / Ndm^(1/3) kpc. This gives 1.882072 and 1.100642 physical
kpc. The 500 kpc box defines a diagnostic length scale. The full halo
contains 3.78071834 × 10¹¹ solar masses of dark matter. FoF includes a
subset, with no energy-based unbinding or overdensity threshold.

Select the largest dark FoF mass, breaking ties by lowest leader.
The selected group was also the one closest to the stellar bulge
centre in every run. Its minimum particle ID was 0 in each separate
catalogue. No cross-resolution ID correspondence is assumed.

| Sampling and mode | Groups ≥64 | Primary DM count | DM FoF mass | Centre offset (kpc) | R90 (kpc) | Assigned stars | Stellar mass | Gas mass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original thermal | 4 | 58,353 | 14.70775 | 0.32768 | 31.77968 | 113,533 | 5.50620 | 0.37315 |
| Original kinetic | 2 | 58,247 | 14.68103 | 0.39057 | 31.71501 | 115,323 | 5.53631 | 0.34289 |
| Fivefold thermal | 11 | 289,622 | 14.59972 | 0.04444 | 31.37673 | 577,353 | 5.52006 | 0.36049 |
| Fivefold kinetic | 12 | 289,689 | 14.60310 | 0.06356 | 31.38466 | 580,549 | 5.54150 | 0.33901 |

All table masses here and below are in **10¹⁰ solar masses**, without
an h factor. Centre offset is the separation of the DM group's mass
centroid and the mass centroid of the original bulge particles. R90
encloses 90% of the DM group mass. Stellar and gas masses here sum
only those carriers assigned exclusively within that radius. The
stellar mass includes the disc, bulge and newly formed stars.
Other retained groups are geometric components, with no evidence here
that they correspond to distinct or bound galaxies.

The [parent tool](../../parent-halo/README.md) supplies group centres
and radii. To reuse its periodic distance and the original observer
unchanged, subtract the bulge centre and translate all positions by
1024 kpc on each axis into a 2048 kpc coordinate cube. The reader
requires every component to lie strictly within ±512 kpc before the
translation. Thus no pair can take a periodic shortcut. Independently
compute distances without translation or periodicity and assign each
carrier to its nearest host in distance/R90 within one R90, then lowest
leader. The observer agreed at the registered 1e-10 relative or 1e-12
absolute arithmetic limits. For example, original thermal bulge ID
173736 belongs to leader 2004 under the overlap rule. Fivefold kinetic
bulge ID 861251 belongs to leader 0. The report lists all six overlaps.

## Fixed physical apertures

These spheres use the mass centroid of **all original bulge particles**
and include every point at or inside the specified distance, independently
of FoF. They are nested and cannot be summed together.

| Sampling and mode | Stars ≤2 kpc | Stars ≤10 kpc | Stars ≤30 kpc | Gas ≤2 kpc | Gas ≤10 kpc | Gas ≤30 kpc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original thermal | 1.13645 | 4.44142 | 5.50614 | 0.06015 | 0.26834 | 0.37294 |
| Original kinetic | 1.10188 | 4.50793 | 5.53625 | 0.03583 | 0.24153 | 0.34242 |
| Fivefold thermal | 1.07430 | 4.42321 | 5.52002 | 0.04583 | 0.25714 | 0.36042 |
| Fivefold kinetic | 1.03168 | 4.50884 | 5.54147 | 0.03296 | 0.24721 | 0.33889 |

The sealed restart contains f64 body positions and all masses, but only
gas generators. The coeval MWflow01 frame supplies f32 bulge-relative
gas centroids. Cell counts, every f32 mass and the specific thermal
energies were checked in file order. Disc and young star positions,
masses and formation times were also checked against the frame. The
frame has no carrier IDs. The row join relies on the driver's common
order. We found no gas centroid within one f32 spacing per coordinate
(combined in quadrature) plus 1e-7 kpc of any listed sphere or R90
boundary. This is a rounding diagnostic. Assigning entire cells by
centroid does not integrate a cell's fractional volume in an aperture.

## Identity completeness and whole-system baryons

| Sampling and mode | All current IDs | Bulge + disc | Young | Gas cells | Retired IDs | Young mass | Gas mass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original thermal | 282,024 | 105,000 | 8,590 | 18,434 | 137,827 | 0.12635 | 0.49865 |
| Original kinetic | 282,260 | 105,000 | 10,381 | 16,879 | 98,001 | 0.15646 | 0.46853 |
| Fivefold thermal | 1,416,700 | 525,000 | 52,599 | 89,101 | 488,118 | 0.14012 | 0.48487 |
| Fivefold kinetic | 1,407,573 | 525,000 | 55,798 | 76,775 | 377,650 | 0.16157 | 0.46342 |

All 3,388,557 live IDs across the four endpoints are unique **within
their own run** and below its next-name counter. All initial collisionless
IDs survive. The original and fivefold samples include 150,000 and
750,000 dark particles respectively. Original bulge and disc masses
are 0.38072576 and 5 in all four. There are no BH particles. The
current gas count equals initial cells + splits − merges. Every gap
in the live name range is accounted for in number by a merged gas cell.
Endpoint files do not reconstruct individual retired-cell ancestry.
The report gives SHA-256 of sorted little-endian u64 IDs by component
and retained DM group. Local u64 names are zero-extended into 32 hex
digits when passed to the observer.

The sum of young particle masses agrees with the accumulated drawn
mass. Total particle plus cell mass agrees with the history to a
maximum relative difference of 2.96e-11 against 1e-10. Gas includes
the atmosphere and any kicked material. Kinetic event mass is not an
additional component. Nothing establishes an escaped mass, a cosmic
volume rate, identification of satellites, or convergence. A change
in sampling also changes softening, the realisation and the link length.

## Exact replay

The [merger-3d rows](../../../galaxy/merger-3d/rows/) contain aggregate
histories and centre tracks, without a complete particle table. The
selected stellar-winds archives supply the necessary records directly.
The evidence files identify original runs `oc3-disc4dfb05-{thermal,kinetic}.1`
and repeats `oc3-wf5dfe362c-{thermal,kinetic}.1`. The two archived Rust
source revisions share the restart layout, with restart.rs SHA-256
`5a861bcefe6023575cf32494f87f606aeb5b42b5152403ea6ea82aa803d5cbba`.
The reducer verifies the checksummed galaxy06/07 payload, REANA receipt,
driver hash, native history, full manifest and final frame and restart
hashes. The executable and source hashes are inherited from the archived
[original records](../../../galaxy/stellar-winds/evidence.json) and
[repeat records](../../../galaxy/stellar-winds/fivefold/evidence.json).

Run here with an authenticated REANA client, CPython 3.12.13, NumPy
2.6.0 and SciPy 1.18.1. No test or solver invocation is required.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
shasum -a 256 -c SHA256SUMS
D=$(mktemp -d)
python3.12 -B isolated.py "$D" --list > "$D/workflows"
while read -r name workflow; do
    mkdir "$D/$name"
    reana-client download -w "$workflow" -o "$D/$name" receipt history.tsv hashes \
        frames/frame-0100.bin frames/restart.bin
done < "$D/workflows"
python3.12 -B isolated.py "$D" | cmp - report.json
```

Two read-only reductions reproduced report SHA-256
`269a1761cf22369f844642989b8abfba6a1bf37369560e9319b5e09805f8589b`.
All new results are confined to this endpoint selection.
