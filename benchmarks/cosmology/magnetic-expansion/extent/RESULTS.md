# Joint refinement of the expanding Alfvén wave on rectangular strips

The opt-in longest-side correction passed all six [registered
refinement checks](PROTOCOL.md). From 16 to 32 cells per wavelength,
the joint error fell by factors of 3.91 to 3.99 across both widths
and both clocks. With the original volume correction, three of the
six checks failed. Its seven earlier histories reproduced every
recorded physical value, including their failed decisions.

## Relative error at a = 5/16

Each entry is the Euclidean norm of the relative RMS errors in
transverse velocity q and comoving field Bc. Each norm uses every
cell in the final plane-by-plane output. N counts cells along the
wave. The columns give the number of log-scale-factor intervals.

| Grid | Volume, 2N | Volume, 4N | Longest side, 2N | Longest side, 4N |
| --- | ---: | ---: | ---: | ---: |
| 8 × 4² | 3.57724e−4 | 4.10315e−4 | 3.41083e−4 | 3.93066e−4 |
| 16 × 4² | 1.23703e−6 | 1.44478e−5 | 1.87378e−5 | 4.29907e−6 |
| 32 × 4² | 1.79522e−5 | 2.15450e−5 | 4.69968e−6 | 1.09700e−6 |
| 32 × 8² | 9.05888e−7 | 2.74756e−6 | 4.70089e−6 | 1.09823e−6 |

The first three rows narrow the box at each doubling of N. The second
and fourth keep the transverse lengths at 1/4. The volume correction
failed the last narrowing comparison on both clocks and the fixed-width
comparison at 2N. Its smallest nominal error at N = 16 came from
[cancellation](../TIME_SPLIT.md). The signed magnetic time contribution
of +1.92489e−5 nearly cancelled the remaining −1.92014e−5. With the
new scale this remaining term was −5.11199e−7. The nominal error there
increased even as the sensitivity to width fell. The original wide
32 × 8² case also had a smaller absolute error on the nominal clock.

## Effect of the width

At N = 32, widening the box from 1/8 to 1/4 in y and z changes the
volume multiplier from 1/64 to about 0.00620079. The longest-side
choice keeps it at 1/1024. The unmodified curl diagonal still depends
on the transverse geometry. The table gives signed fundamental biases
on the wide strip minus those on the narrow one.

| Measurement | Volume | Longest side |
| --- | ---: | ---: |
| Initial induction rate | +1.91504e−5 | +1.72007e−9 |
| Final field, 64 intervals | +1.87571e−5 | +1.13631e−9 |
| Final field, 128 intervals | +1.87553e−5 | +1.54367e−9 |

The [initial probes](initial.json) kept the raw rate, target,
unscreened eigenvalue and diagonal identical for the two choices on
each grid. The fraction of the initial defect left by the two passes
agreed with the diagonal prediction within 9.15e−16 for the longest
side. The [evolved measurements](results.json) use separate trajectories.

## Checks and scope

Across the 18 histories, halving the step changed neither field by
more than 5.80e−5 of its exact RMS. All individual limits passed.
The maximum relative energy discrepancy after subtracting magnetic
work was below 4.30e−14. The maximum h |div B*| / (√a Bc₀) was
below 9.66e−13 for the cell least-squares trace and arithmetic face
flux, and below 2.41e−12 for the limited face flux. The largest true
solve residual was below 1.00e−11. With the longest side the largest
absolute components of Ac and φc were below 1.030e−6 and 1.074e−14.

The [33 REANA receipts](rows/provenance.json) include nine library
checks, six reader controls, two homogeneous controls and sixteen
waves. The Rust revision was `1c5c028799`. In this directory run
`python3 -B initial.py rows` and `python3 -B extent.py rows`.
Use the [packet verifier](../../../roadmap-20261227/verify.py) to
check the full inventory, including the prerequisite controls.
The [native source study](live/RESULTS.md) repeats the longest-side
histories while retaining the clock and restarting at mid-run.
The original [volume result](../RESULTS.md) and its replay remain
unchanged. This is a joint space and time measurement for one
standing mode. The solver default is unchanged. The experiment
does not qualify near-null modes, general gauge cleaning, a moving
grid, distributed face stepping or a matched cosmological box.
