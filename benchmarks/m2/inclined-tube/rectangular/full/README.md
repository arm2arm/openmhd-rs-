# Figure 15 after one crossing at N = 32

All three runs passed the [registered engineering checks](PROTOCOL.md).
**The fixed grid still disagrees with Figure 15.** At t = 1 it retained
99.89% of its initial magnetic energy against about 92.08% in the paper.
The axial ratio reached 0.001123 against about 0.002392.
At every [comparison time](FIXED.md) the fixed grid retained more
energy and produced less axial field than the published curve shows.
All ten readings lie outside the stroke intervals.

![Magnetic energy ratios and axial leakage over one crossing. Fixed and jointly boosted points overlap, while the comoving field stays close to its initial state.](full.png)

The [plotter](plot_full.py) uses the visible [source paths](../../figure-15/README.md)
and seven stored frames per run. The two energy panels have different
vertical scales. The fixed-grid comparisons use t = 1/16, 1/4, 1/2, 3/4 and
1. The markers at 0 and 1/32 provide context. Figure 15 shows a single
moving energy line at unity with no resolvable separation by N. There
is no published moving axial curve. The stroke widths measure how
precisely one can read the drawing. The authors' native states are
unavailable, so these discrepancies cannot rank the solvers by accuracy.

## Which frame matters?

| Run at t = 1 | Initial gas velocity | Mesh velocity | Energy ratio | Axial ratio | Translation error |
| --- | --- | --- | ---: | ---: | ---: |
| Fixed | (1, 1, 2) | (0, 0, 0) | 0.998936920 | 0.001123163 | 0.01013518 |
| Joint boost | (3, 0, 2.5) | (2, −1, 0.5) | 0.998936920 | 0.001123163 | 0.01013518 |
| Rigid comoving | (1, 1, 2) | (1, 1, 2) | 0.999999147 | 0.000006572 | 0.00001093 |

Adding the same velocity to gas and mesh preserves their relative
velocity. Undoing this boost gives a mean magnetic vector difference
of **3.19 × 10⁻¹⁴** in units of 10⁻³, below the 10⁻³ limit. The mean
absolute pressure difference was 8.43 × 10⁻¹⁵. The largest of the five
mean absolute differences in transformed conserved densities was
3.35 × 10⁻¹⁴ in code units. The comoving mesh starts
at rest relative to the gas. It retains 99.99991% of its starting
magnetic energy. This rigid translation leaves mesh shapes unchanged.

The [physical setup](../../PROTOCOL.md) uses binary64, dimensionless
code units, a periodic 1 × 1 × 2 box, 32 × 32 × 64 regular Voronoi
cells, initial density and pressure of one, μ₀ = 1 and the project's
ideal-gas γ = 5/3. With volume averages and discrete starting field B₀,
the two ratios are ⟨|B|²⟩/⟨|B₀|²⟩ and ⟨|2Bz − Bx|⟩/√(5⟨|B₀|²⟩).
The latter projects onto the inclined axis. Translation error is the
mean magnitude of the vector difference from the translated B₀ divided
by 10⁻³. One crossing shifts the seed by (32, 32, 64) cells in the
fixed and boosted runs and zero cells in the comoving run. Magnetic
forces can cause physical departures from passive translation.

## What changed with resolution?

Relative to the [N = 16 crossings](../../RESULTS.md#one-full-crossing),
doubling N and halving the timestep reduced the fixed-grid translation
error from 0.01417 to 0.01014 and axial ratio from 0.001193 to 0.001123.
Each energy ratio starts at one, concealing an initial curl that
retained only 84.95% of the continuum energy at N = 16 and 93.59% at
N = 32. The [full report](full.json) gives differences at common
saved times without interpolating the states.

All three raw RMS divergences increased in every run. The table gives
the N = 32 endpoint values in field per code length. The operators are
the trace of the cell least-squares fit, the signed arithmetic face
sum per volume and the corresponding limited reconstruction.

| Mesh | Least-squares trace | Arithmetic faces | Limited faces |
| --- | ---: | ---: | ---: |
| Fixed | 1.2594 × 10⁻⁴ | 1.2594 × 10⁻⁴ | 2.0948 × 10⁻⁴ |
| Joint boost | 1.2594 × 10⁻⁴ | 1.2594 × 10⁻⁴ | 2.0948 × 10⁻⁴ |
| Rigid comoving | 1.3846 × 10⁻⁴ | 1.3846 × 10⁻⁴ | 2.7722 × 10⁻⁴ |

The protocol has no threshold for these diagnostics. One doubling
does not establish convergence.

## Reproduce the comparison

The [launch record](launch.json) identifies the solver at `a105c3aad4`
and the three REANA workflows that followed 23 preliminary checks. Each requested
four CPUs, four Rayon workers and 12 GiB. The [fixed](receipts/fixed-32.txt),
[comoving](receipts/comoving-32.txt) and [boosted](receipts/boost-32.txt)
receipts record the same executable hash. Each run reproduced the
common records of its first [128 steps](../RESULTS.md) exactly.
All 4,096 projection stages per run were active and used the rectangular
transform without fallback over 2,048 steps of Δt = 1/2048. Density
and pressure remained positive. The largest projection residual was
7.67 × 10⁻¹⁴. The geometric conservation defect and changes in sampled
conserved totals were zero at the reader's precision.

To regenerate only the plot, run `python3 -B plot_full.py` here with
Matplotlib. To replay all states, start at the repository root with a
REANA client configured for the original workflows. The [December
release](../../../../RAW_OUTPUTS.md) supplies the fixed, short and
coarse streams. The two moving streams remain on REANA. This procedure
keeps them in an ignored directory and preserves the [original
one-run manifest](rows/provenance.json).

```sh
set -eu
tube=benchmarks/m2/inclined-tube
d="$tube/rectangular/full"
python3 -B benchmarks/raw_outputs.py fetch "$tube/crossing" "$tube/rectangular/rows" "$d/rows"
mkdir -p results
work=$(mktemp -d "$PWD/results/figure15.XXXXXX")
for key in comoving-32 boost-32; do
    mkdir "$work/$key"
    reana-client download -w "om26-fct27f-$key.1" -o "$work/$key" receipt progress
done
python3 -B "$d/prepare_rows.py" "$work"
python3 -B "$d/full.py" "$work/rows" > "$work/replay.json"
cmp "$work/replay.json" "$d/full.json"
```

[Staging](prepare_rows.py) checks the receipts and native hashes,
compresses the streams with gzip level 5 and zero timestamp, and pins
the combined manifest by SHA-256. The report lists each compressed
and native SHA-256. The byte comparison used CPython 3.9.6 with zlib
1.2.12. For a newer Python with different norm rounding, use
`python3 -B "$d/portable.py" "$work/rows"` and compare the decisions
as described in the [fixed-grid report](FIXED.md#preliminary-result-for-one-motion).

Published paths adapted and rescaled from Springel, Mayer & Pakmor
(2026), [Figure 15](https://arxiv.org/pdf/2609.35989v1#page=27),
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
