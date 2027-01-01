# Why the two curls differ at step 130

**Row 15822 combines higher derivative gain with a larger, better
aligned departure from a quadratic potential.** On exactly the same
saved samples, the local curl raises the field magnitude from 2.073
to 4.244 seed units. The corresponding change at row 6761 is from
2.438 to 3.711. The local fit also measures smooth transverse waves
more accurately. These two selected rows cannot establish that the
extra field is noise, or that it is physically correct.

The [registration](PLAN.md) is at 42673b8b8, before the measurements
at 4235b3c7c. The subsequent [held-out check](HELD_OUT.md) was
registered separately at 3acb68e9d. Only small saved records were
read locally. No new simulation or cluster job ran. The cumulative
allocation stays at 63,376 seconds (17.604 core hours).

## Same stored potential and geometry

Use W for the original wide fit and N for the rejected local fit.
Both use identical centroids, cell widths, periodic images, row lists
and step 130 vector potential from 8168. Their quadratic least-squares
row multipliers are (1 + r²/h²) to powers −1/4 and −3. The only
change in this comparison is the multiplier. One seed is 1e-14
comoving h gauss. Vectors are measured in seeds, distances in Mpc/h.

| Quantity | Row 15822 | Row 6761 |
|---|---:|---:|
| Samples including target | 44 | 49 |
| h = V^(1/3) | 0.74848 | 0.80390 |
| Nearest other centre / h | 0.8752 | 0.9384 |
| Longest / shortest centred coordinate singular value | 1.224 | 1.243 |
| Design condition number W → N | 3.99 → 27.77 | 4.32 → 19.54 |
| Largest h-scaled gradient coefficient norm W → N | 0.0447 → 0.6178 | 0.0405 → 0.4717 |
| Worst-case gain W → N | 0.1709 → 1.0664 | 0.1703 → 0.7918 |
| Independent-noise gain W → N | 0.2879 → 1.7154 | 0.2798 → 1.2424 |
| Magnitude of vector difference N − W | 2.23888 | 1.28176 |

The two stencils have similar overall shape and similar wide gain.
The difference appears when close neighbours carry more weight. For
example, at 15822 the x derivative coefficient of row 12933 rises
from 0.0270 to 0.8228 in inverse distance units. The [full coefficient
table](weights.txt) includes all components and signed contributions.
Neither design loses rank. The smaller of the two minimum local QR
diagonals is 0.0445 against the solver fallback threshold 1e-12.

For a gradient coefficient gⱼ the curl block maps a perturbation δAⱼ
to gⱼ × δAⱼ. The table uses h-scaled blocks, so a unit input is a
perturbation of A divided by h and the current uniform field. The
spectral norm bounds response to a unit total perturbation. For
uncorrelated zero-mean component noise with common RMS σ, the RMS
vector magnitude is σ times the Frobenius norm. This gain increases
**5.96-fold** at 15822 and **4.44-fold** at 6761 under local weighting.
The differential operator D uses the same perturbation for both fits.
Its independent-noise gains are 1.654 and 1.171. The corresponding
σ needed to match the observed gap in RMS would be 1.354 and 1.095.
These are conditional scales, with no measured noise distribution.

## What the actual samples contribute

Both operators differentiate every quadratic exactly at the centre.
Subtract the same unweighted quadratic from A/h on each stencil.
D applied to the remainder reproduces the observed vector gap within
2.3e-16 seeds. Its norm factors as follows.

| Factor | 15822 | 6761 | Ratio |
|---|---:|---:|---:|
| Spectral norm of hD | 1.0332 | 0.7499 | 1.378 |
| Total residual norm | 3.6430 | 3.2024 | 1.138 |
| Fraction of worst response realized | 0.5948 | 0.5337 | 1.114 |
| Product, gap norm | 2.2389 | 1.2818 | 1.747 |

