# Matched source times at 32³

**Synthetic UV raised final gas thermal energy by 18.01% with 27 steps and
18.10% with 54.** No run formed a stellar particle or ended with a cell
above the density threshold. The lower-resolution control tests the thermal response.
It gives no estimate of a fractional change in stellar formation.

[Protocol](PROTOCOL.md) · [Time series](evidence/lower/evolution.csv) ·
[Pairs](evidence/lower/pairs.csv) · [Summary](evidence/lower/summary.json) ·
[Cases](evidence/lower/cases.json) · [REANA reduction](evidence/lower/receipt.json)

## Same gravity clock and source boundaries

Each workflow advanced 32,768 gas cells and 32,768 dark particles in a
periodic 50 Mpc/h box from a = 0.2 to 0.205 (57.9304 Myr). Each used
eight ranks, seed 17, the direct primordial rates, a fixed formation
threshold and a black hole seeded at a = 0.202. The [parent record](../../cooling-tables/coupled/parents/PROVENANCE.md)
documents the missing original run number and the independent phase checks.
The accepted scale factors and elapsed seconds agreed exactly within each
pair. The 54-step schedule bisected all 27 intervals in scale factor.
Particle gravity still chose its own adaptive bins.

| Source steps | Heat without UV | Heat with synthetic UV | Heat change | Integrated cooling change |
| ---: | ---: | ---: | ---: | ---: |
| 27 | 3,427,159 | 4,044,560 | +18.015% | −68.789% |
| 54 | 3,421,773 | 4,041,075 | +18.099% | −68.899% |

Energy is in (10¹⁰ M☉/h)(km/s)², with h = 0.678. Relative changes use
the zero-UV measurement on the same schedule. Doubling the number of
intervals changed the final thermal energy by −0.157% without UV and
−0.0862% with UV. These are endpoint sensitivities over one refinement.

All four final gas fractions were 0.9999999880 of initial baryons.
The seed received 2.95 × 10⁷ M☉ and accreted no gas afterward. The gas
metal mass stayed zero. The relative baryon error stayed below
1.33 × 10⁻¹⁴, and the scaled source energy residual was at most
5.27 × 10⁻¹⁶. The results use a uniform synthetic history. The thermal
and density distributions of the earlier [table comparison](../../cooling-tables/coupled/README.md)
used different time sampling.

## Where the eight ranks spent their time

[Timing definition](TIMING.md) · [1,296 process reports](evidence/timing-32/timing.json) ·
[162 intervals](evidence/timing-32/intervals.csv) · [Input trace digests](evidence/timing-32/timing-input.json) ·
[REANA receipt](evidence/timing-32/receipt.json)

| Field | Steps | Mean seconds per interval | Peer time | Load checkpoint | Local source imbalance |
| --- | ---: | ---: | ---: | ---: | ---: |
| Zero UV | 27 | 1.75 | 8.44% | 37.95% | 1.08 |
| Synthetic UV | 27 | 2.08 | 9.00% | 31.89% | 1.16 |
| Zero UV | 54 | 24.48 | 82.59% | 35.42% | 2.04 |
| Synthetic UV | 54 | 1.87 | 7.19% | 35.65% | 1.13 |

The large spread in worker times prevents a speed comparison between
radiation models. Peer time includes waiting. All recorded MPI groups
used a single shared-memory domain and one compute thread per process.
Every interval restarted the solver. Reloading checkpoints consumed
32–38% of measured driver time, which motivates the
[continuous execution control](continuous/PROTOCOL.md).
