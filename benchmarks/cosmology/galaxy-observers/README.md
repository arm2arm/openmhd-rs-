# Galaxy observers for an expanding periodic cube

**Follow-up, 30 December 2026 UTC.** The [native integration controls](native/README.md)
now preserve full histories and coeval carrier catalogues for the short
manufactured 4³ fixture. The archive-only results below are unchanged.
No qualifying DM halo or resolved galaxy is present in that fixture.

**Item 10 measurement preparation · 29–30 December 2026 UTC.**
The gas-mass replay reproduces all three archived endpoint drifts exactly.
The short K08 log supplies three aperture inventories, and the DM parent
catalogue supplies 294 halo masses. **No original archive here supplies both a
coeval halo and stellar catalogue, or a full archived source history.**
The cosmic star-formation-rate density and the stellar-to-halo mass
relation are therefore still unmeasured.

[Registration and amendment](PROTOCOL.md) · [Observer interface](INTERFACE.md)
· [Reproduction](REPLAY.md) · [Machine-readable measurements](report.json)
· [SHA-256 inventory](SHA256SUMS)

## Existing outputs

### Periodic nonradiative boxes

All 494 recorded history rows span three 50 comoving Mpc/h cubes, each
from a = 1/64 to a = 1. These runs omit stellar, wind and BH sources.
The only simulated baryon component is gas. Each final gas inventory is
1.671787523098 × 10¹⁵ solar masses/h at printed precision.

| Initial gas cells | Rows | Signed final fractional gas drift | Maximum absolute drift | Peak M200 (10¹⁴ Msun/h) | Gas strictly inside (10¹³ Msun/h) | Gas / M200 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32³ | 207 | 0 | 0 | 1.18643 | 1.74448 | 14.704% |
| 64³ | 202 | +1.79456e-12 | 1.79456e-12 | 1.36772 | 1.91407 | 13.995% |
| 128³ | 85 | −2.87117e-11 | 2.87117e-11 | 1.31801 | 1.93281 | 14.665% |

For the [archived gas-box check](../gas-box/README.md), absolute final
drift is |Mgas(final)/Mgas(initial) − 1| against 1e-10. The extrema
cover recorded outputs only. The peak values at a = 1 derive from
[the original spherical analysis](../gas-box/judge.py). It recentres on
the densest dark region, uses the last enclosed sample exceeding 200
times critical density and counts gas at strictly smaller radius.
Multiplying M200 by the recorded relative gas share and 0.0482/0.308
recovers that gas inventory. This uses the archived summaries, without
reconstructing particles or matching peaks across resolutions.

### Short source fixture

The [coupled REANA log](archive/oc3-kh4ca4d4-wind-and-active-hole-resume-wi-da0a.1.progress.txt)
is a manufactured 4³ dense box with h = 0.678. The stellar column
counts the BH host aperture of **245 physical kpc/h**. All masses in
this table use 10¹⁰ solar masses/h.

| a | Aperture stars | Hole | Last accreted | Hole increment minus last accreted |
| --- | ---: | ---: | ---: | ---: |
| 0.010100 | 7.018153554 | 0.002000000000 | 0 | No previous row |
| 0.010101 | 7.088183180 | 0.002000115946 | 1.159463030e-7 | −1.45121e-19 |
| 0.010102 | 7.158198911 | 0.002000231905 | 1.159587645e-7 | +6.84641e-20 |

The first sample contains the gas-funded seed. The two increments agree
with the printed last transfers to roundoff. No assumption of one step
per output interval is needed for this difference. The aperture masses,
hole masses, last accretion and heat (0, 52.1036701242, 52.1092700680
in box mass × (km/s)²) reproduce the [published benchmark table](../k08/README.md)
to its quoted precision. Aperture changes include changed membership.
They cannot recover births or the full stellar census.

The three driver stdout archives retain step counts 1 and 2 across
restart. The [stellar](../../../crates/galaxy-sim/tests/cosmic_stars.rs)
and [BH](../../../crates/galaxy-sim/tests/cosmic_holes.rs) tests delete
their temporary directories. The selected REANA workspaces contained no
native source, birth, wind, BH or endpoint particle tables. Gas, smooth
gross formation, actual retained stellar mass, wind debits, exported mass
and full baryon residual remain unknown for this fixture. All four stdout
hashes and solver receipts match [the K08 record](../k08/checks.json).
The [report](report.json) gives workflow IDs, exact values and hashes.

### Missing stellar catalogue control

The [C1 parent](../parent-halo/README.md) at a = 1 has 294 retained
DM FoF groups on the coarse clock and **zero measured stellar pairs**.
Target 39454 has DM FoF mass 1.12800473264 × 10¹⁴ solar masses/h
and comoving R90 of 1.01449926 Mpc/h. Its gas, stars and hole entries
remain null. Neither the 100 Mpc/h collisionless box nor any unrelated
aperture supplies those components.

## Observer controls

At 9f7051e18, REANA preflight `c1a30-obsbuild02-compile.1` and
[14/14 independent methods](controls/obstests02.json) passed with verified
input hashes, status and output hashes. Each requested one CPU and 1 GiB
and used one thread per library. Each reported nproc 1 and memory.max
1073741824 bytes. cpu.max reported `max 100000`, which does not establish
a hard CPU quota. These are standard-library Python controls only.

* The artificial h = 0.5, 64 comoving Mpc³ arithmetic control has one
  and three proper year intervals. A second resolution combines them
  into one and splits a particle. Both return the same time-averaged
  densities in Msun yr⁻¹ Mpc⁻³. Gross, returned, expected locked and
  drawn are respectively 1.5625e9, 3.125e8, 1.25e9 and 7.8125e8.
  The first interval has positive smooth formation and no draw.
* The synthetic inventory closes at 2e12 solar masses despite repeated
  kicks exceeding that mass. A deliberate removal gives a signed
  −1e10 solar mass residual. A wrapped star enters a halo, a field star
  remains outside, and two overlapping stars split 5 and 4 mass units
  between distinct hosts with the prescribed tie rule.
* The [first 12 methods](controls/decimal/obstests01.json) passed but
  their decimal ID assumption was wrong for native files. The corrected
  reader preserves the driver's 32-hex-digit EntityId. The repeat added
  full-header and identity tests. All tests are manufactured, including
  the full-header case. No native time series was available to validate
  an end-to-end stellar reduction.

## What remains

Preserve complete source histories, initial inventory, coeval live
carrier exports and matched DM group catalogues for future approved
runs. Compare common proper-time intervals, mass completeness and target
associations at multiple resolutions. A flux surface and histories of
crossings would be needed for actual mass escape. The measurements here
make no convergence or galaxy-formation claim. The [C1 failure](../nonlinear-clock/softening/histories/overlap/RESULTS.md)
stands. No C2 or C3 release, zoom, production run or roadmap closure.
