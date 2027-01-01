# Magnetic gas, stars and one black hole in an expanding MPI box

31 December 2026 UTC. This experiment asks two different questions.
Can the MPI source driver evolve all components together and change
rank count without changing the solution? How much does tabulating
primordial cooling change that solution for a weak magnetic seed?

The driver is `cosmic-box-mpi`, built from
`854d6ffe27fcbd0396327680b526f232f0494408`. All results below use the
same MPICH executable and one Rayon thread per rank. Independent cases,
including transfers and rejection tests, ran in separate REANA workflows.
The [method and file formats](../../../../docs/galaxy/COSMIC_MPI.md#magnetic-field-with-live-sources)
describe the carried field in `galaxy-sim`. The core `mhd-vector-pot`
wave and shock tests use a different numerical update.

## What advances together

The periodic, binary64 calculation has fixed gas count on a moving
Voronoi mesh, γ = 5/3 and a 50 comoving Mpc/h side with h = 0.678.
The field starts along +z. Its quoted strength is comoving a²B in h G.
The potential, magnetic forces and heat exchange evolve with the gas.
Short-range particle gravity can subcycle. Long-range gravity, gas,
magnetic evolution and source transfers synchronize at outer boundaries.
At fixed volume, stars and the sink take mass while the gas retains
its field and magnetic energy. This is an experimental choice about
unresolved flux transport. See the [predeclared checks](PROTOCOL.md).

The new `C3part04` checkpoint stores the field, its energy accounts,
the seed and the clock with the owner pages and stellar source state.
It can be read with a different MPI layout. Preserve the accompanying
histories and snapshots. Gas-only checkpoints still use their original
formats.

## Does changing ranks change the dense control?

**All 11 comparisons matched exactly.** The [19 small jobs](cases.json)
include 14 accepted evolutions and five intentional refusals. The
[comparison](comparison.json) checks physical rows in ID order,
source ledgers, births, winds, sink, clock decisions and sampled fields
as applicable. Timing is excluded. It covers one, two and uneven
three-rank layouts, same-rank restart, two-to-three restart, and
explicit zero field against the hydro driver. For a zero field the
normalized divergences are undefined. Changed seed, omitted field,
changed clock, a damaged field page and an altered magnetic sample
each stopped the restart without changing the accepted history.

The [dense setup](MPI.md) is deliberately artificial. It uses 16³ gas
cells and as many dark particles, zero UV, a 10⁻¹² h G seed and wind
loading 10⁸ to exercise feedback in just two intervals. It produced
8,192 stellar particles and 4,093 wind events. The black hole began
at 0.002 and accreted 1.15946 × 10⁻⁷ in mass units of 10¹⁰ M☉/h.
The second interval gave two half steps to eight dark particles and
six stars. The sink stayed on the outer step. Across the accepted
runs, the largest relative baryon and metal budget errors were
2.46 × 10⁻¹⁴ and 9.25 × 10⁻¹⁴ or smaller. This control demonstrates
active feedback under forced conditions. It cannot predict a physical
star formation or black hole growth rate.

## Matched redshift-four parents

The [32³](RADIATION.md) and [64³](RESOLUTION.md) experiments use
[non-radiative parents with common large-scale phases](../../cooling-tables/coupled/parents/PROVENANCE.md).
Each parent has one dark particle per gas cell. At a = 0.2 we added
a uniform 10⁻¹⁴ h G field. We compared zero UV, direct H/He rates with
public synthetic UV, and the same UV with the [fine H/He grid](../../cooling-tables/coupled/VOLUME.md).
The gas initially contained no metals. The runs transport newly
produced metals but evaluate primordial rates. All three include the
microwave background. The zero-UV control still radiates.

The runs span 57.93 Myr to a = 0.205. The 32³ runs use eight ranks and
the 64³ runs use eight or sixteen. Both use a gravity accuracy
parameter of 0.001 and a maximum block depth of eight. Seed sites are spatially close.
Membership of the same halo has not been established.

On the 32³ parent, the [eight-rank direct run](radiation.json)
and its eight-to-four continuation gave identical physical rows,
magnetic diagnostics and source table. The first job advanced four
intervals. The continuation advanced five more. See the [64³ rank
comparison protocol](RANKS.md), the [temperature calculation](temperature/PROTOCOL.md)
and the [separate time-limit regression](OUTPUT.md).

## Thermal response and stellar sampling

![Cell and mass temperatures plus the fraction of dark particles assigned shorter gravity intervals](evolution.svg)

The figure compares the same eight-rank layout at both resolutions.
Each column on the right spans one accepted gas interval. The heights
are the fractions of all dark particles assigned to the two faster bins.
A pair uses the faster partner's bin. The bins are uniform in ln(a).
The shorter interval ending at a = 0.202 is required for sink seeding.

| Gas cells | Cooling | Median T (K) | Mass mean T (K) | Gross SFR density (M☉ yr⁻¹ cMpc⁻³) | Expected locked mass (M☉) |
|---|---|---:|---:|---:|---:|
| 32³ | Zero UV | 1,098 | 25,193 | 0 | 0 |
| 32³ | Direct | 3,139 | 27,533 | 0 | 0 |
| 32³ | Fine grid | 3,144 | 27,534 | 0 | 0 |
| 64³ | Zero UV | 7,318 | 68,329 | 5.880 × 10⁻⁵ | 1.22946 × 10⁹ |
| 64³ | Direct | 4,987 | 71,103 | 5.847 × 10⁻⁵ | 1.22266 × 10⁹ |
| 64³ | Fine grid | 4,992 | 71,090 | 5.878 × 10⁻⁵ | 1.22918 × 10⁹ |

The [thermal records](temperature/cases.json) give gas temperatures
inferred independently with the direct primordial reader. The median
weights each cell equally. The mass mean gives more weight to more
massive cells. The medians respond in opposite directions on the
two meshes. **Total gas thermal energy increased with synthetic UV
on both**. The increase was 17.84% at 32³ and 7.81% at 64³. Cloud
material shares a total-cell equivalent temperature here. Two 64³
cells had cold clouds. The thermal records include separate statistics
for cells without clouds.

Relative to direct H/He at the same gas resolution, the fine grid
met the predeclared 5% bound in all four comparisons.

| Gas cells | Final heat | Cumulative cooling | Cumulative heating | Expected locked mass |
|---|---:|---:|---:|---:|
| 32³ | +0.00290% | +0.304% | +0.233% | Both zero |
| 64³ | −0.01749% | +0.358% | +0.283% | +0.534% |

The [mass balance](budget.json) separates continuous formation before
prompt returns, the expected mass left in stars and the mass actually
sampled. Each 64³ case drew a **single** 1.475 × 10⁹ M☉ particle in
step nine. The stellar mass fraction was 5.982 × 10⁻⁷ of the initial
baryons. The gas fraction was 0.999999390. No 32³ run formed stars,
and the gas fraction there was 0.999999988. The sink in every case
kept its initial 2.950 × 10⁷ M☉. There was no accretion.

The [yield audit](BUDGET.md) integrates the four rate channels over the
accepted intervals. In the 64³ direct case, 1.359 × 10⁹ M☉ formed
and 1.359 × 10⁸ M☉ promptly returned to the gas. Gas and stars held
24,248,972 and 204,234 M☉ of metals respectively. Gas metal masses
were 24,383,625 M☉ with zero UV and 24,379,400 M☉ on the fine grid.
The largest gas-plus-stellar discrepancy across all source records
was below 2 × 10⁻⁸ M☉, less than 8 × 10⁻¹⁶ of the final yield in
each case that produced metals.

Compared with the [nonmagnetic runs](../../cooling-tables/coupled/README.md)
at `9f183e1c2`, the four illuminated, eight-rank runs had the same
birth counts. Final gas heat changed by at most 5.53 × 10⁻⁸ in relative
terms. The largest mass-mean temperature change was under 0.00251 K.
The accepted epochs differed by up to 7.34 × 10⁻¹⁴ in a. The builds
differ, so this comparison cannot isolate a magnetic effect.

## Magnetic field and spatial resolution

Peak proper gas density in the direct UV runs rose from 6.65 × 10⁻²⁴
to 1.97 × 10⁻²² kg/m³. The fixed eligibility threshold is
1.0801 × 10⁻²² kg/m³. Zero cells exceeded it on the coarse mesh
and 14 did on the fine mesh. Crossing it is only one part of deciding
whether stars can form. The 10th, 50th and 90th percentiles of
density were (2.68, 4.93, 12.8) × 10⁻²⁶ kg/m³ at 32³ and
(2.25, 5.10, 22.7) × 10⁻²⁶ kg/m³ at 64³.

| Direct UV | Volume mean of the field magnitude (h G) | Peak (h G) | Fitted divergence | Face divergence |
|---|---:|---:|---:|---:|
| 32³ | 1.00050 × 10⁻¹⁴ | 1.12801 × 10⁻¹⁴ | 3.989 × 10⁻⁴ | 4.235 × 10⁻⁴ |
| 64³ | 1.00090 × 10⁻¹⁴ | 1.81286 × 10⁻¹⁴ | 6.482 × 10⁻⁴ | 6.825 × 10⁻⁴ |

The last two columns report Σ V V^(1/3) |D| / Σ V |B| at the
endpoint. D is the trace of the fitted magnetic gradient or the
oriented sum of face fluxes using the arithmetic mean of the two
cell fields divided by volume. Both errors rose with gas resolution.
The maximum magnetic-to-gas pressure ratio in either direct UV run
was below 1.09 × 10⁻⁹. This weak seed leaves strong-field stability
untested.

## Eight versus sixteen ranks

All three 64³ histories reached a = 0.205 in 15 intervals.
The [eight-rank](eight/resolution.json) and [sixteen-rank](resolution.json)
cases agreed exactly on the physical row digests, magnetic diagnostics,
source records, clock choices, thermal digests and budgets. Writer counts
enter the headers, so the complete checkpoint hashes differ. The
largest relative baryon error over the intervals was 4.53 × 10⁻¹⁴ or
less. The scaled thermal source residual across both resolutions stayed
below 5.33 × 10⁻¹⁶ of the summed absolute changes. This tests the source
account alone. Gravity, expansion and field work have separate accounts.

At most 658 of 32,768 and 7,227 of 262,144 dark particles used
shorter steps during a single interval in the direct runs. All
three 64³ treatments reached four subintervals. On step ten in the
64³ direct run the dark counts in bins 0, 1, 2 were 255,458,
6,295 and 391. Both the star and the black hole occupied bin 1.

The [clock and profile data](clocks.json) retain the separate
invocations. The two 16-rank UV jobs stopped after eight accepted
intervals. Both resumed from their original checkpoint and took
seven more. The direct driver reached its own time limit and wrote
its log. The grid launcher timed out after 3,000 s before flushing
the log. Its diagnostic run repeated only the eight missing intervals,
with a 1.5-hour time allowance, in a separate directory. It reproduced
the saved checkpoint and the birth, wind, sink and source tables
byte for byte. The original state supplied the continuation. Only
the clock and profile records for the lost segment come from this
replay.

| 64³ case | Ranks | Maximum owned / local gas / two-ring rows | Peak RSS (MB) | Time (s) | Communication (s) | Sent (GB) |
|---|---:|---:|---:|---:|---:|---:|
| Zero UV | 8 | 32,768 / 41,237 / 51,283 | 360 | 183.2 | 18.2 | 18.30 |
| Zero UV | 16 | 16,384 / 22,017 / 28,848 | 213 | 385.3 | 297.7 | 22.28 |
| Direct | 8 | 32,768 / 41,238 / 51,282 | 352 | 1,835.1 | 1,390.1 | 18.30 |
| Direct, first 8 | 16 | 16,384 / 22,003 / 28,827 | 209 | 2,995.9 | 2,783.6 | 12.33 |
| Direct, last 7 | 16 | 16,384 / 22,017 / 28,847 | 206 | 48.7 | 6.5 | 10.69 |
| Fine grid | 8 | 32,768 / 41,238 / 51,282 | 409 | 182.1 | 17.1 | 18.30 |
| Fine grid, first 8 replayed | 16 | 16,384 / 22,003 / 28,827 | 241 | 58.2 | 9.6 | 12.46 |
| Fine grid, last 7 | 16 | 16,384 / 22,017 / 28,847 | 242 | 47.3 | 7.4 | 10.69 |

Each time is a separate maximum across ranks for the inclusive
`all` phase. RSS is the largest process high-water mark including
setup. Sent bytes sum peer payloads over ranks. Reductions are
counted separately. Sizes use decimal units. The large variation
in communication time on shared workers precludes a speedup
estimate. No distributed cluster scaling follows from these jobs.

The [fixed threshold still misses pressure checks](../../ultraviolet/onset/README.md).
The synthetic background, primordial rates and omission of shielding
leave physical reionization and enriched cooling unvalidated. Gas
resolution changes the density distribution and stellar sampling
substantially. Neither the sparse births nor the weak field establish
physical convergence or close a cosmology milestone.

## Replay and provenance

The [build and test receipts](controls.json) include formatting, Clippy
with all targets and features, workspace test compilation, and 58
targeted tests. The main workspace compiled 124 test programs and the
MPI workspace compiled two. Only selected tests ran on the original
executable. The [full workspace runs](OUTPUT.md#workspace-tests-on-1-january-2027)
cover the subsequent output changes at `9182f95d8`.

The [reduction receipts](receipts.json) bind
the manifests, reports and archives. [Verification](verification.json)
also binds the clock data, raw progress records and replay scripts.
The [budget and figure receipt](budget-receipt.json) covers the
separate eight-rank analysis. The [clean replay](replay.json) records
the printed digests.

On REANA, stage this directory and the `cases.json` and
`measurements.json` files from both `../../cooling-tables/coupled/lower`
and `../../cooling-tables/coupled/higher`. Preserve the directory
structure. Use Python 3.10 or newer, one CPU and 2 GiB.

```sh
cd benchmarks/cosmology/formation-history/magnetic
python3 -B verify.py
python3 -B output.py
python3 -B clock_guard.py
python3 -B budget.py
python3 -B evolution.py
```

This replays all four reductions from the recorded measurements,
checks the two build records, the 58 test transcripts, the hashes
and the recorded clock schedules. The [clock controls](clock-controls.json)
also require rejection of seven altered histories. [Output tests](OUTPUT.md)
on the later build cover 34 targeted methods and the timed restart.
The archives contain reduced measurements and progress logs. Re-evolving the gas requires the
executable and original parents.

To recreate the [19 small jobs](staging.json), stage
`python3 -B benchmarks/cosmology/formation-history/magnetic/stage.py "$build" fresh`
from the repository root. Supply the original MPI build files as
described below. Run one job per directory. [run.py](run.py) enumerates
the expected rejections. For example, with three CPUs the dense run uses

```sh
export RAYON_NUM_THREADS=1
mpiexec -n 3 ./cosmic-box-mpi --mpi-profile-counted stars-zero-uv \
  --dense 16 0.010101 1 box 0.678 1e-12 17 \
  --wind-fraction 0.25 --wind-loading 1e8 \
  --k08-bh 0.0101 4095 245 --source-stops 0.0101,0.010101 \
  --particle-blocks 6e-14 8 --magnetic-seed 1e-12
```

For the larger cases the [staging tool](../../ultraviolet/stage.py)
expects `$build/mpi/build-input.json`, `$build/mpi/out/solver.gz`
and `$build/mpi/out/build.json`. Put the 32³ prefix's `result.json`
and `state.zip` under `$build/low-prefix/out` before staging the resume. The [32³ manifest](radiation-cases.json)
and 64³ manifests on [16 ranks](resolution-cases.json) and
[eight ranks](eight/resolution-cases.json) identify the exact jobs.
Use a fresh staging directory for the eight-rank comparison and
the same binary. Point `$build8/mpi` to `$build/mpi`.
Use separate workflows for each staged directory. Check all transfers
before evolution and wait for the prefix output before staging the
continuation. From the repository root the staging commands are

```sh
stage=benchmarks/cosmology/ultraviolet/stage.py
python3 -B "$stage" "$build" fieldcheck --parent "$parent32"
python3 -B "$stage" "$build" fieldbox --parent "$parent32"
python3 -B "$stage" "$build" fieldresume --parent "$parent32"
python3 -B "$stage" "$build" field64check --parent "$parent64"
python3 -B "$stage" "$build" field64box --parent "$parent64"
python3 -B "$stage" "$build8" field64check --parent "$parent64" --field64-ranks 8
python3 -B "$stage" "$build8" field64box --parent "$parent64" --field64-ranks 8
```

The [continuation driver](continue_box.py) checks the incomplete
workflow in a fresh directory. It supports the two recorded stop
conditions. The direct continuation used the original driver at
`5899a56f5`. The table case used the extended version at
`8dbb00fe5`. Both versions require the original executable, parent,
plan and complete checkpoint directory. Supply the original progress
digest or, only for a lost log, the original `box/sources.tsv` digest.
The [clock records](clocks.json) retain the interrupted workflow
names and exact checkpoint digests.

```sh
python3 -Bu continue_box.py "$script_sha" "$plan_sha" "$previous_directory" \
  "$previous_workflow" "$progress_or_sources_sha"
```
