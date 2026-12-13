# Issue #104 wave cap-ladder diagnosis

The original Mixed smooth gate failed five of eight families on both
`08a8b196c178402c16dbe922a8dfde9812f951cf` and
`9770fd0026f13a4cb0cd923393d84e96bdf275f3`. Both verdicts are preserved.
The cap change on `9770fd00` principally repartitions owners into bins in
the five failures. The quarter ceiling produced nearly the same macro-step
distribution. The separate step-halving test actually reduced the macro
and both cell intervals together with the same bin partition.
[Original results](RESULTS.md) · [Monotone selector and step-halving results](RERUNS.md)

## What the wave clocks did

The table gives the reconstructed accepted intervals and mixed face posts
from the original `9770fd00` REANA traces. The three-value columns are
ordered initial, half and quarter. The reported B discrepancies use the
unchanged frozen global reference and the original normalization. All
families passed the separate `0.005` endpoint field comparison.

| Family | Global intervals | Local intervals | Local median width × 10³ | Accepted mixed face posts | Retries global + local 0/1/2 | B initial → quarter | Original verdict |
|---|---:|---|---|---|---|---:|---|
| standing-8-fixed | 64 | 33 / 33 / 33 | 3.889 / 3.889 / 3.889 | 47,360 / 47,360 / 26,624 | 0 + 1/1/1 | 1.8572e-6 → 4.0096e-6 | fail |
| standing-8-rigid | 64 | 46 / 46 / 46 | 2.768 / 2.768 / 2.768 | 69,120 / 69,120 / 37,760 | 0 + 0/0/0 | 2.3513e-6 → 5.6256e-6 | fail |
| standing-16-fixed | 65 | 65 / 65 / 65 | 1.954 / 1.954 / 1.954 | 387,072 / 387,072 / 222,272 | 0 + 1/1/1 | 7.6121e-7 → 1.4368e-6 | fail |
| standing-16-rigid | 95 | 92 / 92 / 92 | 1.386 / 1.386 / 1.386 | 540,672 / 540,672 / 540,672 | 6 + 3/3/3 | 3.4893e-6 → 3.4893e-6 | pass |
| travelling-8-fixed | 64 | 22 / 22 / 32 | 5.753 / 5.753 / 3.906 | 32,768 / 18,528 / 8,192 | 0 + 0/0/0 | 1.9811e-5 → 1.7912e-5 | pass |
| travelling-8-rigid | 64 | 48 / 48 / 48 | 2.798 / 2.798 / 2.798 | 64,512 / 64,512 / 35,104 | 0 + 5/5/5 | 6.1646e-6 → 1.9515e-5 | fail |
| travelling-16-fixed | 64 | 49 / 49 / 49 | 2.824 / 2.824 / 2.824 | 441,344 / 441,344 / 230,464 | 0 + 9/9/9 | 1.4321e-5 → 1.5231e-5 | fail |
| travelling-16-rigid | 118 | 96 / 96 / 96 | 1.402 / 1.402 / 1.402 | 509,952 / 509,952 / 509,952 | 54 + 12/12/12 | 3.2236e-5 → 3.2236e-5 | pass |

For each failure the initial and half accepted event grids are bitwise
identical. The quarter case changes the number of mixed face posts in the
first interval while all four event times in that interval remain bitwise
identical. The first-interval counts change from 1,536 to 832 for
standing-8-fixed, standing-8-rigid and travelling-8-rigid, from 6,144 to
3,520 for standing-16-fixed and from 12,288 to 6,336 for travelling-16-fixed.
Across the whole trajectory, the maximum paired displacement of a
synchronization time is at most `3.94e-7` code time. The largest relative
change in time-weighted RMS width is **2.517 parts per million** in
travelling-8-rigid. The initial and quarter values are
`0.0027332983310882895` and `0.00273330520973226`. The
[archive review](../../../scripts/review_mhd_issues.py) reconstructs
`sqrt(sum(dt³) / sum(dt))` from accepted synchronization times and
corrects the earlier 2.3 ppm summary. The frozen verdicts are unchanged. For
travelling-8-fixed the quarter macro cap binds from the start. Its
time-weighted RMS width falls from `0.00570104` to `0.00390625`.

The two 16³ rigid families have bitwise identical accepted event clocks,
bin populations and scientific endpoints at all three caps. Their largest
macro proposal is
`0.00140214` or less, below even the smaller localized quarter ceiling
`1/512 = 0.001953125`. Physical CFL limits can still populate both bins.
The localized ceiling does not tighten any owner on these accepted
intervals, so both attempted refinements leave the accepted scheme unchanged.

