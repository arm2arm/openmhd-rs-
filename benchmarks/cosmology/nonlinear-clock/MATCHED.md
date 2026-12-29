# Adaptive steps match GADGET-4 over the full 64³ history

**27 December 2026, for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).**
All six registered comparisons of the [five adaptive histories](ADAPTIVE.md)
pass, with the limits fixed before the runs. The finest history (`joint`)
agrees with GADGET-4 in 12 of 12 power bands and in both halo mass bins. The
[shared-step histories](HISTORY.md) passed 6 of 12 and failed both bins. That
result stands for shared steps.

| Comparison | Limit on power | Bands passed | Largest power difference | Haloes with 128–255 particles | 256–511 particles |
| --- | ---: | ---: | ---: | ---: | ---: |
| joint → GADGET-4 | 5% | 12/12 | 0.24% | 73 / 72 | 38 / 43 |
| coarse → fine (PM step ÷ 2) | 1% | 12/12 | 0.12% | 69 / 69 | 39 / 38 |
| local → joint (PM step ÷ 2) | 1% | 12/12 | 0.42% | 70 / 73 | 41 / 38 |
| coarse → local (η ÷ 4) | 1% | 12/12 | 0.33% | 69 / 70 | 39 / 41 |
| fine → joint (η ÷ 4) | 1% | 12/12 | 0.12% | 69 / 73 | 38 / 38 |
| mesh → joint (256³ → 512³) | 3% | 12/12 | 0.29% | 67 / 73 | 41 / 38 |

Bands cover three epochs, a = 0.354, 0.595 and 1. Halo counts are candidate /
reference at a = 1, and coherence is at least 0.9999 everywhere. The mesh
halo counts are a diagnostic.

**The time step caused the earlier gap.** The same initial particles, 512³
mesh and softening gave −14.2% power with shared steps of 0.005 in ln a.
Particles in dense regions need shorter steps than that.

## Independent check

A separate count of particles on a 256³ grid with an FFT, sharing no
estimator with the reader, gave at a = 1 for the four shells, relative to
GADGET-4:

| History | 2–4 | 4–8 | 8–12 | 12–16 |
| --- | ---: | ---: | ---: | ---: |
| adaptive `joint` | +0.06% | +0.17% | +0.20% | +0.11% |
| shared steps of 0.005 | −1.27% | −4.89% | −9.21% | −14.17% |

## What it does not show

- **Membership still differs.** Joint and GADGET-4 share 11.5 million
  same-group pairs, and 2.6 million more appear in each alone. No limit was
  registered for this.
- **Few haloes.** The two tested bins hold 72 and 43 reference haloes. The
  count limits are about 11 and 7.
- **One box, one softening.** This is one 100 Mpc/h realization with 64³
  particles. The full-history [softening runs](softening/histories/RESULTS.md)
  followed on 29 December and missed one halo count. The [opening angle](opening/trajectories/RESULTS.md) was
  tested over a short late window only.

The receipts and unchanged reader output are in
[full/](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/full/results.json).
See [how to repeat it](ADAPTIVE.md#full-history-reduction).
