# Which mass and which gas differ in the largest halo?

The [original verdict](README.md) stands. **Five of seven limits pass.**
All seven measured differences and decisions reproduce exactly on
the archived unrefined 64³ snapshots. The reference sign below is
AREPO minus OpenMHD-RS, relative to OpenMHD-RS for percentages.
The [registration](../shock/planes/PROTOCOL.md) tests sensitivity to
how each code samples a sphere. Only the native measurement is M200.

| Sphere, z = 0 | Δ mass | Δ dark | Δ gas | Δ total (%) | Δ temperature (%) |
|---|---:|---:|---:|---:|---:|
| Native R200 and centre | −10.580 | −8.490 | −2.089 | **−7.740** | **+12.940** |
| Common radius, each centre | −7.681 | −5.947 | −1.734 | −5.741 | +13.012 |
| Common radius and midpoint | −5.486 | −3.987 | −1.499 | −4.121 | +13.112 |

Mass units are 10¹² solar masses/h. The registered absolute limits
are 5% on M200 and 10% on halo temperature. The two centres differ by
45.45 comoving kpc/h. OpenMHD-RS gives R200 = 837.71 and AREPO 815.57
comoving kpc/h. Fixing both radius and centre removes 48% of the
absolute native mass gap while leaving the temperature gap intact.
Dark matter accounts for 80.3% of the native mass difference. As in
judge.halo, total mass includes the outermost point. Gas temperature
and the gas fraction use a strict interior. This changes the native
gas mass *difference* by 0.00073 in the table units.

## A cooler dense component

At the common smaller radius about each centre the following quantities
refer to the strict interior. Densities divide by each box's mean gas
density. Temperatures are mass-weighted, in million K. Cell masses
divide by the mean cell mass of the full box.

| Quantity | OpenMHD-RS | AREPO |
|---|---:|---:|
| Cells in the sphere | 1,836 | 2,641 |
| Cells at density ≥1,000 | 565 | 1,163 |
| Dense mass share | 55.14% | 45.13% |
| Mean dense cell mass | 2.92 | 1.06 |
| Dense temperature | 14.49 | 19.37 |
| Remaining temperature | 17.79 | 16.97 |
| Mass share inside a quarter radius | 14.59% | 8.07% |
| Temperature inside a quarter radius | 16.92 | 27.42 |
| Temperature outside that core | 15.81 | 17.23 |

OpenMHD-RS contains an extra 2.695 × 10¹² solar masses/h of dense
gas and 0.954 × 10¹² less other gas. For each bin write the change of
its contribution to mean temperature as mean weight times ΔT plus
mean T times Δweight, using arithmetic means across codes. Within
the dense bin this contributes **+2.444 million K** from ΔT.
The remaining gas offsets 0.411 million K, and changing the two
weights adds just 0.045 million K. This explains the observed +2.078
million K difference. Cutting by radius instead gives +1.190 and
+1.257 million K from core and outer temperatures and −0.369 million K
from weights. The outer gas also differs.

Across the full box the mean temperatures differ by just 0.180 million K.
The density split gives +1.174 million K from temperature and −0.994
million K from weights. OpenMHD-RS puts 13.54% of gas in the dense
component at 7.14 million K, AREPO 3.82% at 17.02 million K. The
original phase table used temperature bins. These are direct sums
over all cells. At 32³ only five dense AREPO cells lie inside the
matched sphere, and the temperature gap there is 81.87%. That resolution
cannot decide whether the dense gas converges.

The analysis cannot identify a causal role for steering, entropy recovery
or the gravity solver. It uses no new evolution, no Angled data, no
refinement and no 128³ pair. Neither the nonmagnetic convergence question
nor the magnetic comparison is closed.

## Reproduce

Use the original unrefined `collapsing-N/a-1.0000.bin` from the 24caf2695
box archive and `arepo-N/output/snap_011.hdf5` from the separate 351aa811
calculation. [32³](rows/apertures-32.json) and [64³](rows/apertures-64.json)
include both raw SHA-256 values and the original comparison JSON digest.
Run from this directory with Python 3.12.13, NumPy 2.6.0, SciPy 1.18.1
and h5py 3.16.0. The comparison retains the original shift correction.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for n in 32 64; do
    ours="$BOX/collapsing-$n/a-1.0000.bin"
    theirs="$AREPO/arepo-$n/output/snap_011.hdf5"
    python3 -B compare.py "$TMPDIR/recheck-$n.json" "$ours" "$theirs"
    python3 -B apertures.py "$ours" "$theirs" "$TMPDIR/recheck-$n.json" |
        cmp - "rows/apertures-$n.json"
done
```
