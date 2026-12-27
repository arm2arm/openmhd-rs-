# Does the shock position agree when a face spans less than 0.5%?

Registered 27 December 2026 UTC for the independent radial reference
in [#15](https://github.com/arm2arm/openmhd-rs-/issues/15). The
[previous doubling](../finer/RESULTS.md) ended with equal radii at
0.80 but different faces at 0.75 and 0.85. At all three times one
fine cell spanned more than the full comparison budget. This separate
test asks for agreement over the whole measurement interval on a
grid able to resolve the budget. Retain the original failed decisions
at every softening and the subsequent discrete pass at 0.80.

## Fixed comparison

Use the [original radial model, units and conventions](../PROTOCOL.md),
including the isolated Plummer shell integral, the finite-volume
Euler update, binary64, γ = 5/3 and no magnetic field. Only ε = 0.025
has a supported outward shock and a passing middle-epoch comparison
on the prior doubling. Use this softening alone. Repeat its primary
1,024 cells per unit radius run and add 2,048 cells per unit radius
with the same four configurations.

| Case | CFL cap | Wall radius | Ambient density |
| --- | ---: | ---: | ---: |
| Primary | 0.3 | 2 | 10⁻⁶ |
| Half cap | 0.15 | 2 | 10⁻⁶ |
| Larger domain | 0.3 | 3 | 10⁻⁶ |
| Lower ambient | 0.3 | 2 | 10⁻⁷ |

Keep the original output times. Require the previous full engineering
and discrete decisions to replay and the 1,024 primary stdout to
reproduce the old record byte for byte at both releases. Require the
same checks on initial data, clocks, forces, budgets, positivity,
file identities, and the original 0.20 prefix. Preserve the previous
full and resolved region comparisons of density, internal energy and
radial velocity below 1% at 0.80 and 1.25. Preserve the original
middle-epoch decision as a separately reported result.

For each comparison against the 2,048 primary, require both detected
outward shocks, the existing pressure, density, velocity, entropy and
Mach conditions, and support outside the core at all three times.
At 0.75, 0.80 and 0.85 require both |r − r₂₀₄₈| / r₂₀₄₈ and
(1/2048) / r₂₀₄₈ strictly below 0.005. Keep the signed displacement
in fine faces. Report any failed comparisons using the same peak
selector without interpolating or shifting the sampling times.
Require all four pairs for a positive result. No angular structure,
3D gravity, magnetic collapse or sub-cell accuracy follows from it.

## Release

Use a formatted and strict Clippy-checked locked offline Linux release,
LTO off, 16 codegen units. On REANA run each Rust example and Python
reader control in its own workflow before submitting the five
histories through 0.20. Include the existing Profiles, Radial and
Finer controls and the new Resolution methods. Require successful
early replay before the five histories through 1.25. Use one CPU,
one thread including Rayon, OpenMP and BLAS, 2 GiB for Rust, 1 GiB
for Python and concurrent independent workflows per stage. Keep all
receipts, hashes and native output, with lossless compression for
the histories. Retain the 1,800 second cap per history. Stop after
the registered matrix or on a failed prerequisite.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_resolution.py Resolution.test_NAME -v
timeout 1800 ./solver N 0.025 CLOCK RADIUS AMBIENT END
python3 -B resolution.py rows --through END
~~~

END is 20 or 125. CLOCK, RADIUS and AMBIENT retain the
[earlier integer codes](../PROTOCOL.md). Exit 1 denotes a
measured failure and exit 2 invalid evidence.
