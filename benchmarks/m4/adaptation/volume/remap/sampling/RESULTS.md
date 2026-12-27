# Refining the initial sites leaves a force difference after edits

On the 8³ gravity grid, refining the retained gas sites reduced the
acceleration RMS difference from the current volume integral from
**1.464 to 0.1161**. Sampling the current geometry at the same finest
level gave **0.0005155**. The first split alone moved the retained
and fresh gas forces apart by 0.1446 RMS, before any drift or kick.

All three synthetic controls and five [registered replays](PROTOCOL.md)
passed their consistency checks. The new force differences have no
acceptance threshold. Each value below is a vector acceleration RMS
in code units against the analytic volume assignment on the same PM
grid. Owners within each species and the nine frames have equal weight
at their respective averaging stages. Numbers in the column headings
are points per tetrahedron. Only gas assignment varied. Dark matter
(DM) always used point CIC and responded to the common field.

| Archived case | Retained gas, centroid | Retained gas, 4 | Retained gas, 32 | Retained gas, 256 | Fresh gas, 256 | Retained DM, 256 | Fresh DM, 256 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Mixed 4³](rows/mixed-4.txt) | 0.07094 | 0.07152 | 0.07170 | 0.07168 | 0.00009634 | 0.001652 | 0.00003858 |
| [Mixed 8³](rows/mixed-8.txt) | 1.464 | 0.1237 | 0.1162 | 0.1161 | 0.0005155 | 0.003182 | 0.0001389 |
| [Mixed 16³](rows/mixed-16.txt) | 3.912 | 0.2658 | 0.2055 | 0.2046 | 0.002001 | 0.004290 | 0.0004854 |
| [Kicks off 8³](rows/off-8.txt) | 1.464 | 0.1237 | 0.1162 | 0.1161 | 0.0005155 | 0.003182 | 0.0001389 |
| [Fixed count 8³](rows/fixed-8.txt) | 1.464 | 0.04377 | 0.004406 | 0.0005036 | 0.0005035 | 0.0001374 | 0.0001373 |

On 4³ the retained gas error **increased** from 4 to 32 points at
all eight frames after the start. At 256 it remained above the
centroid error in trajectory RMS. Fresh sampling improved on both
refinements for both species in all 45 frames.

At 256 points the direct retained–fresh gas difference on 8³ was
0.11611 RMS with kicks enabled or disabled, versus 5.64 × 10⁻⁷ with
motion but no edits. The retained sites translate together within
each initial donor and share its ownership fractions. Refining that
initial shape leaves the effects of transferring mass and representing
each new cell with a uniform density. These observations cannot
separate those effects or establish the true force in an evolving flow.

## Edit checks and memory

Across all cases and levels, each donor mass changed by at most
6.94 × 10⁻¹⁸ during an edit. Maximum changes were 1.05 × 10⁻¹⁷ in
deposited gas mass per node, 2.23 × 10⁻¹⁶ in total deposited potential
energy and 3.11 × 10⁻¹⁵ in any particle acceleration component.

The 64 initial donors represented 903,168 points at the finest level.
At most 8,192 were active at once. The sparse map and displacements
occupied up to 4,680 bytes for 164 shares, with at most ten donors per
owner. On 16³ the dense retained assignment had 65 rows with up to
26,785 nonzero entries overall and 1,328 in one row. The
[specified paired arrays](PROTOCOL.md#memory-accounting) peaked at
5.34 MiB and whole-process RSS at 76.01 MiB including archive and
solver work.

These peaks cover four intervals of 2⁻²⁰ at scale factor one. Trial
forces never changed the saved trajectories. Longer sampling, memory
at larger cell counts, expansion and reciprocal short-range forces
remain open in C2.

## Reproduction

The [eight REANA receipts](rows/provenance.json) record revision
`c094998a`, a common input archive, one CPU and 2 GiB per job.
The runs used Python 3.11.6 and NumPy 1.26.4. From this directory use
the [registered thread settings and commands](PROTOCOL.md#reana-release).
The three preflight methods ran as individual workflows with
`python3 -B test_sampling.py Sampling.test_NAME -v` before the five
`python3 -B measure.py CASE` workflows. Each linked JSON file includes
the trace digest, per-frame comparisons, peak owner errors and
trajectory summaries. To recover a summary RMS from the saved frames,
take the square root of the mean of the nine squared frame RMS values
for that level, comparison and species.
