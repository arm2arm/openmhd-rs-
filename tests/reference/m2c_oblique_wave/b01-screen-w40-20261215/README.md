# Screened induction on the six deforming W40 waves

15 December 2026 UTC · [Registered equations](../../../../benchmarks/m2/alfven/cleaning/SCREEN.md) · [Results and identities](verification.json)

**All 3,080 stages passed.** Independent reconstruction from the
periodic Voronoi polygons and 512 cell states gave these maxima.

| Check | Observed upper bound | Independent limit |
| --- | ---: | ---: |
| Absolute field component | 2.221e−16 | 2e−12 |
| Absolute magnetic defect component | 5.552e−16 | 2e−12 |
| Relative normal equation residual | 8.597e−12 | 2e−11 |

The solver retained its 1e−11 tolerance. The smallest right-hand
side norm was 1.3828e−12, above the 1e−30 zero threshold. Dropping
the diagonal screen, interchanging the full and half time increments,
and omitting the geometric term each exceeded the independent limit
on all 3,080 stages. The experiment covers the 1,540 intervals in
39 T/128 through 40 T/128 with T = 1/√14, code units, γ = 5/3,
unit permeability and binary64 arithmetic in a periodic unit cube.

| Wave | Boost index | Stages | Relative residual, rounded up | Recorder | Audit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 0 | 514 | 8.596e−12 | 3283 | 3297 |
| Standing | 1 | 512 | 8.597e−12 | 3279 | 3293 |
| Standing | 2 | 514 | 8.594e−12 | 3281 | 3295 |
| Travelling | 0 | 514 | 7.429e−12 | 3284 | 3298 |
| Travelling | 1 | 512 | 7.429e−12 | 3280 | 3294 |
| Travelling | 2 | 514 | 7.429e−12 | 3282 | 3296 |

Boosts are (0, 0, 0), (2, −1, 0.5) and (10, 7, −3). The recorder
reproduced the earlier [advective trajectories](../b01-advective-w40-20261215/README.md)
after the registered identity comparison and preserved the original
predictor and gauge bytes directly. The independent Python reader
integrated centered second moments by edge-midpoint quadrature,
reconstructed quadratic face traces by SVD, and assembled both signs
of every shared face into the curl. A dense skew-block solve on
nonuniform volumes tested the transpose and diagonal separately.

Separate readers checked the supplied [physical](../b01-flux-w40-20261215/README.md)
and [geometric](../b01-moving-w40-20261215/README.md) rates. The
full-period and coupled-convergence requirements remain open. No
archived checkpoint was overwritten.

## Reproduction

Run these commands from the repository root with Python 3.10+ and its
standard library to recheck the published records.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_screen_archive.py" -v
python3 -B "$d/screen_archive.py"
```

With NumPy, run `python3 -B "$d/test_screen.py" -v` for the six matrix,
moment, input and corruption controls. The per-cell check used the
[recorder procedure](../../../../benchmarks/m2/alfven/cleaning/SCREEN.md#recording-the-two-stages)
and `read_screen.py` at revision `d4c78d2c01cf392d4b265d261bdbe627b531c117`.
The full input verifier requires the registered binary and job receipts.
Raw streams remain on the cluster. Jobs 3285–3291 tested controls
and first pairs. Jobs 3299 and 3300 checked the archive and repeated
its reduction.

REANA verified formatting, Clippy, 954 workspace tests with zero
failures, and both release recorder controls at the recorded Rust
revision. The ten M01 release-only cases were skipped in that
workspace run. [Separate M01 results](../../../../benchmarks/m2/motion/README.md)
apply to the earlier source identified there.
