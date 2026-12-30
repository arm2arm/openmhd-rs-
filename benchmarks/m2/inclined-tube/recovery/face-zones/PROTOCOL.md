# Which faces drive the first reversal?

Registered for #9 at `0625537b9` on 30 December 2026 UTC. This is
a bounded replay of the [earlier bracket](../reversal/README.md).
Keep its setup, numerical limits and [earlier failed raw-identity
control](../same-state/PROTOCOL.md#first-control-stop-and-independent-common-curl).
The tube geometry is known only to this diagnostic. No production
choices, limit changes or inference of printed values at this time.

## Inputs and interventions

Use the accepted LL state at the start of each native interval
in ticks 11–12, i.e. step 11 for N = 16 and steps 22 and 23 for
N = 32. Restore each saved paired frame independently, including
the Drift gas. Use the same auxiliary grid reconstruction as the
[reciprocal replay](../reciprocal/README.md). Require exact frame
recovery and the same accepted paired endpoint, unchanged Drift
and Local control observations at both stages, and unchanged
Local predictor. If reconstruction fails, retain the failure
and use the original short trajectory to recover the actual
auxiliary state before comparing. Hold Drift material traces, HLLD,
timestep and the incoming LL field and magnetic predictor fixed.
No treatment propagates into the next interval.

At both Heun stages select the jump once per shared face using
the face centroid's transverse distance R from the advected axis
at 11/1024, with the original periodic coordinates. Keep this
membership through the second fine step. Restore Drift on

* exterior only, R ≥ 0.3625,
* rim only, 0.2375 ≤ R < 0.3625,
* core only, R < 0.2375, including the axis,
* rim and exterior together, R ≥ 0.2375.

Keep Local on every other face. Preserve the full Drift and
Local comparisons in each observer. Check every opening and
closing face flux against its selected reference bit for bit.
Independently count faces on the periodic cubic mesh. Retain all
gas, clock, field, exchange, spectral, energy and divergence checks.

## Measured effects

Use the [previous signed budgets](../reversal/PROTOCOL.md) with
the common Local raw curl. Also recover each intervention's native
raw curl and screened field. Subtract the coarse change from the
sum of both fine changes. Compare each result with Local and the
all-face Drift response on the same inputs. Determine whether the
exterior or rim contributes most to restoring a positive axial
change. Report the four receiving cell regions separately to
distinguish the face location from the location of the response.
Check the interaction of exterior and rim by subtracting both
isolated changes relative to Local from the combined effect.
The absolute axial observable can be nonlinear even for additive
field increments. Retain energy and translation tradeoffs.

## Execution

Require formatting, strict targeted Clippy and the prior MUSL
build. On REANA run independent Rust and reader controls including
face selection, changed rows, archive identity, interval alignment,
regional closure and interaction. Each gets one CPU and 3 GiB.
After controls pass submit all twelve cases concurrently, one
workflow per grid, native step and mask. Each gets four CPUs,
four Rayon threads and 16 GiB. Keep ancillary libraries and the
test harness at one thread. Use one independent reduction workflow
with one CPU and 3 GiB. Bound commands at 600 s. Retain all
outcomes. No full crossing or long qualification runs.

## Auxiliary origin before releasing cases

Source inspection during the controls showed that the actual
auxiliary origin integrates the volume-averaged gas velocity at
both stages. The paired files preserve the accepted gas and both
magnetic potentials but omit that origin and the predictor gas.
The reconstruction from the nominal velocity alone cannot certify
the original auxiliary state. Before releasing any masked interval,
use the short native Drift prefix for every input, as allowed above.
Recover the archived input and independently demand the entire
paired frame from the native gas plus the saved Local state. Record
both origins and use the native one even when the nominal difference
is small. Replay no masked history. Retain the initial controls and
require a further control of this exact-prefix path on the final
executable before the twelve cases. No outcome or limit changes.
