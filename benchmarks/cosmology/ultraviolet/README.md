# How much does uniform UV change the expanding gas?

**The observed drift with timestep is larger than the difference
between UV on and off.** The 64³ experiment compares a public
synthetic history with zero external UV. It starts at z = 4 from
the same [source-free gas and dark matter](../formation-history/host/dense/PROTOCOL.md)
and ends at a = 0.205, after 57.9304 Myr. This is a short test of
the source coupling in [#546](https://github.com/arm2arm/openmhd-rs-/issues/546).
It does not measure cosmic reionization.

[Interactive comparison](evidence/radiation.html) · [Registered limits](PROTOCOL.md) · [Time series](evidence/evolution.csv) ·
[Summary](evidence/summary.json) · [Input and workflow records](evidence/cases.json) ·
[Temperature diagnostics](evidence/measurements.json) · [Matched clocks at 32³ and 64³](paired/README.md) · [Replay](REPLAY.md)

The [matched follow-up](paired/README.md) holds all accepted source
times fixed within each pair. With three seeds at 64³, synthetic UV
raised final thermal energy by 7.86% on the 27-step clock and 7.94%
on the 54-step clock. The corresponding change in gross formation
was under 0.5%. The birth count still depends on clock and seed.

## Volume results

Each simulation used 262,144 moving gas cells, 262,144 dark matter
particles and eight MPI ranks. All shared the same K08 seed, wind
prescription, particle block clock and stellar random seed.

| Quantity | Zero UV | Synthetic, 0.05 dex | Synthetic, 0.001 dex |
| --- | ---: | ---: | ---: |
| Accepted source steps | 15 | 15 | 27 |
| Gas heat at a = 0.205, code units | 9,750,304 | 10,512,128 | 10,441,577 |
| Cumulative radiative loss, code units | 37,477,749 | 24,741,006 | 24,890,859 |
| Cumulative radiative gain, code units | 0 | 5,222,265 | 5,269,476 |
| Mass-weighted equivalent T, K | 68,329 | 71,103 | 70,626 |
| Cell median equivalent T, K | 7,318 | 4,987 | 4,998 |
| Gross stellar formation, 10⁹ M☉ | 1.366 | 1.359 | 1.492 |
| Mean gross SFR density, M☉ yr⁻¹ cMpc⁻³ | 5.880 × 10⁻⁵ | 5.847 × 10⁻⁵ | 6.424 × 10⁻⁵ |
| Gas share of initial baryons | 0.999999390 | 0.999999390 | 0.999998792 |
| Final cells above threshold | 14 | 14 | 14 |
| Actual star particles | 1 | 1 | 2 |
| Accretion after seeding, M☉ | 0 | 0 | 0 |

With the default UV cap, gas retained 7.813% more thermal energy
than the zero-UV control. The median fell while the mass-weighted
mean rose. The [common decoder](../cooling-tables/coupled/diagnose.py)
uses direct primordial ionization equilibrium at each total-cell
density and specific thermal energy. Its estimate for the two
cloud-bearing cells in each run is a whole-cell equivalent. Individual
phase temperatures require a separate calculation. Convert a checkpoint
heat value to physical energy by multiplying it by M V²/a². Cumulative radiative budgets use M V², where
M = 10¹⁰ M☉/h and V = 1 km/s. Signed CMB exchange is included once.

The model forms 0.553% less gross stellar mass with the default UV
history. A tighter rate cap shifts the same UV result by **+9.86%**
and changes the sampled star count. The cap limits the entire source
interval. Changing it also changes the dynamics and stochastic draw
opportunities. No ionization effect can be isolated from those changes
on the evidence of a single realization. A stronger control would replay
both histories on an identical sequence of accepted epochs and compare
several random seeds and gas resolutions.

The largest integrated baryon inventory error was 5.31 × 10⁻¹⁴.
The scaled thermal-source residual was at most 4.34 × 10⁻¹⁶ relative
to the sum of absolute step changes. It checks the source ledger alone.
Expansion, gravity and kinetic kicks are separate. A black hole was
seeded at a = 0.202 and did not accrete. The run did not exercise
active black-hole heating in a resolved halo.

## Restarts and controls

The six-step prefix at a = 0.202 resumed on **16 MPI ranks**.
The uninterrupted eight-rank and resumed runs agree byte for byte
in gas, dark matter and stellar rows and in `sources.tsv`. Whole
checkpoint digests differ because the writer count enters the
header and every page digest. The driver rejected different rank
arguments, a missing private input, a changed step policy and a
changed radiation receipt. The five individual Rust controls passed.

The older [zero-UV history](../formation-history/host/dense/evidence/results.json)
also ended in 15 steps with one birth and exactly the same reported
gross stellar mass. Its cumulative cooling differs by about 2 × 10⁻¹⁵
relative and the checkpoint hash differs. We have no bitwise replay
claim across those builds. The legacy direct zero-UV header is unchanged.

## Physical interpretation

The [independent thermal histories](reference/README.md) converge at
first order. At a fixed density, the synthetic gas can be cooler
while carrying more thermal energy per unit mass because it is much
more ionized. The fixed eligibility threshold misses its nominal
pressure target in **all nine** synthetic tests, by up to 8.31%.
These one-zone checks use the full supernova heat budget.
The [wind-enabled pressure check](onset/volume/README.md) measures a
14.69% excess over the ionized pressure target at a = 0.205 using
the box calibration. Changing the density threshold strongly affects
which measured cells can still form stars.
The [pressure matching study](onset/README.md) found a join at
10⁴ K in all 22 cases, but the thermal prescription missed full density
coverage at six illuminated epochs. Keep the same threshold for these
comparisons. Pressure continuity,
private FG20 validation, shielding, unresolved metal-line cooling and
spatially varying radiative transfer remain outside the result.

[![Temperature, hydrogen ionization and energy in the independent gas test](reference/history.png)](reference/README.md)
