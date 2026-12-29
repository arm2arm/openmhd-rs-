# The leading waves reach the fixed-step limit before Ωt = 6

**Both radial controls reached six. All four leading-wave runs
stopped at the solver's face CFL check.** All nine preflight tests
passed. The two radial cases passed all 14 registered windows between
them. The four incomplete histories passed each of their four
completed unit windows. The [release rule](PROTOCOL.md) stopped the
study here. No clock was adjusted and no 12- or 18-unit run was made.

| γ | Added waves | Rejected step | Last accepted time | Last full sample | Minimum density there |
| --- | --- | ---: | ---: | ---: | ---: |
| 2 | lead | 1083 | 4.2265625 | 4.1875 | 0.4134 |
| 2 | phase | 1082 | 4.22265625 | 4.1875 | 0.4115 |
| 5/3 | lead | 1158 | 4.51953125 | 4.5 | 0.3421 |
| 5/3 | phase | 1159 | 4.5234375 | 4.5 | 0.3413 |

Each time is in Ω⁻¹. Last accepted time follows from the reported
first rejected step and the fixed increment 1/256. The recorded
primitives are earlier samples. The log does not identify which cell
or term limited the next step. The peak pressure ratio crossed 1.25
by Ωt = 1.0625 in all four cases, and the density ratio crossed that
mark at 1.5. Neither radial control crossed it.

## The last common full window

In [3,4], the azimuthal share of the integrated density variance was
99.19% for the two γ = 2 cases and 98.98% at 5/3. Reynolds transport
was positive. **Gravitational stress was negative** in this interval.
The large density fluctuations do not establish outward gravitational
transport.

| γ | Waves | Reynolds | Gravity | Viscous | S(R + Gxy)/C | Storage/C | Residual/C |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | axis | −0.000001 | 0 | 0.001500 | −0.00014 | −0.7721 | −0.0000001 |
| 2 | lead | 0.007273 | −0.004208 | 0.001533 | 0.43795 | −0.3535 | −0.01059 |
| 2 | phase | 0.007273 | −0.004208 | 0.001533 | 0.43795 | −0.3535 | −0.01059 |
| 5/3 | axis | ≈0 | 0 | 0.001500 | −0.000003 | −0.8718 | +0.0000001 |
| 5/3 | lead | 0.006463 | −0.002260 | 0.001537 | 0.35568 | −0.5194 | −0.00517 |
| 5/3 | phase | 0.006463 | −0.002259 | 0.001537 | 0.35569 | −0.5194 | −0.00517 |

Stresses are area and time means in surface pressure units. Negative
storage indicates depletion. Both preregistered transport windows
remain unobserved, and the transport verdict is null. There is no
measurement of sustained turbulence or saturation here.

The [subsequent stage trace](limits/RESULTS.md) matched every common
physical sample and stopped at each original rejection. In all four
cases the first evaluation fitted the combined budget and the second
one exceeded it. Conduction consumed the largest share.

The [separate comparison with step halving](dyadic/RESULTS.md)
reached six at both starting steps. Sixteen short windows then
failed the energy check. All four [time quadratures](dyadic/SAMPLING.md)
retain the discrepancy. The original fixed-step results above stand.

## Replay

The [receipts](rows/provenance.json) preserve all 15 REANA workflows
and the exact solver at `24fceeb4aa`. The two complete captures contain
all 16,384 final lab-frame integrals and a verified checkpoint digest.
The other four have a nonzero process status and the original error
line after their last sample. The initial analytic reconstruction
checks means and stresses. Those quantities alone cannot distinguish
the two phases. The Rust control additionally checks the phase at a
specific point.

Run `python3 -B failure.py | cmp - through-6.json` in this directory.
The [failure replay](failure.py) verifies the four exact stop messages,
physical records, completed intervals and both full controls. A
successful replay reproduces the [failed numerical verdict](through-6.json).
The ordinary complete-history reader continues to reject short files.
