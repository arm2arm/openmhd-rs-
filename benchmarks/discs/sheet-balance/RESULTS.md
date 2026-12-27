# The first duration pair stopped at Ωt = 4 for γ = 2

**Stage 5 failed.** The γ = 2 run stopped after step 256 when the
energy residual in [3,4] reached **10.0937% of cooling**. The
[registered limit](PROTOCOL.md) is strictly below 10%. The γ = 5/3
run completed 320 steps to Ωt = 5. Both cases must pass for the next
pair to start. Neither 10 nor 20 was released. Saturation, fragmentation
and the magnetised comparison remain open.

The [REANA receipts](rows/provenance.json) record the same executable
from revision `402e7473` for both runs. The [γ = 2 log](rows/g2-5.txt)
ends at the rejected window with status 1. Its 65 samples and five
earlier windows pass their checks. In [2,3] the signed residual was
only 0.6134% of cooling. There are no endpoint cells for γ = 2.

## The failed interval

The following rates per unit area come from the 17 saved samples in
[3,4]. Storage is the sum of the four signed energy changes per unit
time. The residual is storage plus measured cooling minus shear power.

| Quantity | γ = 2 | γ = 5/3 |
| --- | ---: | ---: |
| Thermal energy rate | −0.03428304 | −0.05229657 |
| Peculiar kinetic energy rate | +0.00742008 | +0.00997840 |
| Magnetic energy rate | 0 | 0 |
| Potential energy rate | +0.02099748 | +0.01878178 |
| Total storage rate | −0.00586548 | −0.02353639 |
| Cooling C | 0.02271786 | 0.03929169 |
| Shear power S T̄ | 0.01455931 | 0.01425158 |
| Residual | +0.00229307 | +0.00150372 |
| Residual / C | +10.0937% | +3.8271% |

For γ = 2 the positive residual exceeds 0.1 C by 2.12857 × 10⁻⁵.
Potential energy became less negative and contributed the largest
positive change. Kinetic energy also rose while thermal energy fell.
The data do **not** isolate an error in any single component. The
cooling law differs from C by only −7.90 × 10⁻⁶ in relative terms.
The change in the [gravity work balance](../../../crates/mhd-vector-pot/src/shearing.rs)
per area and time was +8.16 × 10⁻⁸, and the maximum integrated budget
error per area in this interval was 1.78 × 10⁻¹⁵. Neither accounts for
the observed excess.

Two post-hoc checks use only the saved rows. The middle half of the
interval [3.25,3.75] contributes 67.0% of the integrated residual.
Recomputing shear work with every other sample gives 10.2159% for
residual/C. Composite Simpson quadrature on all 17 samples gives
10.0530%. Both keep the same cooling and endpoint storage. These
sensitivity checks leave the original trapezoidal verdict unchanged.
They cannot recover the work between samples. A separate investigation
could record the actual face flux of azimuthal momentum in the local
shearing frame and the gravity shear power at each Runge–Kutta stage,
then compare their weighted integrals with the sampled stresses.

## Completed γ = 5/3 transient

All 81 samples and nine windows in the [complete log](rows/g53-5.txt)
pass. Reconstructing the endpoint from all 1024 cells, including the
direct Fourier sum, gives a maximum absolute difference of
5.56 × 10⁻¹⁷ or less across the checked observables. Both cases agree
with their respective [earlier pilots](../sheet-stress/RESULTS.md)
through Ωt = 2 within the registered 10⁻¹¹ absolute limit.

| Window | Mean Q | Weighted α | Storage / C | Residual / C |
| --- | ---: | ---: | ---: | ---: |
| 0–2.5 | 1.54465 | 0.002924 | −85.35% | +0.033% |
| 2.5–5 | 1.46195 | 0.005344 | −71.09% | +2.194% |
| 0–5 | 1.50330 | 0.004079 | −78.54% | +1.064% |

Between the two halves, pressure fell by 9.08% and Q by 5.50% of their
full means. The change in weighted α was +12.10% of α_eq = 0.02.
Stored energy still supplied most of the cooling over the full
quarter cooling time.

## Reproduce the analysis

Run `python3 -B failure.py` in this directory. The [post-hoc reader](failure.py)
checks the receipts, archived controls and both histories. It requires
the [original reader](check.py) to reject the failed window and then
recomputes every field of that window independently. The JSON includes
the complete γ = 5/3 reduction, the γ = 2 prefix, component rates and
quadrature comparisons. Successful replay confirms the recorded stop.
It provides no release arguments and leaves the original gate unchanged.
