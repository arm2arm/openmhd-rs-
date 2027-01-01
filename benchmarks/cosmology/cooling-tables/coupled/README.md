# Cooling tables in the expanding gas solver

**The fine H/He grid met the registered comparison limits at 32³ and
64³. Galaxy formation is still sensitive to gas resolution.** Across
the three 32³ runs no stars formed and no gas cell ended above the
density threshold. All three 64³ runs produced one stellar particle and
ended with 14 cells above threshold.

[Source limits](PROTOCOL.md) · [Volume limits](VOLUME.md) ·
[Matched initial phases and location](parents/PROVENANCE.md) ·
[Lookups and units](../MODEL.md) · [Replay](../../ultraviolet/REPLAY.md)

The [hot carbon experiment](fuel/README.md) measures the effect of
composition on a conditional black hole fuel rate in uniform gas.

## What changes in the solver

The [thermal history](../../../../crates/galaxy-sim/src/cosmic/thermal.rs)
binds the UV identity, a table digest and the metal policy. The direct
solver remains the default. A table replaces the thermal exchange
model for all phase decisions, implicit trial steps and feedback.
The epoch uses z = 1/a − 1 at the accepted gas endpoint. Signed
microwave exchange enters once. Unsupported states reject the whole
trial. Ranks check the same identities before enabling sources. A
checkpoint carries the table identity even if the altered grid node
was never sampled.

In `ThermalHistory::tabulated`, every cell's opening mass fraction
in metals selects its rates. The fraction stays fixed during the
implicit solve. Stars return metals that enter the next source step.
The [bounded carbon control](../MODEL.md) exercises this branch at high
temperature. The two public volume grids use
`ThermalHistory::primordial`, track metals and evaluate the primordial
limit at Z = 0. No metal-line emissivity or shielding is included.

## Six independent REANA source checks

All six passed on the same release build, together with the five UV
regressions. The [case records](higher/cases.json) include program
digests, named methods, measurements, resources and individual workflows.

- The worst relative per-cell loss error in the hot carbon case was
  1.96 × 10⁻¹². The integrated ledger differed by 2.22 × 10⁻¹⁶.
  The high-metal contrast against zero abundance was 0.347%.
- The primordial tables matched direct cooling to 7.89 × 10⁻¹⁰
  relative. The largest thermal-energy error was 1.17 × 10⁻¹⁴.
  The checks used both pristine gas and passively mixed tracers.
- A rejected abundance left the live state unchanged.
- The serial restart required the original grid and repeated the
  uninterrupted checkpoint.
- Local peers rejected mismatched table and radiation identities.
- Every reader had to accept the original divided checkpoint settings.

The last two controls exercise the common distributed code using
local peer groups on a REANA worker. The volume runs below use MPICH.
The separate [radiation continuation](../../ultraviolet/README.md)
checks an 8-to-16 rank restart without a cooling grid.

## Matched volumes

Gas, gravity, clocks, winds, stellar streams and a black hole followed
the [same 57.93 Myr protocol](VOLUME.md) on eight ranks. Each resolution
uses a direct H/He solver and two grid spacings. The six redshift
nodes are identical. The fine grid doubles the density and temperature
intervals per decade. All runs start from a non-radiative parent at
z = 4 and apply the public synthetic UV background after that point.

Signed changes are relative to the direct solution at each gas
resolution. The last column is the expected stellar mass retained
after prompt gas return.

| Gas mesh | Grid | Final heat | Cumulative cooling | Cumulative heating | Expected locked mass |
| --- | --- | ---: | ---: | ---: | ---: |
| 32³ | Coarse | +0.01296% | +1.247% | +0.938% | Both zero |
| 32³ | Fine | +0.00290% | +0.304% | +0.233% | Both zero |
| 64³ | Coarse | −0.11264% | +1.464% | +1.179% | +2.054% |
| 64³ | Fine | −0.01749% | +0.358% | +0.283% | +0.534% |

The direct 64³ endpoint at `9f183e1c2` repeats the earlier synthetic
checkpoint at `e8cf7a3f3` byte for byte. The two gas meshes began
with matched phases. The coarse seed is the nearest periodic
location to the 64³ anchor, 0.10273 comoving Mpc/h away.
Their halo memberships were not matched.

| Gas mesh and solver | Median T, K | Mass mean T, K | Gross SFR density, M☉ yr⁻¹ cMpc⁻³ | Metals in gas, M☉ |
| --- | ---: | ---: | ---: | ---: |
| 32³ direct | 3,139 | 27,533 | 0 | 0 |
| 32³ coarse | 3,164 | 27,537 | 0 | 0 |
| 32³ fine | 3,144 | 27,534 | 0 | 0 |
| 64³ direct | 4,987 | 71,103 | 5.847 × 10⁻⁵ | 24,248,973 |
| 64³ coarse | 5,003 | 71,023 | 5.967 × 10⁻⁵ | 24,750,876 |
| 64³ fine | 4,992 | 71,090 | 5.878 × 10⁻⁵ | 24,379,401 |

The direct proper-density 10th, 50th and 90th cell percentiles were
(2.68, 4.93, 12.8) × 10⁻²⁶ kg/m³ at 32³ and
(2.25, 5.10, 22.7) × 10⁻²⁶ kg/m³ at 64³. Peak density rose from
6.65 × 10⁻²⁴ to 1.97 × 10⁻²² kg/m³. The fixed eligibility
threshold was 1.0801 × 10⁻²² kg/m³. The [same decoder](temperature/README.md)
converts all total-cell states to direct H/He equivalent temperatures.
The two cloud-bearing cells at 64³ have no separately inferred phase
temperatures in this measurement.

The largest integrated baryon error across the six cases was
3.42 × 10⁻¹⁴. Gas held 99.9999988% and 99.9999390% of the starting
baryons at 32³ and 64³. All six seeds stayed at 2.950 × 10⁷ M☉,
with zero gas accretion. The comparison gives no constraint on
feedback from an actively growing black hole. A physical cooling
history including enriched low-temperature gas, spatial convergence
and a representative galaxy population remains open for
[#547](https://github.com/arm2arm/openmhd-rs-/issues/547).

| Mesh | Numerical comparisons | Time series | Density and temperature distributions | Build and job records |
| --- | --- | --- | --- | --- |
| 32³ | [Summary](lower/summary.json) | [CSV](lower/evolution.csv) | [Percentiles](lower/measurements.json) | [Receipts](lower/cases.json) |
| 64³ | [Summary](higher/summary.json) | [CSV](higher/evolution.csv) | [Percentiles](higher/measurements.json) | [Receipts](higher/cases.json) |
