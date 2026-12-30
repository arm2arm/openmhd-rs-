# Does the spectral gather account for the change in long binding?

Registered 30 December 2026 UTC before execution. Follow the
[short-force diagnosis](../short/RESULTS.md). Retain all [power
limits](../PROTOCOL.md) and past failures. No evolution, modified
trajectory, corrective source, force replacement or new acceptance
threshold for the physical residual.

## Data and method

Use exactly the four first-interval traces at ffab41f87 under
[short](../short/PROTOCOL.md), crossing 3 and 6 gas planes with 3 and
15 live particle planes. Use both actual kick states and the archived
midpoint momenta. Require prior hashes, gas identity across loads and
the original plane and arithmetic checks. Compare long gas self (lg)
and long gas–particle (lx) separately. Point pairs are outside this
gas binding comparison. Retain the native integrated gas self energy.

Independently project the periodic unit box onto x. The mass-weighted
plane average and the uniform transverse gas source remove all modes
with transverse wavenumber. This uses equal-area transverse tiles and
the checked plane symmetry. Use binary64 and the actual 30-node,
zero-origin mesh. In mode j with k = 2πj, linearly interpolate
exp(−ikx) from adjacent mesh nodes for a point. Average that function
over each gas interval exactly by splitting at grid knots. Let the
mass-weighted sums be G and P for gas and particles. Sum j = 1…15
with kernel

    L = −4π exp(−(0.05 k)²) / (k² sinc(k/60)⁴)

where sinc(t) = sin(t)/t. Count j < 15 twice. Keep Nyquist energy,
set its spectral gradient to zero. Use Ulg = Σ L |G|²/2 and
Ulx = Σ L Re(conj(G) P). Compare two accelerations at each boundary
on the same sources S. For a target row A use

    gS = −Σ L Re(ik conj(A) S)
    gB = −Σ L Re(conj(∂x A) S).

For a gas row with edges l,h and width w, ∂x A is the difference
of the endpoint interpolants divided by w. The width derivative
is (their mean − A)/w. Use point slopes away from CIC knots.
Check aggregate U and midpoint work for each species against each
native PART at 1e−14 absolute and projected gS against both archived
frozen-load gas cross gathers at 1e−11. Require spectral net force
within 2e−11. Measure the net force of gB and its mass-weighted RMS
departure from gS without assuming it conserves momentum.

Report instantaneous spectral and binding-gradient powers Σm qmid g
at each endpoint. Differentiate U independently under rigid translations
in direction qmid at fixed mass and width, comparing to −Σm qmid gB
within 1e−11. Use centered differences at h = 2e−6 and h/2 with
2D(h/2) − D(h) for first-order errors at gas edge knots. Reject
particle knot crossings in this derivative. This is a virtual
translation of the sampled rows, with no change to the accepted path.

## Finite account

Use a straight interpolation of the observed masses, widths, centroid
and point coordinates (nearest periodic images) between endpoints.
It specifies how to attribute a finite difference, without claiming
intermediate hydrodynamic states. Integrate the analytic derivatives
of U along this chord, breaking at every CIC knot crossing of edges
and points. Use Gauss–Legendre orders four and eight. Require each
component change under refinement and the sum versus ΔU within 1e−14.
Report instantaneous chord rates per unit drift too. With t the mean
scale factor, K the native half-kick factors, and W(g) = Σ K Σm qmid g,
split the signed residual into

* gather difference W(gS) − W(gB)
* kinematics W(gB) − t Σ mean(m gB) Δx
* change of the gradient along the chord t (ΔU_translation + Σ mean(m gB) Δx)
* t ΔU_mass and t ΔU_width.

The means in this split average endpoint products. Kinematics includes
the clock weighting and the difference between fluid and centroid
displacements. Report gas and particle translation separately. Require
closure to the archived component residual within 1e−14. Compare all
signed terms and the change with particle load. A small net residual
or a large signed fraction alone cannot justify changing the solver.

## Execution

Use only the Python standard library. Before release verify parent
receipts and run the independent manufactured controls in separate
concurrent REANA workflows. Require one passing method per receipt.
Release all four independent reductions concurrently after preflight.
Each job has one CPU and thread, 1 GiB memory and a 300 s timeout.
Limit each case to 256 evaluations of the planar system (15 modes,
at most 21 rows per mode) including derivative checks, plus four
fixed-load gathers. Count the calls. Stop on failed checks or bounds,
preserve failures. No Rust changes, new gravity runs or larger ladders.
