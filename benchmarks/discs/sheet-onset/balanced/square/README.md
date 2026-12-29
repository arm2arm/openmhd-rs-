# Full-width radial comparison

**All twelve runs through Ωt = 18, the end of this study, pass every registered check** ([result](#result-through-ωt--18)). The gas has collected into one
narrow ring. It is not turbulent, and stored energy still pays for the cooling. The ring is only 4 to 6 cells wide, so its shape has not converged.

On 27 December 2026 at 10:56 UTC REANA accepted the [first twelve
histories](launch-6.json) through Ωt = 6. The two gases, two starting
caps and three square grids run independently. The [protocol](PROTOCOL.md)
keeps the original 8 × 8 domain. A submission provides no measurement
of radial convergence. The [strip exclusion](../strip/RESULTS.md)
remains in force.

All [25 Rust controls](rust-controls/provenance.json) passed on the
locked Linux release, including a step and native restart at each
finer size for both gases. The [first Python group](first-controls/provenance.json)
had seven passes and one rejected synthetic receipt. All [eight
corrected checks](controls/provenance.json) passed with the same reader.
The 128² balanced histories and radial profiles reproduced all
three original releases with Python 3.9 and 3.12.

The [roadmap replay](../../../../roadmap-20261227/replay_recent.py)
binds the submitted commands and resource requests to those controls,
the release binary, the protocol and the original square records.
After a complete group is archived, run `python3 -B square.py rows --through 6`.
The [reader](square.py) verifies both hashes of each capture, every
trial and accepted step, each stored field, the integrated power
accounts and all sampling limits. At 128² and cap 1/512 every
physical byte must match the earlier balanced output. The
[cross-build correction](CHECKPOINTS.md) records the literal verdict
and checks executable-bound hashes separately. All [11 revised
reader controls](checkpoint-controls/provenance.json) passed before
the first completed group. Prefix checks within one build include
the exact checkpoint bytes.
Differences use finer minus coarser for scalar measurements and
absolute values in 64 equal profile bins. A numerical failure returns
1. Invalid evidence returns 2. Either holds the next group.

## Two histories submitted again

On 29 December 2026 ten of the twelve histories had finished with status 0. The two at 256² with
cap 1/512 never started. REANA still listed them as pending two days after submission. They were
submitted again at 10:51 UTC with the same program, command, container and resources
under [new names](resubmission-6.json). This was recorded while both
replacements were in their first minute, before any of their output was read and before the reader opened
any of the other ten. The original launch record stays unchanged. The reader will accept
these two replacement names and no others. All other checks and limits stay as registered.

## Result through Ωt = 6

Read on 29 December 2026 with `python3 -B square.py rows --through 6`. The [full record](through-6.json) has `passed: true` and no failed window at any
sampling rate. The two 128² runs with cap 1/512 repeat every physical record of the [earlier square](../RESULTS.md). Only
the hashes that depend on the executable differ.

| Gas | Grid | Peak column density | Width at half contrast | In cells | Stress over [5,6] |
| --- | ---: | ---: | ---: | ---: | ---: |
| γ = 2 | 128² | 1.030566 | 1.87790 | 30.0 | 0.0027902 |
| γ = 2 | 192² | 1.030745 | 1.87537 | 45.0 | 0.0027898 |
| γ = 2 | 256² | 1.030809 | 1.87515 | 60.0 | 0.0027896 |
| γ = 5/3 | 128² | 1.019910 | 1.90387 | 30.5 | 0.0028992 |
| γ = 5/3 | 192² | 1.020034 | 1.90232 | 45.7 | 0.0028990 |
| γ = 5/3 | 256² | 1.020079 | 1.90155 | 60.8 | 0.0028989 |

The table uses cap 1/1024. The stress is weighted by pressure, like the prediction for a steady disc.

- **Refinement.** The largest change of the binned density is 1.37 × 10⁻⁴ from 128² to 192² and 4.80 × 10⁻⁵ from 192² to 256² for γ = 2.
  The ratio of 2.86 is the one expected at second order. For γ = 5/3 the changes are 9.9 × 10⁻⁵ and 3.5 × 10⁻⁵.
- **Time step.** The runs with cap 1/1024 took 6,144 steps and those with 1/512 took 3,072. They never shared a step, and the binned density differs by at most 1.3 × 10⁻⁹.
- **Budgets.** The largest energy residual is 1.1 × 10⁻⁵ of cooling, against a limit of 0.1.
- **Not a steady state.** Over [5,6] stored energy supplied 75% of cooling for γ = 2 and 86% for γ = 5/3. The stress is 25% and 14% of the value that balances cooling.
- **Transverse modes** stay at rounding level, 4.1 × 10⁻¹³ or less, because the seed is axisymmetric.

## Result through Ωt = 12

Read on 29 December 2026 with `python3 -B square.py rows --through 12`. The [full record](through-12.json) has `passed: true` and no failed window at 16, 32
or 64 samples per unit. Each run repeats its first six units byte for byte. The two 128² runs with cap 1/512 also repeat the earlier square.

| Gas | Grid | Peak column density | Width at half contrast | In cells | Stress over [11,12] |
| --- | ---: | ---: | ---: | ---: | ---: |
| γ = 2 | 128² | 3.1735 | 0.4740 | 7.6 | −0.02972 |
| γ = 2 | 192² | 3.3163 | 0.4442 | 10.7 | −0.03013 |
| γ = 2 | 256² | 3.3717 | 0.4341 | 13.9 | −0.03027 |
| γ = 5/3 | 128² | 1.8985 | 0.7149 | 11.4 | −0.01151 |
| γ = 5/3 | 192² | 1.9326 | 0.6904 | 16.6 | −0.01179 |
| γ = 5/3 | 256² | 1.9452 | 0.6819 | 21.8 | −0.01189 |

The table uses cap 1/1024.

- **A contracting ring.** The peak rose from 1.03 to 3.4 for γ = 2 and from 1.02 to 1.9 for γ = 5/3. The
  pressure-weighted stress turned negative after Ωt = 9 for γ = 2 and after Ωt = 10 for γ = 5/3.
- **Far from a steady state.** Over [11,12] stored energy fell by 3.7 times the cooling for γ = 2 and by 1.6 times for γ = 5/3. A steady disc needs a
  positive stress of 0.0111 and 0.0200, so the saturated state cannot be compared yet.
- **Refinement matters now.** For γ = 2 the largest change of the binned density is 0.089 from 128² to 192² and 0.032 from 192² to 256². At Ωt = 6 it was below 1.4 × 10⁻⁴.
  The change falls with refinement, but the ring is only 14 cells wide at 256².
- **Time step.** The binned density differs by at most 1.32 × 10⁻⁷ between the two caps. One run, γ = 2 at 256² with cap 1/512, halved its step once near the end.
- **Budgets.** The largest energy residual is 0.8% of cooling (128², γ = 2), against a limit of 10%. At 256² it is 0.2%.
- **Transverse modes** grew from 4.1 × 10⁻¹³ to at most 1.9 × 10⁻¹¹. They start from rounding, because the seed is axisymmetric.

On 29 December at 16:01 UTC the [twelve runs through 18](launch-18.json) were submitted with the same program. The protocol stops there.

## Result through Ωt = 18

Read on 29 December 2026 with `python3 -B square.py rows --through 18`. The full record, `through-18.json` in the [archive of raw outputs](../../../../RAW_OUTPUTS.md), has `passed: true` and no failed window at 16, 32
or 64 samples per unit.

| Gas | Grid | Peak column density | Width at half contrast | In cells | Stress over [17,18] |
| --- | ---: | ---: | ---: | ---: | ---: |
| γ = 2 | 128² | 8.838 | 0.2437 | 3.9 | −0.0003 |
| γ = 2 | 192² | 9.835 | 0.1972 | 4.7 | 0.0002 |
| γ = 2 | 256² | 10.358 | 0.1817 | 5.8 | 0.0004 |
| γ = 5/3 | 128² | 12.127 | 0.2198 | 3.5 | −0.0109 |
| γ = 5/3 | 192² | 14.891 | 0.1563 | 3.8 | −0.0045 |
| γ = 5/3 | 256² | 16.305 | 0.1324 | 4.2 | −0.0041 |

The table uses cap 1/1024. The peak is the highest column density over its mean.

- **The ring went on contracting.** Between Ωt = 12 and 18 the peak rose from 3.4 to 10.4 for γ = 2 and from 1.9 to 16.3 for γ = 5/3.
- **Not converged.** From 192² to 256² the peak still rises by 5% and 10%. The largest change of the binned density is 0.039 and 0.184. From 128² to 192² it was 0.173 and
  0.452. The ring is too narrow for these grids.
- **No steady state.** Over [17,18] stored energy fell by 0.97 and 1.21 times the cooling. The stress is 0.0004 and −0.0041, where balance needs 0.0111 and 0.0200.
- **Time step.** The binned density differs by at most 6.7 × 10⁻⁷ between the two caps, although seven of the twelve runs halved their steps near the end.
- **Budgets.** The largest energy residual in any unit is 6.5% of cooling (128², γ = 5/3), against a limit of 10%. At 256² it is 1.9%.
- **Transverse modes** reached at most 1.5 × 10⁻⁶. They grow from rounding, because the seed is axisymmetric.

The study ends here. An axisymmetric seed leads to one ring and not to turbulence, so it cannot give the saturated stress of the published figure. The
[turbulent sheet](../../../sheet-turbulence/PROTOCOL.md) with random seeds is registered for that.

## Submission of the stage through 12

On 29 December at 12:44 UTC the [twelve runs through 12](launch-12.json) were submitted with the same program. The raw histories are larger than
100 kB and are not in Git. The [records](rows/provenance.json) hold their digests.
