# Does the guide field change the measured spin of a fixed core?

Registered on 27 December 2026 UTC for [issue 15](https://github.com/arm2arm/openmhd-rs-/issues/15).
In the [rotating cloud](../RESULTS.md#why-the-measured-rotation-changes-sign-on-refinement)
the initial and final specific angular momenta differ by −0.284% on
8³ and +4.552% on 16³ with self-gravity on. That comparison varies
the resolution. Here vary the initial field at each resolution with
the gas, gravity switch, spin sign and clock held fixed.

## Physical cases

Retain the [original experiment](../PROTOCOL.md), [rotation](../SPIN.md)
and [fixed physical volumes](../SPIN_GRID.md). Use one binary64 gas
with γ = 5/3 and pressure 0.1 in the periodic unit cube, G = 1,
scale factor one, magnetic permeability one. The background density
is one and the spherical excess has amplitude two and radius 3/8.
Use the original quadrature for the density. For displacement r from
the box centre initialize the velocity at each cell centroid to

    ± 0.5 max(0, 1 − |r|²/(3/8)²)² (−y, x, 0).

On N³ fixed Cartesian cells use both N = 8 and 16 with a matching
N³ CIC mesh. Run both signs with and without gravity, for each
of two vertical fields, Bz = 1/8 and Bz = 0. The gas begins with
the same mass, momentum and internal energy. Only the harmonic
field and its energy V/128 differ. Use the existing MHD update in
both cases. Retain the kick and face diagnostics and the two Heun
stages. Hold the endpoint at t = 1/8 after 32 steps of 1/256.
The centred region is [3/8,5/8)³. The offset region remains
[1/2,3/4) × [3/8,3/4) × [1/2,3/4).

Replay the earlier twelve grid records and the signed decomposition
first. Require both the solver log and the full native face stream
to match their published digests for every repeated guide case.
Retain all original field, material, pressure, inventory, impulse,
step, cumulative and region checks, including cell-centre lever
arms. Use the analytic initial cell checks to 10⁻¹⁴ absolute for
both fields. Require identical initial fluid fingerprints under
the gravity switch within each field setting. The guide reader
wraps the original reduction and adds the same checks as the zero
reader on initial mass, momentum, pressure and energy. Require an
identical digest of masses and momenta in owner order for each
field pair, with the appropriate magnetic energy in each. In zero field require
zero field and magnetic energy throughout, including all three
reported RMS divergences. Use no magnetic energy ratio in that case.

## Contrasts

For j = Lz/M in the centred core compute j₁/j₀ − 1 and its
[four signed terms](../specific.py). Each torque increment is
divided by M₁j₀. The mass term is −ΔM/M₁. Retain the closure
bounds 10⁻¹² for each run and 2 × 10⁻¹² for differences. Check
spin reflection for each normalized term, the centred core mass,
angular momentum and specific angular momentum ratios, inward,
outward and polar outward masses and, where defined, the magnetic
energy ratio. Require each absolute discrepancy below 10⁻¹⁰.

At each N and sign compute the guide result minus the zero-field
result with gravity on, then with gravity off. Report both and their
difference, including each term in the angular budget. Retain the
complete endpoint and regional measures. Report direction changes
on mesh refinement and keep the result for each spin. Do not select
signs or grids after measuring the effect. There is no physical
threshold on these contrasts. They include the effect of altered
gas flow and all numerical fluxes. The difference cannot isolate
the Maxwell stress. Two grids cannot establish convergence, and
the boundary is periodic so outward mass has no escape criterion.

## Execution

Require formatting, strict Clippy and one locked offline Linux
release with LTO off and 16 codegen units. On REANA run the exact
gas-blob driver and surface unit tests including the new zero-field
tests. Run the existing Surface, Spin and SpinGrid methods and the
new per-case and comparison methods, each separately. Set one CPU
and one thread including BLAS, OpenMP and Rayon. Use 1 GiB for Python
tests and 2 GiB for Rust tests. Stage the three original per-case
reader modules and the new required modules flat.

After all controls pass submit all sixteen independent cases
concurrently, one CPU and thread, 6 GiB per workflow. Retain the
native solver log and face file in each workspace. Archive the
compact output, raw stream digests, controls, resources, commands
and any failures. Use NAME in plus-gravity, minus-gravity,
plus-control, minus-control. Each physical command below is paired
with the corresponding reader in the same workflow.

~~~sh
timeout 900 ./solver --spin-grid NAME N 32 --surface record.faces > solver.txt
timeout 900 python3 -B field.py --guide NAME N 32 solver.txt record.faces
timeout 900 ./solver --spin-zero NAME N 32 --surface record.faces > solver.txt
timeout 900 python3 -B field.py NAME N 32 solver.txt record.faces
python3 -B contrast.py rows
~~~
