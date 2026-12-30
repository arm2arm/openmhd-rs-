# Which contribution reverses the axial ordering at 12/1024?

Registered on 30 December 2026 UTC from `1a87adb78` for issue #9.
Keep the [original setup](../../PROTOCOL.md), [Local replay and
limits](../PROTOCOL.md), [common-raw amendment](../same-state/PROTOCOL.md)
and [reciprocal design](../reciprocal/PROTOCOL.md). All failures
remain on record. This is a fixed, periodic, binary64 one-process
diagnostic on a 1 × 1 × 2 domain with cubic Voronoi cells, ideal gas
γ = 5/3, μ₀ = 1, initial field scale 0.001 and velocity (1,1,2).
No production or acceptance changes.

## Reconstruct the states

The [earlier history](../phase/README.md) shows that the Local axial
ratio first falls below the coarse value at fine step 24, coarse
step 12. The two printed curves are clipped this early. No direct
comparison to a printed value here.

Replay Drift coupled gas and Local magnetic history from the
original seed on N = 16 and 32. Stop at 13/1024. Keep every accepted
state from 10/1024 through 13/1024 including the three fine
half steps. The solver must recover the archived initial paired
frame and exact prefixes of the original stages, fluxes and
frozen recovery files from the Local pairs. These check every
accepted interval through coarse step 13 and fine step 26, including
the hashes of Local's target, raw curl and final field. There is
no earlier complete paired frame at the reversal. Require equal
new paired bytes across the four interventions on each grid.
Keep a downloadable paired file per grid.

## Paired interventions

One independent history per grid and pairing DD, DL, LD and LL.
The letters designate the incoming magnetic state and magnetic
predictor rule respectively. Observe each accepted interval starting
at 10/1024 and later. Use the same Drift material state and predictor,
actual auxiliary grid and three corrector rules Drift, Local and
Jump within each observation. Preserve opening-flux identity under
a predictor switch. Require DD to recover the coupled step, LL to
recover Local. Check the original two screened passes and each
rule's native raw and final curls as in the reciprocal comparison.
The probes never feed back into the paired evolution.

Combine changes over the three windows [10,11], [11,12] and
[12,13] in units of 1/1024. Use **both** fine steps in each window.
The second fine probe starts on the actual native history again.
The two changes telescope for the native DD/Drift and LL/Local
results. Other sums are conditional responses, with no autonomous
two-step evolution inferred. Verify signed closure to 10⁻¹⁰ in
normalized units and check both native changes against the original
records. Retain the exchange, solve, gas positivity, conservation,
mean, pressure, CFL, fallback, spectral and energy checks.

## Contributions

For axial ratio, energy and shifted-seed translation use the
[prior definitions](../same-state/README.md#what-is-held-fixed).
Compare fine minus coarse changes. Report the entering separation,
the face target, orthogonal curl projection, remaining screening
and ending separation. Also retain native raw and total correction.
For each face rule compute the reciprocal incoming and predictor
effects by averaging the two orders of switching, and their
interaction. Compare face rules on the same incoming state and
predictor. Report which signs persist throughout the bracket.

Group each cell's absolute axial component by its distance R from
the advected axis at the beginning of each common window. Use the
original periodic transverse coordinates. Choose one **coarse**
spacing h = 1/16 on both grids to mark the cusp and edge. Intervals
are [0,h), [h,0.3−h), [0.3−h,0.3+h), and [0.3+h,∞).
Keep memberships fixed through both fine steps. Use whole-grid
normalization so contributions add, and verify this identity for
the incoming field, target, projected, screened and native fields.
A localized difference would motivate a spatially targeted
reconstruction study. A change dominated by an earlier field
would motivate earlier matched states. No tuning to a printed line.

## Execution

Use the previous formatting, strict Clippy and MUSL build. On
REANA require the existing Rust and reader controls, plus checks
for damaged prefixes, radial membership, grouped changes, window
alignment, changed checkpoints and signed closure. One independent
workflow per control, one CPU and 3 GiB. After those pass submit
all eight matched histories concurrently. Each uses four CPUs,
four Rayon workers, 16 GiB and at most 1200 s. Use a single test
thread and one thread per ancillary library, including compression.
Keep each workflow's outputs and receipts. Check the measured
prefixes before releasing the independent comparison with one CPU,
3 GiB and a 600 s limit. Preserve failures and never infer
convergence or paper agreement from this short bracket.
