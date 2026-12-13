# First crossing of a periodic sheet

Registered for the `crossing` example at `1599d3d4b3`, 13 December 2026.
Use the [joint 3D control](README.md) with its unit cube, equal numbers
of gas cells and dark matter particles, G = H₀ = 1, Einstein–de Sitter
background, γ = 5/3, 16% gas, no field, fixed comoving gas sites and
one synchronized clock. Gravity uses the 64³ compensated TSC mesh with
ε = 1/16 and the fully opened short-range tree. Each point has a live
three-dimensional state even though the wave is plane symmetric.

## Initial conditions and analytic comparison

Adapt the pre-crossing relations in [Springel (2010), §9.2, equations
127–129](https://arxiv.org/pdf/0901.4107#page=58). This project uses its
own epoch, temperature, two-component mass fractions and resolution.
For a uniform initial mass label u and D = a / 0.4 take

    s(u) = −D sin(2π(u−1/2))/(2π)
    x(u) = u + s(u)
    q(u) = a v_pec = √a s(u).

The cold map first folds in the continuum at a = 0.4. Invert it at gas
faces at a₀ = 0.25, when it is strictly monotone. Set cell density
by the enclosed mass and momentum by the integral of q in u. Initialize
a uniform gas entropy proxy K = P/ρ^γ with supercomoving sound speed
0.018 at mean density. The formula uses cell-average density. It
does not add the unresolved velocity variance to the gas pressure.
Particles start on the displaced integer-index lattice. Evolve to
a = 0.625. The post-crossing solution has no analytic dust reference.

## Measurements and stopping conditions

After release preflight run four REANA workflows at 8³ and 16³ per
component with 192 and 384 steps each. Use eight CPUs and 10 GiB per
workflow. On both coarse-clock runs resume the midpoint checkpoint
on one thread and verify the same final bytes and subsequent samples.
Use all the original positivity, zero field, CFL, mass, force, momentum,
potential, face mass, kick and energy accounting checks. Report the
uncorrected energy defect. Compare the mean x coordinate of each
particle layer and the mean gas density at each x index to independent
cold profiles at the last output a ≤ 0.3125. Require particle position
RMS < 0.1 cell widths and mean absolute density error < 10% of mean
density. This is a coarse sampling control.

For each time sample compute the signed separation of the two particle
layers immediately on either side of the centre, retaining their original
labels. Interpolate the first sign change in a. Require a reversal after
the early comparison and before the endpoint. At the final time require
a larger peak gas density than initially and a central mean K at least
5% higher than initially. The central value averages the two cells
straddling x = 1/2. Require peak density change below 3% and first
reversal shift below 0.02 in a under time refinement at each resolution.
Stop the sequence on a failure. Report the entropy change before
the cold fold and retain the spatial profiles. Entropy generation
can include diffusion. Neither a reversal nor heating alone measures
an accurate shock jump. No adaptive or magnetic claim follows.

Invoke the release executable in a fresh directory, for example

```sh
coupled-box --threads 8 crossing 16 64 192 0
```

All density, pressure, velocity and entropy columns are means over
the transverse plane in the simulation's supercomoving units. The
particle columns use initial mass labels and unwrapped x positions.

Use the corrected release `7e65652123` after the [test compilation
fix](SCALE64.md#release-test-correction). No initial data or acceptance
criterion changed.
