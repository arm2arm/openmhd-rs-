# Isolate gas transport in the plane-symmetric calculation

The two [integrated-layer runs at 16³](../RESULTS.md#active-infall-with-the-integrated-layer-model)
closed the total work budget while losing central entropy. The
summed pressure fell below the minimum adiabatic bound. No local
redistribution can repair this at fixed density, momentum and energy.

Use the same [live diagnostic](INFALL.md), clock, stops, initialization,
force, softening, work partition, precision and domain at
`a211a392c7`. Change only the face policy to the solver's existing
`LimitedLinear` method. It changes the gas trace and corresponding
Riemann flux together. This is a comparator for transport at coarse
resolution. Added diffusion can heat a flow prematurely.

Run the frozen [Slurm comparison](linear.sh) with four independent
24-core teams on two nodes after the release tests. On the new build,
first require each default Drift prefix to match the corresponding
original history byte for byte. Require rejection of a checkpoint
opened with the wrong face policy. Run each limited-linear counterpart
through the same stops, then apply the same continuation and time
refinement gates. Preserve every failed attempt. The original cases
keep their previous verdicts.

Record minimum K in all planes, the minimum total thermal energy
ratio relative to the adiabatic bound, early central K, peak density,
order reversal, heating, momentum, expansion-corrected energy, timing
and restart identity. Keep a separate physical warning if any total
thermal ratio falls below one by more than 10⁻¹⁰, or if the local
minimum K decreases. No change to a public default, admission of
a long collapse, 3D force acceptance or shock accuracy follows from
this comparison.

```sh
"$EXE" --infall --threads 24 --limited-linear 16 192 0.0625 --checkpoint-steps 24 --stop-at-step 124
```
