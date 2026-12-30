# The coarsest clock also misses the GADGET-4 halo count

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**The registered softening comparison still fails.** At ε = 0.02
comoving Mpc/h, the coarse history has 35 groups with 256–511 particles.
Tightening only the local clock gives 42. A difference of 7 exceeds the
original limit of 6.48074. Against the 43 GADGET-force groups the gap
is 8, again above the numerical limit, now 6.55744.

The second comparison is a [diagnostic](PROTOCOL.md) added after the
original failure. It uses the same initial conditions and changes the
force law as well as the solver. GADGET-4 retained ε = 0.01 and PM 128³.
The Rust histories used PM 512³. The [registered match](../../../MATCHED.md)
at ε = 0.01 with joint refinement still passes. The native files
reproduce both registered results.

## The count and power spectra tell different stories

For each combination of softening and clock, the table gives the two
counts at a = 1 and the largest fractional power difference from
GADGET-force across all four bands at a = 0.35355, 0.59460 and 1.
The [original halo bins](../PROTOCOL.md) use the same periodic
friends-of-friends method in both codes, with a linking length of
0.3125 comoving Mpc/h. Counts use particle numbers, with the largest
allowed differences of 10.8 and 6.55744 relative to GADGET-force.

| ε (Mpc/h) | Clock | 128–255 | 256–511 | Largest power change |
| ---: | --- | ---: | ---: | ---: |
| 0.01 | GADGET-force | 72 | 43 | — |
| 0.005 | Coarse | 70 | 38 | 0.458% |
| 0.005 | Fine | 71 | 38 | 0.310% |
| 0.005 | Local | 68 | 40 | 0.553% |
| 0.005 | Joint | 71 | 40 | 0.248% |
| 0.01 | Coarse | 69 | 39 | 0.302% |
| 0.01 | Fine | 69 | 38 | 0.272% |
| 0.01 | Local | 70 | 41 | 0.577% |
| **0.01** | **Joint** | **73** | **38** | **0.244%** |
| 0.02 | Coarse | 75 | **35, misses** | 0.437% |
| 0.02 | Fine | 67 | 41 | 0.439% |
| 0.02 | Local | 67 | 42 | 0.341% |
| 0.02 | Joint | 66 | 41 | 0.500% |

All 144 bands against GADGET-force meet the 5% and 0.98 matched
criteria. The minimum coherence was 0.999898. The 24
internal GADGET band decisions remained unchanged when recomputed,
with the largest signed ratio change below 1.02 × 10⁻¹⁴. The original
Rust time square separately retained 144/144 bands and 23/24 halo
counts under its own limits.

At ε = 0.02, coarse and local share all 1,664 PM intervals with a
maximum Δ ln a of 0.0025. Reducing η from 0.00125 to 0.0003125
halves the permitted local step at a fixed acceleration. Mixed
intervals increased from 976 to 1,230 and scheduled pair kicks from
77.88 to 152.16 billion. Fine halves the PM cap alone. Joint changes
both controls. Either refinement brings the count difference from
GADGET-force within the limit. The group identities need a separate
check.

## The seven objects are present in the GADGET reference

Every one of the 35 original coarse groups in [256,512) still occupies
the bin on local. Seven more enter from below. Each of the seven also
matches a **distinct GADGET-force group in the same bin**, whether the
search starts with its coarse or its local membership. These are
reciprocal largest-overlap matches using immutable particle IDs. The
first column identifies a coarse group by its smallest ID. Other columns
give the particle count of its counterpart. The three GADGET columns
use the original base, tightened time and tightened force settings.
The four Rust columns all use ε = 0.02.

| Coarse ID | Coarse | Fine | Local | Joint | GADGET base | GADGET time | GADGET force |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 742 | 234 | 344 | 306 | 210 | 347 | 335 | 335 |
| 5580 | 182 | 285 | 280 | 185 | 183 | 188 | 290 |
| 14165 | 253 | 251 | 263 | 256 | 242 | 233 | 260 |
| 54604 | 249 | 267 | 257 | 256 | 258 | 262 | 258 |
| 72249 | 252 | 254 | 272 | 294 | 261 | 258 | 258 |
| 194481 | 252 | 293 | 270 | 280 | 287 | 276 | 268 |
| 195230 | 247 | 263 | 264 | 262 | 266 | 256 | 262 |

