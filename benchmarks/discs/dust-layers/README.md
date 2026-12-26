# Dust settling in a cooling, self-gravitating disc

**The study fails two of its three checks.** Doubling the horizontal box size raised the gas height by
17.2% and the dust height by 32.6%. Both exceed the 15% limit. The wide run also missed the energy limit,
with a residual of 5.60% of the heat lost against 5%. Its stress divided by pressure changed by just 2.70%.
This comparison does not establish a box-independent thickness or isolate the cause of the discrepancy.

The [protocol](PROTOCOL.md) gives the runs, windows and limits. These are unmagnetized local boxes with
self-gravity, Keplerian shear, γ = 5/3, a cooling time of 10/Ω, Epstein drag and 1% dust relative to gas.
The first sound speed, orbital frequency Ω and nominal gas surface density set the units. The gas has
closed vertical walls. Gravity has vacuum boundaries above and below. The nominal midplane sampling is five cells per initial scale height H₀ = cₛ₀ / Ω.

![Four edge-on density maps and the measured and fitted height ratios](../../../paper/final/figures/v19_dust_layers.png)

The maps show mean dust density along the orbit at tΩ = 200. The points use all 51 snapshots from
100 through 200 at intervals of 2. Height is the rms distance from the midplane of the time-averaged
mass profile. Each orange mark uses that run's own gas profile.

## Domain and boundaries

[Download the interactive D and W maps](domain.html) and open the HTML file locally.
Switch the box size or move the shear slider to see where a point crosses the radial seam.
The disc around the star is a schematic. Each calculation evolves only the local patch.

![Disc geometry, radial image, boundary conditions, dust columns and mesh for D](domain-D.png)

| Direction | Gas and dust | Self-gravity |
| --- | --- | --- |
| x, radial | A copy one box outward shifts by −1.5 Ωt Lₓ along y, modulo Lᵧ. Its y velocity changes by −1.5 Ω Lₓ. | Shear-periodic |
| y, orbital | Periodic | Periodic |
| z, vertical | Reflecting walls at ±3 H₀ | Vacuum above and below, including the horizontal mean layer |

At tΩ = 100 both boxes have completed 150 shear shifts. Each snapshot stores
cell centres and masses. The points in the detail are centres of moving Voronoi
cells in |y| < 0.1 H₀, shared by both fluids. The squares show the separate gravity
grid with nodes at the centres. It has 100 × 100 × 30 physical nodes in D and
200 × 200 × 30 in W, plus vertical padding. Near pairs add a short-range correction.

To rebuild the data in the viewer from the two original pictures, run
`python3 domain.py D/snap-0050.bin W/snap-0050.bin rebuilt.html` here with NumPy.
The script checks the input hashes and conserves projected dust mass before
logarithmic display. Colour gives column density relative to the mean of each view.
The vertical profiles used below are measured separately.

## Midplane cells and the dust column

