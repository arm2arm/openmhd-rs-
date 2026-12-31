# Gas growth on moving Voronoi planes

**A five-cell reconstruction passed the original gas growth limit
on both fixed and moving rectangular cells.** The 64-step moving
guide error fell from 3.37% with limited linear reconstruction
to 2.07% with compact HLLD and 1.18% with product HLLD. On the
finer grid product HLLD reached 0.33%. The two earlier methods
stopped at the first resolution.

![Gas growth error at 8³ for fixed and moving centroids and the integral over the moving cells](growth.svg)

## What changed

All four experiments follow one planar compression from a = 0.25
to 0.3125 with live gas, dark matter, synchronized gravity and
zero or transverse magnetic field. The [common setup](PROTOCOL.md)
defines the geometry, clocks, initial conditions and limits.
The first three use ε = 1/16. The last repeats the product case
with half that gravitational softening.

| Reconstruction | 8³ warm cases passed | 16³ warm cases passed | Change in moving gas growth with the guide at 8³ |
| --- | ---: | ---: | ---: |
| [Limited linear](RESULTS.md) | 0/8 | Withheld | +0.003729 |
| [Compact HLLD](compact/RESULTS.md) | 4/8 | Withheld | −0.000759 |
| [Product HLLD](product/RESULTS.md) | 8/8 | 8/8 | −0.003531 |
| [Product HLLD, ε = 1/32](half/RESULTS.md) | 8/8 | 8/8 | −0.003455 |
| Independent two-fluid calculation | | | −0.004109 |

The signed comparison uses 64 steps. The guide should slow growth.
The original method reversed this trend even with stationary cells.
Compact HLLD recovered the sign. Product HLLD improved both the
stationary and moving results. The [material flux comparison](flux/README.md)
shows that a small induction error can coexist with a gas growth
failure. At smaller softening all 16³ dark growth errors decreased,
but gas errors increased at both resolutions. The [opening force
comparison](half/force/README.md) isolates the effect of replacing
gas volumes by centroids when summing forces from dark particles.

The [live volume calculation](volume/RESULTS.md) then integrated
gas forces throughout all 40 histories at both softenings. Gas
growth increased with reduced softening in all 16 paired tests.
With moving planes, the guide field, ε = 1/32 and 64 steps, gas
growth error at 16³ fell from 0.392% to 0.255% while dark matter
error rose from 0.0063% to 0.0240%.

## Why a moving centroid sum differs from the volume integral

Normalize each current cell mass to a fraction pᵢ of the gas mass.
Let Vᵢ be its volume in the unit cube, zᵢ = exp(2πi xᵢ) at the
centroid, sᵢ = sin(π Δxᵢ)/(π Δxᵢ), and s₀ the same factor on the
initial uniform grid. C₀ = 2 Σ pᵢ(0) zᵢ(0) is the original mode.

The centroid growth is 2 Σ pᵢ zᵢ / C₀. Integrating a constant
density in each cell replaces pᵢ by pᵢ sᵢ / s₀. Their difference
separates into two terms.

    uniform      = 2 Σ Vᵢ zᵢ (1 − sᵢ/s₀) / C₀
    perturbation = 2 Σ (pᵢ − Vᵢ) zᵢ (1 − sᵢ/s₀) / C₀

The uniform contribution is also 2 Σ Vᵢ zᵢ / C₀, since the exact
integral of that harmonic over the periodic box vanishes.
The [signed calculation](terms.json) adds the two terms to the
fixed-grid error and the moving-minus-fixed difference in integral
growth. The result is the moving centroid error. Here are the real
parts at 64 steps with a guide, in growth units.

| Method | Fixed error | Integral change | Uniform term | Perturbation term |
| --- | ---: | ---: | ---: | ---: |
| Linear 8³ | −0.031574 | +0.000102 | −0.008645 | −7.27 × 10⁻¹⁰ |
| Compact 8³ | −0.016001 | +0.000098 | −0.008793 | −6.27 × 10⁻¹⁰ |
| Product 8³ | −0.005273 | +0.000097 | −0.008833 | −9.60 × 10⁻¹⁰ |
| Product 16³ | −0.001525 | −0.000007 | −0.002401 | −2.27 × 10⁻¹⁰ |
| Product 8³, ε = 1/32 | −0.013561 | +0.000579 | −0.008467 | −1.06 × 10⁻⁹ |
| Product 16³, ε = 1/32 | −0.002393 | +0.000114 | −0.002391 | −3.79 × 10⁻¹⁰ |

Most of the difference between the two measurements comes from
sampling the uniform background on unequal widths. Even the compact
method would meet the 2% gas bound using its moving integral at
8³. The registered comparison keeps the centroid measurement.
The product reconstruction passed all 20 cases at each softening.
The defaults are unchanged.

## Reproduce

From this directory, the first command verifies all 64 physical
histories against the archived inputs, receipts and original
decisions. It preserves the failures. The second redraws the plot.

```sh
python3 -B quadrature.py linear compact product half | cmp - terms.json
python3 -B chart.py terms.json | cmp - growth.svg
```
