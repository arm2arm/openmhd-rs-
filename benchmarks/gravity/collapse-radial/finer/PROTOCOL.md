# Does one more grid doubling resolve the smallest-softening front?

Registered 27 December 2026 UTC after the [first radial ladder](../RESULTS.md)
and before the new runs. Only ε = 0.025 produced an outward shock
outside 3ε on the previous grids. The shock moved by one fine face
between 256 and 512 cells per radius. The other softenings still fail
their original support checks. Hold those results and all budgets fixed.

Use the [same radial equations and staged controls](../PROTOCOL.md).
Add N = 1024 at ε = 0.025 only, with the primary, half-step, radius 3
and lower ambient choices, keeping every output time and the same three
shock observations. On the new Linux release repeat the primary N = 512
case as an identity check. Require the previous full engineering replay
and its three original failed reference decisions. All five jobs through
0.20 must pass before starting the five full runs through 1.25. Require
the N = 512 output to match the corresponding previous raw record
byte for byte at each endpoint. Keep the 0.20 prefix on all five cases.

Use one CPU and thread and 2 GiB per Rust case, 1 GiB per Python
control. Repeat all radial example and reader controls, including
the additional finer-grid checks. Use the same offline build and
separate REANA workflow per case with ready peers submitted concurrently.
Use `timeout 1800 ./solver N 0.025 CLOCK RADIUS AMBIENT END` and
`python3 -B finer.py rows --through END` from this directory. Stop
after this grid doubling. No extension of the duration or change to
the front selection, flank separation, thermodynamic variables or
comparison intervals is allowed in this experiment.

Reapply the 1% full and resolved profile budgets and 0.5% shock
budget to 512 → 1024 and all three controls versus the new primary.
Retain failed tests and the grid-quantized candidate radii. Separately
report the scale h/r of a one-face change and the offsets at all three
observation times. At r near 0.147 one new face still spans 0.66%.
A repeated face location would satisfy the discrete radius comparison
but would not establish a sub-cell location or release any 3D run.