The original wave driver writes both stage rows at each global accepted time.
For local steps it also writes partial events that can later be discarded.
For the table, a local interval ends only at its terminal tick and face
posts from abandoned trials are excluded. The initial/half/quarter
visible lower bounds on rejected local trials are 1/1/1 for standing-8-fixed,
2/2/2 for standing-16-rigid, 2/2/2 for travelling-8-rigid, 5/5/6 for
travelling-16-fixed and 6/6/6 for travelling-16-rigid. The remaining
families show no abandoned partial events. Retries before the first
accepted event are invisible in these archives. The original reducer's
wave `rejected_trials` and `cell_bins_at_synchronization` entries are
initialized defaults for the original driver. The retries in the table
come from the instrumented replays. All 32 replays reproduce the exact
archived accepted clocks, scientific endpoint digests and mixed-face
totals. The five failing families' first macro proposals are limited by
physical CFL or the remaining time at all three ceiling levels.

## What the controls measure

`macro_cfl_limit` on `9770fd00` uses the physical CFL extrema without
the user's ceiling. The subsequent scheduler applies each localized cap
when choosing an owner's dyadic bin. At fixed macro width this can move
owners across the bin boundary in only one half of the box and also change
which faces post on the finer grid. For example, at the same first accepted
time in standing-8-fixed, the original bins contain 192 and 320 cells and
the quarter bins contain 96 and 416 cells in the diagnostic reproduction.
At midpoint events the solver rebuilds a common-time field from the shadow
vector potential, projects the induction rate and updates the rate for due
owners. Reassigning an owner changes that rate's evaluation times and the
shadow state seen by its neighbors. The mixed face post count measures
conservative exchange across bin boundaries. It does not measure the
magnetic error of those different update schedules.

### Matched synchronization times

The REANA controls advance both localized cap assignments on the archived
initial-cap synchronization times, applying the original stage CFL checks.
All ten exact clocks completed. The matched initial-cap endpoints agree
with their independently advanced counterparts to `5.34e-16` in the
magnetic norm. The table compares the initial and quarter local endpoints
on this common clock, and compares the quarter result on the common and
independently selected clocks.

| Family | Endpoint change from cap assignment on common clock | Endpoint change from prescribing quarter clock | Initial → quarter vs frozen global on common clock |
|---|---:|---:|---:|
| standing-8-fixed | 3.6871e-6 | 2.0579e-12 | 1.8572e-6 → 4.0096e-6 |
| standing-8-rigid | 5.7693e-6 | 2.8912e-12 | 2.3513e-6 → 5.6256e-6 |
| standing-16-fixed | 1.1659e-6 | 9.7056e-14 | 7.6121e-7 → 1.4368e-6 |
| travelling-8-rigid | 1.9437e-5 | 5.6632e-10 | 6.1646e-6 → 1.9515e-5 |
| travelling-16-fixed | 1.3908e-5 | 4.6302e-7 | 1.4321e-5 → 1.5296e-5 |

Prescribing the clock leaves the quarter bin populations identical in
four cases. In travelling-16-fixed, the accepted population differs in
one interval, number 36, where the natural clock assigns 864 owners to
the coarse bin and the prescribed clock assigns 832. The total mixed-face
posts and their per-interval counts agree. This case exhibits feedback from
the clock into a discrete bin decision. Its common-clock reversal still
survives. Uniform Heun replay on the accepted finest local cell grids
also succeeds in all ten cases. The change between the two Heun grids
is at most `8.19e-7` in B and at most `8.50e-8` among the three
families whose reversal survives fine Heun. That replay removes the mixed
update mechanism and uses a different integrator from the midpoint path.

### Finite synchronized reference error

Both fine Heun caps at `t = 1/8` give the same ordering for all five
families. The table uses the finer of those two references for the local
diagnostic comparisons. The frozen comparator remains the original
quarter-ceiling global run.

| Family | Frozen global vs fine | Fine 1/4096 vs fine 1/8192 | Local initial vs fine | Local quarter vs fine |
|---|---:|---:|---:|---:|
| standing-8-fixed | 3.3811e-6 | 3.9314e-8 | 4.7041e-6 | 6.1893e-6 |
| standing-8-rigid | 1.9694e-6 | 2.2828e-8 | 2.0664e-6 | 5.7955e-6 |
| standing-16-fixed | 3.5343e-6 | 4.2603e-8 | 3.3140e-6 | 2.4056e-6 |
| travelling-8-rigid | 1.6583e-5 | 1.9170e-7 | 1.5190e-5 | 2.5002e-5 |
| travelling-16-fixed | 6.7266e-5 | 7.8901e-7 | 5.9315e-5 | 5.8345e-5 |

In the two 16³ fixed families both finer comparators give smaller quarter
errors than initial errors. The initial local and original global
errors in each of those two cases align with a volume-weighted L2 cosine
greater than 0.97. This explains why the frozen comparison can reward the
initial cap even when its solution is farther from fine Heun. For
travelling-16-fixed the two measured fine comparators agree on the
ordering, while the separation is small enough that the triangle bound
using their difference cannot certify the zero-timestep limit.

