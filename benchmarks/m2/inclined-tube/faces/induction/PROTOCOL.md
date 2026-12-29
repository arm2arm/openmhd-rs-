# Where does the fixed tube lose magnetic energy?

Registered 27 December 2026 UTC for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9).
The [six fixed profiles](../RESULTS.md) gave different energy and
axial-field histories. Measure how much of each accepted energy
change already appears in the induction target and how much enters
when the solver closes the field from the vector potential. Recover
the separate potential and correction contributions on the same step.

## Controlled histories

Use the [original initialization, units, EOS, clock and six methods](../PROTOCOL.md)
unchanged. This is the periodic 16 × 16 × 32 fixed lattice, cell
volume V = 16⁻³, flow (1,1,2), γ = 5/3, μ₀ = 1 and Δt = 1/1024 in
binary64. The axial unit vector is (−1,0,2)/√5. Require the previous
short and half-crossing releases. Preserve every prior discrepancy.

Run the original example tests and new observer and reader methods
as separate REANA workflows. Require the locked offline default-feature
Linux release with 16 codegen units, LTO off, formatting and strict
Clippy checks. Use one CPU, one thread and 2 GiB for each Rust test,
1 GiB for Python. After they pass, submit one independent workflow per
profile for 64 steps. Require the complete six-case short replay before
advancing to 512. Submit all six cases concurrently within each stage.
Use four CPUs, four Rayon workers, 8 GiB and one BLAS and OpenMP thread.

```sh
timeout 5400 ./solver faces-audit PROFILE STEPS 4
```

Profiles are drift, resolved, cold, compact, linear and screened. The
audited command adds two T lines per step to the original faces stream.
After removing them, require byte-for-byte agreement with the entire
corresponding native stdout from `52d8a50d8d`, including header and
trailer. Archive the T records, original and combined stream hashes,
workflow receipts and reconstruction order. Check that the first 64
steps' T records are identical across durations. Preserve rejected
cases and stop progression on any discrepancy.

## Two budgets for the same change

Both Heun reports use the same old field O. For each stage measure
the solver's finite-volume induction target T, the actual closed curl
field C and the integrated face exchanges F. Independently accumulate
−F at the lower owner and +F at the higher owner for each of the
24,576 faces, including periodic images. Check all 8,192 target
vectors. In the following equations E(X) = Σ V |X|² / 2.

* Recover E(T) − E(O) as the sum of F dotted with the difference of
  (T + O)/2 between higher and lower owners. Record signed and
  absolute face sums.
* Split E(C) − E(T) into Σ V T·(C−T) and Σ V |C−T|²/2. Report the
  RMS vector and axial gap and both mean absolute axial fields.
* Independently sum the three S21 transfers for geometry, raw potential
  and correction. Their sum recovers E(C) − E(O). These two budgets
  describe the same change and must never be added together.

Keep predictor rows separate. Only correctors advance the accepted
energy history. Their transfers already include the integration over
the step. Sum them without a further half weight or Δt. Reconcile
every saved frame, each old field with its preceding corrector, and
the aggregate through the last step. Use 10⁻¹¹ for maximum component
residual in units of 10⁻³ and per-cell S21 residual in units of
V(10⁻³)²/2. Use 10⁻¹⁰ of the initial magnetic energy for each summed
identity and accumulated closure. These are arithmetic cross-checks.
Keep the original physical limits unchanged.

Require identical first-predictor old fields, targets, integrated
induction exchanges and geometry/raw transfers for Drift and Screened.
Compare the first closed field and the subsequent corrector targets.
Screened changes both the weighting and number of projection passes.
Compact can also change the raw potential update. The target starts
from the actual state on every step, so its accumulated changes do
not represent an independent solver trajectory. This test cannot
attribute any difference to the authors' implementation or establish
agreement with Figure 15.
