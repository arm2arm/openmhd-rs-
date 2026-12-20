# Which increments change the W40 potential mode?

20 December 2026 UTC. Register before numerics on `383545f5`.
Use only the six [archived trajectories](../../../../tests/reference/m2c_oblique_wave/b01-advective-w40-20261215/README.md)
and their [signed stages](../cleaning/ADVECTIVE.md) from 39 T/128
through 40 T/128. Keep the two 8³ waves, three frames, full accepted
clocks, periodic unit box, binary64, γ = 5/3 and unit permeability.
This is a local attribution along the measured solution. Do not edit
the fields, drop a source, solve again or infer a whole-period result.

## Checks before attribution

1. Replay the W40 advective and origin archives, original gauge and
   cleaning identities and existing controls. Check the original
   recorder and native hashes after the registered identity substitutions,
   both checkpoints, predicted states and signed rate stream. Retain all
   1,540 intervals including the short intervals in the 257-step paths.
2. Check both stage owners, clocks and lifted auxiliary origins,
   actual old and predictor gas means, positive volumes, centroid
   reference and full signed cell updates. Keep the registered
   2e−13 component tolerance on raw rates and both updates and 2e−11
   on reference and modal comparisons. Retain actual residuals.
   Distinguish dropped and doubled predictor corrections. Stop on a
   failed control. Do not treat an insensitive control as evidence.
3. Before reading the six streams, test analytic amplitudes, signs,
   unequal moving weights, uniform shifts, branch crossing, zero
   changes, cancellation and corrupt clocks and terms. Run one Slurm
   CPU and 2 GiB per case with at most two workers.

## Endpoint projection

Use the [original orientation](../diagnose_harmonic.py)
$z(X)=X\cdot E_2+iX\cdot E_1$. Let $r_i=z(A_{*,i})$ where $A_*$
is the analytic **point** potential at a cell's instantaneous volume
centroid, using the physical time and the boost-corrected coordinates.
Define a linear functional
$L(v,r)X=\sum_i v_i(z(X_i)-\bar z)\overline{(r_i-\bar r)}
/\sum_i v_i|r_i-\bar r|^2$, centering each quantity by its own
volume-weighted mean. Verify against independent scalar summation.
Keep the reference normalization and the zero response to a constant
for every snapshot. This is potential gain in this particular gauge.

For endpoints 0 and 1 let $c_j=L_j A_j$. Decompose the complex
difference exactly into $L_1(A_1-A_0)+(L_1-L_0)A_0$. Project both
signed Heun stages with $L_1$. Each rate contributes $dt/2$ times
its projection. The OLD screened increment gets half weight, STAR
gets unit weight. Split the recorded guide source into
$(u-v_{\rm ref})\times G$ and the remaining scalar gradient using
the recorded auxiliary velocity and registered reference velocity.
Keep distortion, electromotive and transport contributions separate.
Check each sum against the given raw rate and both predictor and
accepted updates. Keep the pointwise update residual as a separate
projected term.

For the functional change evaluate $L$ on $A_0$ with old and new
volumes and old and new boost-corrected positions at the old reference
time. Split the volume and centroid effects by averaging the marginal
difference in both orders. Then advance the analytic reference time
at the new position and volume. This last contribution vanishes for
the standing wave. Verify the travelling reference rotates by exactly
$2\pi\sqrt{14}\,(t_1-t_0)$ within the replay tolerance.

## Finite gain and phase differences

For a complex contribution $d$ to $c_1-c_0$, use
$\Re[\overline{(c_0+c_1)}d]/(|c_0|+|c_1|)$ for its signed gain
change. Attribute continuous phase by
$\Im[d\,\log(c_1/c_0)/(c_1-c_0)]$, integrating the phase derivative
on the segment between observations. At zero change use the limit
$\Im(d/c_0)$. Require $|c_1-c_0|<|c_0|/2$ before this phase
attribution. Otherwise report the complex change alone for the path.
Check closure per interval and for the entire window to 2e−11,
including the direct endpoint gain and phase modulo $2\pi$.
Report signed contributions, cancellations and differences among
frames without matching individual ticks across unequal clocks.
The assignment depends on the specified projection and allocation
of interactions. It cannot predict a trajectory with a term removed.
