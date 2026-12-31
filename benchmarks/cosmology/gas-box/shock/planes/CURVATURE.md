# Control for smooth compression

Registered on 29 December 2026 after the eight [cold runs](COLD.md).
All eight finish. At 64 layers the strain law still heats smooth gas
51.36% above compression at a=0.9 on both clocks. Its 128-layer
value is 3.16%. The front lies too far out, by 56.53% at 64 and
27.31% at 128 at a=1.2. The failed series stops.

Test **only** the source of the remaining early dissipation at the
same and smaller sizes. The minimum over neighbours leaves a residual
proportional to the first derivative of the positive compression rate
even in smooth gas. Take the positive excess over the mean of the
two neighbouring rates instead. For linearly varying rates in the
uniform gas mass coordinate this gives zero, and it retains the full
stress at a single-cell spike. No switches based on epoch or strength.
Report front position and jump because under-damping is possible.

Keep all other settings, controls, measurements, limits and failure
rules of COLD.md. On one new release build first run all four Rust
methods and require the previous local and strain 64/1 outputs
to be byte-identical. On success run `plane-work curvature N RATE`
at (32,1), (64,1), (64,2), stopping there. One REANA workflow each,
1 thread, 1 CPU, 2 GiB and 1800 seconds, concurrent within phase.
Check all comparable limits including refinement 32 to 64 and
agreement of the two 64 clocks. No larger runs. A lower excess by
itself will not validate this method.
