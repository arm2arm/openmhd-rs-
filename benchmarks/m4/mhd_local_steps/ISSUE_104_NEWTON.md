# Issue #104 original-endpoint clock refinement on Newton

All eight wave families passed the separately registered clock and
physical checks at `t = 1/8`. All 32 jobs followed their exact prescribed
clock with zero retries. Each local run held the same half-box partition.
The magnetic discrepancy fell 16.13× to 16.36× over the two halvings.
The original frozen cap-ladder result remains 3/8.
[Registration](ISSUE_104_NEWTON_FREEZE.md) · [Original diagnosis](ISSUE_104.md)

## Newton pilot and extension

The travelling-8-rigid pilot passed every requirement before the extension
was submitted. Its magnetic discrepancy fell by 4.02× and 4.06× across
the two halvings.

<!-- replay: python3 tables.py newton-pilot -->

| Pilot job | Configuration | Accepted intervals | Accepted events | Retries | Normalized B L1 |
|---|---|---:|---:|---:|---:|
| 1614 | Local H | 256 | 1,024 | 0 | 7.4512e-7 |
| 1615 | Local H/2 | 512 | 2,048 | 0 | 1.8517e-7 |
| 1616 | Local H/4 | 1,024 | 4,096 | 0 | 4.5614e-8 |
| 1617 | Heun H/32 | 8,192 | 8,192 | 0 | reference |

<!-- replay: python3 tables.py newton -->

| Family | Jobs H / H/2 / H/4 / Heun | B at H | B at H/2 | B at H/4 | H / (H/4) error | Verdict |
|---|---|---:|---:|---:|---:|---|
| standing-8-fixed | 1618 / 1619 / 1620 / 1621 | 1.5482e-7 | 3.8522e-8 | 9.5383e-9 | 16.231 | pass |
| standing-8-rigid | 1622 / 1623 / 1624 / 1625 | 1.8028e-7 | 4.4670e-8 | 1.1113e-8 | 16.222 | pass |
| standing-16-fixed | 1626 / 1627 / 1628 / 1629 | 1.6047e-7 | 3.9925e-8 | 9.8123e-9 | 16.354 | pass |
| standing-16-rigid | 1630 / 1631 / 1632 / 1633 | 5.7730e-7 | 1.4376e-7 | 3.5798e-8 | 16.127 | pass |
| travelling-8-fixed | 1634 / 1635 / 1636 / 1637 | 3.5295e-7 | 8.7717e-8 | 2.1576e-8 | 16.359 | pass |
| travelling-8-rigid | 1614 / 1615 / 1616 / 1617 | 7.4512e-7 | 1.8517e-7 | 4.5614e-8 | 16.335 | pass |
| travelling-16-fixed | 1638 / 1639 / 1640 / 1641 | 2.9669e-6 | 7.3840e-7 | 1.8153e-7 | 16.343 | pass |
| travelling-16-rigid | 1642 / 1643 / 1644 / 1645 | 7.1567e-6 | 1.7807e-6 | 4.3779e-7 | 16.347 | pass |

Every level passed the unchanged `0.005` field limit. The largest
normalized field discrepancy was `1.772e-5` in velocity. Minimum stage
density was `0.983744` and minimum stage pressure was `0.0891466`.
The maximum normalized gas budget residual was `1.017e-13` against
`1e-10`. The largest projection residual was `1.003e-14`, and the
largest dimensionless limited-face divergence RMS was `0.005562`
against `0.1`. Every endpoint reconstructed unit total volume. All
local variants recorded inter-bin face posts, with totals from 65,536
to 1,048,576.

## Provenance and reproduction

Build job 1613 compiled the release example with Rust 1.85.1 and locked
dependencies from diagnostic source
`e233971d215aa1c574a6bcee31d8cbbb6091c3b7`, whose parent is
`9770fd0026f13a4cb0cd923393d84e96bdf275f3`. The Newton binary SHA-256
is `abfe0b7809926519ef857455bc5b778c9916b8f0e2ee43b9543416a755421ce3`.
The verified REANA executable requires glibc 2.35 and Newton provides
2.34. The original driver, accepted-state CFL enforcement and all
production solver sources remain unchanged by the study.

All cases ran as `arm2arm` with four cores and one Rayon worker per core
on shared allocations on `nnew001`. The scientific jobs ran from
17:39:05 through 17:54:11 UTC. The [build wrapper](issue_104/newton_build.sbatch)
and [case wrapper](issue_104/newton_wave.sbatch) record the exact invocation.
Retain the build receipt and `cases/<family>/<variant>/` layout when
downloading native receipts and traces. The reviewer verifies the output
digests and accepted clocks before applying the registered comparisons.

```sh
python3 -B benchmarks/m4/mhd_local_steps/issue_104/review_newton.py \
  DOWNLOADED_ARCHIVE issue-104-newton.json
```

[Complete job receipts, observed clocks and field comparisons](evidence/issue-104-newton.json)
