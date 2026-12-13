# Adaptive gas and live particles in a nonexpanding box

Registered 13 December 2026 UTC for #13 and #15. This is a short
coupling diagnostic. It does not qualify cosmological collapse.

Use the [adaptive gravity example](../../../crates/cosmology/examples/adaptive-gravity.rs)
with the [irregular periodic MHD initial state](README.md), binary64,
γ = 5/3, G = 1, fixed scale factor 1 and four gravity intervals of
2⁻²⁰ in code units. Use 64 live particles of mass 1/16 at rest, with
each coordinate x = (j + 1/4)/4 shifted by −0.04 sin(2πx).
For each PM evaluation place one mass carrier per gas cell at its
actual centroid. Rebuild the input in owner order after any edits.
Use a periodic 8³ Poisson mesh with matched cloud-in-cell deposit and
gather and no tree force. Both species take opening and closing half
kicks from the same field. Drift collisionless particles once between
kicks. The gas advances on the regularized moving mesh with local
steps. A failed trial must not publish the particle updates.

After a locked release build and the example kick test, run five
independent REANA workflows using [run_case.py](run_case.py) with
four threads, 5 GiB and one BLAS thread. Use the same caller policy
and output order as the adaptive controls.

* `mixed` alternates insertion and removal at the start of each
  synchronized window, with two gas clocks.
* `resume` restarts both species after the second window. Compare
  all output bytes, including the state digest at each window.
* `equal` uses identical edits and one hydro clock.
* `fixed` keeps 64 moving cells with two clocks and active gravity.
* `off` uses zero acceleration on both species with edits and two
  clocks. Evaluate the PM energy for diagnosis only.

Require the expected cell counts, 64 live particles, two kick calls
per interval, a positive gas pressure, actual mixed flux exchanges
in the two-clock cases, GCL ≤1e−12, projection and mean field errors
≤1e−9. At every edit and step check each species mass, combined
momentum, gas energy minus reported kick work and collisionless
kinetic energy minus independent mean-velocity work to 1e−10 in unit
box scales. Require nonzero particle motion and gas work when gravity
is on and no kick work when off. Check equal-clock agreement of the
integrated state within 1e−9. Report the PM energy jump for every
edit using both the deposited energy and the estimate with the
assignment diagonal removed. These jumps are measured separately
from mechanical work. No tolerance for a physical collapse or
gravitational energy qualification is inferred from this diagnostic.
