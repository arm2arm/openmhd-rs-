# Candidate 1, local quadratic curl

Registered 1 January 2027 after [diagnostics](DIAGNOSTICS.md) at a8890a2e6
and before any candidate measurements. The original protocol stands.

## Diagnosis

Newton 8160 reproduced all 32³ endpoint bins of both programs and the
three frozen medians from the original archives. See [the trace](baseline.json).
At a = 1/64 the seed is exactly one and A is zero. The first lattice is
slightly displaced, so frozen.py already gives 0.980 in the populated
sub-mean bin. Use its result unchanged. At z = 20 that bin is 0.976
native, 0.961 AREPO and 0.944 frozen. At z = 5 the second bin has four
native cells, three frozen samples and no AREPO gas. At z = 4 these
counts are 45, 35 and eight. The first resolved factor above 1.25
occurs at z = 3 in that bin, with 223, 170 and 96 samples.

| z | Density | Native | Same A, local curl | AREPO | Frozen |
|---:|---|---:|---:|---:|---:|
| 3 | 0.1–0.32 | 0.619 | 0.547 | 0.499 | 0.458 |
| 0 | 0.032–0.1 | 0.492 | 0.288 | 0.252 | 0.228 |
| 0 | 0.1–0.32 | 0.671 | 0.563 | 0.420 | 0.407 |
| 0 | 0.32–1 | 1.075 | 1.132 | 0.848 | 0.871 |

The thinnest bin only reaches 20 in all samples at z = 0. Removing mass
weights gives 0.502 and 0.700 in the first two bins. The normalized
uniform component stays within 3.2e-15 of one. Cell output energy and
the sidecar energy differ by at most 1.1e-5 relative. Output omits
linear fallbacks, while the energy uses them. Even the diagnostic
refit recovers just 66% and 76% of the sinusoidal derivative in the
two bins at z = 0. Its local improvement at fixed A identifies attenuation
of the curl opposing the seed. It cannot isolate the residual transport
error from the refit's own error, gas dynamics or dark tracer effects.

## Intervention

Test a serial opt-in `--local-curl` on gas-magnetic. Retain the same
two rings within 4h and QR quadratic fit. Change its row multiplier
from (1 + r²/h²)^(-1/4) to (1 + r²/h²)^(-3), h = V^(1/3).
This reduces the leverage of distant samples on the derivative without
a discontinuous nearest-neighbour cutoff or a density switch.
The centre value, slope limiter, linear fallback, backtrace and its
Jacobian, the mean-field term, damping, force, heat, growth, seed and
units stay fixed. Use the same fit throughout transport and diagnostics.
Tag restart files separately. Keep the historical default unchanged.

## Decisions fixed before the run

1. Require the existing cosmic_magnetic release controls with their
   original limits under both fits. Include an affine compression/shear
   test of the mean increment through second order, a smooth periodic
   curl test, and a state-bound restart test. Stop for a failed control.
2. Run 32³ from the archived catalogue, GROUP 4, to a = 1. Require the
   original five single-grid checks at 32³. Require strictly smaller
   two-sided factors against **both** frozen and AREPO in each of the
   first two bins, and no new factor over 1.25 against frozen in the
   third. Require finite values and no loss of any originally eligible
   bin. Report all available 32³ comparisons, divergence, fallback count,
   peak and dense-bin changes. These have no 32³ protocol limit.
   Compare the evolved field with the fixed-A diagnostic to assess what
   changes during transport. Do not select or tune a fit on the fine box.
3. Only on a documented pass, run GROUP 2 with the same executable.
   Both use the shared clock, seed 1e-14 and original endpoint. Apply
   tables.py rules exactly to all six internal checks (including each
   sub-mean change |64/32 − 1|) and the original 13 AREPO comparisons.
   Match exact bin edges, require all eleven bins with at least 100
   cells on each side, volume mean and largest halo mass mean. Fail
   closed on incomplete output. Use the original printed histories
   for the account and historical nonmagnetic and AREPO rows. Keep
   every original failure. No acceptance or larger pair on any miss.
4. Newton pilot only. Initial estimate 2–5 min to build, 2–6 min for
   controls, 12–20 min at 32³ and 2–3.5 h at 64³ from start, Berlin
   time. Caps 12 min for a 16-core build, 15 min for 32-core controls,
   35 min for 32³ and 5 h for 64³ (48 cores each), 4 cores for up
   to 8 minutes per reduction. No automatic retries of evolutions.
   Use bounded short checks within this stage. No other simulations.
