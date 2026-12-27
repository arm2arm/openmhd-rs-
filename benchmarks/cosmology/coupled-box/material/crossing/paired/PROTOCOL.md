# Does the live sheet offset the increase in dissipation from paired layers?

Registered on 27 December 2026 UTC before the paired evolutions. On the
[recorded paths](../budget/affine/RESULTS.md), combining the 128 layers
into 64 before evaluating the quadratic stress increased the post-fold
mass mean of ΔK/K₀ by 1.22545. The change of trajectory contributed
−1.18036. The 64-layer trajectory also had a different inertia, gas
representation and dark matter sampling. This control changes only
the spatial support and allocation of the dissipative pressure while
solving for all 128 gas faces and 128 particles again.

## Model and discrete pressure

Keep the [refinement setup](../refine/PROTOCOL.md) in binary64, with
periodic comoving length, transverse area, G and Hubble constant all
one. Use Einstein–de Sitter expansion from a₀ = 0.25, the same gas
mass labels, baryon fraction 0.16, displacement amplitude 0.625,
sound parameter 0.018, γ = 5/3 and spline softening 1/16. There is
no magnetic field, remap or mass transfer. Keep the [material](../../PROTOCOL.md)
inertia, piecewise linear velocities, pressure secants, path-integrated
gravity and exact drift D and kick factors. Gas remains ordered.
Keep particle labels even when their order reverses.

Group the fixed gas labels (2j, 2j+1) for j = 0,…,63. At every trial
and on the accepted drift write hᵢ₀, hᵢ₁ for the two widths of layer
i and mᵢ for its mass. Let H₀, H₁ and M be the corresponding pair sums.
With α = γ−1, define

    sᵢ = hᵢ₀ − hᵢ₁                  S = s₀ + s₁
    rᵢ = (hᵢ₁/hᵢ₀)^(−α)            rG = (H₁/H₀)^(−α)
    λᵢ = (hᵢ₁/mᵢ)^α                  λG = (H₁/M)^α
    cᵢ = max(sᵢ,0) / [(hᵢ₀+hᵢ₁)/2]
    pG = [2rG/(1+rG)] [2M/(H₀+H₁)] [max(S,0)/D]² .

Use the signed sum of the individual width changes for S to retain
small changes lost on subtracting two rounded pair widths. For S ≤ 0
set both additions to zero. For S > 0 use

    δpᵢ = pG S λG cᵢ / Σⱼ [λⱼ max(sⱼ,0) cⱼ] .

Common positive rescalings of the compression lengths and strains
cancel between numerator and denominator. Do not divide by a vanishing
weight, apply a compression floor or switch to another stress. Reject
invalid inputs or nonfinite results. The strain weighting gives equal
extra pressure on two same-density layers under proportional compression
for any mass split. An expanding child receives no extra pressure.

Add δpᵢ to each child's own adiabatic secant. Use the resulting P*ᵢ
for both D(P*ᵢ₋₁−P*ᵢ) at node i and Iᵢ₁ = Iᵢ₀ + P*ᵢ sᵢ in the layer.
There is no subsequent heat adjustment. The excess internal energy
above the closing adiabat is Cᵢ = δpᵢ sᵢ ≥ 0. Retain the earlier
heat convention Hᵢ,heat = (1+rᵢ) Cᵢ/(2rᵢ) separately. For
K = P/ρ^γ = α I h^α/m^γ the intended identity is

    Σᵢ mᵢ ΔKᵢ = α Σᵢ λᵢ Cᵢ = α λG pG max(S,0) .

This matches the **discrete** merged source of mass-weighted K. It
does not impose a common child entropy, integrated thermal work or
mass-weighted log K. Report the signed difference Σᵢ Cᵢ − pG max(S,0),
mixed-sign pairs and compressing layers whose pair has S ≤ 0. A
contracting child can lose its local damping in such a pair. The
[diagonal pressure derivative](../iteration/PROTOCOL.md) no longer
describes the coupled iteration.

