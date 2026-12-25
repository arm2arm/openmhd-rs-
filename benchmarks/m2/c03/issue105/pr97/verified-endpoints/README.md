# Fixed 64³ C03 vortex control results

**Pressure weight one passed 13 of 13 frozen CT128 checks. Gas-only directional van Leer PLM passed 0 of 13.** Both runs reached exactly `t=1` after 6,144 capped steps and one shorter final step. The archived original fixed C03 endpoint retains all 13 misses. Both replacement jobs passed the applicable fixed-run positivity, conserved budgets, mean field, geometry, projection and limited-face divergence checks.

<!-- replay: python3 tables.py -->

| Slurm job | Variant | Accepted steps | Solver wall time | Minimum stage pressure | Maximum stage budget error | Terminal limited-face RMS divergence |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1662 | Pressure weight one | 6,145 | 4 h 23 min 39 s | 0.00032866 | 8.98e−14 | 0.02767 |
| 1663 | Gas-only van Leer | 6,145 | 4 h 33 min 4 s | 0.00571234 | 8.32e−14 | 0.01410 |

Limited-face RMS refers to the original dimensionless operator, `r div(B) / (|B| + 1e-12 B_scale)`. Its frozen limit is 0.1. The source is `dea3a7c4c3fc00e6823184422c6573a63faa9703` with the separately pinned diagnostic, selector and PR #97 patches, built with Rust 1.85.1. The executable SHA-256 is `5817eb6302db4b600706e0ee3c1ca03ae480944e4f3088c962460963bdb5109b`. Both ran as `operator` on pilot with one 16-thread Rayon team and 20 GiB requested on separate nodes. The original jobs 1655 and 1656 were stopped only after parity and held replacements were confirmed. Their checksummed partial traces contain no `t=1` output. [Source, parity and switch receipt](../parity-receipt.json) · [Live stage identity through 204 and 191 steps](../live-prefix-receipt.json) · [Frozen fixture and limits](../../freeze.json)

## Each frozen accuracy check

The fields use absolute volume-weighted L1 on the common 16³ grid against the pinned Athena++ CT128 endpoint. The magnetic-vector norm is Euclidean within each cell. The spectrum compares the shell energies of the restricted fields. Every original limit is reproduced from the pinned CT64→CT128 increment plus the CT64 half-CFL increment.

| Frozen measurement | Limit | Original fixed | 1662 weight one | 1663 gas van Leer |
| --- | ---: | ---: | ---: | ---: |
| `dens` | 0.01225809943 | 0.01471819701 fail | 0.007966318097 pass | 0.01706529908 fail |
| `mom1` | 0.01496890666 | 0.01916838153 fail | 0.01085383489 pass | 0.02126323151 fail |
| `mom2` | 0.01690639448 | 0.01880483841 fail | 0.0104928145 pass | 0.02317315651 fail |
| `mom3` | 0.007675575903 | 0.009035919167 fail | 0.004305234373 pass | 0.01040289399 fail |
| `Etot` | 0.01804143199 | 0.02275850656 fail | 0.01282681382 pass | 0.02502493187 fail |
| `press` | 0.01443835744 | 0.01595406028 fail | 0.008795095952 pass | 0.01972630885 fail |
| `Bcc1` | 0.03228523196 | 0.04348055102 fail | 0.01936918372 pass | 0.05022906386 fail |
| `Bcc2` | 0.03224199433 | 0.03726232761 fail | 0.02132116331 pass | 0.04780179606 fail |
| `Bcc3` | 0.01350046201 | 0.01663179797 fail | 0.008628730989 pass | 0.01901154045 fail |
| `magnetic_energy` | 0.009661286281 | 0.01054794113 fail | 0.004861104349 pass | 0.01322506617 fail |
| `gas_energy` | 0.01995100153 | 0.02477825387 fail | 0.01297789203 pass | 0.0285278084 fail |
| `magnetic_vector` | 0.05387457531 | 0.06753475249 fail | 0.03445263349 pass | 0.08114531123 fail |
| `spectrum` | 0.003333951093 | 0.005063963523 fail | 0.001362821417 pass | 0.007266370855 fail |

## Stage measurements and interpretation

At the common starting state, pressure weight one kept all eight trace-jump RMS values bit-identical and changed 749,536 blended faces to HLLD. At step 6,144, it used HLLD on 783,716 faces, HLL fallback on 14 and upwind flux on 2,702. The original archived final-state replay had 783,508 blended faces, six HLL fallbacks and 2,918 upwind faces. In the weight-one control the magnetic-vector L1 error fell 49.0% and spectral L1 fell 73.1%. Magnetic-vector residual alignment with CT refinement weakened from cosine −0.722 to −0.451. The shell-2 deficit fell from −0.002115 to −0.000379. These results identify the pressure-dependent addition of HLL in the C03 Riemann path as a major contributor to the fixed-case discrepancy. The experiment retains signal-weighted face completion and the HLL admissibility fallback. It measures the effect of this Riemann change through the coupled gas and induction updates.

The gas-only PLM control changed the initial gas jumps and preserved all three magnetic jumps and the pressure-weight stencil. At step 6,144, it used the blend on 785,626 faces, HLL fallback on 50 and upwinding on 756. It increased all 13 errors relative to the original, including a 20.2% increase in magnetic-vector L1 and a 43.5% increase in spectral L1. Its magnetic-vector residual cosine against CT refinement was −0.865 and its shell-2 deficit grew to −0.003965. This directional gas substitution provides no evidence that the original compact gas traces alone caused the gap in the tested blend configuration.

At step 6,144 on the common clock, the corrector RMS difference between closed and finite-volume target B was `3.31e−5` for weight one and `2.12e−5` for gas PLM. The smaller target mismatch accompanied the larger CT128 error in these two trajectories. The held induction control was decided separately from these outcomes. On the exact archived final state, the baseline raw and screened B-rate RMS differences to the finite-volume target were 0.35864 and 0.13162. The alternate donor improved the screened difference by 0.0015%. Neither the donor nor stronger-correction trigger passed on the two archived states. The measurements qualify the specific fixed-mesh fixture and frozen clock used here.

## Evidence

- **1662:** [Raw and compressed file checksums](1662-outputs.sha256), [native trace digest](1662-native-trace.sha256), [checkpoint receipt](1662-evolution.stderr), [full review](1662-review.json), [stage ledger](1662-ledger.json), [runtime](1662-resources.json).
- **1663:** [Raw and compressed file checksums](1663-outputs.sha256), [native trace digest](1663-native-trace.sha256), [checkpoint receipt](1663-evolution.stderr), [full review](1663-review.json), [stage ledger](1663-ledger.json), [runtime](1663-resources.json).
- [Machine-readable verdicts](summary.json) · [Original and conditional-control replay](../../preflight.json)