The [blog figures](https://arm2arm.github.io/blog/openmhd-rs-gas-and-dust-disc-2026-12-25.html#voronoi)
and [paper, §8.4](../../../paper/final/main.pdf#page=48) use the actual generators
from the matching restart files. The viewer above uses the centroids in the pictures.

![Gas and dust slices beside the projected dust in the same patch of D](../../../paper/final/figures/v20_section_D.png)

The cells follow gas, with a correction towards their centroids. Dust drifts through them.
In [the motion law](../../../crates/galaxy-sim/src/gas.rs), the correction ramps up
between offsets 0.225 R and 0.275 R. Here R is the radius of a sphere with the cell volume.
The speed scale is the adiabatic sound speed plus R times the norm of the velocity
gradient. Close pairs also have a separate relative-motion limit.

| At Ωt = 100 | D | W |
| --- | ---: | ---: |
| Cells with centroid within 0.25 H₀ of the midplane | 36,409 | 119,533 |
| Median width in lowest gas-density quartile, H₀ | 0.202 | 0.219 |
| Median width in highest gas-density quartile, H₀ | 0.142 | 0.145 |
| Spearman correlation of width with gas density | −0.896 | −0.875 |
| Spearman correlation of width with local dust density | −0.642 | −0.548 |
| All cells, median generator offset / R | 0.176 | 0.172 |
| All cells, 95th percentile of offset / R | 0.233 | 0.232 |

Width is the cube root of the 3D volume. The quartiles and correlations use one
entry for each of the selected cells, without mass weighting. The offset uses the
saved generator and the single-precision centroid. A narrow polygon can come
from a slice grazing the edge of a cell. It does not measure the 3D cell shape.

The [rendering log](section-log.txt) records both views. The slice uses squared
distance to each site in three dimensions. At z = 0 this gives a power diagram
with an added squared vertical distance. At each edge midpoint the two closest
3D sites agree in distance to within 3 × 10⁻¹² H₀. All 114,465 nearest-site
changes across adjacent pixels of both 840² close-ups have corresponding edges.
The dust column uses exact line lengths through piecewise-constant cells.
The pixel sums recover total dust mass within 0.002%. Independent midpoint
quadrature along 49 rays per box gives relative L1 differences below 0.055%.

To reproduce these plots in a scratch directory, name the two original pictures
`D.bin` and `W.bin`, and the corresponding restart files at Ωt = 100
`D.restart` and `W.restart`. They are not in Git. The script checks the four
file hashes, checkpoint seals, cell order by gas mass, and dust masses. Use
Rust 2024, Python, NumPy, SciPy and Matplotlib. The renderer uses up to eight workers.

```sh
python3 "$REPO/paper/final/figures/make_domain.py"
python3 "$REPO/paper/final/figures/make_voronoi.py" --prepare
python3 "$REPO/paper/final/figures/make_sections.py"
```

## What the fit tells us

We used [Rendon Restrepo et al. (2025), Eq. 12](https://arxiv.org/pdf/2503.13136#page=4) with one
effective vertical diffusion coefficient fitted to E, F and D. The geometric mean of ξ²/St is 12.49,
giving α_z = 0.0870. St here uses the measured midplane density and the mean isothermal sound speed.
The ratios for those three runs agree with the fit to within 5.1%, meeting the 15% criterion.
This is a fit to the same runs, with no independent measurement of turbulent diffusion.
The analytic model assumes little dust relative to gas. Individual cells in F reached a dust-to-gas
ratio of 0.89, and its peak gas density reached 6,534.5 in code units. We kept these cells in the fit.

D barely clears the 1.5-cell requirement. G has only 0.79 cells per dust height, so its measurement
is an upper limit under the protocol. Its initial St = 1 is also at the edge of the
[fluid approximation](../dust/README.md#where-the-fluid-fails). Equation 35 is shown as a comparison
for constant stopping time, with the same fitted coefficient. It has no acceptance limit here.

## Measurements and checks

The comparison of D and W uses the same 26 snapshots per run over tΩ = 50–100.
The gas and dust heights include the extent of each cell, unlike the centroid-only heights in
the [original run histories](../gravitoturbulence/README.md). ⟨w²⟩ is the mass-weighted mean square
vertical gas speed. The peak ratio is the largest cell value in the window, sampled every 0.1/Ω.
Mass changes are zero at the printed precision. The energy calculation starts at tΩ = 20.

<!-- replay: python3 check.py rows -->

| Run | Window | St at midplane | Gas | Dust | Dust in cells | α_z | Stress / pressure | ⟨w²⟩ | Peak dust / gas |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| E | 100–200 | 0.00845 | 0.545 | 0.374 | 2.06 | 0.0613 | 0.1011 | 0.0957 | 0.050 |
| F | 100–200 | 0.02340 | 0.830 | 0.481 | 2.77 | 0.1022 | 0.1026 | 0.2344 | 0.891 |
| D | 100–200 | 0.08566 | 0.531 | 0.252 | 1.51 | 0.1059 | 0.0965 | 0.0860 | 0.248 |
| G | 100–200 | 0.85305 | 0.517 | 0.124 | 0.79 | 0.1767 | 0.0959 | 0.0824 | 4.714 |
| D | 50–100 | 0.08502 | 0.575 | 0.252 | 1.56 | 0.0858 | 0.0926 | 0.0968 | 0.384 |
| W | 50–100 | 0.09163 | 0.674 | 0.334 | 1.93 | 0.1314 | 0.0951 | 0.1461 | 0.396 |

```text
run e, energy: 3.27e-02, limit 0.05: pass
run e, mass: 0.00e+00, limit 1e-09: pass
run f, energy: 4.43e-02, limit 0.05: pass
run f, mass: 0.00e+00, limit 1e-09: pass
run d, energy: 3.29e-02, limit 0.05: pass
run d, mass: 0.00e+00, limit 1e-09: pass
run g, energy: 3.80e-02, limit 0.05: pass
run g, mass: 0.00e+00, limit 1e-09: pass
run w, energy: 5.60e-02, limit 0.05: FAIL
run w, mass: 0.00e+00, limit 1e-09: pass
resolved: e f d, (1 + alpha_z) / alpha_z = 12.49
run e: ratio 0.686, Eq. 12 0.718, Eq. 35 0.951
layers, run e: 4.68e-02, limit 0.15: pass
run f: ratio 0.579, Eq. 12 0.558, Eq. 35 0.880
layers, run f: 3.65e-02, limit 0.15: pass
run d: ratio 0.474, Eq. 12 0.450, Eq. 35 0.695
layers, run d: 5.06e-02, limit 0.15: pass
run g: ratio 0.240, Eq. 12 0.174, Eq. 35 0.293
run g not resolved
width, gas_height: 1.72e-01, limit 0.15: FAIL
width, dust_height: 3.26e-01, limit 0.15: FAIL
width, stress / pressure: 2.70e-02, limit 0.2: pass
FAIL
```

## Reproduce

Run `python3 check.py rows` here with the standard library. Exit status 1 reports the measured
failures. The five gzip files contain the full histories, including the continuations. The
six window measurements in `layers.tsv` and the four mean gas mass profiles in `gas.tsv` come
from snapshots that are not in Git. The replay checks coverage and recomputes the profile fits
before applying the limits. The edge-on maps are archived in `paper/final/data/dust-sides.npz`.

For new reductions, use NumPy and a fresh output directory. Set RUNS to a folder containing the
complete snapshot series in subfolders e, f, d, g and w. Combine both halves of D first.

```sh
python3 layers.py --test
python3 layers.py d "$RUNS/d" 100 200 0.1 measured
python3 layers.py d "$RUNS/d" 50 100 0.1 measured
python3 layers.py w "$RUNS/w" 50 100 0.1 measured
python3 layers.py e "$RUNS/e" 100 200 0.01 measured
python3 layers.py f "$RUNS/f" 100 200 0.03 measured
python3 layers.py g "$RUNS/g" 100 200 1 measured
diff layers.tsv measured/layers.tsv
diff gas.tsv measured/gas.tsv
```

The [disc launcher](../gravitoturbulence/README.md#repeat) takes the width, end time and initial
St listed in the protocol. The starting revision was `91b1f896`. W and F resumed before their
measurement windows with `78d5769c`. From `paper/final`, use `python3 figures/make_layers.py`
with NumPy and Matplotlib to redraw the figure, or add `--snapshots "$RUNS"` to rebuild the maps.
