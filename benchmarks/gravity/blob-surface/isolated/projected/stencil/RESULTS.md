# Matching the opening force leaves a larger mismatch at closing

30 December 2026 UTC · [Issue 492](../../../../ISSUE_492.md) · [Registration](PROTOCOL.md)

**Keep the potential-stencil correction experimental.** It matches
the opening boundary force to the potential gradient seen by the
periodic gas. At 8³ the work constraint then requires a closing
correction farther from that gradient than in the previous pilot.
Refining to 16³ reduces the total change from direct gravity, but
the weighted boundary mismatch grows. The two measures answer
different questions.

The 16³ magnetic cloud crossed 3.3 times its mean density on step
30 and reached 3.4246. All eight new trajectories passed their
registered energy and entropy checks. The seam force remains altered,
there is no converged reference and no polar core outflow was
measured. These are two grids at one clock. No default changes.

## The opening fit moves the error to the closing kick

The [earlier pilot](../opening/live/RESULTS.md) halves the opposing
normal impulse at opening. The new pilot replaces that choice with
a difference of the isolated potential on the periodic gas stencil.
Both then recompute the accepted mass transfers and enforce signed
work at closing. All four earlier 8³ trajectories reproduced their
solver, face and work files byte for byte, including all 12 SHA-256
values. Their logged saving, capacity and multiplier traces also
matched exactly.

Positive spin at 8³, 32 steps of 1/256 through t = 1/8. R compares
the weighted boundary mismatch with direct gravity on each run's own
states. Smaller means closer to the centered gas stencil. Each of the
first two columns restricts R to the indicated half kick.

| Field | Rule | Opening R | Closing R | Both R | Impulse change |
| --- | --- | ---: | ---: | ---: | ---: |
| Guide | Half | 0.12972 | 0.37012 | 0.27727 | 23.009% |
| Guide | Stencil | < 2e−15 | 0.49655 | 0.35102 | 23.077% |
| Zero | Half | 0.12972 | 0.37143 | 0.27814 | 22.989% |
| Zero | Stencil | < 2e−15 | 0.49784 | 0.35194 | 23.057% |

In the guide run, matching the first kick removed 1.857 × 10⁻⁶
of accumulated squared mismatch. The corresponding closing sum
rose from 1.510 × 10⁻⁵ to 2.718 × 10⁻⁵. None of the 6,144 closing
directions per history reached a clipping limit. The closing
constraint itself needs a substantial adjustment even when its
nearest admissible solution is strictly inside the allowed interval.
The proof of optimality applies to a single closing kick with fixed
mass transfers. Changing the opening also changes those transfers
and all subsequent states.

The guide endpoint RMS of ∇·B using limited shared faces fell
slightly from 0.00224513 to 0.00224160. The cell least-squares
and arithmetic shared-face values **rose** from 0.00036219 to
0.00037539. The earlier global multiplier gave 0.00185476 on
limited faces at the same clock. The stencil choice offers no
consistent improvement across the three operators.

## Refinement at the same clock

The table covers the new stencil rule. Both fields and spin directions
used the [same initial cloud](../../PROTOCOL.md) as the prior kinetic
and global controls. The magnetic field starts at Bz = 1/8 in the guide
cases. Gas is periodic on a fixed unit cube, gravity uses all centroid
masses with isolated spline softening ε = 1/16, γ = 5/3 and G = μ₀ = 1.
The initial pressure is 0.1. Results use binary64. The largest absolute
spin-reflection discrepancy was below 6.67 × 10⁻¹⁶.

| Grid | Field | Peak / mean | Core mass | Core Lz/M | Core magnetic energy | Impulse change | Both R |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | Guide | 2.6852 | +18.375% | +5.903% | +32.545% | 23.077% | 0.35102 |
| 8³ | Zero | 2.6863 | +18.426% | +6.387% | — | 23.057% | 0.35194 |
| 16³ | Guide | 3.4246 | +20.943% | +9.490% | +34.237% | 9.241% | 0.54984 |
| 16³ | Zero | 3.4255 | +20.958% | +9.728% | — | 9.214% | 0.55229 |

The positive-spin guide's accumulated squared boundary mismatch
**increased** from 2.718 × 10⁻⁵ to 2.973 × 10⁻⁵. The raw reference sum
on the same histories fell from 2.206 × 10⁻⁴ to 9.834 × 10⁻⁵.
Both changes increase R. At 16³ the opening R remained below
2 × 10⁻¹⁵, but closing R reached 0.7784. All 24,576 closing directions
per 16³ history were strictly inside their allowed intervals.

At 16³ the [kinetic control](../../torque/RESULTS.md) gained 20.946%
in core mass and 9.491% in specific spin with the guide. The
[global correction](../RESULTS.md) gained 18.157% and 8.259% with
an 11.934% impulse change. Close agreement of core quantities with
the kinetic control does not validate the force. That control failed
joint energy accounting. The original half reduction was repeated
only at 8³.

| Grid | Field | Core inward | Core outward | Polar outward | Seam Σ\|F\| | Minimum pressure |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8³ | Guide | 0.00701887 | 6.75628e−5 | 0 | 6.77896e−5 | 0.078887 |
| 8³ | Zero | 0.00703821 | 6.75826e−5 | 0 | 6.52020e−5 | 0.078886 |
| 16³ | Guide | 0.00798224 | 5.66178e−5 | 0 | 1.91091e−6 | 0.059037 |
| 16³ | Zero | 0.00798795 | 5.66259e−5 | 0 | 1.61790e−6 | 0.058994 |

