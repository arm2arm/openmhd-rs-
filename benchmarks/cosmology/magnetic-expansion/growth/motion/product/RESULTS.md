# Gas and dark matter growth on a deforming product grid

**All 20 cases passed the [registered checks](PROTOCOL.md) on
30 December 2026 UTC.** Four homogeneous controls preceded eight
perturbed cases at 8³ and eight at 16³. Each resolution has that
many gas cells and that many dark particles. All 468 pairs of
post-restart checkpoints agreed exactly. See the [complete
decisions](results.json) and the [comparison with two earlier
reconstructions](../COMPARISON.md).

## Measured growth

The table uses the original mass-weighted centroid measurement
after 64 equal steps in ln a from a = 0.25 to 0.3125. Fields are
zero or a uniform transverse comoving guide, B₀ = √ρg/4. The
independent two-fluid calculation gives gas growth 1.195827 with
zero field and 1.191718 with the guide.

| Grid | Field | Motion | Gas growth | Gas error | Dark error | Integral gas growth |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 8³ | Zero | Fixed | 1.190163 | 0.474% | 0.048% | 1.190163 |
| 8³ | Guide | Fixed | 1.186445 | 0.442% | 0.048% | 1.186445 |
| 8³ | Zero | Planes | 1.181240 | 1.220% | 0.052% | 1.190261 |
| 8³ | Guide | Planes | 1.177709 | 1.176% | 0.052% | 1.186542 |
| 16³ | Zero | Fixed | 1.194274 | 0.130% | 0.144% | 1.194274 |
| 16³ | Guide | Fixed | 1.190192 | 0.128% | 0.144% | 1.190192 |
| 16³ | Zero | Planes | 1.191816 | 0.335% | 0.144% | 1.194267 |
| 16³ | Guide | Planes | 1.187784 | 0.330% | 0.144% | 1.190185 |

The effect of the guide on moving gas was −0.003531 at 8³ and
−0.004031 at 16³, approaching the predicted −0.004109. With
fixed cells the changes were −0.003718 and −0.004082. At 16³
the integrated magnetic response on moving cells was 0.190185
in units of B₀ times the initial density mode. The [material
test](../flux/README.md) compares local flux with gas mass.

The 32-step moving gas errors peaked at 1.224% at 8³ and 0.337%
at 16³, rounded up. Across all paired runs, the maximum relative
amplitude change on clock doubling was 3.67 × 10⁻⁵. Particle
errors rose on refinement while staying within the 2% limit.
Two resolutions do not establish joint asymptotic convergence.

## What was conserved

All cases kept positive pressure and density. Maximum relative
species mass error was 9.05 × 10⁻¹⁴. Total momentum stayed below
2.81 × 10⁻²¹ in code units. The peak geometric conservation
residual was 2.78 × 10⁻¹⁷. The 16³ moving guide changed individual
volumes by up to 1.82 × 10⁻⁴ relative at 64 steps. Mean comoving
field error stayed below 6.11 × 10⁻¹⁴. Peak normalized divergence,
with h = 1/N and field scale √a B₀, was 1.18 × 10⁻¹⁶ for the
area-weighted least-squares trace, 3.53 × 10⁻¹⁶ for arithmetic
face fluxes and 3.49 × 10⁻¹⁶ for limited face fluxes, rounded up.
The axial symmetry strongly restricts these measurements.

The energy ledger closed within 8.20 × 10⁻²⁰. The physical defect
after expansion, magnetic source work and potential evolution
remained finite. At 64 steps with a guide, it changed from
−1.609 × 10⁻¹² to −4.896 × 10⁻¹³ on the fixed grid and from
+5.259 × 10⁻¹³ to −3.087 × 10⁻¹³ on moving cells. All values
use the [parent comoving units and source conventions](../PROTOCOL.md).

## Scope and replay

The optional reconstruction uses the actual widths of five
successive cells per trace. It requires a Cartesian product of
rectangular Voronoi cells, gentle width changes and smooth planar
flow. TreePM places gas mass at cell centroids. Gravity, sources
and the gas clock synchronize. This experiment omits cooling,
feedback and general mesh topology changes. It does not settle
the full volume-integrated gravity work or shock checks.

[Seven library, fifteen example and ten reader controls](controls/provenance.json)
passed before the [20 physical workflows](rows/provenance.json).
The library controls used `6ee817bb9`, the example used `9648eff1e`
and the reader used `8ada45779`. Each REANA job had one CPU and
one thread. Interrupted uploads were resumed under their original
workflow IDs before execution. The original source accepts
`--fixed-product` and `--planes-product` before the case name.
Replay in this directory with Python 3.12.

```sh
python3 -B ../motion.py rows | cmp - results.json
```