## Cases and checks

Use one locked offline Linux release of the sheet-force example,
LTO off, 16 codegen units. Check formatting and strict Clippy. Run
each Rust material and Python reader control separately on REANA.
Use one CPU and thread per case including BLAS, OpenMP, Rayon and the
Rust test runner, 2 GiB for Rust, 1 GiB for Python controls. Submit
ready peers together. Use case IDs `paired-128-CLOCK-END`.

~~~sh
./solver TEST --exact --nocapture
timeout 1800 ./solver paired 128 CLOCK END
python3 -B paired.py rows --through END
~~~

After controls, release clocks 384 and 768 together through END = 98.
Release both through 128 only after both earlier processes, archives
and independent engineering checks pass. Apply the same rule for 192
and stop there. Start each run at the original seed. Keep all partial
records and failures. Do not retune a clock, pressure, iteration or
tolerance after a failure.

Use the header `PAIRED_V1 128 CLOCK COUNT EPS GAMMA K0`, then the
original INITIAL, STATE, GAS, DM, STEP, LOAD and END records, with
COUNT = END × CLOCK/192 and aⱼ = 0.25 × 2.5^(j/CLOCK). LOAD gives the
actual pressure including both terms. Verify inventories, executable,
commands, resources, native and gzip digests, previous verdicts and
the entire earlier prefix except the header count and shorter END.
Check initialization including loads against the corresponding
[original 128-layer records](../refine/rows/provenance.json).

Reconstruct every trajectory with the [refinement checks](../refine/PROTOCOL.md#independent-checks)
using the paired law. Keep the 0.8 relaxation only for intermediate
gas trials, full particle updates and full accepted candidate. Require
the undamped maximum velocity change ≤ 5 × 10⁻¹³ within 32 iterations.
Retain finite values, positive gas states, fixed masses, both gravity
quadratures, reflection, net momentum and force, local and total
entropy bounds and the raw signed expansion residual. The original
limits are 10⁻¹⁴ for masses, energy integrals and local work, 10⁻¹¹
for path quadrature, kinematics and mechanical balances, and 10⁻¹⁰
for fields, pressure, reflection, momentum and entropy ratios. Check
the step entropy ratio against 1 + Cᵢ/(rᵢ Iᵢ₀). Check the pair identity
after division by M and the largest of K₀ and the two closing K values
to 10⁻¹⁰. Keep the scalar cross-check for vectorized gravity at 10⁻¹¹.

## Discriminating measurements

At clock 384 compare the mass mean of ΔK/K₀ over the whole domain.
Use the same discrete pressure convention for each of four quantities.

1. A is the original 128-layer measurement.
2. B applies the paired source to those same 128-layer drifts.
3. C is the new coupled 128-layer measurement.
4. D is the original 64-layer measurement on its own trajectory.

Report B−A (direct support change), C−B (live response at fixed
resolution) and D−C (remaining changes of representation and motion).
Check their signed sum against D−A to 10⁻¹⁰ times the larger of unity
and the largest absolute source. Compare A, B and C at 768 on all
native substeps between the same boundaries. Use common clock-384
windows 0→196, 196→197, 197→384 and 288→384, truncating to the released
endpoint and omitting empty intervals. Keep the earlier continuous
affine-work estimates separate. These contributions depend on the
chosen order and cannot isolate gravity alone.

At END = 98 compare the pre-fold thermal excess with the archived
smooth 128-layer runs at the corresponding clock. Keep the original
particle reversal and [two-sided jump](../jump/PROTOCOL.md) diagnostics
at every applicable native boundary. Also use the [fixed physical
intervals](../refine/WIDTHS.md) of 64/384 on both clocks with both
entropy averages. Keep unsupported samples, reason counts, paired gap
comparisons where defined, and the original 10⁻¹² relative guard.
Only engineering checks govern release. No threshold on response,
shock identification or convergence is introduced. Preserve all prior
iteration and jump failures. This experiment cannot qualify a 3D box.
