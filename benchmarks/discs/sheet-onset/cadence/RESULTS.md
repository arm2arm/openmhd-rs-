# Finer pressure measurements resolve the four short-window discrepancies

**All 84 windows pass at both 32 and 64 intervals per unit.** The
[registered comparison](PROTOCOL.md) used the same twelve physical
histories through Ωt = 6. Every earlier sample and cell, attempted
step and stability limit matched. The four original failures at
16 intervals per unit recur on those same histories. They reflect
the time sampling of the pressure integral in this experiment.

| Measurement | Largest absolute pressure discrepancy | Largest absolute energy residual / cooling | Failed windows |
| --- | ---: | ---: | ---: |
| 16 intervals per unit | 0.00110824 | 0.072888 | 4 |
| 32 intervals per unit | 0.00027693 | 0.071863 | 0 |
| 64 intervals per unit | 0.00006833 | 0.071571 | 0 |
| Every accepted step | 3.23 × 10⁻⁸ or less | — | 0 pressure |

The pressure limit remains 0.001 and the energy limit remains 0.1.
At every accepted step the extra observation recovered pressure
directly from the lab-frame integrals. The energy comparison needs
the full stress record, which was taken at 64 intervals per unit.

## The four original failures

These are signed discrepancies in mean pressure divided by
(γ−1)β times the cooling rate, minus unity, for γ = 2 over [4,5].
Cooling was measured independently, using both source halves.

| Wave | Starting step | 16 | 32 | 64 | Every accepted step |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lead | 1/256 | +0.00110793 | +0.00027662 | +0.00006802 | −3.18e−8 |
| Lead | 1/512 | +0.00110824 | +0.00027693 | +0.00006833 | −2.22e−8 |
| Phase | 1/256 | +0.00110768 | +0.00027605 | +0.00006798 | −3.16e−8 |
| Phase | 1/512 | +0.00110799 | +0.00027635 | +0.00006829 | −2.22e−8 |

Across all windows the largest absolute pressure change between 32
and 64 was 0.00020860. From 64 to the accepted-step trapezoid it
was 0.00006835. Both are below 0.0005. The largest change in signed
energy residual divided by cooling was 0.003209 or less against 0.025.
The energy failures with the [earlier cell sensor](../dyadic/RESULTS.md)
remain separate.

## Source and archive checks

The twelve runs supplied 32,894 thermal observations including the
initial states and 4,620 full stress samples. The largest discrepancy
against pressure recovered from the conserved integrals was below
4.27 × 10⁻¹⁴. Reconstructing the two exponential cooling halves from
the accepted boundary pressures agreed with the measured cooling
increment within 2.72 × 10⁻¹⁷ on all 32,882 steps. No trajectory
accumulated a signed source error larger than 3.09 × 10⁻¹⁶ in magnitude.

The [29 REANA records](rows/provenance.json) include twelve exact
Rust tests, five Python controls and twelve trajectories. The release
binary was built at `736963445d`. The [reader](cadence.py) checks
the prior decision and all four failed windows before returning the
[new measurements](results.json). From this directory use
`python3 -B cadence.py rows | cmp - results.json`.

Late transport remains unmeasured by this experiment. Both starts
reach the same late step on the leading waves, so the two starts
cannot independently establish late time-step convergence.