Looking in reverse, all 43 GADGET-force groups match reciprocally
on coarse. **34 stay in the bin, eight fall below and one rises above.**
Alongside the seven rows above, GADGET 197804 (270) matches coarse
198187 (242). GADGET 79399 (489) matches coarse 79399 (529).
Coarse 1335 (499) enters from GADGET 1335 (521), giving 34 + 1 = 35.
The numbers of reciprocal matches still in the bin on fine, local
and joint are 39, 41 and 39. This explains why close total counts can
conceal different group assignments. Across all retained groups the
fraction of GADGET-force same-group pairs shared with coarse, fine,
local and joint is 81.04%, 81.18%, 81.48% and 81.43% respectively.

## Group membership and enclosed mass respond differently

![Net changes in group size and fixed-radius counts for the seven crossings](crossings.svg)

We centred a fixed-radius sphere on the median position of the same
coarse IDs in each calculation, using periodic coordinates. We counted
every particle in it, regardless of group membership. The radius is 1.05243 comoving
Mpc/h, the [nominal radius](../../../../matched_box_metrics.py) at
256 particles. Each particle represents 3.26013 × 10¹¹ solar masses/h.
The [full object records](objects.json.gz) also give masses, coordinates,
matches and counts for both smaller spheres and fixed centres.

- **Two joins.** The coarse groups 742 and 5580 gain 72 and 98 FoF
  members on local, yet the enclosed counts change from 241 to 241
  and 198 to 199. Secondary groups 234278 and 1549 contribute 79 of 82
  and 84 of 99 IDs respectively to the local objects. Of 231 newly assigned
  IDs for these two primaries, 195 lie outside the respective local
  sphere. Of 61 IDs lost, 14 were outside the coarse sphere. These
  changes in connectivity across calculations do not identify a
  merger in time.
- **Reference variability.** The second join also appears between
  GADGET time and force. The primary's counterpart changes from 188 to
  290 members, while its enclosed count changes from 194 to 195.
  The first join appears on all three GADGET settings. Object 14165
  crosses 256 only at the last GADGET setting. Thus five of these seven
  occupy the bin in every GADGET run.
- **Five individual crossings.** They gain 73 net FoF members and
  21 enclosed particles. Their median absolute enclosed change is
  four particles, the same as the other 68 coarse groups of 128–255.

These sums describe paired responses. Spheres can overlap and matches
can share targets. For example, coarse 51619 (174) sends 149 members
to local 31457 (809), whose reverse match is a different group.
The [seven-object extract](selected.tsv) includes ID overlaps, the
two secondary matches and all 15 catalogue measurements.

| Coarse sample | Groups | Median absolute change in FoF | Within R | Within R/2 | Within R at coarse centre |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seven entries | 7 | 18 | 2 | 11 | 1 |
| Other groups of 128–255 | 68 | 8 | 4 | 5 | 3.5 |
| Original groups of 256–511 | 35 | 9 | 7 | 6 | 7 |

For the seven entries the net change across the spheres is +22 at R,
+13 with the coarse centres held fixed and −17 at R/2. Their smaller
spheres are more sensitive to the clock. A small change at one radius
cannot establish internal profile convergence or replace a FoF count.

## Decision for issue #66

Retain the passed adaptive joint result at ε = 0.01 and the failed
four-clock comparison at ε = 0.02. The departure on the coarsest
clock survives the external check. Large membership changes without
corresponding enclosed-mass changes, and sensitivity in the reference
itself, argue against a targeted change to the integrator or count
threshold. One common realization cannot establish the frequency of
these crossings. The seven were selected after the count failure.

Keep this clock and softening combination outside any qualified use.
The three refined counts do not remove the required coarse comparison.
A future numerical correction would need a separate registration and
replay of the original matrix. This study makes no change to the
production defaults or to C2 and C3 eligibility.

[Reproduction](REPLAY.md) · [Registered scope](PROTOCOL.md) ·
[Power and count records](comparison.json.gz) · [Raw control receipts](controls.json) ·
[Independent spatial receipts](spatial.json)

The study used archived particle files only. A second extraction of all
12 Rust packets reproduced the new comparison. The unmodified original
reader also returned exit status 1 with byte-identical output, preserving
the failed count. All six synthetic methods
passed on REANA. Fifteen independent REANA jobs agreed with the SciPy
search on the exact member IDs for all 4,950 aperture selections.
The initial creation requests failed. Each missing workflow was retried
after confirming its absence. One interrupted upload was resumed before
starting its job. All retained workflow numbers are 1.
