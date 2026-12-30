# From cosmological gas to a first stellar particle

30 December 2026 UTC · [Development status](DEVELOPMENT_STATUS.md) · [Roadmap](ROADMAP.md) · [Earlier 170 workflows](SIMULATION_RESULTS_20261230.md)

**All three gravity clocks formed the same single star particle in the
redshift-four experiment.** It formed in a different halo from the one
that received the black hole. No star formed in the redshift-one
experiment. The 8-to-16-rank restart now reproduces the full checkpoint.
The two tests use different starting haloes. They are short continuations
of non-radiative snapshots with zero external UV.

![Two slices of the same cosmological run showing the different host haloes of the stellar particle and black hole.](../benchmarks/cosmology/formation-history/host/hosts.png)

## Which jobs finished?

**All 198 study workflows ended by 14:59 UTC.** REANA returned 194 successful
completions and four unsuccessful runs. The four failures are three
original metal-transport histories and the diagnostic repeat. The
subsequent corrected runs all finished. One additional REANA analysis
workflow reproduced the shock tables and figure twice. The
[workflow inventory](SIMULATION_WORKFLOWS_20261230.csv) records these
199 unique IDs and final states, checked at 15:00 UTC. These counts
include controls and restarts. The separate Linux build checks are
listed below.

| Study | Finished | Failed | Finding |
| --- | ---: | ---: | --- |
| [Halo sources and transfer](../benchmarks/cosmology/formation-history/host/README.md) | 43 | 4 | All six final clock histories finished. The original metal transport failure is reproducible. |
| [Stellar budgets](../benchmarks/cosmology/source-restart/budgets/README.md) | 15 | 0 | All 8,192 births and the full 16³ checkpoint matched across a two-to-three-rank restart. |
| [Adaptive dark matter clocks](../benchmarks/cosmology/magnetic-expansion/growth/motion/volume/dark-steps/RESULTS.md) | 34 | 0 | All 484 checkpoint pairs matched. The cheaper clocks lost accuracy at equal finest width. |
| [Magnetic volume work](../benchmarks/cosmology/volume-expansion/magnetic/transport/RESULTS.md) | 57 | 0 | Four-step absolute energy residuals fell by factors of 305–1,226. |
| [Figure 15 trajectories](../benchmarks/m2/inclined-tube/recovery/pressure-interface/README.md) | 34 | 0 | The new interface rule held the printed axial ordering for 20 of 33 visible times. |
| [Perpendicular magnetic shock](../benchmarks/m2/planar-motion/perpendicular/PROTOCOL.md) | 11 | 0 | The moving branch passed the bounded refinement test. The fixed branch failed. |

## What the cosmology runs establish

Each run started from 64³ gas cells and 64³ dark particles in a
periodic 50 comoving Mpc/h box. The runs included a gas-funded black hole
seed and a stochastic model for stellar births. They used 8 or 16 MPI
ranks within a single shared-memory group. Gas transport and stellar
sources remain synchronized at the outer steps. The finer clocks
resolve short gravitational interactions.

| Measurement | Start at z = 4 | Start at z = 1 |
| --- | ---: | ---: |
| Simulated interval | 57.93 Myr | 16.239 Myr |
| Original dark members retained by the seed host | 202 / 203 | 1,244 / 1,265 |
| Stellar particles born per run | 1 | 0 |
| Wind launches and gas accreted | 0 | 0 |
| Dark position RMS difference, shared step | 3.234 pc/h | 1.445 pc/h |
| Dark position RMS difference, adaptive η = 0.001 | 0.869 pc/h | 0.208 pc/h |

Position differences use comoving distances to the tighter η = 0.00025
run at the same mass resolution. This checks sensitivity to the clock.
All three redshift-four runs created a 10⁹ M☉/h particle after 35.78 Myr.
The adaptive run's mean expected and sampled rates were 5.292 × 10⁻⁵ and
6.348 × 10⁻⁵ M☉ yr⁻¹ per comoving Mpc³. A single stochastic event cannot
measure cosmic star formation or its convergence.

![Expected stellar formation rate and cumulative expected and sampled mass.](../benchmarks/cosmology/formation-history/host/history.png)

Two failures led to different corrections.

* At redshift four, three histories and a diagnostic repeat stopped at
  the seventh step. The diagnostic found a negative transported metal
  fraction in cell 23983. A [conservative face retry](../benchmarks/cosmology/formation-history/host/dense/RETRY.md)
  preserved the first six steps and completed all 15. The maximum
  relative baryon error was 5.31 × 10⁻¹⁴.
* At redshift one the first restart changed two cumulative energy sums
  despite identical gas and dark records. The [exact global sums](../benchmarks/cosmology/formation-history/host/sums/README.md)
  removed the dependence on MPI partitioning in the tested case.
  All six checks passed, including the final checkpoint and 20 files.

### Radiation and cooling

