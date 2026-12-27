# Matched blast at two Rust and two CT clocks

Registered 27 December 2026 UTC for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
before a new Rust trajectory. The [16³ blast](../RESULTS.md)
showed 3.69% less magnetic vector L₁ error for moving planes than
for the fixed grid, with 8.19% more raw limited-face divergence.
Check whether the direction or size of either change depends on
the synchronized step. Separately measure sensitivity to the
reference timestep in the already archived constrained-transport
(CT) calculations. Keep all original verdicts.

## Clocks and motion

Use the [original experiment](../PROTOCOL.md), including the exact
seed, EOS, units, periodic box, projected compact fields, field
screen, gas-controlled coordinate planes, joint boost and final
time 0.02. On 16³ use 512 steps instead of 256. Evaluate the same
time formula at j/512, so that every even boundary matches the
original clock exactly. Do not retry a rejected step. Resume from
the midpoint within the same executable and compare every later
step record and the final checkpoint byte for byte. Bind native
metadata to the clock. Require the original per-stage, geometry,
conservation, S21, mean field, projection and Galilean limits.
Require the complete initial snapshot to match the corresponding
original case for every motion. Check the original CT seed too.

Use all three motions together after the controls pass. Each
independent trajectory and each test has its own REANA workflow.
Use a locked offline Linux release with ordinary features, LTO
off and 16 codegen units. Require formatting, strict Clippy, all
previous Rust driver controls, clock and restart controls, reader
controls and a replay of the original 8³ and 16³ campaign. Use
one CPU and thread for tests, 2 GiB for Rust and 1 GiB for Python.
Use four CPUs, four Rayon threads and 8 GiB for each trajectory,
one thread for BLAS and OpenMP throughout. Archive all outcomes.

    timeout 7200 ./solver live-blast MOTION 16 4 half

## Comparisons

At each N use the original HLLE linear CT reference with CFL
0.03125 and a second recorded HLLE linear result with CFL 0.0625.
Require identical decompressed cycle-zero tables, the archived
identities and the original budget and format checks. Use 70 and
35 cycles at 8³, 149 and 75 at 16³. Include the 8³ donor CT control
at CFL 0.0625 separately as a reconstruction contrast. Its clock
may differ. Exclude the failed 64³ reference. These comparisons
use existing CT tables and do not select a preferred reference.

Reuse the same conservative remap and the same volume-normalized
component and vector norms as in the original comparison. Measure
the change in each error from fixed to planes, the absolute
distance between the two remapped fields and the corresponding
CT differences. Check the reverse triangle bound for the magnetic
vector norm to 10⁻¹¹ absolute. Record the sign of the fixed-to-moving
difference at each pair of clocks. Compare the two Rust endpoints
directly at matched motion, including peak relative volume change,
energies, the three raw and dimensionless divergence measures and
the normalized boost difference. No new agreement tolerance or
spatial convergence order is inferred from this control.
