# Issue 14 local MHD evidence

The latest solver, `08a8b196`, completed the 48-workflow short matrix. All endpoint absolute field comparisons pass. Five short-wave magnetic refinement checks fail and the frozen short gate remains open. The 64³ endpoint runs await short qualification and resource authorization.
[Frozen criteria](FREEZE.md) · [Per-case records](evidence/reana-short-08a8b196.json)

## Physical comparisons

The entries are volume-weighted normalized endpoint L1 discrepancies. The wave row gives the worst discrepancy across all 24 local-to-global comparisons.

<!-- replay: python3 tables.py fields -->

| Comparison | Density | Pressure | Velocity | Magnetic field | Limit for each |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oblique waves, all | 1.226e-05 | 9.919e-05 | 0.0001077 | 3.224e-05 | 0.005 |
| blast-16-fixed | 5.853e-06 | 0.0005102 | 5.713e-05 | 8.955e-06 | 0.02 |
| vortex-16-fixed | 1.151e-05 | 2.017e-05 | 1.683e-05 | 1.865e-05 | 0.02 |
| vortex-16-rigid-rest | 1.149e-05 | 2.022e-05 | 1.71e-05 | 2.087e-05 | 0.02 |
| vortex-32-fixed | 8.977e-07 | 1.711e-06 | 1.412e-06 | 1.447e-06 | 0.02 |
| vortex-32-rigid-rest | 1.016e-06 | 2.044e-06 | 1.712e-06 | 1.824e-06 | 0.02 |

Both 8³ single-bin vortex cases reproduced the global scientific snapshot, terminal entropy and accepted energy injection exactly. The largest normalized conservation residual was 2.328e-13. The largest local entropy residual after closure resynchronization was 3.949e-15. The gas and entropy limit was `1e-10`. The largest dimensionless endpoint limited-face divergence RMS was 0.01055 against the `0.1` limit.

The minimum short-stage density was 0.1707 and the minimum pressure was 0.08734. The short physical runs recorded zero accepted injection, so the raw and injection-corrected budgets agreed. The focused restart regression preserves a nonzero prior injection.

The fixed blast and the rigid-rest vortex both had nonzero deferred registers at event 2. Checkpoint bytes and the remaining native events matched an uninterrupted run after one-to-one and one-to-four Rayon-worker restarts. The release build and all six focused regressions passed on REANA. The pinned switch-off release matched main in 29 established controls and both dual-energy prefixes.
[REANA preflight](evidence/reana-build-08a8b196.json) · [Switch-off records](evidence/switch-off.json)

## Magnetic refinement

The frozen gate requires the quarter-ceiling magnetic discrepancy to be at most the initial one, or both to be at most `1e-7`. All eight ladders exercised mixed faces. The requested ceilings could leave the CFL constraints binding at multiple levels, so they did not prescribe actual factors of two in the accepted macro clock.

<!-- replay: python3 tables.py refinement -->

| Wave | Initial B error | Quarter B error | Initial median interval | Quarter median interval | Refinement |
| --- | ---: | ---: | ---: | ---: | --- |
| standing-16-fixed | 2.319e-06 | 1.585e-06 | 0.007812 | 0.003906 | pass |
| standing-16-rigid | 6.802e-07 | 3.489e-06 | 0.0009766 | 0.001386 | fail |
| standing-8-fixed | 3.952e-06 | 2.941e-06 | 0.00389 | 0.003906 | pass |
| standing-8-rigid | 2.351e-06 | 3.94e-06 | 0.002768 | 0.002371 | fail |
| travelling-16-fixed | 1.432e-05 | 2.924e-05 | 0.002824 | 0.002397 | fail |
| travelling-16-rigid | 1.786e-05 | 3.224e-05 | 0.0009766 | 0.001402 | fail |
| travelling-8-fixed | 1.981e-05 | 1.791e-05 | 0.005753 | 0.003906 | pass |
| travelling-8-rigid | 6.165e-06 | 1.452e-05 | 0.002798 | 0.002384 | fail |

## Mac wall time

Three repetitions per core count. The global control started with the same cap and CFL, and halved rejected global trials. The regular-blast local runs committed 2,104 mixed-face intervals. The timed fixed vortex used the single-bin Heun path after CFL retries.
[Raw per-run timings and face counts](evidence/mac-timings-08a8b196.json)

<!-- replay: python3 tables.py timings -->

| Case | Rayon workers | Local wall s | Global wall s | Wall speedup | Solver speedup |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16³ blast | 1 | 2.069 | 3.753 | 1.814× | 1.964× |
| 16³ blast | 4 | 0.8461 | 1.71 | 2.021× | 2.297× |
| 16³ blast | 8 | 0.6483 | 1.371 | 2.115× | 2.45× |
| 16³ blast | 16 | 0.706 | 1.532 | 2.17× | 2.487× |
| 32³ vortex | 1 | 28.46 | 37.26 | 1.309× | 1.342× |
| 32³ vortex | 4 | 11.96 | 19.52 | 1.632× | 1.718× |
| 32³ vortex | 8 | 8.09 | 15 | 1.855× | 2.004× |
| 32³ vortex | 16 | 7.768 | 15.13 | 1.947× | 2.126× |

Newton job 1609 measured 130.0 s through `t=0.006574` fixed and 126.7 s through `t=0.006288` rigid-rest, with 48 cores. Those prefixes were single-bin after CFL retries. A linear extrapolation gives 5.49 and 5.60 node-hours, respectively. Late-time CFL and occupancy can change that estimate. No endpoint job was submitted.
[Newton provenance and prefix budgets](evidence/newton-profile-08a8b196.json)

## Scope and history

The supported metric is fixed in the solver chart, including the C03 rigid-rest transform. Extending to deformation requires a shared swept-volume integral on each dyadic face interval whose signed sum reproduces the owner volume change. Predictor and accepted geometry stages would then need a local geometric conservation and curl check before enabling topology changes.

The first candidate exposed bin aliasing and two global CFL rejections. Its original results and the successful separate rigid-rest restart clock probe are retained. The revised sweep keeps the original acceptance matrix and thresholds.
[First short matrix](evidence/reana-short-9b0b901d.json) · [Rigid-rest probe](evidence/reana-rigid-restart-probe.json)
