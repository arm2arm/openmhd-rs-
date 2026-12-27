# The dust flux reverses between Ωt = 0.1 and 0.2

**All six [registered cases](PROTOCOL.md) passed.** The reversal occurred
in every selected bin on both meshes, bracketing the predicted crossing
at Ωt ≈ 0.14946. The cadence does not locate it more precisely. The
positive case stayed positive. All 630 selected bin–time measurements
had a defined coefficient. The eight Rust and four Python controls
passed on REANA. Each run reached Ωt = 0.4 in 28 or 52 steps, with no
retries. See the [receipts](logs/provenance.json) and [full reduction](results.json).

The table gives the volume mean of within-bin Dz = −C/K over the 21
centres with |z| ≤ 1 on the 122-plane mesh, in units of (p₀/ρ₀)/Ω.

| Ωt | Reversal | Trace prediction | Positive | Trace prediction |
| ---: | ---: | ---: | ---: | ---: |
| 0.0 | −0.0045000000 | −0.0045000000 | +0.0045000000 | +0.0045000000 |
| 0.1 | −0.0008063381 | −0.0008065294 | +0.0052264241 | +0.0052263510 |
| 0.2 | +0.0004525251 | +0.0004523441 | +0.0044963552 | +0.0044963048 |
| 0.3 | +0.0007495239 | +0.0007493886 | +0.0034601619 | +0.0034601365 |
| 0.4 | +0.0007029030 | +0.0007028088 | +0.0025198881 | +0.0025198775 |

In the fine reversal run, C changed from +1.6126763×10⁻¹¹ at 0.1 to
−9.0505019×10⁻¹² at 0.2. The mean grain velocity remained downward.
Across all runs K stayed within 1.40×10⁻⁹ relative of +2×10⁻⁸.
Weighting by represented volume and trapezoidal time gives a negative
full-window mean Dz of −0.000375709403 for reversal and +0.004173221315
for positive at 122 planes. The separate −⟨C⟩/⟨K⟩ estimates differ from
these means by less than 4×10⁻¹³. A single time average hides the reversal.

| Case | Peak absolute Dz error, 61 → 122 | Post-initial RMS error, 61 → 122 |
| --- | ---: | ---: |
| Reversal | 6.509×10⁻⁷ → 1.953×10⁻⁷ | 5.532×10⁻⁷ → 1.554×10⁻⁷ |
| Positive | 4.552×10⁻⁷ → 9.049×10⁻⁸ | 3.522×10⁻⁷ → 4.881×10⁻⁸ |
| Null | 1.241×10⁻¹⁶ → 5.529×10⁻¹¹ | 1.107×10⁻¹⁷ → 3.298×10⁻¹¹ |

Both signed RMS errors decreased. The null met its absolute 10⁻⁷ limit
but grew on refinement. Each fine observer bin combines two planes.
In the [fine null capture](../../../RAW_OUTPUTS.md), within-plane |C| stayed
below 4.6×10⁻²⁴. With f the first plane's volume fraction, the between-plane
term f(1−f) Δρd Δw reached −1.1057934×10⁻¹⁸, accounting for the peak
apparent Dz. The maximum scaled discrepancy between reconstructed and
recorded bin moments was 2.40×10⁻¹⁴ or less. Volume and both masses
agreed with their initial targets to 1.45×10⁻¹⁵ fractional error.

This validates a signed covariance measurement under drag. The common
downward velocity was imposed. Gravity and prescribed diffusion were
off. Gravitational settling, turbulent diffusivity and the
[earlier box-size and energy failures](../../riols-comparison/README.md)
remain outside this result. Replay from this directory with
`python3 -B check_lanes.py logs | diff -u results.json -`.
