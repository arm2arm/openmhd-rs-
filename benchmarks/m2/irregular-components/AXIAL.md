# Is there a three-cap witness with a z-only potential trace?

## Protocol of 20 December 2026 UTC

The two original periodic potentials have $A_x=A_y=0$. A correction
of the form $F=(0,0,f)$ on each shared polygon gives zero z component
in $S_f n_f\times F$ identically. The [component audit](README.md)
showed that the earlier two-cap witnesses lost all four linear passes
when the x and y magnetic components were held fixed and the physical
z value was restored. Can a fresh, **z-only trace** meet all three
original 8³ cubic caps on the saved 16³ fields, preserving that
constant and the original physical L1 budget?

Use the [three-cap protocol](../irregular-nonlinear/PROTOCOL.md) and
its binary64 code units, signed flux and mean checks, reference
integration allowances, full native limiter, target, controls, solver
options and one zero start per family. No EOS or time integration
enters. Project each optimizer input and gradient onto the allowed
trace component. Require both excluded components to be zero in
every saved trace, and the original and delivered $B_z=0.4$ words
to be identical in all cells. Compare directional derivatives on
the restricted subspace and test false constant and altered trace
rejection before launching. Rebuild the field and the three RMS
values independently from the archived trace and the native output.

Stop after these two cases, including on failure. One unsuccessful
search cannot prove infeasibility. A successful construction would
still use the independently integrated field in the objective and
one scalar per face. It would establish neither a reconstruction
from cell potentials nor a change in the registered spatial verdict.
No tuning, additional resolution or change to a physical solver.
