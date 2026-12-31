# Rotating magnetic cloud with isolated gravity

28 December 2026 · [Issue 492](https://github.com/arm2arm/openmhd-rs-/issues/492) · [Earlier slab](ISSUE_15.md)

**The 32³ magnetic cloud reached 3.591 times the mean density.**
It crossed 3.3 on step 54 of 64. The 16³ peak was 3.310 and the
8³ peak was 2.566. All 20 projected histories retained positive
pressure and passed the energy and entropy limits set before the
runs. No gas flowed outward through the polar faces of the core.

**Keep the issue open.** The experiment makes the gas energy gain
match the potential energy released by the mass flow. It does so
by rescaling the closing gravity kick across the entire box. This
changes the infall and the spin. The calculation has no independent
converged cloud reference.

## Common endpoint on three grids

Positive rotation, vertical Bz = 1/8, 64 global steps to t = 1/8
in code units. The initial density contrast already varies across
the meshes. The first two numeric columns divide the maximum cell
density by the contemporaneous box mean, first at initialization
and then over all saved frames.

Mass, specific angular momentum j and magnetic energy refer to the
fixed central cube. Polar loss is the outward mass through its two
z faces. D measures the change in the sum of absolute gravitational
impulses on the same states. The [full report](blob-surface/isolated/projected/RESULTS.md)
gives the energy, entropy and magnetic divergence measurements,
the clock comparison and reproduction commands.

<!-- replay: python3 blob-surface/isolated/projected/tables.py cloud -->

| Grid | Initial | Peak | Δ mass | Δ j | Δ magnetic energy | Polar loss | D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | 2.2684 | 2.5664 | +13.140% | +3.889% | +22.297% | 0 | 25.79% |
| 16³ | 2.6600 | 3.3097 | +17.993% | +8.186% | +29.204% | 0 | 12.30% |
| 32³ | 2.7721 | 3.5910 | +19.912% | +9.007% | +32.343% | 0 | 4.65% |

![Time histories of peak density and closing impulse for each grid](blob-surface/isolated/projected/cloud.png)

The initial gas is a smooth overdensity with differential rotation
in a unit cube. The ideal gas has γ = 5/3 and pressure 0.1 initially.
All gas including the ambient material contributes to isolated
gravity with G = 1 and fixed spline softening ε = 1/16. Gas and field
boundaries are periodic. A flux across the core is distinct from
escape from the domain.

## What the controls establish

* **Spin.** Both previously stalled tests passed on new REANA
  workflows. The [torque calculation](blob-surface/isolated/torque/RESULTS.md)
  matched all 24 original output hashes at 32 steps, then repeated
  the eight cases at 64 steps. At 16³ the guide reduced the gain in
  j by 0.23853 percentage points under the original kinetic rule.
  Magnetic tension contributed −0.19284 points, mostly through the
  polar faces. The sign reversal in the [periodic gravity test](blob-surface/field/RESULTS.md)
  remains a separate resolution issue.
* **Energy.** The [kinetic and signed face rules](blob-surface/isolated/RESULTS.md)
  each failed a different check. In a centered reference calculation
  the force mismatch at the periodic seam accounted for 99.66% of the
  excess kinetic work on the 16³ magnetic face-work histories.
  [Changing only the closing impulses of opposite boundary cells](blob-surface/isolated/projected/BOUNDARY.md)
  could not supply the correction on 204 of 256 archived steps.
  A [30 December opening-kick experiment](blob-surface/isolated/projected/opening/RESULTS.md)
  halved the opposing normal impulse at each seam and recomputed
  mass transport. All 256 resulting single steps had enough closing
  capacity. The [live 8³ pilot](blob-surface/isolated/projected/opening/live/RESULTS.md)
  then completed all four 32-step histories. Its largest joint energy
  error was below 9.57 × 10⁻¹⁴. The magnetic case still changed
  23.01% of the summed gravitational impulse magnitude. The limited
  shared-face divergence RMS rose from 0.001855 under the global
  correction to 0.002245 in this pilot.
* **Boundary force.** The [periodic gas stencil experiment](blob-surface/isolated/projected/stencil/RESULTS.md)
  matched the opening boundary force to the isolated potential
  differences and minimized the remaining change at closing.
  All eight 8³ and 16³ runs passed the registered energy and
  entropy checks. The 16³ guide reached 3.425 times the mean
  density with a 9.24% impulse change. At 8³ the relative boundary
  mismatch over both kicks grew from 0.277 to 0.351 compared with
  the half reduction. This rule remains experimental. It has no
  third resolution or independent reference.
* **Opening fraction.** On 8³, a nine-point scan around the half reduction
  with the centered closing projection passed all 36 histories. The smallest
  combined opening and closing seam mismatch occurred at 7/16 rather than
  1/2: the normalized ratio fell from 0.27735 to 0.25062. The
  [16³ confirmation](blob-surface/isolated/projected/joint/fine/RESULTS.md)
  preserved that ordering: ratio 0.44844 at 7/16 versus 0.51644 at 1/2.
  Both fractions reached 3.4246 times the mean density with the guide field
  and had zero polar outward flux. The force still changed by about 9.2%
  of the raw impulse at 16³, and no 32³ run is registered. See
  [joint seam](blob-surface/isolated/projected/joint/RESULTS.md).
* **Remaining physics.** The [5× slab trials](../m4/magnetic-collapse/README.md)
  still fail positivity. The [published rotation rate and softening](../../docs/MHD_METHOD_COMPARISON.md#a-separate-constraint-on-gravity)
  require clarification. This independent adiabatic cloud does not use
  the paper's barotropic law. The [cold sphere requirement](../../docs/galaxy/GRAVITY_PARTICLES_SPEC.md)
  is also separate. Its [one-dimensional reference](collapse-radial/resolution/RESULTS.md)
  is qualified only at ε = 0.025 without a field. The three-dimensional
  comparison remains open.
