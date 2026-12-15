# W1 local damping control failed

15 December 2026 UTC. This is negative evidence. All six original
strict-chart streams were reproduced from the catalogue, starting
with zero scalar and zero auxiliary winding. Each case had 256
accepted intervals. All positions, windings, native observations
and sealed physical endpoints matched. The replay failed the
[registered local sensitivity check](../../../benchmarks/m2/alfven/cleaning/INITIAL.md)
in all six frames. No W2 observer continuation follows this result.

The periodic 8³ standing and travelling waves use binary64 code units,
γ = 5/3, ideal MHD and the unit cube. In each wave the translation
velocities are (0, 0, 0), (2, −1, 0.5) and (10, 7, −3). Both fits
checked 1,572,864 cell-stage values across 1,536 accepted intervals.

| Largest absolute deviation | SVD | Fixed-order projection |
| --- | ---: | ---: |
| Predictor | 4.267 × 10⁻²² | 6.122 × 10⁻²³ |
| Corrector | 4.094 × 10⁻²² | 4.219 × 10⁻²³ |
| Omit predictor divergence | 1.252 × 10⁻¹¹ | 1.252 × 10⁻¹¹ |
| Omit predictor damping | 1.871 × 10⁻¹⁴ | 1.871 × 10⁻¹⁴ |

Values are rounded upward. Correct updates must stay within 2 × 10⁻¹³.
Each omission must exceed this limit somewhere in each window.
The damping signal was too small for that test.

## Separate signed diagnostic

Sum both Heun half-step contributions by permanent cell ID and
compare with the net scalar change. The two fixed-order repeats
agreed on all six frames. Their largest full residual was below
5.752 × 10⁻²². Omitting predictor damping gave maxima from
2.188 × 10⁻¹² to 2.302 × 10⁻¹². The fixed-order integral detected
both omissions. This cannot change the local verdict.

Two attempts required each SVD rerun to reproduce the originally
stored per-interval residuals exactly. The first reproduced one
frame and the second reproduced five. The second explicitly reread
the zero initial snapshot. Small differences in the recorded SVD
residuals persist. The files retain both attempts and exclude unsigned
substitutes. Neither attempt qualified as a complete six-frame repeat.

## Evidence

Native jobs 3533–3538 used four CPUs and 16 GiB each. Independent
audits 3541–3546 used two CPUs and 8 GiB. Signed diagnostic jobs
3549–3554 and 3563–3568 used two CPUs and 8 GiB each. Archive
verification 3573 reread the local gates, anchor and all available
integral receipts. Original member-list SHA-256
`eb5871a911fb0f5361eb3334c787a576415c03a16c45ec1b41b7188ad441254c`.

From the repository root, run the following with Python 3.10+.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/initial_archive.py"
python3 -B "$d/test_initial.py" -v
```

The archive command succeeds when it reproduces the recorded
**failure**. [Per-frame results and hashes](verification.json) ·
[Separate attempt outcomes](attempts.json) ·
[First window after the chart change](../b01-early-w10-20261215/README.md).
