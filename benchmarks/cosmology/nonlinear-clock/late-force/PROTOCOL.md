# Late-time force accuracy under mesh refinement and translation

For [#66](https://github.com/arm2arm/openmhd-rs-/issues/66), measure
instantaneous acceleration at a = 1 on the [existing 64³ state](../LATE.md).
Keep its original CSV and locked Linux binary, signed in the
[softening capture](../softening/softening_case.py). Use a periodic
100 comoving Mpc/h box, Ωm = 0.308, H₀ = 100, G = 43.0187083681447,
mass in 10¹⁰ solar masses/h, and binary64. Apply no clock update.
This is the Rust late state, with its earlier integration errors.
There is no matched GADGET-4 acceleration reference here.

Use the direct Gaussian split with TSC, split width 1.5 mesh cells,
cutoff eight widths and ε = 0.01 comoving Mpc/h. Repeat at 128³,
256³ and 512³ force nodes. Use three translations at each mesh,
in units of its own cell width. Preserve sorted identities, masses,
and positions modulo the shift and the box to 10⁻¹¹ absolute.

| Name | Shift |
| --- | --- |
| origin | (0, 0, 0) |
| whole | (1, −2, 3) |
| half | (1/2, 1/2, 1/2) |

## Reference and decisions

Use [two independent Ewald splits](EWALD.md) on sorted indices
19 + 4021 j for j = 0…63. Include the spline correction. No selection
by measured error. Transfer the earlier same-snapshot and Gaussian
TSC limits from revision `3dc41ea718` at
`benchmarks/cosmology/c1_same_snapshot_forces.json` and
`benchmarks/cosmology/c1_gaussian_tsc_validation.json`. These define
new diagnostics for a clustered late state. They leave the original
matched power, timestep, halo and initial force decisions unchanged.

Compute relative RMS as the square root of the total squared vector
difference divided by the summed squared reference norm. Reject
nonfinite inputs, a zero reference norm, bad inputs or missing rows.
Report the projection response, coherence, and the 50th, 95th, 99th
and largest vector difference divided by the reference RMS, without
additional cuts. Compute quantiles by linear interpolation at (N−1)p.

* Require each Ewald tail below 10⁻¹⁰ GM/L² and mutual relative RMS
  ≤ 2 × 10⁻⁹ with the αL = 6 result as reference. Only then interpret
  the absolute error of each of the nine captures against both
  reference sets. The limit for each sample is 0.05.
* For every mesh compare all 262,144 rows to the same mesh at the
  origin, with whole-cell relative RMS ≤ 10⁻⁸ and half-cell ≤ 0.02.
  Compare each pair of origin meshes with the finer as reference,
  requiring relative RMS ≤ 0.05. Report the two successive grid
  changes separately from the end-to-end change. Report all failures.

## Execution

Require the [seven earlier controls](../LATE.md), the five independent
[softening reader tests](../softening/PROTOCOL.md) and five
[Ewald controls](test_ewald.py) to pass on REANA. Run the Ewald
controls separately with one CPU and 1 GiB. Use single-threaded BLAS
and OpenMP in every workflow. Submit the two references and eight
new mesh cases independently and concurrently. Reuse exactly the
unshifted 512³ capture `eps010` with its original receipt and digest.

The references use the [registered commands](EWALD.md). For each
other capture, stage `solver`, `initial.csv`, `softening_case.py`
and [mesh_case.py](mesh_case.py) together. Use eight CPUs, eight
Rayon workers, 20 GiB and a 900 second solver limit in a separate
workflow per case. Invoke `python3 -B mesh_case.py SIDE-NAME`.
Capture stdout, input and output digests and `forces.csv.gz`.
Name each native file `SIDE-NAME.csv.gz` in the analysis directory.
Keep the original `eps010.csv.gz` name for the shared run. Run
`python3 -B review.py initial.csv logs NATIVE_DIR` from this folder
after checking the receipts. Retain the full Ewald vectors, sampled
mesh vectors and all-row reductions with the packet digests. The
large native outputs remain in their individual REANA workspaces.
A failure blocks escalation. No long history is released here.
