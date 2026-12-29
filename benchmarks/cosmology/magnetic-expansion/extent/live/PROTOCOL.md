# Does the in-place expansion source preserve the longest-side wave comparison?

Registered 27 December 2026 UTC. Require the complete [reset
comparison](../PROTOCOL.md) to pass before starting these checks.
Also require the [harmonic source repair](../../HARMONIC.md) and its
original failed control to reproduce. No additional interval,
different cell layout or fitted tolerance is introduced.

The reset experiment rebuilds after both source updates and sets the
harmonic field from the analytic guide. Here the native solver retains
its own time, rescales the stored field and potentials, and accumulates
signed work. Use the same binary64, EdS, γ = 5/3, a = 1/4 to 5/16,
unit density, P* = 0.005, axial Bc = 1/4, periodic Cartesian strips,
Heun fluxes, external log clock and [independent equation choices](../../PROTOCOL.md).
Use the longest-side correction in all nine histories. The only
change to the paired wave experiment is how the source is applied.

## Required observations

* Repeat all three [source controls](../../NATIVE.md#source-and-restart)
  with each screen. Require atomic rejection, forward and reverse
  magnetic work, scalar and field scaling, pressure preservation and
  exact continuation with the chosen correction. These are unit cubes
  where the two scale formulas coincide mathematically.
* Run the 8 × 4² homogeneous case for 16 steps. Require all previous
  uniform-state, expansion-work, divergence, solve and continuation
  checks before launching any wave.
* Run the eight nonuniform waves with the same 10⁻⁵ cell-averaged
  perturbation, 8 × 4², 16 × 4², 32 × 4² and 32 × 8², at both 2N
  and 4N steps. Keep the [per-step and endpoint limits](../PROTOCOL.md#controls-and-decision),
  including both factor-two ladders at each clock. Report time
  sensitivity and signed biases without using them to adjust a limit.

For each history save a checkpoint at the middle source–flux–source
boundary with the external scale and work. Rebuild and advance the
copy independently. At each subsequent boundary require exact
checkpoint bytes, CFL ratio and predictor and corrector solve
residuals. Match the continuation records to time, scale and work.
Record the same field extrema, normal-diagonal multiplier and true
residuals as in the paired comparison. Require the maximum absolute
change in any EXPAND value from its reset counterpart below 10⁻¹⁰.
Require the RMS field differences, normalized separately by the exact
q and Bc waveforms, below 10⁻⁸. These are the earlier native-source
limits. Preserve every negative result. Agreement on fixed,
stationary strips leaves cosmological gauge cleaning, moving sites,
coupled gravity and a matched box outside the scope of this test.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen units
after formatting and strict Clippy. Use separate concurrent REANA jobs
within each stage. Request one CPU and thread including BLAS, OpenMP,
Rayon and the test harness, with 1 GiB for Python or 2 GiB for Rust.
Stage live.py, test_live.py, extent.py, check.py, width.py, native.py
and time_split.py together. Require all six fixed_expansion controls
and every Python Live method before the homogeneous run. Save all
receipts, hashes and native output. Use the live_ prefix in place
of extent_ for the nine magnetic_expansion test names.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_live.py Live.test_live_NAME -v
python3 -B live.py rows
~~~

The final command returns 0 for agreement, 1 for a measured miss
and 2 for invalid evidence or a failed prerequisite.
