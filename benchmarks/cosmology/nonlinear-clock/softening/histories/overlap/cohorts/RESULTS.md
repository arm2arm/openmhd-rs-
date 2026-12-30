# Do the seven crossings concentrate clock error?

**29 December 2026 UTC · [#66](https://github.com/arm2arm/openmhd-rs-/issues/66) · C1 remains open.**
The seven groups show **no consistent excess in bulk displacement**
over the other 68 groups in the same mass bin. Their internal velocity
response is larger at a = 1, but its size depends on the control sample.
On an independent short restart two groups stand out and one is unusually
insensitive. The data support no group-specific correction. The
[35 versus 42 failure](../RESULTS.md) remains above 6.48074 allowed.

The [protocol](PROTOCOL.md) was frozen at 2e5fdc45d after identifying
the crossings, before measuring these responses. It fixes 1,669 IDs
from the seven primary coarse groups. We follow the same particles
at every epoch, even when their group membership changes.
This is selection on the observed outcome. The earlier samples follow
those IDs back in time and cannot serve as independent predictions.

## The full histories measure sensitivity

Each entry gives **seven groups / other 68**. Compare local minus
coarse (quarter η, same PM cap) at ε = 0.02 comoving Mpc/h. Bulk is
the length of each group's mean vector difference. Internal is the
RMS after subtracting that vector. The table pools squared norms
weighted by group size. Positions are nearest-image comoving Mpc/h,
velocities peculiar km/s. Internal response includes orbit dephasing.

| a | Bulk position | Internal position | Bulk velocity | Internal velocity |
| ---: | ---: | ---: | ---: | ---: |
| 0.35355 | 0.000748 / 0.00212 | 0.0803 / 0.1101 | 0.799 / 1.870 | 153.1 / 163.2 |
| 0.59460 | 0.00718 / 0.01113 | 0.3634 / 0.3697 | 5.60 / 7.10 | 448.2 / 450.2 |
| 1 | 0.02287 / 0.03295 | 0.5701 / 0.5463 | 11.66 / 15.29 | 742.8 / 662.8 |

At a = 1, equal-object median bulk shifts are closer still, 0.02356 /
0.02394 Mpc/h and 11.70 / 11.36 km/s. Of 262,144 IDs, 1,101 needed a
periodic correction. The seven account for 0.637% of the particles,
1.356% of the squared displacement and 1.809% of the squared velocity
change. The population matters. Total velocity RMS is 440.7 across
the box, 855.2 among the 60,922 retained coarse members, and 177.7
in the complement. The seven give 742.9.

| Change at a = 1 | Bulk x ratio | Internal x ratio | Bulk v ratio | Internal v ratio |
| --- | ---: | ---: | ---: | ---: |
| fine − coarse, PM cap halved | 0.861 | 0.998 | 1.240 | 1.124 |
| joint − local, PM cap halved | 0.807 | 1.037 | 0.964 | 1.108 |
| local − coarse, η quartered | 0.694 | 1.044 | 0.763 | 1.121 |
| joint − fine, η quartered | 1.341 | 1.022 | 1.104 | 1.086 |

Ratios divide the seven-group RMS by the other 68. The difference
between the two η responses has internal RMS 0.808 Mpc/h and
1,026 km/s for the seven, compared with 0.794 and 933 for controls.
This interaction is as large as individual clock responses. There
is no independent fine solution to the entire history here.

**Control choice changes the comparison.** The seven average 238
members versus 172 for the other 68. In local minus coarse the
internal position and velocity ratios become 0.972 and 0.986 against
the other 103 groups of 128–511 members. For the five single crossings
against nine other 224–255 groups they are 1.003 and 1.091. Selecting
the seven local targets against the other 35 local groups of 256–511
gives 0.940 and 0.872. Against each primary's five nearest spatial
peers the ratios range from 0.80 to 1.19 in position and 0.84 to
1.34 in velocity. Those 35 neighbour slots use 28 distinct groups.

## The two contributor pairs

At a = 1 in local minus coarse, these are changes in **relative**
bulk vectors (secondary minus primary), followed by the same
measurement restricted to the contributors' intersections with
the local object. Values are norms in Mpc/h and km/s.

| Coarse leaders → local | Full IDs | Δx | Δv | Shared IDs | Δx | Δv |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 742 + 234278 → 741 | 234 + 82 | 0.01586 | 33.17 | 190 + 79 | 0.06886 | 25.02 |
| 5580 + 1549 → 1550 | 182 + 99 | 0.02548 | 20.75 | 165 + 84 | 0.05365 | 18.90 |

Both full shifts are small relative to the 0.3125 Mpc/h linking
length. They cannot resolve the [individual connections](../bridges.json).
The two secondary groups have 1.48 times the bulk velocity RMS of
159 other 64–127 groups, but only 0.69 times their bulk displacement.
Conditioning on target membership changes the relative shifts.

## The short experiment isolates integration over a later interval

All four [archived clocks](../../SHORT.md) and both [shared references](../../../trajectories/RESULTS.md)
start from the same **earlier rust512-half catalogue** at a = 1
and stop at 1.0048. They use the same ε and force law. This start
differs from every adaptive endpoint. Fixed IDs transfer across the
experiments, but their surrounding groups and phases can differ.

Below, subtract the shared 123-interval calculation. Each pair is
seven / 68. Position units are 10⁻⁶ Mpc/h and velocity units are m/s.
The last row shows reference sensitivity. These discrepancies estimate
short-interval integration error relative to a finite numerical control.

| Clock | Bulk position | Internal position | Bulk velocity | Internal velocity |
| --- | ---: | ---: | ---: | ---: |
| coarse | 0.0555 / 0.0628 | 1.675 / 1.339 | 0.911 / 0.698 | 28.97 / 24.24 |
| fine | 0.0320 / 0.0351 | 1.370 / 1.167 | 0.937 / 0.594 | 25.37 / 20.55 |
| local | 0.0467 / 0.0514 | 0.926 / 0.662 | 0.231 / 0.173 | 7.23 / 6.04 |
| joint | 0.0139 / 0.0157 | 0.403 / 0.325 | 0.232 / 0.146 | 6.25 / 5.06 |
| shared 62 | 0.00054 / 0.00046 | 0.0242 / 0.0185 | 0.0180 / 0.0113 | 0.524 / 0.389 |

Quartering η alone reduces the seven's internal velocity discrepancy
by 75.0% and halving the PM cap alone by 12.4%. Both together reduce
it by 78.4%. The corresponding coarse → local change in the other
68 groups is also about 75%. The seven have larger short internal
discrepancies than that sample across all four clocks, yet coarse
ratios against the broader 128–511 controls are only 1.004 in position
and 1.059 in velocity. Against the 224–255 controls the five singles
give 1.040 and 0.973.

On the coarse restart, leaders 742 and 72249 have internal velocity
discrepancies larger than 65 of the 68 controls and 1.60 and 2.32
times their respective five-neighbour RMS. Leader 5580 exceeds only
nine controls and gives 0.45 times its neighbour RMS. Thus even the
two primary merger contributors, 742 and 5580, behave differently.
The 62-to-123 difference for the seven is 8.4% of joint's internal
velocity discrepancy. This measures sensitivity to the reference
step without bounding the remaining error.
The short interval follows the selection epoch and cannot explain
earlier boundary crossings. No new evolution was needed.

## Retest decision and cost

There is no demonstrated defect in the conservative pair kicks or
evidence for correcting just the crossing groups. The short data
separate the two time controls but do not validate a replacement
schedule for the full history. The largest relative momentum drift
recomputed on the six restarts was 1.29 × 10⁻¹⁷, below 10⁻¹⁰.
Keep all four clocks, all original thresholds and the failed decision.
No change to the solver, C2 or C3 qualification follows.

[Recorded job times](runtime.json) at eight requested CPUs, eight
Rayon threads and 20 GiB per history give these estimates for a
comparable unchanged retest. Elapsed time with concurrent starts
uses the longest job. Actual throughput and queue delays can vary.

| Scope | Sum of job hours | Requested core hours | Longest job |
| --- | ---: | ---: | ---: |
| Four ε = 0.02 histories | 38.07 | 304.59 | 12.37 h |
| Full twelve histories, including those four | 106.90 | 855.21 | 13.02 h |

The four ε = 0.02 high-redshift starts and four late controls add
0.50 and 0.96 requested core hours. The twelve original early cases
and eight outer late cases together used 3.05 requested core hours.
These totals exclude prior shared references, the separate mesh
diagnostic, build, other prerequisites and postprocessing. A future
numerical change needs separate registration and fresh cost assessment.
No full histories were launched.

[Exact replay](REPLAY.md) · [SHA-256 inventory](SHA256SUMS) ·
[Full measurements and workflow IDs](results.json.gz) ·
[All sample comparisons](summary.tsv) · [Seven REANA controls](controls/cohort01.json).
The original solver SHA-256 is
`58a99bfebb103e970ad027705fd43fb08f2125a7c108b4aa394e99b9d18335d9`
from release build 612791 at `1d7e6b3b4644b535b36dd5622f53b03e8a318333`.
All seven synthetic methods passed. Two independent packet extractions
gave identical reduction bytes and the registered whole-population
RMS values agreed at every checked epoch.
