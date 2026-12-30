# Which faces lose the central mass and what sets their flux?

Starting at `a4ba25336`, freeze the six [original moving gas
trajectories](../planar/README.md) at N = 96 with the same units, clocks,
initialization, two offsets and three seeds. Replay until the first outer
endpoint at s t/h ≥ 1. No feedback from an alternative into the gas.
Keep the [planar checks and limits](../planar/PROTOCOL.md) and earlier
failed screens. Compare the original input hashes and all available
accepted gas steps with their archives. Stop on any discrepancy above
10⁻¹⁰ in normalized budgets or physical checks, negative states or retry.

For the 128 initially nearest labels sum every boundary face once,
positive into these labels. Split off the exchanges with the next
128 labels, retaining all other neighbours as a separate bin. Sum old
and new half-step contributions separately. Keep the donor correction
and the integration remainder. Check against the independent change
of measured minus exact mass integrated over the actual cells. Require
each native reconstructed mass flux to agree with the live flux to
10⁻¹⁰ in units of h² times incident mass flux. Compare the total
and the sum of absolute face errors, both per 128 h³. Retain the
per-step and per-stage totals, with the largest signed deficits.

Evaluate these alternatives on the same recorded geometry, frame,
step lengths and old and predicted primitive states.

1. Reproduce the live limited reconstruction and HLLC.
2. Change only HLLC to a converged ideal-gas Riemann mass flux.
3. Drop only the spatial offsets at faces, retaining each stage's
   cell states and HLLC. Keep the prediction fixed.
4. Combine 2 and 3.
5. For diagnosis supply the exact planar **cell averages** on each
   side to 4, with no spatial offsets. This uses the known solution.

Each comparison subtracts the same instantaneous planar flux integrated
over patches of the moving face. This is a fixed-state diagnostic.
No counterfactual trajectory or entropy verdict follows from these sums.

Use all whole steps whose **start** is at 0.30 ≤ s t/h < 0.65 as
the primary window. Show the preceding and following steps separately
through one spacing. Flag a candidate for a future evolution only if
it reduces the magnitude of the signed window face error by at least
20% on all three seeds at each offset and does not increase the sum of
absolute face errors on any of them. Exclude 5 from adoption. Do not
change any earlier limits or solver defaults.

Before all six individual profile workflows, check the exact normal
solve against analytic shocks, contacts, fans and symmetry, the gas
jump, polygon integration and the read-only observer. Use independent
REANA workflows concurrently for each ready group with four CPUs,
4 GiB, four Rayon workers, one Rust harness and BLAS/OpenMP thread each.