At the 16³ magnetic endpoint the RMS of ∇·B was 0.00094821 for
the trace of the cell linear least-squares fit and for the
finite-volume flux sum with arithmetic shared-face fields. With
limited shared faces it was 0.00152670. The latter remains above
0.00130118 from the matched global correction. The limiter uses
neighbour extrema of all components to set one coefficient per
cell. Zero-field runs had zero for all three endpoint diagnostics.

### Conservation and admissibility

Across the 256 new steps the largest departures in joint gas and
potential energy were 5.40 × 10⁻¹² from the initial state and
5.25 × 10⁻¹² over a step. Maximum relative mass and momentum errors
were below 2.09 × 10⁻¹⁶ and 8.70 × 10⁻¹⁸. The largest cell residual
was below 5.91 × 10⁻¹⁶. The smallest density was 0.72246.

Every complete step increased Σ m log(p/ρ^γ)/(γ−1) by at least
1.905 × 10⁻⁶. The accumulated kick heat and entropy changes stayed
below 1.07 × 10⁻¹⁸ and 1.20 × 10⁻¹⁷ in magnitude. The smallest closing
capacity margin was 3.650 × 10⁻⁶. The independently reconstructed
kinetic saving and the signed work both matched their targets to
within 1.96 × 10⁻¹⁷.

## Which force is being matched?

The isolated gravitational acceleration comes from all centroid
masses in the finite cube, with no periodic images. The gas neighbours
across a seam use a different geometry. On this fixed grid, a
[centered mass transfer](../TRANSPORT.md) multiplied by the isolated
potential drop has a corresponding discrete force. For the normal
component that force per unit mass is (φ_left − φ_right) / (2 Δx),
with neighbours across the seam included. It need not agree with the
direct isolated field or with the work of the accepted MHD transfers.

The [stencil pilot](../../../../../../crates/cosmology/examples/gas_blob/isolated/stencil.rs)
sets the relative opening acceleration of each opposite pair to this
centered value, preserving the pair's total impulse. It leaves all
interior components unchanged. The closing kick has an additional
constraint. Kinetic work over both kicks must equal the signed
potential energy released by the actual mass transfers. The
[registered projection](PROTOCOL.md) finds the closest admissible
relative velocities to the centered target in the reduced-mass
norm. The common positive multiplier acts on the target relative
velocities before projection onto their feasible intervals. It
does not multiply the gravitational field throughout the box.

R is the root of the ratio of two sums over the seam components of
both kicks, weighted by reduced mass. The numerator sums the squared
differences of actual and centered relative velocity increments.
The denominator uses direct instead of actual increments on the
same states. Raw direct impulses give R = 1. This diagnostic singles
out the relative normal force at the periodic gas boundary. It
does not measure the absolute error of the gravitational field.

The separate impulse percentage sums the magnitudes of all changes
to cell impulses and divides by the sum of magnitudes of the raw
isolated impulses on that trajectory. The definition follows the
[earlier comparison](../opening/live/RESULTS.md). The reference
solutions use the same material, pressure, rotation, guide, timestep,
fixed gas geometry and spline kernel. Density peaks use the
instantaneous box mean, and all core changes use the fixed cube
[3/8,5/8)³. The polar mass statistic resolves outward episodes
between the two stages on the core's z faces. The seam transport is
the sum of absolute accepted mass transfers across the periodic
faces over 32 steps. Neither measure establishes escape.

## Replay and provenance

The [protocol](PROTOCOL.md) was committed at `2a0b94d7c` before
the [solver](../../../../../../crates/cosmology/examples/gas_blob/isolated/stencil.rs)
at `24ceab22a` and the [independent reader](measure.py) at
`0d3f2a76e`. The [33 Rust controls](rust.json) include every gas
example method and the normally ignored regression. The [five
reader controls](reader.json) cover face orientation, unequal masses,
interior and saturated projections, non-saving directions and invalid
roots. Each ran separately on REANA before the [coarse histories](runs-8.json)
were released together. The [coarse comparison](coarse.json) also
ran independently on REANA. All step records and diagnostic outputs
are retained in [compressed JSON](rows/).

Use the [previous build settings](../opening/RESULTS.md#reproduce-the-measurement).
The exact tests, commands, workflow IDs and input and output hashes are
in the receipts. For a history, stage the gas example as `solver`
and the Python files listed by `inputs()` in [compare_stencil.py](compare_stencil.py)
as flat files in a clean REANA workspace. Use one thread each for
Rust, Rayon, OpenMP, MKL and OpenBLAS. The following example invokes
`./solver --stencil-seam guide plus 8` and audits the output.

```sh
timeout 1800 python3 -B measure.py stencil guide plus 8 > progress
```

The workflows retain `record.faces`, `work.txt`, `solver.txt` and
`live.log`. To reconstruct a comparison workflow's input, run
`git archive --format=tar REVISION -- benchmarks/gravity/blob-surface > evidence.tar`
in the repository root using the source revision in its receipt.

All 52 workflows passed, including the [16³ histories](runs-16.json)
and [combined REANA comparison](paired.json). Three control uploads
and three coarse-history uploads needed recovery. They resumed
under their original workflow IDs. The final replay matches the
[archived comparison](paired.json.gz) byte for byte. From this
directory run

```sh
report=$(mktemp)
python3 -B compare_stencil.py 16 > "$report"
gzip -dc paired.json.gz | cmp - "$report"
```

The [earlier failures](../../../../ISSUE_492.md) stand, including
the rejected 32³ run at this clock. The present diagnostic leaves
a sharper question. Can a joint adjustment of both kicks reduce the
two-kick mismatch while recomputing the mass transfers that depend
on the opening state? A closer fit at opening alone was insufficient.

The [crossed replay](cross/RESULTS.md) found that holding transfers
fixed and switching to the centered opening raised the minimum
closing mismatch on all 256 archived steps. The changed transfers
and later states offset a small part of this increase.
