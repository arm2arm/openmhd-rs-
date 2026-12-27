# Self-gravitating gas and dust columns

Both static comparisons and both short holds passed the
[registered checks](PROTOCOL.md) on REANA. Each workflow used the
[same binary](rows/provenance.json), one thread and 4 GiB. One profile
tests equal gas and dust masses with strong drag. The other tests trace
dust with diffusion balancing its terminal drift. The force reference
includes the dust in both cases.

## Static solution

The pressure support error is a joint mass-weighted RMS in |z| ≤ 2.5.
The force and potential errors use the respective peak analytic values.
The profile errors compare the density inferred from the computed
potential with the supplied mass of each species. Each error fell on
doubling the number of vertical planes.

| Column | Planes | Force | Potential | Gas profile | Dust profile | Support RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mixture | 24 | 0.0042492 | 0.0016946 | 0.0023401 | 0.0023401 | 0.028927 |
| Mixture | 48 | 0.0010947 | 0.0004233 | 0.0006244 | 0.0006244 | 0.007338 |
| Trace | 24 | 0.0042492 | 0.0016946 | 0.0023353 | 0.0027224 | 0.028933 |
| Trace | 48 | 0.0010947 | 0.0004233 | 0.0006194 | 0.0007435 | 0.007344 |

## Moving cells through Ωt = 1/8

The following profile errors use the analytic densities at the final
centroids. Gas RMS is the mass-weighted vertical speed in the project
units. The drift error measures the relative velocity of the species
against τg within |z| ≤ 2. Each comparison kept both species' total
masses to better than 10⁻¹³ relative.

| Column | Planes | Gas profile | Dust profile | Gas RMS | Drift error | Gas RMS without gravity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mixture | 24 | 0.0024944 | 0.0007714 | 0.007332 | 0.036749 | 0.14282 |
| Mixture | 48 | 0.0004111 | 0.0002924 | 0.003520 | 0.009053 | 0.14277 |
| Trace | 24 | 0.0017074 | 0.0011723 | 0.006158 | 0.036789 | 0.14251 |
| Trace | 48 | 0.0002861 | 0.0003121 | 0.002630 | 0.006077 | 0.14267 |

At 48 planes both heights remained within 0.01% of their initial values
with gravity. Disabling gravity made both columns expand. The gas
height grew by about 0.99% and the mean of z times vertical gas velocity
became positive. The largest normalized internal force residual in
the holds was below 3.3 × 10⁻¹⁵.

These are two tide-free hydrostatic limits with finite stopping times.
Gas pressure supports the combined weight in the mixture. The trace
run uses prescribed diffusion. No result here determines a turbulent
dust scale height or long-time stability. The [Figure 4 normalization
question](../vertical-equilibrium/README.md) remains open.

Use `python3 -B check.py rows` in this directory to verify the digests
and reproduce both tables with the height and mass diagnostics.
