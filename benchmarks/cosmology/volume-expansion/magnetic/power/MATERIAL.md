# Flux through approximate material strips

Additional reader registered 29 December 2026 UTC, before any new
evolution. The [power control](PROTOCOL.md) measures a Fourier mode and
flux through mesh cells. To distinguish these from a material surface,
also integrate the physical magnetic flux through twelve equal initial
xz strips in the unit periodic cube from x = 1/48 + j/12 to the next
such edge. Include the wrapped strip. Average uniformly over y.
For each guide or gauge case predict each material edge independently
from the initial continuous velocity,

    X(x,T) = x − 0.06 sin(2πx) T,    T = 1/1024.

This is first order in the short drift. It ignores accelerations and
higher-order advection, so the flux errors include an O(T²) trajectory
error. Use physical B_y = Bc,y/a² on each actual final box, physical
xz area a² times the comoving intersection area and the transverse
sampling weights. Integrate exactly for the piecewise constant output.
Use fractional errors against initial Bguide/12. For a null comparison
use a spatially uniform final Bc,y on the same displaced strips.
Report the RMS and largest absolute error and the RMS divided by the
uniform-field error. Require total fractional flux within 1e−10 and
complete coverage of each strip within 1e−11 in comoving units. Look
for a smaller RMS than the uniform prediction and a decrease from
n = 12 to 24 for each long guide cadence. Report failures, without
introducing a new C2 acceptance criterion.

Run the additional reader tests individually and concurrently on REANA
with one CPU, one thread and 1 GiB, staging material.py, power.py and
test_material.py. Use `python3 -B test_material.py Material.test_NAME -v`.
Require the power controls and the new tests before replay. Run
`python3 -B material.py rows` on the same archived outputs.