The first ratio measures geometry and weighting at equal dimensionless
input norm. It is the largest multiplier. The other two depend on the
actual samples. This is an identity for selected rows, not a variance
partition or a statistical estimate. The residual RMS per component
is 0.317 and 0.264. The minimum total A/h perturbation reproducing
the full gap vector has norm 2.205 and 1.719 respectively. Applying
a perturbation of norm 1e-6 in D's most sensitive direction to both
operators changes the gap by only 1.033e-6 and 0.750e-6 seeds.

At 15822, projected onto the measured gap direction, rows 12933,
15823 and the target itself contribute +0.709, +0.523 and +0.341
seeds. Together they account for 70.2% of the signed residual sum.
At 6761 the top three (6747, 6759, 6760) sum to 59.3%. These shares
depend on the declared common quadratic subtraction. They do not
locate an error in any one sample.

## Controls for smooth variation

[Periodic probes](comparison.json) use both phases on the same
sample centres. Entries are RMS across directions and polarizations
of the paired sine and cosine error norm, at unit peak curl for the
transverse tests. The longitudinal potentials have exact zero curl.

| Frequency m | Transverse W → N at 15822 | Transverse W → N at 6761 | Longitudinal W → N at 15822 | Longitudinal W → N at 6761 |
|---:|---:|---:|---:|---:|
| 1 | 0.0150 → 0.00277 | 0.0151 → 0.00354 | 0.00149 → 0.000479 | 0.00103 → 0.000743 |
| 4 | 0.214 → 0.0431 | 0.215 → 0.0549 | 0.0202 → 0.00781 | 0.0142 → 0.0113 |
| 8 | 0.607 → 0.159 | 0.614 → 0.199 | 0.0473 → 0.0317 | 0.0351 → 0.0385 |

N improves every transverse RMS in this set. Gauge leakage increases
on the highest-frequency 6761 longitudinal test. The actual residual
could include resolved higher derivatives, shorter-scale variation,
gauge content or numerical error.

The [leave-one-out results](held-out.json) test whether the next smooth
polynomial order predicts samples it did not fit. At 6761 the cubic
reduces RMS versus the quadratic by 31% overall and 57% when weighted
by differential curl leverage. Its predicted vector gap has 39%
relative error and 61% of the observed signed projection. This supports
a smooth contribution. At 15822 overall RMS **increases 3%** while
the leverage-weighted RMS falls 16%. The cubic recovers only 23% of
the projection, with 77% relative error. Evidence is mixed there.
On the prescribed transverse controls the cubic's pooled gap errors
at 15822 are 4%, 17% and 42% for m = 1, 4 and 8. They are 3%, 15%
and 38% at 6761. The archived peak is less predictable than these
examples. That alone cannot distinguish noise from unresolved structure.

## Identity and time limits

The [segment record](../substeps.txt) has the wide and near peak
rows 6761 and 15822 through all ten accepted updates. Each previous
list matches the preceding current list. Gas and potential were sorted
at step 128, with the next sort at 192. No earlier or later array
indices are used as persistent identities. From 130 to 140 the 15822
stencil lost four members and gained two (44 → 42). Row 6761 lost
one (49 → 48). The saved segment lacks later per-neighbour A and
centroids, so it cannot give the later derivative weights.

The step 130 gap norm 2.23888 at 15822 was already present when
the passive arms started. Its projection along the final NN direction
was 2.215969. The [measured segment](../change.txt) added 0.808134
to that projection, including +0.705414 change in curl contrast at
wide interpolation, −0.000046 interpolation at wide curl and
+0.102767 interaction. The fixed-state gain measured here cannot
attribute those increments or the later pressure stop. Both rejected
trials and the original failures of 1.72 and 1.55 versus 1.25, and
2.04 versus 2.0, remain unchanged. No solver, guard or reference changed.

**Smallest next check.** At the frozen step 130 geometry and potential,
swap only the two measured membership lists for steps 130 and 140.
The two additions at 15822 require rows 15818 and 16337 from the
existing step 130 files. This would measure sensitivity to the observed
list change at the initial configuration, without claiming to reconstruct
the missing trajectory or requiring an evolution.

[Reproduction instructions](REPLAY.md) include numerical residuals
and limitations.
