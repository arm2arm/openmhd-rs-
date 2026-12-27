# How sensitive is the blast comparison to the timestep?

## Halving the OpenMHD-RS step

The moving planes remain closer to both linear constrained-transport
(CT) tables at 16³. Halving the synchronized step increases the
reduction in magnetic-vector L₁ difference by about **0.049 percentage
points**. The raw limited-face RMS divergence remains higher with
motion. Both observations survive the change of timestep.

| Rust steps | CT CFL | Fixed L₁ | Moving L₁ | Reduction |
| ---: | ---: | ---: | ---: | ---: |
| 256 | 0.03125 | 0.05627441 | 0.05419667 | 3.6922% |
| 512 | 0.03125 | 0.05629800 | 0.05419174 | 3.7413% |
| 256 | 0.06250 | 0.05589529 | 0.05383275 | 3.6900% |
| 512 | 0.06250 | 0.05591832 | 0.05382756 | 3.7390% |

The magnetic-vector distances **between the two Rust endpoints**
were 4.2643 × 10⁻⁵ at fixed sites and 3.7568 × 10⁻⁵ with moving
planes. The peak relative change in volume with motion rose from
10.9167% to 10.9242%. All distances use the same conservative remap
at t = 0.02. These paired distances do not establish a temporal order.

| Divergence at 512 steps | Fixed RMS | Moving RMS | Raw change | Dimensionless change |
| --- | ---: | ---: | ---: | ---: |
| Cell least squares | 0.14573318 | 0.14437296 | −0.933% | +0.378% |
| Arithmetic face | 0.14573318 | 0.14143057 | −2.952% | −2.500% |
| Limited face | 0.21781691 | 0.23559583 | +8.162% | +7.710% |

Each RMS uses native cell volumes. Before taking the dimensionless
RMS the [reader](../live_blast.py) multiplies each discrete divergence
by the equal-volume sphere radius and divides by |B| + 10⁻¹¹.
That weighting reverses the sign of the least-squares comparison.

All [three histories](rows/provenance.json) passed the original
engineering gates, including the bytewise midpoint restarts.
The maximum normalized L₁ difference under the joint boost was
2.57 × 10⁻¹⁴ or less. See the [complete measurements](results.json).
Connectivity stayed fixed. The original C03 failures at higher
resolution remain on record.

## Changing the reference timestep

At 16³ the [original OpenMHD-RS histories](../RESULTS.md) gave a
**3.6922%** smaller magnetic-vector L₁ difference for moving planes
than for fixed sites against the finer Athena++ clock. With twice
the CT Courant number the reduction was **3.6900%**. The difference
between these estimates is 0.0021 percentage points. The limited-face
RMS divergence of the same moving run was still **8.19% higher**.
Changing the comparison table leaves that diagnostic unchanged.

### Reference timestep and reconstruction

All entries use the periodic HLLE blast at t = 0.02 and an identical
cycle-zero table within each grid. The two Rust clocks used here are
128 steps at 8³ and 256 at 16³. Entries are volume-normalized vector
norms after conservative remapping. The last column gives 100 times
one minus the ratio of the moving error to the fixed error.

| Grid | CT reconstruction | CFL | CT cycles | Fixed | Moving planes | Reduction |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8³ | Linear | 0.03125 | 70 | 0.12285962 | 0.11778046 | 4.1341% |
| 8³ | Linear | 0.0625 | 35 | 0.12289340 | 0.11773750 | 4.1954% |
| 8³ | Donor cell | 0.0625 | 34 | 0.22844843 | 0.22273313 | 2.5018% |
| 16³ | Linear | 0.03125 | 149 | 0.05627441 | 0.05419667 | 3.6922% |
| 16³ | Linear | 0.0625 | 75 | 0.05589529 | 0.05383275 | 3.6900% |

The magnetic-vector distances **between** the linear CT tables
were 0.00219233 at 8³ and 0.00160639 at 16³. At 8³ changing from
linear to donor cell at the same CFL gave a much larger 0.12106562.
That comparison also changes the cycle count by one. The moving
result was closer in all five comparisons. These measurements do
not determine the error against an exact solution. The two grids
also have different hot volume fractions. No spatial order follows.

## Reproduce the comparison

The [reader](references.py) checks the three source archives and
member digests before using their tables. The [full record](references.json)
contains the component differences, energy differences, boost,
direct pair distances and reverse triangle checks. All five
comparisons passed the [registered checks](PROTOCOL.md). Use Python
with NumPy in this directory.

    python3 -B clocks.py
    python3 -B clocks.py rows

All 23 controls passed individually on REANA. The records cover the
[seven driver checks](rust-controls/provenance.json), [seven original
reader checks](original-controls/provenance.json), [three clock
checks](controls/provenance.json) and [six reference checks](reference-controls/provenance.json).
The [separate 512-step protocol](PROTOCOL.md#clocks-and-motion)
requires all three motions, exact restarts and the original numerical
limits before a timestep comparison can be accepted.
The [launch record](launch.json) binds all three submitted cases to
the release binary, control receipts and reference comparison.
