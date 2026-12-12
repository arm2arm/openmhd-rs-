# C03 recovery experiments, 12 December 2026 UTC

These runs test new methods against the [registered physical limits](freeze_v1.json).
Keep the original [failed verdicts](RESULTS.md). No change to benchmark initial
conditions, cap, target, ladder, boost, units or equation of state is permitted.

## Short controls

Use the [verified full HLLD executable](HLLD_CONTROL.md) from 90a45ad6 with
the fixed and rigid-rest vortex and blast. Run the full 8³ cases and first
four steps of each 64³ case on REANA. Record all predictor and corrector
minima, projection and geometry residuals, conservation and wall time.
These are independent cost and stability diagnostics. A stopped prefix
cannot pass the endpoint criteria. Each case has a separate workflow.

## Cartesian adaptive HLLD candidate

Use `--projected-initial-v1 --cartesian-adaptive-hlld-v1` with
`--features moving-mesh/large-geometry-budget`. The two-step controls missed
late failures. The full 8³ blast in each frame and the rigid-rest 8³ vortex
lost pressure under full HLLD. The 64³ prefixes hit a build capacity limit.
Keep both failures as evidence. First preflight this replacement and repeat
the small stability controls. Test both 8³, 16³ and 32³ advection ladders and
the two boosts of each fixed 16³ case. Check 16³ and 32³ blast and vortex
staging in both frames before escalating to 64³.

At each oriented face, integrate the degree-eight polynomial that matches
nine consecutive cell averages along the normal. Its value at the face is
the transverse average. Use the reflected stencil for the opposite state.
Reconstruct all eight conserved and magnetic channels. Weight this trace
by the smallest smoothness weight across all nine adjacent pairs of the
ten-cell union. The sensor is the maximum of the relative density and
pressure jumps, the component velocity jump divided by sqrt(min P/min rho)
and the component field jump divided by sqrt(min P). Clip 2 minus 32 times
this sensor to [0,1]. Use the compact trace for the remaining weight.

Let r be the smallest pressure ratio across faces incident on either owner.
Clip 4r−1 and 8r−1 to [0,1] to obtain the high-order primitive trace fraction
and HLLD flux fraction respectively. Complement with limited linear traces
and HLL. If either conserved trace is inadmissible use both limited traces.
The thresholds are experimental method parameters. They apply to every
fixture and frame. No pressure floor, entropy injection, or oracle field is
used. GCL, curl, gauge, projection and timestep are unchanged. Compute one
oriented Riemann flux per face. The new reconstruction is restricted to
regular cubes. It makes no claim about general moving Voronoi stencils.