In standing-8-fixed the initial local error and frozen global error have
positive volume-weighted L2 alignment relative to the fine reference
(cosine 0.953). Their difference under the frozen L1 norm is
`1.8572e-6`, smaller than the initial local comparison with fine Heun.
The frozen comparator contributes cancellation but cannot account for
the inversion. Both half-box contributions to the normalized L1 error
against fine Heun increase in the quarter case, including the half with
the looser localized ceiling. From initial to quarter the contributions
change from `2.3520e-6` each to `3.1388e-6` and `3.0505e-6`. In a
separate standing-8-fixed control, the difference
between a half-box two-bin midpoint run and a uniform midpoint run using
the same macro clock falls from `1.1871e-7` to `2.9576e-8` when the shared
macro width halves from `1/2048` to `1/4096`. The two pairs use the same
endpoint and complete without retries. This was an exploratory Mac result.
The same controlled REANA experiment on travelling-8-rigid measures
`6.9344e-7` and `1.7207e-7` at the two widths, a 4.03× reduction.
The uniform midpoint control uses the mixed-path integrator with uniform
bins to separate asynchrony from the synchronized Heun branch. In both
experiments the mixed solution is also closer to the fine Heun reference
than the uniform midpoint solution at those two widths. There is a
measurable asynchronous contribution. It decreases at approximately
second order when the common clock actually refines.

The separate frozen step-halving test goes to `t = 1/32` on the same
partition at all three widths and compares against Heun on an even finer
clock. All eight families pass on `9770fd00`. Changing the localized bin
assignment under a CFL-limited macro clock and halving the actual macro
and cell clocks test different properties. The cap-ladder inversion
does not identify a loss of temporal consistency under actual clock
refinement.

## Earlier selector

The older `08a8b196` selector fed the requested localized ceilings back into
the proposed macro width. The archived standing-16-rigid median increased
from `0.0009766` to `0.001386` when quartering the ceiling. That earlier
clock inversion is distinct from the five failures above with practically
unchanged macro widths. The archived clocks for both versions are retained
in the diagnostic reduction.

## Disposition

The evidence supports an experimental limitation. The original cap
matrix mixes changes in bin assignment with finite comparator error.
At the same accepted macro times, the changed assignment is enough to
produce the five reversals against the frozen comparator. Against both
finer comparators only three reversals persist, and actual clock refinement
reduces the measured asynchronous error. No general solver change follows
from these results. The original gate stays open with both sets of failures
and its existing tolerances.

The owner commissioned a separate temporal refinement experiment at
`t = 1/8`. Travelling-8-rigid was the pilot because it had the largest
remaining reversal against fine Heun. It passed on Newton and unlocked
the other seven registered families, which also passed. All eight held
their bin partition and exact clocks, with zero rejected trials.
[Original-endpoint clock refinement](ISSUE_104_NEWTON.md)

The positivity, conservation, restart, switch-off and short step-halving
evidence remains tied to the solver that ran it. The two archived 64³ runs
qualify their local-to-global comparisons for `9770fd00`. The REANA
diagnosis and Newton wave study made no production solver change.
[Short-run evidence](RERUNS.md) · [Pinned 64³ results](SCALE_RESULTS.md)

## Reproduce the reduction

The registered plan and the diagnostics use the existing `cases.py`, native
wave comparison, REANA preflight, `reana_case.py` and normalized L1 reducer.
Each new trial preserves fixture, chart, resolution, initial state and
the exact `1/8` endpoint. Only the diagnostic reference cap, bin assignment
or prescribed clock changes as recorded per case. The archived runs keep
their original comparator and acceptance rule.

Retrieve the `case-results.json` and `traces.tar.gz` files from the original
case workflows named in the two committed short-run evidence JSON files.
Use the same `reana-cases-<revision>/<case>/outputs/` layout under an
archive directory. `reduce.py` verifies the case receipts and stdout
digests before reading accepted clocks. Its optional `--mac` and repeated
`--reana` arguments add separately identified diagnostic records.

```sh
python3 -B benchmarks/m4/mhd_local_steps/issue_104/reduce.py \
  results/m4-local-steps issue-104-clocks.json.gz
```

The REANA diagnostic source fixture used `9770fd00` with
[`diagnostics.patch`](issue_104/diagnostics.patch), staged with
`prepare_reana.py build`. Preflight `openmhd-m4-issue104-build.1` passed
formatting, strict all-target/all-feature Clippy, all six focused Rust
tests and release example compilation on
`e233971d215aa1c574a6bcee31d8cbbb6091c3b7`. All 66 short workflows
completed. Their minimum stage density was `0.98373`, minimum stage
pressure was `0.089159`, and maximum normalized gas budget residual
was `8.52e-14` against `1e-10`. After preflight,
[`prepare.py`](issue_104/prepare.py) verifies the released binary and
copies the archived wave catalogs and accepted clocks into independent
workflow packages. The exploratory Mac build used the earlier
[`diagnostics-mac.patch`](issue_104/diagnostics-mac.patch) and the same base
solver. Both patches are applied only in isolated diagnostic builds.
[Diagnostic registration](ISSUE_104_PLAN.md) ·
[Build receipt](evidence/issue-104-reana-build.json) ·
[Clocks, retries and scientific comparisons](evidence/issue-104-clocks.json.gz)
