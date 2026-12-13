# Does fixed comoving softening bias the growth of the cold mode?

Register before evolving the scale comparison. The existing controls
measure growth against an unsoftened continuum reference. A shortfall
of about 0.14% at 32³ survives timestep and PM refinement. One possible
cause is using a fixed comoving spline length of 1/16 of the box.

## Prediction from the force law

This is an explanatory calculation motivated by the [previous data](RESULTS.md).
It does not replace the registered two-component reference. For a
continuum density mode, neglecting pressure and PM discretization, the
spline multiplies the gravity term by

$$W(k)=\int_0^1 \mathrm{sinc}(k R x)\,dM(x),\quad
R=2.8\epsilon,\quad k=2\pi,\quad \mathrm{sinc}(u)=\sin(u)/u.$$

Here $x=r/R$. Differentiating the enclosed mass in
[the short force](../../../crates/cosmology/src/split.rs) gives
$M'(x)=32x^2(1-6x^2+6x^3)$ below one half and $64x^2(1-x)^3$ above.
The [calculation](softening.py) integrates the sinc series using the
exact polynomial moments. In an Einstein–de Sitter box the two power
law indices are $p_\pm=(-1\pm\sqrt{1+24W})/4$. Combine them so both
the density contrast and its derivative in log scale factor start at one.
The three predicted changes relative to unsoftened pressureless growth
are printed by `python3 softening.py --predict`. At ε = 1/16 the expected
change is −0.13888%. At ε = 1/32 it is roughly one quarter as large.

## Acceptance and stops

Use source `b6d8eb52f5` and the [original protocol](README.md), including
its original unsoftened two-fluid comparison. Before starting any cases
require formatting, strict Clippy and the release unit checks, including
mismatched softening rejection on restart. Keep one eight-thread REANA
workflow per case and the original failure stops.

1. Repeat the 8³ static offset run at PM 32³ with the default and the
   16³ cold case at PM 128³ with explicit ε = 1/16. Check the original
   bounds, require identical CSV histories to the archived runs, and
   require one-thread midpoint restarts to reproduce the prior eight-thread
   final checkpoint and subsequent samples.
2. Repeat the 32³ PM 128³ control with explicit ε = 1/16. Require the
   same CSV match. For both 16³ and 32³ cold cases use PM 128³ and
   eight log intervals. Reduce ε to 1/32 and 1/64 separately. At 32³
   also halve the timestep with ε = 1/32. Keep θ = 0. Require the
   original phase, positivity, energy bookkeeping and 2% growth bounds,
   a change below 0.1% for the timestep comparison, and a successful
   one-thread restart at 16³ with ε = 1/32.
3. For the hypothesis to receive support at 32³, the absolute growth
   error against the original reference must decrease in **both**
   components from ε = 1/16 to 1/32. Report the residual against the
   pressureless prediction, the 16³ sensitivity and the smaller ε result
   without assuming monotonic improvement. One mode cannot set a
   production softening, resolve halo convergence or qualify small-scale
   forces. Keep the two 64³ matched dark matter failures separate.
