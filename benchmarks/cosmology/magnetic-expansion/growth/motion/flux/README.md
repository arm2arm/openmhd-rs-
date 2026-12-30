# Does the guide field follow the moving gas?

**The product-grid solution transported the transverse field with
the gas to within 5.03 × 10⁻⁷ of the predicted signal in weighted
RMS at 16³ with 64 steps.** The absolute RMS was 6.72 × 10⁻¹¹
of the initial guide field. This tests flux freezing in one smooth
planar compression with a known reflection plane. It does not
establish a three-dimensional flux-freezing limit.

## Material comparison

For each slab, the [calculation](PROTOCOL.md) inverts the initial
smooth mass profile at both current cumulative gas masses. This
recovers the initial width of the corresponding parcel of gas.
That width times the uniform initial field gives the transverse
flux expected today in comoving units. The prediction uses no
measured magnetic growth and no fitted growth rate. The reference
density is the smooth initial profile underlying the cell averages.

The [complete measurements](results.json) retain the signed errors
at every boundary and in every slab for 16 magnetized histories.
These are the 64-step errors. RMS weights use the actual slab widths.
The last column divides the RMS by the RMS predicted field change.

| Reconstruction | Cells | Motion | RMS / B₀ | Peak / B₀ | RMS / signal |
| --- | --- | --- | ---: | ---: | ---: |
| Limited linear | 8³ | Fixed | 1.784 × 10⁻⁷ | 2.551 × 10⁻⁷ | 1.601 × 10⁻³ |
| Limited linear | 8³ | Planes | 1.665 × 10⁻⁷ | 2.263 × 10⁻⁷ | 1.494 × 10⁻³ |
| Compact HLLD | 8³ | Fixed | 4.154 × 10⁻⁹ | 4.973 × 10⁻⁹ | 3.430 × 10⁻⁵ |
| Compact HLLD | 8³ | Planes | 1.029 × 10⁻¹⁰ | 1.640 × 10⁻¹⁰ | 8.490 × 10⁻⁷ |
| Product HLLD | 8³ | Fixed | 2.619 × 10⁻¹⁰ | 4.364 × 10⁻¹⁰ | 2.039 × 10⁻⁶ |
| Product HLLD | 8³ | Planes | 4.123 × 10⁻¹⁰ | 5.624 × 10⁻¹⁰ | 3.208 × 10⁻⁶ |
| Product HLLD | 16³ | Fixed | 5.157 × 10⁻¹¹ | 8.736 × 10⁻¹¹ | 3.859 × 10⁻⁷ |
| Product HLLD | 16³ | Planes | 6.715 × 10⁻¹¹ | 9.338 × 10⁻¹¹ | 5.026 × 10⁻⁷ |

On moving product cells the RMS fell by factors of 6.16 and 6.14
on the 32- and 64-step clocks. Doubling the clock resolution at 16³
changed the RMS from 6.724 to 6.715 × 10⁻¹¹. The peak normalized
cumulative flux error was 1.521 × 10⁻¹¹ at 64 steps. All consistency
checks, including symmetry, mass and transverse scatter, stayed
below 1.01 × 10⁻¹³.

The moving compact case reproduced the local flux more closely
than product HLLD at 8³, yet missed the original [growth
bound](../COMPARISON.md). A scheme can transport the correct flux
with a mass distribution whose growth is biased. These checks answer
different questions. General flow, shocks and material surfaces
without a symmetry anchor remain open.

## Replay

[Five independent REANA controls](controls.json) passed before
the reduction. Run in this directory with Python 3.12. This checks
the controls, authenticates the earlier histories, reproduces
their original growth verdicts and extracts the guide cases.

```sh
python3 -B reduce.py | cmp - results.json
```
