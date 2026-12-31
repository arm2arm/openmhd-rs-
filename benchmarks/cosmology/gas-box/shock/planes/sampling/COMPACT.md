# Independent control for the width of the viscous layer

Registered 29 December 2026 after f7dca02a5. In the first scored
epoch on 64 intervals the staggered restriction of the 4096 reference
has a 10% to 90% rise of 0.05551 in mass and radius error +26.72%.
The curvature run gives 0.06424 and +47.82%. It slows inflow one
interval farther out. The 2048 projection gives 0.05568 and +26.50%.
This supports testing less quadratic pressure in sharp compressions
at fixed mass resolution. The reference itself has a finite shock
width and the projections discard subcell information. No correction
to the front measure or denominator is allowed.

## A single coefficient fixed by a compact model

For a steady, cold planar shock let j denote mass flux, V specific
volume and z = (V₀ − V)/(V₀ − V₁). Momentum and energy flux give total
stress j²(V₀ − V) and specific internal energy j²(V₀ − V)²/2. With
V₁/V₀ = (γ − 1)/(γ + 1), subtracting ideal gas pressure leaves

    q = ρ (Δu)² (γ + 1) z(1 − z)/2

where Δu = j(V₀ − V₁) is the full speed drop. For quadratic viscosity
q = C ρ (Δu)² (dz/di)² in layer index i this gives a continuous
transition length π √(2C/(γ + 1)). Specify two intervals for that
length, the minimum spanning both neighbours of a stress maximum.
Thus C = 2(γ + 1)/π². There is no fit to the measured displacement.
The actual operator also subtracts smooth compression, integrates
pressure over a finite drift and evolves in gravity and expansion.
The steady calculation sets a scale only. It cannot predict the
width or absence of ringing in this control.

Use the same [cold equations](../COLD.md) and [curvature subtraction](../CURVATURE.md),
multiplying only the excess speed by √C before squaring it. The same
pressure enters both opposed impulses and local internal work.
No change to the original three laws. No recalibration after seeing
results. Retain all original positive pressure, entropy, step, energy,
momentum, clock, profile, front, jump and refinement requirements and
the stricter front mass bounds. Record the original 10% to 90% width
and post-shock velocity variation (sum of successive absolute changes
in inward cell speeds with centres inside the reference mass, divided
by peak speed) as additional diagnostics only. Compare the latter to
the curvature controls since less damping may worsen oscillations.

## Bound

One locked offline Linux release with the previous build settings.
Run format and strict example Clippy first. Run the four original
methods and a coefficient and compression work control. Also require
bitwise reproduction of local, strain and curvature 64/1. Then and
only then run `timeout 1800 ./solver compact N RATE` for (32,1),
(64,1), (64,2), independently of the stopped curvature series.
Every case has its own REANA workflow with one CPU, one thread and
2 GiB. Submit each phase concurrently. Stop after these three cases
regardless of outcome. This tests one-dimensional spatial dissipation
only. No larger or 3D runs, post-hoc passes or edits to old verdicts.
