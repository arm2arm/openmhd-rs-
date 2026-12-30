# Does the periodic return field limit damped shock accuracy?

Registered against `9c129b535` before any new runs. The [upstream
damping study](../../DAMPING.md) already finds smaller pressure bias
and transverse speed at finer resolution. A signed mean can hide cell
errors. The [undamped ladder](../README.md) also found sensitivity to
the periodic box. Separate a change of initial field at fixed gas and
mesh from a change of box. This is a short test of the carried-field
solver, with no change to defaults or acceptance limits.

## Inputs and controls

Use the [original protocol](../PROTOCOL.md) in dimensionless f64 units
with μ₀ = 1, γ = 5/3, density 1, gas pressure 0.6, speeds ±1 and B = 0.8
along z in the incident streams at the central shock. Keep the 8³
jittered tile, h = 6/N, transverse dimensions 8h × 8h, flowing sites,
periodic boundaries, gravity 10⁻¹², Courant number 0.30 and four gas
substeps per outer interval. Use the existing damping (velocity strength
1 and potential strength 0.03), heat and the **enabled** production
stability watch. A stop at local magnetic/gas pressure ratio above 1
is a failure to reach the endpoint. Keep its log, discard the rejected
step and never count it as a pass.

1. At N = 96, 144, 192 use width 6 and the original abrupt field
   reversal 1.5 away on either side. Run the same initial gas, ordering
   and sites separately with a rotating reversal. Verify paired initial
   gas hashes. The field around the shock is unchanged.
2. With the abrupt reversal only, use width 9 at N = 96 and 192,
   3N/2 cells along x. This also moves the far velocity jump. It
   checks sensitivity to the periodic setup, without identifying a
   cause by itself.
3. If any of these eight cases hits the production watch, repeat the
   paired width-six ladder with B = 0.4 as a separate guarded control.
   Recompute its jump conditions and reference pressure. Keep the
   original strength and weaker results distinct. No guarded stop
   can be reclassified by the outcome of a different run.

Use x relative to the centre, z = |x|, q = 1.5, d = 0.375 and k = π/(2d).
For z ≤ q−d use Ay = Bx, Az = 0 (here Bx denotes B times x).
For z ≥ q+d use Ay = sign(x) B(2q−z), Az = −2B/k. In between, for
θ = k(z−q+d) use

    Ay = sign(x) B (q−d + sin(θ)/k)
    Az = B (cos(θ) − 1)/k

Ax = 0 throughout. The continuum field in the layer is
(0, sign(x) B sin θ, B cos θ). This continuous, periodic potential
gives zero mean field and constant magnitude. The planar magnetic
normal stress B²/2 is exactly flat as for the abrupt reversal. The
rotation adds a transverse component far from the shock. The comparison
cannot identify a unique numerical mechanism or prescribe a general
shock fix.

## Decisions and measurements

Require the perpendicular jump fluxes, analytic rotating-field
derivative and exact pressure balance, heated energy and damping
stability-stop controls to pass first on the same release executable.
Run ready cases concurrently, one REANA workflow each, 4 CPUs,
4 GiB, four Rayon threads and one test and BLAS thread. Keep the
existing 5% N = 96 damped regression and ±0.00005 agreement with
the [merged test](../integration/rows/damped.txt) for the standard
B = 0.8 case if it reaches the endpoint. All historical failures stand.

* Record whole-box mass, momentum, gas plus deferred plus magnetic
  energy, minima of density and pressure, failed and linear fits and
  both independent divergence measures from the original protocol.
  Require finite positive density and pressure, no failed fits and
  endpoint budget errors ≤ 10⁻¹⁰ in the same normalization.
* Without clipping the trajectory, sample initially, after 0.125,
  0.30 and 0.45 at the first completed outer step, and at exactly
  0.60. In |z−q| < 0.5 around each return (q = width/4), measure
  volume-weighted signed and absolute magnetic normal-stress errors
  relative to B²/2, plus mean absolute fractional gas-pressure change
  and RMS normal speed error relative to unit incident speed.
  Compare initial fitted stress and the first gas response. Later
  the layer moves through a fixed window.
* At the last three samples, use the same volume-weighted primary
  [0,0.6), core [0,0.3), shoulder [0.3,0.6) and outer [0.6,0.8)
  windows in z/(s t). Record signed relative bias, mean absolute
  relative cell error and RMS relative error in density, pressure,
  Bz, Bz/(B ρ), entropy proxy p/ρ^γ and total normal momentum flux
  ρ vx² + p + |B|²/2 − Bx². The exact downstream gas is at rest.
  Also measure RMS transverse velocity and the largest sampled local
  ratio of magnetic to gas pressure over the whole box.
* Call an error decreasing only if it falls in magnitude on **every**
  refinement of that complete series. Report bias and mean absolute
  error separately. No fitted smooth order. At N = 192 flag a shift
  in signed pressure or Bz bias at 0.005 (0.5 percentage point)
  between paired returns or widths. Report all differences, including
  earlier times and outer windows. This flag is a diagnostic only.
