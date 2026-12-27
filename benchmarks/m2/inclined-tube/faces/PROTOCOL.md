# Which choices affect the fixed inclined tube in Figure 15?

Registered 27 December 2026 UTC for #9. At half a crossing the
[measured magnetic energy ratio](../FIGURE15.md) is 0.998753 and
the printed line reads about 0.8518. The axial ratios also differ.
Test sensitivity to existing solver choices, without fitting parameters
to the plot or changing any default. The paper's native numbers and
a paper-specific tolerance are unavailable.

## Paired histories

Use the [original initialization, units, EOS and grid](../PROTOCOL.md)
and [crossing clock](../CROSSING.md). Use binary64, γ = 5/3, μ₀ = 1,
ρ = P = 1, the initial shared-face curl of the prescribed potential
and zero mean field. The 16 × 16 × 32 regular fixed periodic generators
cover a 1 × 1 × 2 domain. The flow and reference speed are (1,1,2).
Keep Δt = 1/1024, the CFL check, the default topological reconstruction
and the default induction transport. Start each history from scratch.

| Profile | Face method | Induction correction |
| --- | --- | --- |
| drift | CartesianDriftHlld | MeshScaledResidual |
| resolved | CartesianResolvedHlld | MeshScaledResidual |
| cold | CartesianColdHlld | MeshScaledResidual |
| compact | CompactCellAveragesHlld | MeshScaledResidual |
| linear | LimitedLinear | MeshScaledResidual |
| screened | CartesianDriftHlld | Screened |

The screened pair changes only the correction. Resolved and cold
compare unions of 16 and 10 owners along each Cartesian line. Drift
also treats normal bulk advection separately. Compact removes the
wide line. Limited linear can change both slopes and numerical flux.
These differences cannot identify a unique cause of disagreement.

## Evidence and limits

Preserve the complete fixed-grid frames every 64 steps, starting at
zero. Retain all [original single-chart tests](../PROTOCOL.md#preflight-and-reduction)
for thermodynamics, geometry and the budget, with positive density
and pressure, scaled total changes ≤ 10⁻¹⁰, scaled mean field and
projection residual ≤ 10⁻⁹ and relative GCL defect ≤ 10⁻¹². Require
each initial cell record and all Drift frames and predictor and
corrector diagnostics to match the corresponding [fixed crossing](../crossing/fixed.txt.gz)
within 10⁻¹¹ absolute per number. Require identical bytes from frame
zero to the end of frame 64 between both lengths of each new profile.

After each stage record the maximum jump J across all 24,576 periodic
positive-axis neighbour pairs, the minimum weight w and the count of
pairs with w < 1. For each pair use r = min(ρ) and p = min(P).

    J = max(|Δρ|/r, |ΔP|/p, max_i |Δv_i| √(r/p), max_i |ΔB_i|/√p)
    w = clamp(2 − 32 J, 0, 1)

Read the input state of each stage, first the previous accepted state,
then the actual predictor. The Cartesian wide line takes the minimum
weight along the line. The pair count measures smoothness even on
profiles without that line. Record the solver's actual reconstruction
fallback count separately. Check the weight relation at every stage,
and independently reconstruct these jumps, weights and exact counts
on all saved states that start a step, within 10⁻¹¹ for real numbers.

Report both Figure 15 observables and their differences from the
[printed estimates](../figure15.json) at 1/16, 1/4 and 1/2 when
available. Retain the stroke-width ranges. Report the three divergence
RMS values as defined in the original protocol and mean vector error
scaled by 10⁻³ against the initial discrete curl shifted cyclically
by (k,k,2k) at step 64k. These measurements have no pass threshold.

## Execution

Replay the fixed, boosted and comoving crossing report byte for byte
with the compressed seed and histories. Follow the [locked release build](../PROTOCOL.md#execution)
and require all four Rust example tests and eight Python Faces methods
before evolution. Stage check.py, faces.py and test_faces.py together.
Use one CPU and thread with 1 GiB for Python or 2 GiB for Rust controls.
Run each case independently on REANA and submit all ready peers together.
Use four CPU threads, 8 GiB and one thread per BLAS and OpenMP runtime
per history. Record digests, receipts and failures.

```sh
./solver TEST --exact --nocapture
python3 -B test_faces.py Faces.test_NAME -v
timeout 5400 ./solver faces PROFILE STEPS 4
python3 -B faces.py rows --through STEPS
```

Run all six profiles for 64 steps. Require every engineering and replay
check before submitting all six 512-step histories. No larger grid or
longer run is part of this comparison.
