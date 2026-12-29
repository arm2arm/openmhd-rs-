# Terminal settling and prescribed support

All four [controls](PROTOCOL.md) passed on REANA on 26 December 2026 UTC.
Each workflow used a single Rayon worker on one CPU with 2 GiB. The
[receipts](rows/provenance.json) give the release build and output hashes.
All jobs finished within the 15 minute allocation. The worker script did
not impose a separate timeout.

The supported column changed its height by at most 0.123% in half an
inverse orbital frequency. Without dust diffusion the same columns
contracted by 0.976% to 1.62%. The finer grid decreased the terminal
drift error and all four supported-profile errors. Gas support in this
comparison is an effective pressure with prescribed diffusivity and
low dust loading. The calculation does not measure turbulent transport
or the gravity of an evolving joint column.

## Measurements

The drift error is a mass-weighted RMS relative to the terminal drift.
Gas and dust profile errors are relative L1 errors. All heights are
ratios to the initial value for the same run.

| Vertical levels | Drift error | Height ratio | Terminal prediction |
| ---: | ---: | ---: | ---: |
| 24 | 0.0078784 | 0.9973587 | 0.9975031 |
| 48 | 0.0013369 | 0.9975462 | 0.9975031 |

| Drag | Levels | Gas error | Dust error | Height with D | Height without D |
| --- | ---: | ---: | ---: | ---: | ---: |
| Constant | 24 | 0.0014736 | 0.0023631 | 0.9995378 | 0.9897256 |
| Constant | 48 | 0.00041643 | 0.00082296 | 1.000144 | 0.990242 |
| Epstein | 24 | 0.0014736 | 0.0011003 | 1.001225 | 0.9846696 |
| Epstein | 48 | 0.0004168 | 0.00039219 | 1.000437 | 0.9838225 |

Peak density error for slope 0 was 0.
Peak density error for slope 0.1 was 2.2204e-16.
Peak fractional mass errors were 5.3291e-15 for gas and 5.3291e-15 for dust.

Reproduce the two tables and the verdict from this directory with
`python3 -B check.py rows`.
