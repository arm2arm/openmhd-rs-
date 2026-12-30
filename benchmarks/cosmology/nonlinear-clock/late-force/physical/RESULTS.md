# The force errors fall when the Gaussian length stays fixed

All 66 [registered force comparisons](PROTOCOL.md) passed. Every
origin and half-shift RMS error decreased on both grid refinements
against both direct references. The decreases range from factors of
7.61 to 8.38. These trends concern one late particle distribution
at a = 1. Holding the physical split fixed extends the direct part
over more cells as the grid gets finer.

The table reports vector RMS error divided by reference RMS, as
percentages, for the αL = 4 direct Ewald sum. Both the αL = 6 sum
and all three mesh phases are in the [full results](results.json).
The two direct sums agree within 3.46 × 10⁻¹⁴ relative RMS in every set.

| Targets | Mesh phase | 128³ | 256³ | 512³ |
| --- | --- | ---: | ---: | ---: |
| 64 evenly spaced IDs | Origin | 0.012813% | 0.0015622% | 0.00020514% |
| Same IDs | Half cell | 0.013218% | 0.0015915% | 0.00020111% |
| 2,339 spline contacts | Origin | 0.0032212% | 0.00038465% | 0.000047432% |
| Same contacts | Half cell | 0.0032303% | 0.00038653% | 0.000047238% |
| 128 dense neighbours | Origin | 0.010450% | 0.0013074% | 0.00016302% |
| Same neighbours | Half cell | 0.010768% | 0.0013370% | 0.00016504% |

All three 128³ native force tables reproduced the [earlier run](../RESULTS.md)
byte for byte. At 512³ the earlier rule used a split four times
shorter. It gave a 0.02294% origin error on the 64 IDs. Holding
the split at 1.171875 comoving Mpc/h reduces that error by a factor
of about 112. The change includes the larger short-range cutoff.
These two series alone cannot separate cutoff effects from the
Gaussian smoothing.

On all 262,144 particles, the half-shift response fell from 0.021410%
to 0.0024592% to 0.00030009%. The whole-cell response stayed below
5.38 × 10⁻¹⁴ in relative units. The differences between adjacent
origin grids fell from 0.010961% to 0.0012655%. At 512³ the two-phase
mean on the 64 IDs differs from the direct field by 2.13 × 10⁻⁷
relative RMS, compared with a half-difference amplitude of 2.02 × 10⁻⁶.
There is substantial cancellation between these phases. This does
not measure every alias or establish an order of convergence.

## Replay and limitations

The [receipts](logs/provenance.json) record eight Rust and four
Python preflights and nine independent measurements. The solver was
built from `5d98476e05`. The [reader](reduce_physical.py) checks the
nine native tables, previous references, exact catalogue and all
translations. See the [replay command](PROTOCOL.md#execution).
The [signed samples](../../../../RAW_OUTPUTS.md) and packet digests are retained
here. The complete force tables remain in the REANA workspaces as
`forces.csv.gz`.

This capture used direct short forces, no opening angle and no time
steps. Neither force performance nor trajectory convergence follows.
The [softening sensitivity](../../softening/RESULTS.md) and
[matched-history differences](../../HISTORY.md) still limit
[issue 66](https://github.com/arm2arm/openmhd-rs-/issues/66).

The subsequent [short trajectories](trajectories/RESULTS.md) use the
same three meshes and Gaussian length at two shared step sizes.