The two halo runs above used direct hydrogen and helium rates,
microwave exchange and zero external UV. The [current driver](galaxy/COSMIC_STARS.md#radiation-and-cooling-in-cosmological-runs)
also accepts an evolving UV background and tabulated thermal rates.

The [58 Myr comparison](../benchmarks/cosmology/ultraviolet/README.md)
at z = 4 found 7.813% more final gas thermal energy with synthetic UV.
Gross stellar formation varied more with the source timestep than with
the radiation field. The [fine primordial table](../benchmarks/cosmology/cooling-tables/coupled/README.md)
met the registered limits at both 32³ and 64³. Metals were passive
in these volumes. The private FG20 history has yet to run.

[Explore the paired curves](../benchmarks/cosmology/ultraviolet/evidence/radiation.html)
or [check the integrated build records](../benchmarks/cosmology/ultraviolet/REPLAY.md#workspace-preflight).

The [C3 milestone](https://github.com/arm2arm/openmhd-rs-/milestone/2)
now includes [UV reionization and heating](https://github.com/arm2arm/openmhd-rs-/issues/546)
and [tabulated cooling and heating](https://github.com/arm2arm/openmhd-rs-/issues/547).
It also needs a galaxy population test across resolutions and
multi-node performance measurements. The two halo runs omit the earlier
cooling history and magnetic evolution.

## Magnetic evolution and published comparisons

The expanding planar wave used 512 moving cells and 512 particles.
Adaptive short-range dark gravity saved 22.95–24.93% of scheduled
pair half kicks. All 42 endpoint errors grew at equal finest width
against the tighter short-force reference. The synchronized clock
remains the default.

On 27 irregular moving cells and 27 dark particles, accounting for
the change in gravitational potential over the actual volumes reduced
the expanding guide-field energy residual from +1.304 × 10⁻¹⁰ to
−1.092 × 10⁻¹³. All ten midpoint restarts matched. Nine cells still
lost specific entropy in that configuration. The new calculation took
about twice as long. It remains optional.

**Figure 15 remains unresolved.** In the coupled histories starting
at the seed, the two-sided pressure rule delayed the first reversal
of the published ordering from tick 8 to 52. Both printed ranges
were reached together in six fine-grid samples after the reversal
and in zero coarse-grid samples. At 1/16 of a crossing the measured
fine-minus-coarse axial ratio was −104.09 millionths. The published
value was +165.25 millionths. The local rule still has smaller mean
errors over both curves.

![Measured energy and axial-ratio histories against the printed ranges.](../benchmarks/m2/inclined-tube/recovery/pressure-interface/curves.png)

### Magnetic shock

**The moving mesh passed the registered perpendicular shock test.** The
magnetic field affected the pressure jump. Both branches used
N × 4 × 4 three-dimensional Voronoi cells, an initial transverse field
Bz = 0.8, γ = 5/3 and a common end time of 3/32 in code units. The
[registered comparison](../benchmarks/m2/planar-motion/perpendicular/PROTOCOL.md)
requires strictly decreasing volume-weighted relative L1 errors on
both refinements for each of the three primary quantities.

| Mesh and axial cells | Density | Gas pressure | Bz |
| --- | ---: | ---: | ---: |
| Fixed 16 | 4.745% | 12.807% | 5.786% |
| Fixed 32 | 1.381% | 2.746% | 0.652% |
| Fixed 64 | 1.966% | 3.262% | 2.226% |
| Moving 16 | 6.697% | 9.880% | 7.716% |
| Moving 32 | 3.191% | 3.197% | 3.383% |
| Moving 64 | 1.368% | 2.132% | 1.684% |

The fixed branch met the 5% finest-grid limit but all three errors
grew at the last refinement. On the moving branch the finest front
offsets were 0.262 cell widths and peak Bz was 1.53048 against an
exact 1.50027. The error in Bz/(0.8ρ) grew from 0.878% to 0.942%
on the last refinement. This remaining error matters for flux freezing.

Across both branches the maximum relative mass and energy drifts
were 8.33 × 10⁻¹⁵ and 2.21 × 10⁻¹⁴. The maximum normalized divergence
V^(1/3) |div B| / 0.8 was 3.46 × 10⁻¹⁴ for the linear least-squares
trace and arithmetic-face flux, and 5.11 × 10⁻¹⁴ for the limited flux.
The [full results](../benchmarks/m2/planar-motion/perpendicular/README.md)
apply to a planar jump in 3D cells. General oblique and cosmological
shocks still require their own comparisons.

![Measured fixed and moving profiles against the perpendicular shock reference.](../benchmarks/m2/planar-motion/perpendicular/perpendicular.png)

## Reproduction and limits

Each linked study retains its protocol, solver identity, commands
and measured outputs. The [roadmap](ROADMAP.md) records 134 decisions
out of 144. Ten items remain open, three in disc physics, three in
expanding gas and MHD, and four in galaxy formation. Closed items
include documented owner decisions with failed limits. No single
calculation yet combines validated moving 3D magnetic cosmology,
star formation and black hole feedback at scale.

Both [REANA build workflows](../tests/reference/reana_linux/20261230/README.md)
passed formatting and Clippy. The Linux workspace job compiled
115 test programs with `--no-run`. The MPI job built the release
cosmology executable and verified its dynamic libraries. Thirteen
individual tests of the packaging and download tools passed.
The full Rust test suite was not executed.
