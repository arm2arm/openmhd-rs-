# Does the expanding sheet still heat early when neighbours share the compression?

Registered on 29 December 2026 before any evolution with this pressure at 32 or more layers. The
[six gas collisions](../../collision/strain/velocity/RESULTS.md) released this pressure for the sheet.

Two questions are open in the [expanding sheet](../RESULTS.md):

1. The local pressure heats the gas long before the cold fold. On 16, 32, 64 and 128 layers the excess over the reversible run is
   63.89%, 27.18%, 8.95% and 2.49%. How much remains when only the compression beyond that of the neighbours dissipates?
2. After the fold no sample on [shared physical intervals](../refine/WIDTHS.md) allows an ideal gas shock. Does this pressure change that?

## Method

Everything stays as in the [refinement runs](../refine/PROTOCOL.md) except the dissipative pressure: initial data, units, gravity, drift and
kick factors, gas inertia, fixed particle labels, the 0.8 relaxation of gas trials, the limit of 5 × 10⁻¹³ and 32 trials.
The new pressure is the [strain law](../../collision/strain/PROTOCOL.md) with [closing speeds from the velocities](../../collision/strain/velocity/PROTOCOL.md).
For layer i with widths h₀ and h₁, mean width h̄ and face velocities q:

    vᵢ = ½[(q₀ᵢ + q₁ᵢ) − (q₀ᵢ₊₁ + q₁ᵢ₊₁)]   if h₀ᵢ > h₁ᵢ, otherwise 0
    wᵢ = vᵢ − h̄ᵢ min(vᵢ₋₁/h̄ᵢ₋₁, vᵢ/h̄ᵢ, vᵢ₊₁/h̄ᵢ₊₁)

The quadratic pressure uses wᵢ in place of vᵢ. Work and heat use the full width change, as before. The velocities are canonical,
as the drift factor is the exact comoving one. The stencil is periodic. It does not know about the particles.

If the solver stops, it prints its trials. The change shares code with the older commands, whose output must not change.

## Runs

One locked offline Linux release build, 16 codegen units, LTO off, formatting and strict Clippy. On REANA with one CPU and one thread each:

- **Controls:** all 39 Rust tests of the material code, five reader tests, and one archived run of each older command (`stream`, `relaxed`,
  `refine smooth`, `paired`, `strain-velocity-collision`). The five outputs must have their archived SHA-256.
- **To a = 0.399 (END = 98), before the fold:** 16, 32, 64 and 128 layers with clock 384, and 128 layers with clock 768.
- **To a = 0.461 (END = 128), then a = 0.625 (END = 192):** 64 layers with clock 384, 128 layers with clocks 384 and 768.

These are the grids and clocks that already have a reversible and a local-law reference. Each group starts after the previous one passed.
A failed run or check stops the series and stays on record. Nothing is retuned.

    timeout 1800 ./solver strain N CLOCK END
    python3 -B strain.py rows --through END

## Checks

The [reader](strain.py) recomputes the pressure from the recorded widths and applies all [stream checks](../stream.py) with their
original limits: gas order, masses, both force quadratures, impulses, local work, energy, momentum, reflection and entropy.
The start must match the reversible run byte for byte, and each longer run must contain the shorter one. These engineering checks alone decide
whether a group passes.

## Measurements

- **Early heating at END = 98:** gas internal energy over that of the reversible run with the same grid and clock, minus one, for the new and
  the local law. Also the central density and pressure, mean log K and the change with grid and clock.
- **After the fold:** the [two-sided jump screen](../jump/PROTOCOL.md) at every epoch on the native layers, and on the four shared
  physical intervals of the original 64-layer run. Report all counts, also after the particle reversal, and the entropy gap minus that of the local law.
- **Oscillation:** the pressure variation around the period divided by that of a single peak. It is 1 without extra extrema. The collision
  showed that this law lets the pressure oscillate behind a shock.

## How to read the outcome

There is no accuracy threshold. These rules are fixed now:

- Early heating counts as a property of the pressure law, not of the gas, to the extent that it differs between the two laws on the same grid.
- The gas shock stays **unresolved** unless the shared physical intervals allow a jump on both sides at the same epoch on both clocks. Overlap on
  native layers alone does not count, because [each grid chooses its own layers there](../paired/RESULTS.md).
- An allowed jump is necessary for a shock but does not prove one. No outcome qualifies a three-dimensional box.

## Seen before registration

Two unit tests advance 64 and 128 layers by one step. There the new law gave less than 5% of the local heat. One 16-layer run to END = 98
was made to test the reader's balance checks. Its excess heat was not evaluated. The full comparison was tested with archived local-law data.
