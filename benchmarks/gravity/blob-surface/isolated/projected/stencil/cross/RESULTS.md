# The opening choice raises the minimum closing error

30 December 2026 UTC · [Issue 492](../../../../../ISSUE_492.md) · [Registration](PROTOCOL.md)

**Switching from the half reduction to the centered opening raised
the minimum squared closing mismatch on all 256 recorded steps.**
This holds on both 8³ trajectories, with both spins and with or
without the guide field. Changing the recorded transfers and later
states slightly offsets that increase in aggregate. The exact work
requirement already explains 99.755% of the original guide-field
closing mismatch and all of the new one to roundoff.

The next useful control is to vary the opening around the half
reduction, recompute the face transfers and minimize the **sum**
of opening and closing mismatch. Tuning the closing multiplier
alone has little room to help under the same work requirement.
This conclusion is limited to the tested seam impulses, clock and
grid. All prior failures stand, including the 32³ stop.

## Crossed comparisons

The replay uses the [same physical setup](../PROTOCOL.md) and
the accepted Heun mass **and momentum** transfers on every step.
The two histories start with identical gas and field data for each
field and spin. The input state subsequently differs. For each
of these states, replace only the opening impulse and reconstruct
the raw post-kick momentum at the fixed endpoint masses. Evaluate
the minimum squared mismatch E at the required kinetic work. This
is the squared distance between the required and centered velocity
norms in the reduced-mass metric. The radial solution rescales the
centered relative velocities by a common positive number. Each
pair's interval and the actual saving are checked independently.

H is the [half reduction](../../opening/live/RESULTS.md), S the
[centered opening](../RESULTS.md). In HH, HS, SH and SS the first
letter selects the recorded trajectory and transfers, the second
the opening impulse. The two crossed choices isolate the immediate
response at fixed transfers. They are algebraic checks, with no
claim that the Riemann problem would give the same transfers when
recomputed with that opening.

The reported change is S minus H for the measured squared closing
mismatch. Split the work minimum symmetrically by averaging the
direct change on each trajectory and the trajectory change under
each opening. Add the change in excess above the work minimum to
recover the measured result. The interaction compares the direct
changes between trajectories. It is already shared between the
first two terms.

Accumulated squared errors over 32 steps in units of 10⁻⁶.
Both spins agree at this precision.

| Field | Measured H | Measured S | Change | Opening | Transfers and history | Change in excess | Interaction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Guide | 15.10445 | 27.18494 | +12.08050 | +12.28898 | −0.17141 | −0.03707 | −0.10299 |
| Zero | 15.21070 | 27.32683 | +12.11613 | +12.32064 | −0.16772 | −0.03679 | −0.10191 |

All 512 work minima are attainable within the original intervals.
No optimum contacted an interval endpoint or reversed a direction.
The least spare capacity was 3.700 × 10⁻⁶ and the largest absolute
work residual was below 1.97 × 10⁻¹⁸. The [full comparison](paired.json.gz)
includes both spins, all four minima, signed gaps and first-step
attributions. All 24 original output hashes matched.

## The effect is visible before the two histories separate

The first guide-field step starts with the same input cells. At
positive spin the four work minima, in units of 10⁻⁸, are

| Recorded transfers | H opening | S opening |
| --- | ---: | ---: |
| H | 5.285 | 22.656 |
| S | 3.099 | 17.784 |

Changing the opening raises the minimum for either set of transfers.
Changing the transfers alone initially reduces it. On H transfers
the signed centered-work gap (A − B)/2 falls from −7.119 × 10⁻⁷
to −1.416 × 10⁻⁶. A negative gap means that using the centered
target exactly at closing would extract too much kinetic energy.
The first guide step's direct contribution is +1.603 × 10⁻⁷.
Changed transfers offset 3.529 × 10⁻⁸ and the smaller excess
above the minimum offsets 1.114 × 10⁻⁹.

## Reproduce

The [registration](PROTOCOL.md) predates the crossed calculations.
The [four synthetic controls](controls.json) ran independently on
REANA before all eight [history workflows](runs.json) were submitted
in parallel. The [comparison workflow](paired.json) also ran there.
The profiles used one CPU, one thread for each runtime and the
registered time and memory limits. No solver changes or new evolutions.

Recreate a history in an empty REANA workspace. Use the original
workflow named in its `archive` field for `record.faces`, `work.txt`
and `solver.txt`, or regenerate the exact files with the
[earlier build](../RESULTS.md). Copy the [prior row](../rows/)
for that key as `previous.gz`. Add [crossed.py](crossed.py) and the
files from [the earlier input list](../compare_stencil.py) as flat
files. The `files` field in [runs.json](runs.json) gives all digests.
For the exact input tar, add those file names in ascending order
using Python's `tarfile` in write mode, each with a fresh `TarInfo(name)`
and only its size set. A representative command after unpacking is

```sh
timeout 600 python3 -B crossed.py stencil-guide-plus-8 > progress
```

All [per-step rows](rows/) are compressed copies of the original
progress outputs. The comparison used an archive of
`benchmarks/gravity/blob-surface` as in the earlier study, including
the earlier two-grid comparison. To repeat the receipt checks and
the attribution from this directory run

```sh
report=$(mktemp)
python3 -B compare_cross.py > "$report"
gzip -dc paired.json.gz | cmp - "$report"
```

All 13 workflows passed. Two stalled status queries were retried
under the same workflow IDs. The replay matched the REANA report
byte for byte.
