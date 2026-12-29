# Face fluxes account for the late radial energy discrepancies

The four new histories reproduced all **22 failed windows** in the
[original comparison](../RESULTS.md#through-ωt--18). The same windows
failed with 16, 32 and 64 sampling intervals per unit. In every case
the residual was positive. The signed terms in the [registered
decomposition](PROTOCOL.md) reproduce the discrepancy within
5.96 × 10⁻¹⁵ in integrated energy per sheet area. The physical limit
remains 0.1 times cooling. **The radial controls still fail.**

## Which terms are largest?

Of the 72 individual unit windows, 16 failed. For γ = 2 these were
the last three units of each history. For γ = 5/3 they were the last
five. In 14 of the 16 failures the largest absolute term was the
difference between the high-order Riemann flux and the mean of the
two advective and pressure traces. The other two were the final
γ = 5/3 units, where the change from the high-order flux to the
applied blend was largest.

The four overlapping [12,18] segments and the two γ = 5/3 [0,18]
prefixes also failed. Including them gives 16 windows led by the
Riemann difference and six by blending. These counts describe the
same four trajectories. Changing from 32 to 64 sampling intervals
changed neither a decision nor the largest term in any of the 92
windows.

### Signed contributions during [17,18]

All entries are divided by cooling at 64 intervals per unit.
The first term compares advective traces with cell Reynolds power.
The sampling column sums the Reynolds, viscous and gravitational
quadrature differences. Pressure and the change in gravity balance
are each below 2.0 × 10⁻⁸ in absolute value in these four rows.

| γ | Initial cap | Advection | Riemann difference | Blend | Sampling | Residual |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 1/256 | +0.030095 | +0.207920 | +0.039469 | +0.000004 | +0.277488 |
| 2 | 1/512 | +0.030095 | +0.207920 | +0.039469 | +0.000004 | +0.277488 |
| 5/3 | 1/256 | −0.204961 | +1.265115 | +2.438024 | +0.000185 | +3.498363 |
| 5/3 | 1/512 | −0.205008 | +1.264973 | +2.437779 | +0.000185 | +3.497930 |

For γ = 5/3 the advective change offsets part of the two larger
positive contributions. Across all failed windows the absolute
sampling sum was below 0.0030 of cooling at 16 intervals, 0.00076
at 32 and 0.00019 at 64. Sampling includes the difference between
the cooled stage states and the saved endpoint values.

The terms describe integrated differences along the recorded
solutions. The Riemann difference alone cannot diagnose numerical
dissipation or inadequate resolution. The histories do not measure
how changing a flux would alter later states, and they provide no
evidence of saturated transport.

## Archive and verification

The [27 REANA records](rows/provenance.json) include 15 Rust
controls, eight reader controls and four histories using the Linux
build at `7105918e9f`. They cover 30,750 accepted steps and 92,250
accepted stages. Six rejected attempts were excluded from the
integrals. Each history has 18 unit records and three distinct
checkpoint digests. The attempts, physical samples and saved cells
match the original build after accounting for the executable and
checkpoint identifiers. The largest absolute stage identity error
was below 4.96 × 10⁻¹⁴. All integrated identities closed within
9.77 × 10⁻¹⁵ per area.

Run these commands in this directory.

    python3 -B stages.py rows
    python3 -B attribution.py results.json

The [first report](results.json) checks the trajectories and the
stage integrals against the original decisions. The [second](attribution.json)
reads the native work and checkpoint records again, uses the original
stress means to check the signed sums, and records cancellation and
the leading term by cadence. Successful replay requires the physical
failures to recur.
